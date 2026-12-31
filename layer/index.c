// SPDX-License-Identifier: GPL-2.0-only
/*
 * In-memory attribute index of the MoobFS memory layer (phase 2d, domains in Q2a).
 *
 * Built per permission domain by the first query on it (ADR-0012), by walking
 * that domain's lower subtree and reading every user.moob.* attribute; a built
 * domain is kept current by the xattr, unlink, rmdir, rename, setattr, set_acl
 * and link paths of main.c; never persisted. The index is
 * partitioned by permission domain (docs/spec-query-v2.md): a partition is the
 * set of entries of one attribute name in one domain, split again by whether
 * the inode passes the homogeneity rule. Answers MOOB_IOC_QUERY (all
 * partitions; privileged when domains are on) and MOOB_IOC_GET_INFO on the
 * mount root, and MOOB_IOC_QUERY2 and MOOB_IOC_QUERY2_BATCH (one domain) on a
 * domain directory.
 */
#include <linux/module.h>
#include <linux/slab.h>
#include <linux/namei.h>
#include <linux/file.h>
#include <linux/xattr.h>
#include <linux/uaccess.h>
#include <linux/dcache.h>
#include <linux/seqlock.h>
#include <linux/lockref.h>
#include <linux/list.h>
#include <linux/string.h>
#include <linux/uio.h>
#include <linux/limits.h>
#include <linux/posix_acl.h>
#include <linux/capability.h>
#include <linux/uidgid.h>
#include <linux/random.h>
#include <linux/siphash.h>
#include <linux/sched.h>
#include <linux/sched/mm.h>
#include <linux/shrinker.h>
#include <linux/jiffies.h>
#include <linux/security.h>
#include <linux/ktime.h>
#include <linux/delay.h>
#include <linux/moduleparam.h>
#include "moobl.h"
#include "moobl_compat.h"
#include "moobfs_attr.h"
#include "moobfs_ioctl.h"

#define CREATE_TRACE_POINTS
#include "moobl_trace.h"

/*
 * Every section runs in a NOFS scope, so an accounted allocation made with the index lock held
 * does not recurse into filesystem reclaim. The scope dates from when eviction took the lock;
 * since ADR-0038 (issue #117) eviction does not, and reclaim reaches the lock only through the
 * shrinker, which takes it with a trylock. The scope and the lockdep annotation in
 * moobl_index_init() are kept unchanged.
 */
static inline unsigned int ix_write_lock(struct moobl_index *ix)
{
	down_write(&ix->lock);
	return memalloc_nofs_save();
}

static inline void ix_write_unlock(struct moobl_index *ix, unsigned int nofs)
{
	memalloc_nofs_restore(nofs);
	up_write(&ix->lock);
}

static inline unsigned int ix_read_lock(struct moobl_index *ix)
{
	down_read(&ix->lock);
	return memalloc_nofs_save();
}

static inline void ix_read_unlock(struct moobl_index *ix, unsigned int nofs)
{
	memalloc_nofs_restore(nofs);
	up_read(&ix->lock);
}

/* One partition: ordered in ix->names by (name, domain, hetero). */
struct moobl_ix_name {
	struct rb_node node;
	struct rb_root entries;		/* struct moobl_ix_entry, ordered by (type, value, ino) */
	u32 count;
	u64 domain;			/* lower ino of the domain directory; 0: outside any domain */
	bool hetero;			/* inodes failing the homogeneity rule */
	char name[MOOB_ATTR_NAME_MAX + 1];
};

struct moobl_ix_inode {
	u64 ino;
	u32 gen;			/* the lower inode's i_generation: with ino, one inode */
	struct list_head entries;	/* this inode's typed attributes */
	struct rcu_head rcu;		/* freed after a grace period: see moobl_index_inode_cached */
	char *path;			/* mount-relative path recorded at scan or write time */
	u64 domain;			/* partition key of all its entries */
	bool hetero;
	/*
	 * Holds every typed attribute of its file: set when the file was read whole from the
	 * lower filesystem, or when the record was made by a write in a built domain. A write
	 * in a domain being built makes a record with that attribute only (F1, journal 0266).
	 */
	bool whole;
};

/* Where an inode's entries belong (docs/spec-query-v2.md §2, §3). */
struct moobl_place {
	u64 domain;
	bool hetero;
};

struct moobl_ix_entry {
	struct rb_node node;
	struct list_head by_ino;
	struct moobl_ix_name *name;
	struct moobl_ix_inode *owner;
	u8 type;
	u16 len;			/* payload length, type byte excluded */
	u8 value[];
};

static inline struct moobl_index *IX(struct super_block *sb)
{
	return &MOOBL_SB(sb)->index;
}

/* ---- ordering ---------------------------------------------------------- */

static u64 double_key(const u8 *payload)
{
	u64 bits = moob_attr_get64(payload);

	/* Maps IEEE 754 binary64 to an unsigned key with the same ordering. */
	return (bits & (1ULL << 63)) ? ~bits : (bits | (1ULL << 63));
}

/* Compares a stored entry with (type, payload, len); ino breaks ties on request. */
static int value_cmp(u8 atype, const u8 *a, u16 alen, u8 btype, const u8 *b, u16 blen)
{
	if (atype != btype)
		return atype < btype ? -1 : 1;
	switch (atype) {
	case MOOB_T_INT64:
	case MOOB_T_TIME: {
		s64 x = (s64)moob_attr_get64(a), y = (s64)moob_attr_get64(b);

		return x < y ? -1 : x > y ? 1 : 0;
	}
	case MOOB_T_DOUBLE: {
		u64 x = double_key(a), y = double_key(b);

		return x < y ? -1 : x > y ? 1 : 0;
	}
	case MOOB_T_BOOL:
		return a[0] < b[0] ? -1 : a[0] > b[0] ? 1 : 0;
	default: {
		int c = memcmp(a, b, min(alen, blen));

		if (c)
			return c;
		return alen < blen ? -1 : alen > blen ? 1 : 0;
	}
	}
}

static int entry_cmp(const struct moobl_ix_entry *e, u8 type, const u8 *v, u16 len, u64 ino)
{
	int c = value_cmp(e->type, e->value, e->len, type, v, len);

	if (c)
		return c;
	return e->owner->ino < ino ? -1 : e->owner->ino > ino ? 1 : 0;
}

/* ---- accounting and lookup --------------------------------------------- */

/*
 * The record that counts a partition's bytes (ADR-0027): the domain's, or the outside part's for
 * key 0. Everything charged to a partition exists only while its domain is being built or is
 * built (domain_live()), and a record is not erased before that, so a missing one is a bug.
 */
static struct moobl_domain *part_rec(struct moobl_index *ix, u64 domain)
{
	struct moobl_domain *dom = domain ? xa_load(&ix->domains, (unsigned long)domain)
					  : &ix->outside;

	lockdep_assert_held_write(&ix->lock);
	WARN_ON_ONCE(!dom);
	return dom;
}

static void part_add(struct moobl_index *ix, u64 domain, size_t bytes)
{
	struct moobl_domain *dom = part_rec(ix, domain);

	if (dom)
		WRITE_ONCE(dom->used, dom->used + bytes);
}

static void part_sub(struct moobl_index *ix, u64 domain, size_t bytes)
{
	struct moobl_domain *dom = part_rec(ix, domain);

	if (dom) {
		WARN_ON_ONCE(dom->used < bytes);
		WRITE_ONCE(dom->used, dom->used - min_t(u64, dom->used, bytes));
	}
}

/*
 * One record joins (add) or leaves the heterogeneous partition of domain: the count that
 * MOOB_QUERY2_F_REPORT reads in O(1) (ADR-0063 feature 1, spec-query-v2 §4.8). A record of the
 * outside part (key 0: a file that could not be placed, or that kept moving) counts there and
 * in no domain.
 */
static void part_hetero(struct moobl_index *ix, u64 domain, bool add)
{
	struct moobl_domain *dom = part_rec(ix, domain);

	if (!dom)
		return;
	if (add) {
		WRITE_ONCE(dom->hetero, dom->hetero + 1);
	} else {
		WARN_ON_ONCE(!dom->hetero);
		if (dom->hetero)
			WRITE_ONCE(dom->hetero, dom->hetero - 1);
	}
}

/* Bytes for the partition domain: the mount's budget, and the partition's own count. */
static int charge(struct moobl_index *ix, u64 domain, size_t bytes)
{
	if (ix->used + bytes > ix->budget) {
		ix->refusals++;	/* never reset: concurrent builds compare samples (issue #111) */
		return -ENOMEM;
	}
	ix->used += bytes;
	part_add(ix, domain, bytes);
	return 0;
}

/*
 * An update failed after the lower change (F2, ADR-0016): the domain's entries no longer match
 * the lower filesystem. A built domain is built again by the next query that needs it
 * (domain_fresh), as after a rename in it; a domain being built starts its build again. Only
 * that domain is affected, and no answer comes from it until it is built again.
 */
static void domain_lost(struct moobl_index *ix, u64 domain, int err)
{
	struct moobl_domain *dom = domain ? xa_load(&ix->domains, (unsigned long)domain)
					  : &ix->outside;

	lockdep_assert_held_write(&ix->lock);
	trace_moobfs_index_incomplete(ix->dev, err);
	/* a user can cause it at will (a budget full of values): the tracepoint counts (0221) */
	pr_warn_once("moobfs_layer: index update failed (%d); its domain is built again by the next query\n",
		     err);
	if (!dom)
		return;
	if (dom->state == MOOBL_DOM_BUILDING)
		dom->restart = true;
	else if (dom->state == MOOBL_DOM_BUILT)
		WRITE_ONCE(dom->lost, true);
}

static void uncharge(struct moobl_index *ix, u64 domain, size_t bytes)
{
	ix->used -= min_t(u64, ix->used, bytes);
	part_sub(ix, domain, bytes);
}

/* What an inode record costs besides its entries: the record and its recorded path. */
static size_t rec_bytes(const struct moobl_ix_inode *rec)
{
	return sizeof(*rec) + (rec->path ? strlen(rec->path) + 1 : 0);
}

static int part_cmp(const char *name, u64 domain, bool hetero, const struct moobl_ix_name *nm)
{
	int c = strcmp(name, nm->name);

	if (c)
		return c;
	if (domain != nm->domain)
		return domain < nm->domain ? -1 : 1;
	return (int)hetero - (int)nm->hetero;
}

static struct moobl_ix_name *name_find(struct moobl_index *ix, const char *name, u64 domain,
				       bool hetero)
{
	struct rb_node *n = ix->names.rb_node;

	lockdep_assert_held(&ix->lock);
	while (n) {
		struct moobl_ix_name *nm = rb_entry(n, struct moobl_ix_name, node);
		int c = part_cmp(name, domain, hetero, nm);

		if (!c)
			return nm;
		n = c < 0 ? n->rb_left : n->rb_right;
	}
	return NULL;
}

/* First partition of this name at or after (domain, hetero), or NULL. */
static struct moobl_ix_name *name_lower_bound(struct moobl_index *ix, const char *name, u64 domain,
					      bool hetero)
{
	struct rb_node *n = ix->names.rb_node;
	struct moobl_ix_name *best = NULL;

	while (n) {
		struct moobl_ix_name *nm = rb_entry(n, struct moobl_ix_name, node);

		if (part_cmp(name, domain, hetero, nm) <= 0) {
			best = nm;
			n = n->rb_left;
		} else {
			n = n->rb_right;
		}
	}
	return best && !strcmp(best->name, name) ? best : NULL;
}

static struct moobl_ix_name *name_get(struct moobl_index *ix, const char *name, u64 domain,
				      bool hetero)
{
	struct rb_node **p = &ix->names.rb_node, *parent = NULL;
	struct moobl_ix_name *nm;

	lockdep_assert_held_write(&ix->lock);
	while (*p) {
		int c;

		parent = *p;
		nm = rb_entry(parent, struct moobl_ix_name, node);
		c = part_cmp(name, domain, hetero, nm);
		if (!c)
			return nm;
		p = c < 0 ? &parent->rb_left : &parent->rb_right;
	}
	if (charge(ix, domain, sizeof(*nm)))
		return ERR_PTR(-ENOMEM);
	nm = kzalloc(sizeof(*nm), GFP_KERNEL_ACCOUNT);
	if (!nm) {
		uncharge(ix, domain, sizeof(*nm));
		return ERR_PTR(-ENOMEM);
	}
	strscpy(nm->name, name, sizeof(nm->name));
	nm->domain = domain;
	nm->hetero = hetero;
	nm->entries = RB_ROOT;
	rb_link_node(&nm->node, parent, p);
	rb_insert_color(&nm->node, &ix->names);
	return nm;
}

static void name_put_if_empty(struct moobl_index *ix, struct moobl_ix_name *nm)
{
	if (nm->count)
		return;
	rb_erase(&nm->node, &ix->names);
	uncharge(ix, nm->domain, sizeof(*nm));
	kfree(nm);
}

static void rec_drop(struct moobl_index *ix, struct moobl_ix_inode *rec);

/*
 * The record of inode (ino, gen), created if there is none. A record with the same number and
 * another generation belongs to a file removed on the lower, behind the layer, whose number the
 * lower filesystem gave to a new file (GHSA-756j-cgwq-gvwm): its entries are the removed file's
 * values and go with it, or the next index_put() would move them into the new file's partition.
 */
static struct moobl_ix_inode *inode_rec_get(struct moobl_index *ix, u64 ino, u32 gen)
{
	struct moobl_ix_inode *rec = xa_load(&ix->inodes, ino);

	lockdep_assert_held_write(&ix->lock);
	if (rec && rec->gen == gen)
		return rec;
	if (rec)
		rec_drop(ix, rec);
	/* a new record is in the outside part (domain 0) until rec_set_partition() moves it */
	if (charge(ix, 0, sizeof(*rec)))
		return ERR_PTR(-ENOMEM);
	rec = kzalloc(sizeof(*rec), GFP_KERNEL_ACCOUNT);
	if (!rec) {
		uncharge(ix, 0, sizeof(*rec));
		return ERR_PTR(-ENOMEM);
	}
	rec->ino = ino;
	rec->gen = gen;
	INIT_LIST_HEAD(&rec->entries);
	if (xa_err(xa_store(&ix->inodes, ino, rec, GFP_KERNEL_ACCOUNT))) {
		kfree(rec);
		uncharge(ix, 0, sizeof(*rec));
		return ERR_PTR(-ENOMEM);
	}
	ix->inode_count++;
	return rec;
}

static void inode_rec_put_if_empty(struct moobl_index *ix, struct moobl_ix_inode *rec)
{
	if (!list_empty(&rec->entries))
		return;
	if (rec->hetero) {
		ix->hetero_count--;
		part_hetero(ix, rec->domain, false);
	}
	xa_erase(&ix->inodes, rec->ino);
	uncharge(ix, rec->domain, rec_bytes(rec));
	kfree(rec->path);
	kfree_rcu(rec, rcu);	/* moobl_index_inode_cached() reads gen under RCU */
	ix->inode_count--;
}

static void entry_free(struct moobl_index *ix, struct moobl_ix_entry *e)
{
	lockdep_assert_held_write(&ix->lock);
	rb_erase(&e->node, &e->name->entries);
	list_del(&e->by_ino);
	e->name->count--;
	ix->entries--;
	uncharge(ix, e->name->domain, sizeof(*e) + e->len);
	name_put_if_empty(ix, e->name);
	kfree(e);
}

/*
 * A record that lost part of its file's attributes is dropped whole (journal 0156): with no
 * record, rec_whole() cannot vouch for it, and a rename or a link reads the file again from
 * the lower filesystem instead of carrying the partial record into another built domain.
 */
static void rec_drop(struct moobl_index *ix, struct moobl_ix_inode *rec)
{
	struct moobl_ix_entry *e, *tmp;

	list_for_each_entry_safe(e, tmp, &rec->entries, by_ino)
		entry_free(ix, e);
	inode_rec_put_if_empty(ix, rec);
}

static struct moobl_ix_entry *entry_find(struct moobl_ix_inode *rec, const char *name)
{
	struct moobl_ix_entry *e;

	list_for_each_entry(e, &rec->entries, by_ino)
		if (!strcmp(e->name->name, name))
			return e;
	return NULL;
}

/* The entry of rec under one name node of rec's partition (NULL node: none carries it). */
static struct moobl_ix_entry *entry_find_node(struct moobl_ix_inode *rec,
					      const struct moobl_ix_name *nm)
{
	struct moobl_ix_entry *e;

	if (!nm)
		return NULL;
	list_for_each_entry(e, &rec->entries, by_ino)
		if (e->name == nm)
			return e;
	return NULL;
}

static void entry_link(struct moobl_ix_name *nm, struct moobl_ix_entry *e, u64 ino)
{
	struct rb_node **p = &nm->entries.rb_node, *parent = NULL;

	while (*p) {
		struct moobl_ix_entry *cur;

		parent = *p;
		cur = rb_entry(parent, struct moobl_ix_entry, node);
		p = entry_cmp(cur, e->type, e->value, e->len, ino) < 0 ? &parent->rb_right
								       : &parent->rb_left;
	}
	rb_link_node(&e->node, parent, p);
	rb_insert_color(&e->node, &nm->entries);
}

/*
 * Moves every entry of an inode to the partition given by pl. An entry that cannot be
 * moved for lack of memory is dropped and the domain of pl is built again (domain_lost), so it
 * can never be answered from a partition it no longer belongs to. Caller holds the write lock.
 */
static int rec_set_partition(struct moobl_index *ix, struct moobl_ix_inode *rec,
			     const struct moobl_place *pl)
{
	struct moobl_ix_entry *e, *tmp;
	int err = 0;

	if (rec->domain == pl->domain && rec->hetero == pl->hetero)
		return 0;
	list_for_each_entry_safe(e, tmp, &rec->entries, by_ino) {
		struct moobl_ix_name *old = e->name, *nm;

		rb_erase(&e->node, &old->entries);
		old->count--;
		nm = name_get(ix, old->name, pl->domain, pl->hetero);
		if (IS_ERR(nm)) {
			list_del(&e->by_ino);
			ix->entries--;
			uncharge(ix, old->domain, sizeof(*e) + e->len);
			kfree(e);
			name_put_if_empty(ix, old);
			err = -ENOMEM;
			continue;
		}
		if (old->domain != nm->domain) {	/* its bytes go with it (ADR-0027) */
			part_sub(ix, old->domain, sizeof(*e) + e->len);
			part_add(ix, nm->domain, sizeof(*e) + e->len);
		}
		e->name = nm;
		entry_link(nm, e, rec->ino);
		nm->count++;
		name_put_if_empty(ix, old);
	}
	if (rec->hetero)
		part_hetero(ix, rec->domain, false);
	if (pl->hetero)
		part_hetero(ix, pl->domain, true);
	if (rec->hetero != pl->hetero) {
		if (pl->hetero)
			ix->hetero_count++;
		else
			ix->hetero_count--;
	}
	if (rec->domain != pl->domain) {
		part_sub(ix, rec->domain, rec_bytes(rec));
		part_add(ix, pl->domain, rec_bytes(rec));
	}
	rec->domain = pl->domain;
	rec->hetero = pl->hetero;
	if (err) {
		/* the entries that moved go too: the caller frees the record (rec_drop) */
		while (!list_empty(&rec->entries))
			entry_free(ix, list_first_entry(&rec->entries, struct moobl_ix_entry, by_ino));
		domain_lost(ix, pl->domain, err);
	}
	return err;
}

/* Replaces or inserts one typed attribute. Caller holds the write lock. */
static int index_put(struct moobl_index *ix, u64 ino, u32 gen, const struct moobl_place *pl,
		     const char *name, const u8 *value, size_t size)
{
	struct moobl_ix_inode *rec;
	struct moobl_ix_name *nm;
	struct moobl_ix_entry *e, *old;
	u16 len = (u16)(size - 1);
	int err;

	lockdep_assert_held_write(&ix->lock);
	if (value[0] == MOOB_T_RAW)
		return 0;	/* raw payloads are stored but never indexed */
	rec = inode_rec_get(ix, ino, gen);
	if (IS_ERR(rec))
		return PTR_ERR(rec);
	err = rec_set_partition(ix, rec, pl);
	if (err) {
		inode_rec_put_if_empty(ix, rec);
		return err;
	}
	old = entry_find(rec, name);
	if (old)
		entry_free(ix, old);	/* before name_get: freeing may drop the name node */
	nm = name_get(ix, name, rec->domain, rec->hetero);
	if (IS_ERR(nm)) {
		rec_drop(ix, rec);	/* the old value is gone, the new one not stored */
		return PTR_ERR(nm);
	}
	if (charge(ix, nm->domain, sizeof(*e) + len)) {
		name_put_if_empty(ix, nm);
		rec_drop(ix, rec);
		return -ENOMEM;
	}
	e = kmalloc(sizeof(*e) + len, GFP_KERNEL_ACCOUNT);
	if (!e) {
		uncharge(ix, nm->domain, sizeof(*e) + len);
		name_put_if_empty(ix, nm);
		rec_drop(ix, rec);
		return -ENOMEM;
	}
	e->name = nm;
	e->owner = rec;
	e->type = value[0];
	e->len = len;
	memcpy(e->value, value + 1, len);
	entry_link(nm, e, ino);
	list_add(&e->by_ino, &rec->entries);
	nm->count++;
	ix->entries++;
	return 0;
}

static int index_set_path(struct moobl_index *ix, struct moobl_ix_inode *rec, const char *path)
{
	size_t len = strlen(path) + 1;
	char *copy;

	if (rec->path && !strcmp(rec->path, path))
		return 0;
	if (charge(ix, rec->domain, len))
		return -ENOMEM;	/* the old name is kept; QUERY will fall back to the dentry cache */
	copy = kmemdup(path, len, GFP_KERNEL_ACCOUNT);
	if (!copy) {
		uncharge(ix, rec->domain, len);
		return -ENOMEM;
	}
	if (rec->path)
		uncharge(ix, rec->domain, strlen(rec->path) + 1);
	kfree(rec->path);
	rec->path = copy;
	return 0;
}

/*
 * The one privilege test of the index (ADR-0026): CAP_SYS_ADMIN in the initial user namespace
 * may run the mount-wide QUERY with domains on, read the counters of GET_INFO and build
 * domains without the per-uid admission. The privilege is a superset: denial is the expected
 * outcome for every client, so it is tested without an audit record on denial, as
 * kallsyms_show_value() does for CAP_SYSLOG and cap_vm_enough_memory() for CAP_SYS_ADMIN;
 * a grant still marks the task PF_SUPERPRIV (ns_capable_common()).
 */
static bool moobl_index_admin(void)
{
	return ns_capable_noaudit(&init_user_ns, CAP_SYS_ADMIN);
}

/* ---- domains and the homogeneity rule (docs/spec-query-v2.md §2, §3) ---- */

#define MOOBL_MAX_DEPTH 64

/*
 * True when the inode carries an access ACL that may decide otherwise than its mode bits: one
 * with a named or mask entry (posix_acl_equiv_mode() not 0), or a minimal one whose three
 * entries differ from the bits. acl_permission_check() asks the ACL, not the bits, for anyone
 * but the owner, and a lower filesystem can hold a minimal ACL the VFS would have dropped
 * (posix_acl_update_mode()), for example one written offline (journal 0222).
 */
static bool ext_acl(struct inode *inode, int *err)
{
	struct posix_acl *acl;
	umode_t mode = 0;
	bool ext;

	if (!IS_POSIXACL(inode))
		return false;
	acl = get_inode_acl(inode, ACL_TYPE_ACCESS);
	if (IS_ERR(acl)) {
		if (err)
			*err = PTR_ERR(acl);
		return true;	/* unknown: treat as restrictive */
	}
	if (!acl)
		return false;
	ext = posix_acl_equiv_mode(acl, &mode) || ((mode ^ inode->i_mode) & 0777);
	posix_acl_release(acl);
	return ext;
}

/*
 * Sufficient condition for "everyone who can traverse the domain directory dom can also
 * reach in": read it (MOOBL_REACH_FILE, a file or a directory carrying attributes) or list
 * and traverse it (MOOBL_REACH_DIR, an intermediate directory). Either in grants the class
 * bits to owner, group and others and has no extended ACL, or in and dom share owner and
 * group, neither has an extended ACL, and in grants the bits to every class that dom lets
 * traverse. The bits of others alone are not enough: the kernel judges the owner by the
 * owner bits and a member of the group by the group bits, never by those of others
 * (acl_permission_check), so a file 0604 is not readable by its group (journal 0116). An
 * intermediate directory needs read as well as search: a search-only directory (0711) keeps
 * the names under it from those who cannot list it, and an answer must not hand them out
 * (journal 0215, ADR-0025). Lower inodes: permissions are the lower filesystem's. An ACL that
 * could not be read counts as restrictive; a caller that must not take that for an answer (a
 * build) passes err and gets the error there.
 */
#define MOOBL_REACH_FILE	04	/* class bits: read */
#define MOOBL_REACH_DIR		05	/* class bits: read and search */

static bool reach_ok(struct inode *in, struct inode *dom, umode_t need, int *err)
{
	/* the class bits need, split per owner, group, other */
	umode_t u = need << 6, g = need << 3, o = need;
	bool acl = ext_acl(in, err);

	if (!acl && (in->i_mode & (u | g | o)) == (u | g | o))
		return true;
	if (acl || ext_acl(dom, err))
		return false;
	if (!uid_eq(in->i_uid, dom->i_uid) || !gid_eq(in->i_gid, dom->i_gid))
		return false;
	if ((dom->i_mode & 0100) && (in->i_mode & u) != u)
		return false;
	if ((dom->i_mode & 0010) && (in->i_mode & g) != g)
		return false;
	if ((dom->i_mode & 0001) && (in->i_mode & o) != o)
		return false;
	return true;
}

static bool target_ok(struct inode *in, struct inode *dom, int *err)
{
	if (S_ISREG(in->i_mode) && in->i_nlink > 1)
		return false;	/* another name may live in another domain */
	return reach_ok(in, dom, MOOBL_REACH_FILE, err);
}

/*
 * Where a layer dentry is, as one consistent reading: its distance from the mount root in
 * *depth and, when n is not 0 and the dentry is at least that deep, its ancestor at depth n
 * (the domain directory) referenced in *domd. False when the path is deeper than
 * MOOBL_MAX_DEPTH.
 *
 * The walk is done under the dcache's rename_lock sequence counter, as path lookup does, and
 * repeated if a rename happened meanwhile. Reading the depth and the ancestor in two separate
 * walks (journal 0096) let a rename of the file between them hand back a directory that is
 * not at depth n: the write was then taken for one outside every built domain and the index
 * was not updated (journal 0098). Nothing here allocates: an allocation failure must not be
 * mistaken for a path that is too deep (journal 0096).
 */
static bool where_is(struct dentry *dentry, unsigned int n, unsigned int *depth,
		     struct dentry **domd)
{
	struct dentry *d, *dom;
	unsigned int k, i, seq;
	bool need;

	for (;;) {
		dom = NULL;
		rcu_read_lock();
		seq = read_seqbegin(&rename_lock);
		for (k = 0, d = dentry; !IS_ROOT(d) && k <= MOOBL_MAX_DEPTH; k++)
			d = READ_ONCE(d->d_parent);
		need = n && k >= n && k <= MOOBL_MAX_DEPTH;
		if (need) {
			for (i = 0, d = dentry; i < k - n; i++)
				d = READ_ONCE(d->d_parent);
			if (lockref_get_not_dead(&d->d_lockref))
				dom = d;
		}
		rcu_read_unlock();
		if (!read_seqretry(&rename_lock, seq) && (!need || dom))
			break;
		dput(dom);
		cond_resched();
	}
	*depth = k;
	*domd = dom;
	return k <= MOOBL_MAX_DEPTH;
}

/*
 * Partition of a layer dentry that carries attributes. With self, the inode is placed at the
 * name of dentry (a rename target, before the VFS moves the dentry). May sleep (ACL reads).
 */
static void place_dentry_above(struct moobl_index *ix, struct dentry *dentry, struct inode *self,
			       struct moobl_place *pl, bool *above)
{
	unsigned int n = ix->domain_depth, k, i, tries;
	struct dentry *domd, *d, *p;
	struct inode *dom;
	bool ok;

	pl->domain = 0;
	pl->hetero = false;
	if (above)
		*above = false;
	if (!n)
		return;
	for (tries = 0; tries < 8; tries++) {
		if (!where_is(dentry, n, &k, &domd)) {
			pl->hetero = true;	/* cannot evaluate: keep it out of every domain answer */
			return;
		}
		if (k <= n) {
			dput(domd);
			return;
		}
		dom = moobl_lower_inode(d_inode(domd));
		ok = true;
		/* the directories between the two; a file moved meanwhile no longer leads to domd */
		d = dget_parent(dentry);
		for (i = 0; d != domd && !IS_ROOT(d) && i < MOOBL_MAX_DEPTH; i++) {
			if (ok)
				ok = reach_ok(moobl_lower_inode(d_inode(d)), dom, MOOBL_REACH_DIR,
					     NULL);
			p = dget_parent(d);
			dput(d);
			d = p;
		}
		if (d == domd) {
			dput(d);
			if (above)
				*above = ok;	/* every directory between the domain and the name passes */
			if (ok)
				ok = target_ok(moobl_lower_inode(self ? self : d_inode(dentry)), dom,
					       NULL);
			pl->domain = dom->i_ino;
			pl->hetero = !ok;
			dput(domd);
			return;
		}
		dput(d);
		dput(domd);
	}
	pl->hetero = true;	/* it kept moving: out of every domain answer until it settles */
}

static void place_dentry(struct moobl_index *ix, struct dentry *dentry, struct inode *self,
			 struct moobl_place *pl)
{
	place_dentry_above(ix, dentry, self, pl, NULL);
}

/*
 * Places dentry and takes the index write lock with the placement still current: a rename or
 * a link that completed while it was being computed (it sleeps, with no lock held) makes it
 * be computed again. Without this a write could put a file back into the domain it had just
 * been renamed out of.
 */
static unsigned int place_and_lock(struct moobl_index *ix, struct dentry *dentry,
				   struct moobl_place *pl)
{
	unsigned int nofs, tries;
	u64 gen;

	for (tries = 0;; tries++) {
		gen = READ_ONCE(ix->move_gen);
		place_dentry(ix, dentry, NULL, pl);
		nofs = ix_write_lock(ix);
		if (ix->move_gen == gen || tries == 8)
			return nofs;
		ix_write_unlock(ix, nofs);
	}
}

/* Depth of a layer dentry and the lower ino of its ancestor at depth n (0 when none or negative). */
static bool depth_and_domain(struct moobl_index *ix, struct dentry *dentry, unsigned int *depth,
			     u64 *domain)
{
	struct dentry *dom;

	*domain = 0;
	if (!where_is(dentry, ix->domain_depth, depth, &dom))
		return false;
	/* the dentry itself may be negative (a rename target): it then has no domain inode yet */
	if (dom && d_really_is_positive(dom))
		*domain = moobl_lower_inode(d_inode(dom))->i_ino;
	dput(dom);
	return true;
}

/* ---- building a domain on demand (ADR-0012) ----------------------------- */

/*
 * Nothing is indexed at mount. The part of the index that belongs to a domain is built by
 * the first query on it, from the lower filesystem, while the domain stays writable. The
 * method is the online index build of Mohan and Narang (SIGMOD 1992) in its variant without
 * a side file: during the build the write paths update the index directly, and the scan
 * must not overwrite what they wrote with an older reading. The scan announces the file it
 * is reading (struct moobl_loader on ix->loaders), reads its attributes from the lower
 * filesystem with no lock held, and replaces that file's entries under the index lock only
 * if no update from main.c touched the same file meanwhile (index_touched), reading again
 * otherwise. A first version compared one counter bumped by every update of the mount: under
 * a steady write load no build ever finished (journal 0098). A file is therefore always absent
 * from the index or whole in it. A directory rename can carry a subtree from a part not yet
 * scanned into one already scanned: the rename records the directory in the domain's side
 * list (struct moved_dir) and the build scans it again before it declares the domain built.
 */
#define MOOBL_LOAD_TRIES 16
#define MOOBL_BUILD_TRIES 4

/* Initial bounded policy for issue 118; a build attempt pays even if it fails. */
#define MOOBL_BUILD_WINDOW (60 * HZ)
#define MOOBL_BUILD_UID_ATTEMPTS 16U
#define MOOBL_BUILD_MOUNT_ATTEMPTS 64U
/*
 * ADR-0031: the ten-second budget counts the building task's own CPU time, the clock that
 * RLIMIT_CPU samples (p->se.sum_exec_runtime, kernel/time/posix-cpu-timers.c), so time asleep
 * on lower I/O or waiting for a CPU does not refuse a build that fits index_build_work. The
 * elapsed backstop, the hung-task detector's default timeout, keeps a finite bound on how long
 * a build holds its domain's build mutex. Both are checked between operations (scan_check()).
 */
#define MOOBL_BUILD_CPU_NS (10ULL * NSEC_PER_SEC)
#define MOOBL_BUILD_TIME_NS (120ULL * NSEC_PER_SEC)
#define MOOBL_MOVED_ROUNDS 64

/* A directory renamed inside a domain while it was being built, at its new name. */
struct moved_dir {
	struct list_head list;
	struct dentry *lower;		/* referenced */
	char *path;			/* mount-relative */
	unsigned int depth;
	struct moobl_place self;	/* partition of its own attributes */
	bool inner_ok;			/* every directory from the domain down to it passes */
};

static void moved_dir_free(struct moved_dir *md)
{
	if (!md)
		return;
	dput(md->lower);
	kfree(md->path);
	kfree(md);
}

static void moved_list_free(struct list_head *head)
{
	while (!list_empty(head)) {
		struct moved_dir *md = list_first_entry(head, struct moved_dir, list);

		list_del(&md->list);
		moved_dir_free(md);
	}
}

/*
 * For tests only (tests/buildrace.c, vm/suite.sh). The window between reading a file and
 * storing what was read lasts microseconds, so concurrent writes almost never land in it and
 * a test cannot tell a correct build from one without the conflict check. scan_delay_us makes
 * the scan sleep in that window. A reading repeated because an update arrived is reported by
 * the tracepoint moobfs_scan_reread (journal 0102), which replaced a counter parameter.
 * It stays in the module that is shipped, rather than behind a test-only build, so that the suite
 * exercises the binary users install (M8, journal 0221): only root can write it, it is 0 unless
 * written, and while 0 it costs one predicted branch per scanned file.
 */
static unsigned int scan_delay_us;
module_param(scan_delay_us, uint, 0644);
MODULE_PARM_DESC(scan_delay_us, "tests only: microseconds the index scan sleeps between reading a file and storing it");

/*
 * For tests only (vm/suite.sh step buildtime, ADR-0031): microseconds the index scan spends on
 * the CPU, in busy-waits of at most a millisecond with cond_resched() between them, between
 * reading a file and storing it, so that a test can reach the CPU-time budget; scan_delay_us
 * sleeps instead, as a slow lower device does, and must not reach it. Same rules as above.
 */
static unsigned int scan_spin_us;
module_param(scan_spin_us, uint, 0644);
MODULE_PARM_DESC(scan_spin_us, "tests only: microseconds the index scan busy-waits between reading a file and storing it");

static void scan_spin(unsigned int us)
{
	while (us) {
		unsigned int step = min(us, 1000U);

		udelay(step);
		us -= step;
		cond_resched();
	}
}

/*
 * For tests only (vm/suite.sh step hookrace, journal 0266): microseconds the rename hook of a
 * file waits after the lower rename and before it takes the index lock, so that a test can end
 * a build inside that window. Same rules as above.
 */
static unsigned int rename_hook_delay_us;
module_param(rename_hook_delay_us, uint, 0644);
MODULE_PARM_DESC(rename_hook_delay_us, "tests only: microseconds the rename hook of a file waits before it takes the index lock");

/*
 * For tests only (vm/suite.sh step ixlock, issue #117): microseconds the index scan sleeps
 * with the index lock held for writing, once per file, so that a test can show which paths
 * wait for that lock and which do not.
 */
static unsigned int scan_hold_us;
module_param(scan_hold_us, uint, 0644);
MODULE_PARM_DESC(scan_hold_us, "tests only: microseconds the index scan holds the index lock for each file");

/* Tests only, kept for the reason above: fail one listed attribute's value read after listxattr. */
static int scan_getxattr_errno_once;
module_param(scan_getxattr_errno_once, int, 0644);
MODULE_PARM_DESC(scan_getxattr_errno_once, "tests only: errno for one index-scan getxattr");

/* One file being read from the lower filesystem into the index, by a build or an adoption. */
struct moobl_loader {
	struct list_head list;
	u64 ino;
	bool dirty;	/* an update from main.c touched ino since the reading began */
};

/* Every update from main.c says which inode it is about. Caller holds the write lock. */
static void index_touched(struct moobl_index *ix, u64 ino)
{
	struct moobl_loader *ld;

	lockdep_assert_held_write(&ix->lock);
	list_for_each_entry(ld, &ix->loaders, list)
		if (ld->ino == ino)
			ld->dirty = true;
}

static bool domain_live(struct moobl_index *ix, u64 domain)
{
	struct moobl_domain *dom = domain ? xa_load(&ix->domains, (unsigned long)domain)
					  : &ix->outside;

	lockdep_assert_held(&ix->lock);
	return dom && dom->state != MOOBL_DOM_NONE;
}

static bool domain_built(struct moobl_index *ix, u64 domain)
{
	struct moobl_domain *dom = domain ? xa_load(&ix->domains, (unsigned long)domain)
					  : &ix->outside;

	lockdep_assert_held(&ix->lock);
	return dom && dom->state == MOOBL_DOM_BUILT;
}

/*
 * Built, with names that can be trusted. A domain that is built but had a directory renamed
 * in it (or above it) is built again by the next query: the names recorded below that
 * directory are stale, and so may be the homogeneity of its files, which now have other
 * directories between them and the domain.
 */
static bool domain_fresh(struct moobl_index *ix, const struct moobl_domain *dom)
{
	return READ_ONCE(dom->state) == MOOBL_DOM_BUILT && !READ_ONCE(dom->paths_stale) &&
	       !READ_ONCE(dom->lost) && READ_ONCE(dom->top_gen) == READ_ONCE(ix->top_gen);
}

/*
 * domain_fresh(), and built from the directory lower is now. Records are keyed by the inode
 * number of the domain directory, which ext4 and XFS reuse: a directory removed on the lower,
 * behind the layer, and a new one given its number would otherwise be answered from the removed
 * one's entries (GHSA-756j-cgwq-gvwm). The number and the inode's generation together name one
 * inode, as in an NFS file handle (generic_encode_ino32_fh()): ext4 and XFS give a new inode a
 * random generation, btrfs the transaction that created it. A filesystem that leaves it 0 is not
 * protected by this check.
 */
static bool domain_fresh_for(struct moobl_index *ix, const struct moobl_domain *dom,
			     const struct dentry *lower)
{
	return domain_fresh(ix, dom) &&
	       (dom == &ix->outside ||
		READ_ONCE(dom->lower_gen) == READ_ONCE(d_inode(lower)->i_generation));
}

/*
 * Domain records of every mount, for tests only: issue #113 is that removing a domain directory
 * left its record until unmount.
 */
static atomic_long_t domain_records = ATOMIC_LONG_INIT(0);

static int domain_records_get(char *buf, const struct kernel_param *kp)
{
	return sysfs_emit(buf, "%ld\n", atomic_long_read(&domain_records));
}

static const struct kernel_param_ops domain_records_ops = { .get = domain_records_get };
/* root only: it counts every user's domains (stage-3 review #1 R3, journal 0312) */
module_param_cb(domain_records, &domain_records_ops, NULL, 0400);
MODULE_PARM_DESC(domain_records, "tests only: domain records held by every mount");

static void domain_takedown(struct moobl_index *ix, struct moobl_domain *dom, u64 domain);

static void domain_put(struct moobl_index *ix, struct moobl_domain *dom)
{
	if (dom == &ix->outside)
		return;
	if (refcount_dec_and_test(&dom->ref)) {
		atomic_long_dec(&domain_records);
		kfree_rcu(dom, rcu);
	}
}

/*
 * Drops the record of a removed domain directory if nobody holds it: no build, no release in
 * progress, no query (query_sem for writing). Every lock is only tried, since the caller may be
 * rmdir with the directory locks of the VFS held while a build of this domain waits for them; a
 * busy record stays marked gone and is dropped by its last holder or by a later attempt.
 */
static bool domain_reap(struct moobl_index *ix, u64 key)
{
	struct moobl_domain *dom;
	unsigned int nofs;
	bool erased = false;

	rcu_read_lock();
	dom = xa_load(&ix->domains, (unsigned long)key);
	if (dom && !refcount_inc_not_zero(&dom->ref))
		dom = NULL;
	rcu_read_unlock();
	if (!dom)
		return false;
	if (!mutex_trylock(&dom->build))
		goto out;
	if (!down_write_trylock(&ix->query_sem))
		goto unlock_build;
	nofs = memalloc_nofs_save();
	if (!down_write_trylock(&ix->lock))
		goto unlock_query;
	/* two references: ix->domains and ours; any other is a holder still using it */
	if (dom->gone && refcount_read(&dom->ref) == 2 &&
	    xa_load(&ix->domains, (unsigned long)key) == dom) {
		if (dom->state == MOOBL_DOM_BUILT)
			domain_takedown(ix, dom, key);
		WARN_ON_ONCE(dom->state != MOOBL_DOM_NONE || !list_empty(&dom->moved));
		xa_erase(&ix->domains, (unsigned long)key);
		ix->domains_gone--;
		erased = true;
	}
	up_write(&ix->lock);
unlock_query:
	memalloc_nofs_restore(nofs);
	up_write(&ix->query_sem);
unlock_build:
	mutex_unlock(&dom->build);
out:
	if (erased)
		domain_put(ix, dom);	/* the reference of ix->domains */
	domain_put(ix, dom);
	return erased;
}

/* Releases a holder's reference; the last holder of a removed domain drops it. No lock held. */
static void domain_unpin(struct moobl_index *ix, struct moobl_domain *dom)
{
	u64 key;
	bool gone;

	if (dom == &ix->outside)
		return;
	key = dom->key;
	gone = READ_ONCE(dom->gone);
	domain_put(ix, dom);
	if (gone)
		domain_reap(ix, key);
}

#define MOOBL_REAP_BATCH 8

/* Before a new record: try to drop a few removed ones a busy moment left behind. No lock held. */
static void domain_reap_some(struct moobl_index *ix)
{
	struct moobl_domain *dom;
	unsigned long idx;
	u64 keys[MOOBL_REAP_BATCH];
	unsigned int n = 0, i;

	if (!READ_ONCE(ix->domains_gone))
		return;
	rcu_read_lock();
	xa_for_each(&ix->domains, idx, dom) {
		if (READ_ONCE(dom->gone))
			keys[n++] = idx;
		if (n == MOOBL_REAP_BATCH)
			break;
	}
	rcu_read_unlock();
	for (i = 0; i < n; i++)
		domain_reap(ix, keys[i]);
}

/*
 * The record of a domain, created on first use, with a reference the caller releases with
 * domain_unpin(). A record found marked gone belongs to a directory that reuses the inode
 * number of a removed one (ext4 and XFS reuse them): it is taken back, and a built one is
 * built again by the next query, since it described the removed directory.
 */
static struct moobl_domain *domain_get(struct moobl_index *ix, u64 domain)
{
	struct moobl_domain *dom, *cur;
	unsigned int nofs;

	if (!domain)
		return &ix->outside;
	rcu_read_lock();
	dom = xa_load(&ix->domains, (unsigned long)domain);
	if (dom && !refcount_inc_not_zero(&dom->ref))
		dom = NULL;
	rcu_read_unlock();
	if (dom) {
		if (READ_ONCE(dom->gone)) {
			nofs = ix_write_lock(ix);
			if (dom->gone) {
				dom->gone = false;
				ix->domains_gone--;
				if (dom->state == MOOBL_DOM_BUILT)
					WRITE_ONCE(dom->lost, true);
			}
			ix_write_unlock(ix, nofs);
		}
		return dom;
	}
	domain_reap_some(ix);
	dom = kzalloc(sizeof(*dom), GFP_KERNEL_ACCOUNT);
	if (!dom)
		return NULL;
	mutex_init(&dom->build);
	INIT_LIST_HEAD(&dom->moved);
	refcount_set(&dom->ref, 2);	/* ix->domains and the caller */
	dom->key = domain;
	nofs = ix_write_lock(ix);
	cur = xa_load(&ix->domains, (unsigned long)domain);
	if (!cur && xa_err(xa_store(&ix->domains, (unsigned long)domain, dom,
				     GFP_KERNEL_ACCOUNT)))
		cur = ERR_PTR(-ENOMEM);
	else if (cur) {
		refcount_inc(&cur->ref);	/* under the write lock: not being erased */
		if (cur->gone) {
			cur->gone = false;
			ix->domains_gone--;
			if (cur->state == MOOBL_DOM_BUILT)
				WRITE_ONCE(cur->lost, true);
		}
	}
	ix_write_unlock(ix, nofs);
	if (cur) {
		kfree(dom);
		return IS_ERR(cur) ? NULL : cur;
	}
	atomic_long_inc(&domain_records);
	return dom;
}

/* Removes everything the index holds for one domain. Caller holds the write lock. */
static void domain_drop(struct moobl_index *ix, u64 domain)
{
	struct moobl_domain *dom;
	struct rb_node *n, *next;

	lockdep_assert_held_write(&ix->lock);
	for (n = rb_first(&ix->names); n; n = next) {
		struct moobl_ix_name *nm = rb_entry(n, struct moobl_ix_name, node);
		bool last = false;

		next = rb_next(n);
		/*
		 * The walk covers every name of the mount and can free millions of entries with the
		 * index lock held for writing; the lock is a semaphore, so give the CPU away between
		 * names (review item 6, journal 0120). next stays valid: nobody else changes the
		 * tree while the write lock is held.
		 */
		cond_resched();
		if (nm->domain != domain)
			continue;
		while (!last) {		/* freeing its last entry frees nm */
			struct moobl_ix_entry *e = rb_entry(rb_first(&nm->entries),
							    struct moobl_ix_entry, node);
			struct moobl_ix_inode *rec = e->owner;

			last = nm->count == 1;
			entry_free(ix, e);
			inode_rec_put_if_empty(ix, rec);
			/*
			 * One name may hold an entry for every file of the domain (a client that
			 * tags each file with the same name): give the CPU away between its entries
			 * too (V2, journal 0335). The same context as above: only the semaphore is
			 * held, no spinlock and no RCU read section.
			 */
			cond_resched();
		}
	}
	dom = domain ? xa_load(&ix->domains, (unsigned long)domain) : &ix->outside;
	WARN_ON_ONCE(dom && dom->used);		/* every byte of a partition is in it (ADR-0027) */
	WARN_ON_ONCE(dom && dom->hetero);	/* and every heterogeneous record (ADR-0063) */
}

/*
 * Takes a built domain down: back to "not built", nothing of it left in the index, and the next
 * query builds it again. Caller holds dom->build, ix->query_sem for writing (no query is reading
 * the domain) and the index lock for writing.
 */
static void domain_takedown(struct moobl_index *ix, struct moobl_domain *dom, u64 domain)
{
	lockdep_assert_held(&dom->build);
	lockdep_assert_held_write(&ix->query_sem);
	lockdep_assert_held_write(&ix->lock);
	domain_drop(ix, domain);
	WRITE_ONCE(dom->has_builder, 0);
	WRITE_ONCE(dom->state, MOOBL_DOM_NONE);
	ix->domains_built--;
	ix->drop_gen++;
}

/* How long a domain used by a query is kept from the shrinker (mount option index_idle). */
static unsigned long reclaim_idle(const struct moobl_index *ix)
{
	return (unsigned long)ix->idle * HZ;
}

/* A budget release may drop only a domain last built by this uid (ADR-0021). */
/*
 * Which built domains a release may take (ADR-0021, ADR-0027): any idle one for the shrinker; for
 * a build over the budget, the builder's own first and then, while the builder holds less than
 * its share, one of a uid holding more than its share.
 */
enum moobl_release { MOOBL_REL_ANY, MOOBL_REL_OWN, MOOBL_REL_LEND };

/*
 * The bytes each filesystem uid's built domains hold, and the share: index_budget over the
 * number of uids with a built domain, the builder counted once even without one (ADR-0027).
 * The table holds MOOBL_SHARE_UIDS uids; past that the share stays larger than the exact one,
 * so fewer domains qualify and a release fails toward ENOMEM.
 */
#define MOOBL_SHARE_UIDS 32

struct moobl_shares {
	u64 share;
	u32 n;				/* uids in the table, the builder first */
	u32 uid[MOOBL_SHARE_UIDS];
	u64 bytes[MOOBL_SHARE_UIDS];
};

static void shares_add(struct moobl_shares *sh, u32 uid, u64 bytes)
{
	u32 i;

	for (i = 0; i < sh->n; i++) {
		if (sh->uid[i] == uid) {
			sh->bytes[i] += bytes;
			return;
		}
	}
	if (sh->n < MOOBL_SHARE_UIDS) {
		sh->uid[sh->n] = uid;
		sh->bytes[sh->n++] = bytes;
	}
}

static void shares_count_one(struct moobl_shares *sh, const struct moobl_domain *dom,
			     const struct moobl_domain *building)
{
	if (dom != building && READ_ONCE(dom->state) == MOOBL_DOM_BUILT &&
	    READ_ONCE(dom->has_builder))
		shares_add(sh, READ_ONCE(dom->built_uid), READ_ONCE(dom->used));
}

/* Under rcu_read_lock() for a candidate, or under the index lock for the check. */
static void shares_compute(struct moobl_index *ix, const struct moobl_domain *building, u32 uid,
			   struct moobl_shares *sh)
{
	struct moobl_domain *dom;
	unsigned long idx;

	sh->n = 0;
	shares_add(sh, uid, 0);
	shares_count_one(sh, &ix->outside, building);
	xa_for_each(&ix->domains, idx, dom)
		shares_count_one(sh, dom, building);
	sh->share = div_u64(ix->budget, sh->n);
}

/* The builder (entry 0) is below its share and uid, another one, above its. */
static bool shares_lend(const struct moobl_shares *sh, u32 uid)
{
	u32 i;

	if (sh->bytes[0] >= sh->share)
		return false;
	for (i = 1; i < sh->n; i++)
		if (sh->uid[i] == uid)
			return sh->bytes[i] > sh->share;
	return false;
}

static bool builder_matches(const struct moobl_domain *dom, enum moobl_release mode, u32 uid,
			    const struct moobl_shares *sh)
{
	if (mode == MOOBL_REL_ANY)
		return true;
	if (!READ_ONCE(dom->has_builder))
		return false;
	if (mode == MOOBL_REL_OWN)
		return READ_ONCE(dom->built_uid) == uid;
	return READ_ONCE(dom->built_uid) != uid && shares_lend(sh, READ_ONCE(dom->built_uid));
}

/*
 * The built domain queried least recently, other than except, and not used in the last idle
 * jiffies; NULL when there is none. The cursor finds the next oldest candidate after a busy
 * build mutex, ordered by (used_at, key). The walk runs under rcu_read_lock() without the index
 * lock (records are freed with RCU since issue #113), and the record returned carries a reference
 * the caller drops with domain_unpin(); the state is checked again under domain_release()'s locks.
 * A plain walk rather than a list_lru: the domains of one mount are few, and the index memory
 * is not charged to a memory cgroup, so a per-cgroup, per-node list would buy nothing.
 * mode restricts the choice as builder_matches() says.
 */
static struct moobl_domain *domain_lru(struct moobl_index *ix, struct moobl_domain *except,
				       unsigned long idle, bool after, unsigned long after_used,
				       u64 after_key, u64 *key, unsigned long *selected_used,
				       enum moobl_release mode, u32 uid,
				       const struct moobl_shares *sh)
{
	struct moobl_domain *dom, *best = NULL;
	unsigned long idx, used, best_used = 0;

	rcu_read_lock();
	used = READ_ONCE(ix->outside.used_at);
	if (READ_ONCE(ix->outside.state) == MOOBL_DOM_BUILT && &ix->outside != except &&
	    builder_matches(&ix->outside, mode, uid, sh) &&
	    time_after_eq(jiffies, used + idle) &&
	    (!after || time_after(used, after_used))) {
		best = &ix->outside;
		best_used = used;
		*key = 0;
	}
	xa_for_each(&ix->domains, idx, dom) {
		used = READ_ONCE(dom->used_at);
		if (dom == except || READ_ONCE(dom->state) != MOOBL_DOM_BUILT ||
		    !builder_matches(dom, mode, uid, sh) ||
		    time_before(jiffies, used + idle) ||
		    (after && !time_after(used, after_used) &&
		     !(used == after_used && (u64)idx > after_key)))
			continue;
		if (!best || time_before(used, best_used) ||
		    (used == best_used && (u64)idx < *key)) {
			best = dom;
			best_used = used;
			*key = idx;
		}
	}
	if (best && best != &ix->outside && !refcount_inc_not_zero(&best->ref))
		best = NULL;	/* its last reference went meanwhile: being freed */
	rcu_read_unlock();
	if (best)
		*selected_used = best_used;
	return best;
}

/*
 * Releases the least recently queried available built domain other than except. From the shrinker
 * (reclaim), every lock is only tried: reclaim can run inside a query, a build or an index
 * update of this very mount. From a build over the budget the caller holds except->build, so
 * the other domain's build mutex is only tried (two builds could otherwise wait for each
 * other) and the rest is taken in the order of domain_ensure(). A busy candidate does not hide
 * later candidates that can be released. A budget release takes the builder uid's own domains
 * (MOOBL_REL_OWN) or, lending, another uid's over its share (MOOBL_REL_LEND, ADR-0027); the
 * shares are computed again under the index lock, and a candidate that no longer qualifies is
 * skipped. The shrinker passes MOOBL_REL_ANY and may drop any idle domain. Returns whether one
 * was released.
 */
static bool domain_release(struct moobl_index *ix, struct moobl_domain *except, bool reclaim,
			   enum moobl_release mode, u32 uid)
{
	unsigned long idle = reclaim ? reclaim_idle(ix) : 0;
	struct moobl_shares sh;
	struct moobl_domain *dom;
	unsigned int nofs, attempts, limit;
	u64 key = 0;
	unsigned long after_used = 0, selected_used;
	u64 after_key = 0;
	bool after = false;

	/* A busy oldest domain must not hide another domain that can make room. */
	limit = READ_ONCE(ix->domains_built) + 1;
	for (attempts = 0; attempts < limit; attempts++) {
		bool owned;

		if (mode == MOOBL_REL_LEND) {
			rcu_read_lock();
			shares_compute(ix, except, uid, &sh);
			rcu_read_unlock();
		}
		dom = domain_lru(ix, except, idle, after, after_used, after_key,
				 &key, &selected_used, mode, uid, &sh);
		if (!dom)
			return false;
		if (!mutex_trylock(&dom->build)) {
			domain_unpin(ix, dom);
			after = true;
			after_used = selected_used;
			after_key = key;
			continue;
		}
		if (reclaim) {
			if (!down_write_trylock(&ix->query_sem)) {
				mutex_unlock(&dom->build);
				domain_unpin(ix, dom);
				return false;
			}
			nofs = memalloc_nofs_save();
			if (!down_write_trylock(&ix->lock)) {
				memalloc_nofs_restore(nofs);
				up_write(&ix->query_sem);
				mutex_unlock(&dom->build);
				domain_unpin(ix, dom);
				return false;
			}
		} else {
			down_write(&ix->query_sem);
			nofs = ix_write_lock(ix);
		}
		if (mode == MOOBL_REL_LEND)
			shares_compute(ix, except, uid, &sh);
		owned = dom->state == MOOBL_DOM_BUILT && builder_matches(dom, mode, uid, &sh);
		if (owned) {
			u64 before = ix->used;

			domain_takedown(ix, dom, key);
			ix->releases++;
			trace_moobfs_domain_release(ix->dev, key, reclaim, (s64)(before - ix->used));
		}
		ix_write_unlock(ix, nofs);
		up_write(&ix->query_sem);
		mutex_unlock(&dom->build);
		domain_unpin(ix, dom);
		if (owned)
			return true;
		after = true;
		after_used = selected_used;
		after_key = key;
	}
	return false;
}

#define MOOBL_BUDGET_RELEASES 1024

/*
 * The typed attributes of one file as read from the lower filesystem: records of the value
 * size (u16), the attribute name with its NUL, and the value.
 */
struct attr_buf {
	u8 *data;
	size_t len, cap;
	char *list;	/* XATTR_LIST_MAX bytes */
	u8 *value;	/* MOOB_ATTR_VALUE_MAX + 1 bytes */
};

static void attr_buf_free(struct attr_buf *b)
{
	kvfree(b->data);
	kvfree(b->list);
	kfree(b->value);
}

static int attr_buf_init(struct attr_buf *b)
{
	memset(b, 0, sizeof(*b));
	b->list = kvmalloc(XATTR_LIST_MAX, GFP_KERNEL_ACCOUNT);
	b->value = kmalloc(MOOB_ATTR_VALUE_MAX + 1, GFP_KERNEL_ACCOUNT);
	if (!b->list || !b->value) {
		attr_buf_free(b);
		return -ENOMEM;
	}
	return 0;
}

static int attr_buf_add(struct attr_buf *b, const char *name, size_t n)
{
	size_t nl = strlen(name) + 1, need = b->len + sizeof(u16) + nl + n;
	u16 size = (u16)n;

	if (need > b->cap) {
		size_t cap = max_t(size_t, need, max_t(size_t, 2 * b->cap, PAGE_SIZE));
		u8 *data = kvmalloc(cap, GFP_KERNEL_ACCOUNT);

		if (!data)
			return -ENOMEM;
		if (b->len)
			memcpy(data, b->data, b->len);
		kvfree(b->data);
		b->data = data;
		b->cap = cap;
	}
	memcpy(b->data + b->len, &size, sizeof(size));
	memcpy(b->data + b->len + sizeof(size), name, nl);
	memcpy(b->data + b->len + sizeof(size) + nl, b->value, n);
	b->len = need;
	return 0;
}

/*
 * Reads the valid typed attributes of one lower dentry into b. No lock of ours is held. Only a
 * reading for the index (inject) takes the fault of scan_getxattr_errno_once; the self-check's
 * does not, so that it leaves the fault to the reading a test aims it at.
 */
static int attrs_read(struct dentry *lower, struct attr_buf *b, bool inject)
{
	ssize_t len;
	char *p;
	int err = 0;

	b->len = 0;
	len = vfs_listxattr(lower, b->list, XATTR_LIST_MAX);
	if (len == -EOPNOTSUPP || len == -ENODATA || len == 0)
		return 0;
	if (len == -ERANGE)
		return 0;	/* more than the list holds: left out of the index, reported by moobfs-check */
	if (len < 0)
		return (int)len;
	for (p = b->list; p < b->list + len && !err; p += strlen(p) + 1) {
		const char *name = p + MOOB_ATTR_PREFIX_LEN;
		ssize_t n;

		if (strncmp(p, MOOB_ATTR_PREFIX, MOOB_ATTR_PREFIX_LEN))
			continue;
		if (moob_attr_name_reserved(name, strlen(name)) || !moob_attr_name_ok(name, strlen(name)))
			continue;
		n = inject ? xchg(&scan_getxattr_errno_once, 0) : 0;
		n = n > 0 ? -n : vfs_getxattr(&nop_mnt_idmap, lower, p, b->value,
						  MOOB_ATTR_VALUE_MAX + 1);
		if (n == -ENODATA || n == -ERANGE)
			continue;	/* removed meanwhile, or exceeds the typed-value limit */
		if (n < 0)
			return (int)n;
		if (!n || moob_attr_validate(b->value, n) != MOOB_ATTR_OK)
			continue;	/* invalid encodings are not indexed; moobfs-check reports them */
		if (b->value[0] == MOOB_T_RAW)
			continue;	/* raw payloads are stored but never indexed */
		err = attr_buf_add(b, name, n);
	}
	return err;
}

/* Puts what b holds in place of whatever the index has for ino. Caller holds the write lock. */
static int index_replace(struct moobl_index *ix, u64 ino, u32 gen, const struct moobl_place *pl,
			 const struct attr_buf *b)
{
	struct moobl_ix_inode *rec = xa_load(&ix->inodes, ino);
	struct moobl_ix_entry *e, *tmp;
	size_t off = 0;
	int err = 0;

	if (rec) {
		list_for_each_entry_safe(e, tmp, &rec->entries, by_ino)
			entry_free(ix, e);
		inode_rec_put_if_empty(ix, rec);
	}
	while (off < b->len && !err) {
		const char *name = (const char *)b->data + off + sizeof(u16);
		size_t nl = strlen(name) + 1;
		u16 size;

		memcpy(&size, b->data + off, sizeof(size));
		err = index_put(ix, ino, gen, pl, name, b->data + off + sizeof(size) + nl, size);
		off += sizeof(size) + nl + size;
	}
	return err;
}

/* ---- S16: a self-check of the index against the lower filesystem (ADR-0033) ---- */

/*
 * For tests only (vm/suite.sh step selfcheck, security roadmap S16, ADR-0033), under the rules of
 * scan_delay_us above. When set, each update that main.c applies to the index and each file a
 * build or an adoption reads is followed by a second reading of the file from the lower
 * filesystem: its typed attributes, and its partition computed from the lower tree alone rather
 * than by place_dentry_above() or the scan, are compared with its record. A difference is logged
 * and counted; the index is never changed. A reading overtaken by an update of the file or by a
 * rename is not conclusive and is counted as such. A difference counts only when
 * MOOBL_SELFCHECK_TRIES readings in a row show one, since a chmod of a directory reaches the
 * lower filesystem before its hook marks the domain (journal 0271).
 * It shares reach_ok(), target_ok() and ext_acl() with the code it checks, so it cannot see a
 * defect inside them; it can see one in where and when they are applied.
 */
bool moobl_selfcheck;
module_param_named(selfcheck, moobl_selfcheck, bool, 0644);
MODULE_PARM_DESC(selfcheck, "tests only: read each updated or built file again from the lower filesystem and warn if its record differs");

static atomic64_t selfcheck_runs = ATOMIC64_INIT(0);
static atomic64_t selfcheck_diffs = ATOMIC64_INIT(0);
static atomic64_t selfcheck_open = ATOMIC64_INIT(0);

static int selfcheck_counts_get(char *buf, const struct kernel_param *kp)
{
	return sysfs_emit(buf, "checks=%lld differences=%lld inconclusive=%lld\n",
			  (long long)atomic64_read(&selfcheck_runs),
			  (long long)atomic64_read(&selfcheck_diffs),
			  (long long)atomic64_read(&selfcheck_open));
}

static const struct kernel_param_ops selfcheck_counts_ops = { .get = selfcheck_counts_get };
/* root only: it counts every user's updates (stage-3 review #1 R3, journal 0312) */
module_param_cb(selfcheck_counts, &selfcheck_counts_ops, NULL, 0400);
MODULE_PARM_DESC(selfcheck_counts, "tests only: self-checks done, differences found, readings that were not conclusive");

#define MOOBL_SELFCHECK_TRIES 3

/*
 * The partition of lower from the lower tree: its depth below the lower root, the directory at
 * domain_depth on its path, and the homogeneity rule applied to every directory between the two
 * and to lower itself. False when that is not conclusive: a rename meanwhile, a path deeper than
 * the write paths place, an ACL that could not be read.
 */
static bool selfcheck_place(struct moobl_index *ix, struct dentry *root, struct dentry *lower,
			    struct moobl_place *pl)
{
	unsigned int n = ix->domain_depth, k, i, seq;
	struct dentry **chain, *d;
	struct inode *dom;
	bool done, ok = true;
	int err = 0;

	pl->domain = 0;
	pl->hetero = false;
	chain = kcalloc(MOOBL_MAX_DEPTH + 1, sizeof(*chain), GFP_KERNEL);
	if (!chain)
		return false;
	rcu_read_lock();
	seq = read_seqbegin(&rename_lock);
	/* chain[0] is lower, chain[j] its ancestor j levels up, the lower root excluded */
	for (k = 0, d = lower; d != root; k++) {
		if (IS_ROOT(d) || k > MOOBL_MAX_DEPTH || !lockref_get_not_dead(&d->d_lockref))
			break;
		chain[k] = d;
		d = READ_ONCE(d->d_parent);
	}
	done = d == root;
	rcu_read_unlock();
	if (read_seqretry(&rename_lock, seq))
		done = false;
	if (done && n && k > n) {
		dom = d_inode(chain[k - n]);
		for (i = 1; i < k - n && ok; i++)
			ok = reach_ok(d_inode(chain[i]), dom, MOOBL_REACH_DIR, &err);
		if (ok)
			ok = target_ok(d_inode(lower), dom, &err);
		pl->domain = dom->i_ino;
		pl->hetero = !ok;
		done = !err;
	}
	for (i = 0; i < k; i++)
		dput(chain[i]);
	kfree(chain);
	return done;
}

/*
 * What differs between the record of ino and its reading (pl, b), or NULL. A record that holds
 * part of its file (a write in a domain being built), a domain already known to be stale, and a
 * file the rule keeps out of its partition while the domain answers with per-result checks are
 * not compared: the index says nothing there that could be wrong. Caller holds the write lock.
 */
static const char *selfcheck_compare(struct moobl_index *ix, u64 ino, u32 gen,
				     const struct moobl_place *pl, const struct attr_buf *b)
{
	struct moobl_ix_inode *rec = xa_load(&ix->inodes, ino);
	struct moobl_domain *dom;
	struct moobl_ix_entry *e;
	size_t off = 0, have = 0, seen = 0;

	lockdep_assert_held_write(&ix->lock);
	if (!domain_live(ix, pl->domain))
		return NULL;
	dom = pl->domain ? xa_load(&ix->domains, (unsigned long)pl->domain) : &ix->outside;
	if (!dom || READ_ONCE(dom->lost) || dom->restart)
		return NULL;	/* the next query builds it again */
	if (rec && rec->gen != gen)
		rec = NULL;	/* the record of an earlier inode with this number */
	if (!rec)
		return domain_built(ix, pl->domain) && b->len ?
		       "a file with typed attributes has no record in its built domain" : NULL;
	if (!rec->whole)
		return NULL;
	/*
	 * The partition is compared only while the domain says its placements are current: after a
	 * directory rename (paths_stale, top_gen) the files below keep their old placement until the
	 * build scans the directory again (dom->moved) or the next query builds the domain again,
	 * and no answer comes from the partition meanwhile (domain_fresh()).
	 */
	if (dom->paths_stale || dom->top_gen != ix->top_gen || !list_empty(&dom->moved))
		goto attributes;
	if (!pl->hetero && !rec->hetero && rec->domain != pl->domain)
		return "the record is in another domain's partition";
	/* only the unsafe direction: a record kept out of a partition it could join is not wrong */
	if (pl->hetero && !rec->hetero && !READ_ONCE(ix->fallback_all) &&
	    !xa_load(&ix->fallback, (unsigned long)pl->domain))
		return "a file that fails the homogeneity rule is in its domain's partition";
attributes:
	list_for_each_entry(e, &rec->entries, by_ino)
		have++;
	while (off < b->len) {
		const char *name = (const char *)b->data + off + sizeof(u16);
		size_t nl = strlen(name) + 1;
		const u8 *v;
		u16 size;

		memcpy(&size, b->data + off, sizeof(size));
		v = b->data + off + sizeof(size) + nl;
		e = entry_find(rec, name);
		if (!e || e->type != v[0] || e->len != size - 1 || memcmp(e->value, v + 1, e->len))
			return "an attribute differs from the lower filesystem";
		seen++;
		off += sizeof(size) + nl + size;
	}
	return seen == have ? NULL : "the record holds an attribute the lower filesystem does not";
}

/* The self-check of one lower dentry. Takes the mounter's credentials; no lock may be held. */
static void selfcheck_run(struct super_block *sb, struct dentry *lower)
{
	struct moobl_sb *sbi = MOOBL_SB(sb);
	struct moobl_index *ix = &sbi->index;
	struct inode *li = d_inode(lower);
	struct moobl_loader ld = { .ino = li ? li->i_ino : 0 };
	const char *what = NULL;
	const struct cred *old;
	struct moobl_place pl;
	struct attr_buf b;
	unsigned int nofs, tries;
	bool ok = false;
	u64 gen;

	if (!ix->enabled || !li || moobl_other_device(sb, lower) || attr_buf_init(&b))
		return;
	old = override_creds(sbi->creds);
	for (tries = 0; tries < MOOBL_SELFCHECK_TRIES; tries++) {
		if (tries)
			fsleep(1000);
		ok = false;
		if (!IS_ROOT(lower) && d_unhashed(lower))
			break;	/* removed: its hook dropped the record */
		nofs = ix_write_lock(ix);
		ld.dirty = false;
		list_add(&ld.list, &ix->loaders);
		gen = ix->move_gen;
		ix_write_unlock(ix, nofs);
		ok = selfcheck_place(ix, sbi->lower.dentry, lower, &pl) && !attrs_read(lower, &b, false);
		nofs = ix_write_lock(ix);
		list_del(&ld.list);
		ok = ok && !ld.dirty && ix->move_gen == gen;
		what = ok ? selfcheck_compare(ix, li->i_ino, READ_ONCE(li->i_generation), &pl, &b)
			  : NULL;
		ix_write_unlock(ix, nofs);
		if (!ok || !what)
			break;
	}
	revert_creds(old);
	attr_buf_free(&b);
	atomic64_inc(&selfcheck_runs);
	if (!ok) {
		atomic64_inc(&selfcheck_open);
	} else if (what) {
		atomic64_inc(&selfcheck_diffs);
		pr_warn_ratelimited("moobfs_layer: selfcheck: ino %llu: %s\n",
				    (unsigned long long)li->i_ino, what);	/* u64 on 7.3 */
	}
}

/* For main.c, through moobl_index_selfcheck(): dentry is a layer dentry, after its update. */
void moobl_index_selfcheck_run(struct super_block *sb, struct dentry *dentry)
{
	if (d_really_is_positive(dentry))
		selfcheck_run(sb, moobl_lower_dentry(dentry));
}

static void record_dentry_path(struct moobl_index *ix, struct moobl_ix_inode *rec,
			       struct dentry *dentry);

/* Whether dentry still has the last component of path as its name (the rename takes d_lock). */
static bool name_is(struct dentry *dentry, const char *path)
{
	const char *base = strrchr(path, '/');
	size_t len;
	bool same;

	base = base ? base + 1 : path;
	len = strlen(base);
	spin_lock(&dentry->d_lock);
	same = dentry->d_name.len == len && !memcmp(dentry->d_name.name, base, len);
	spin_unlock(&dentry->d_lock);
	return same;
}

/*
 * Brings the index to what the lower filesystem holds for one file or directory, placed at
 * pl. A dentry that was removed meanwhile is skipped, and so is one that left parent, the
 * lower directory its name was read from (when given), and one whose name is no longer the last
 * component of path: the write path that removed, moved or renamed it has updated the index.
 * The name comes from path (the scan) or from where (a layer dentry).
 * With dom (the lower domain directory), the file's own homogeneity is not taken from pl but
 * decided here at every reading, after the loader is registered: a change of permissions that
 * completed before is seen by the reading, one that runs after makes the reading be done
 * again. pl->hetero then says only whether the directories down to the file pass. A
 * classification computed before the reading could otherwise outlive a chmod that found no
 * record to update (journal 0152).
 * -EAGAIN when updates to this very file kept arriving for MOOBL_LOAD_TRIES readings.
 */
static int index_load(struct super_block *sb, struct dentry *lower, struct dentry *parent,
		      const struct moobl_place *pl, struct inode *dom, const char *path,
		      struct dentry *where, struct attr_buf *b)
{
	struct moobl_index *ix = IX(sb);
	struct inode *li = d_inode(lower);
	struct moobl_loader ld = { .ino = li->i_ino };
	struct moobl_place cur = *pl;
	struct moobl_ix_inode *rec;
	unsigned int nofs;
	int tries, err = 0;

	nofs = ix_write_lock(ix);
	list_add(&ld.list, &ix->loaders);
	ix_write_unlock(ix, nofs);
	for (tries = 0; tries < MOOBL_LOAD_TRIES; tries++) {
		err = 0;
		if (!IS_ROOT(lower) && d_unhashed(lower))
			break;	/* removed */
		if (parent && READ_ONCE(lower->d_parent) != parent)
			break;	/* renamed away */
		if (path && !IS_ROOT(lower) && !name_is(lower, path))
			break;	/* renamed within its directory: the rename hook adopted it (0156) */
		if (dom && !pl->hetero) {
			cur.hetero = !target_ok(li, dom, &err);
			if (err)	/* an ACL that could not be read is not an answer */
				break;
		}
		err = attrs_read(lower, b, true);
		if (err)
			break;
		if (unlikely(READ_ONCE(scan_delay_us)) && path)
			usleep_range(scan_delay_us, scan_delay_us + 50);
		if (unlikely(READ_ONCE(scan_spin_us)) && path)
			scan_spin(READ_ONCE(scan_spin_us));
		nofs = ix_write_lock(ix);
		if (unlikely(READ_ONCE(scan_hold_us)) && path)
			fsleep(READ_ONCE(scan_hold_us));
		if (ld.dirty) {		/* this file was updated while it was being read */
			ld.dirty = false;
			trace_moobfs_scan_reread(ix->dev, li->i_ino);
			ix_write_unlock(ix, nofs);
			cond_resched();
			err = -EAGAIN;
			continue;
		}
		list_del(&ld.list);
		err = index_replace(ix, li->i_ino, READ_ONCE(li->i_generation), &cur, b);
		rec = err ? NULL : xa_load(&ix->inodes, li->i_ino);
		if (rec)
			rec->whole = true;	/* everything the file held when it was read */
		if (rec && path)
			err = index_set_path(ix, rec, path);	/* a scan has no other source of the name */
		else if (rec)
			record_dentry_path(ix, rec, where);
		ix_write_unlock(ix, nofs);
		if (!rec || err)
			return err;
		if (unlikely(READ_ONCE(moobl_selfcheck)))
			selfcheck_run(sb, lower);
		return 0;
	}
	nofs = ix_write_lock(ix);
	list_del(&ld.list);
	ix_write_unlock(ix, nofs);
	return err;	/* -EAGAIN when every reading was overtaken by an update */
}

/* Fixed-size accounting cannot grow in response to an unprivileged query. */
static int build_admit(struct moobl_index *ix)
{
	struct moobl_build_uid *slot = NULL, *free_slot = NULL;
	unsigned long now = jiffies;
	kuid_t uid = current_uid();
	unsigned int i;
	int err = 0;

	/* Mount-wide QUERY is already restricted to an administrator. */
	if (moobl_index_admin())
		return 0;
	spin_lock(&ix->build_rate_lock);
	if (time_after_eq(now, ix->build_window + MOOBL_BUILD_WINDOW)) {
		ix->build_window = now;
		ix->build_attempts = 0;
	}
	for (i = 0; i < MOOBL_BUILD_UID_SLOTS; i++) {
		struct moobl_build_uid *entry = &ix->build_uids[i];

		if (entry->used &&
		    time_after_eq(now, entry->window + MOOBL_BUILD_WINDOW))
			entry->used = false;
		if (entry->used && uid_eq(entry->uid, uid)) {
			slot = entry;
			break;
		}
		if (!entry->used && !free_slot)
			free_slot = entry;
	}
	if (!slot)
		slot = free_slot;
	if (ix->build_attempts >= MOOBL_BUILD_MOUNT_ATTEMPTS || !slot ||
	    (slot->used && slot->attempts >= MOOBL_BUILD_UID_ATTEMPTS)) {
		err = -EDQUOT;
		goto out;
	}
	if (!slot->used) {
		slot->uid = uid;
		slot->window = now;
		slot->attempts = 0;
		slot->used = true;
	}
	slot->attempts++;
	ix->build_attempts++;
out:
	spin_unlock(&ix->build_rate_lock);
	return err;
}

struct scan_name {
	struct list_head list;
	int len;
	char name[];
};

/*
 * Names read from one directory before they are handled. A directory is read in batches of this
 * many names, as getdents(2) reads it, instead of whole: a user could otherwise make a build hold
 * a listing as large as the directory, outside the index budget (review item 5, journal 0120).
 */
#define MOOBL_SCAN_BATCH 1024U

struct scan_ctx {
	struct dir_context ctx;
	struct list_head names;
	unsigned int count;	/* names in this batch */
	u32 *work;		/* cumulative across batches, moved scans and retries */
	u32 work_limit;
	int err;
};

static bool scan_actor(struct dir_context *ctx, const char *name, int len, loff_t pos,
		       u64 ino, unsigned int d_type)
{
	struct scan_ctx *sc = container_of(ctx, struct scan_ctx, ctx);
	struct scan_name *sn;

	if ((len == 1 && name[0] == '.') || (len == 2 && name[0] == '.' && name[1] == '.'))
		return true;
	if (sc->count == MOOBL_SCAN_BATCH)
		return false;	/* not consumed: the next iterate_dir() starts with it */
	if (*sc->work >= sc->work_limit) {
		sc->err = -E2BIG;
		return false;
	}
	(*sc->work)++;
	sn = kmalloc(sizeof(*sn) + len, GFP_KERNEL_ACCOUNT);
	if (!sn) {
		sc->err = -ENOMEM;
		return false;
	}
	sn->len = len;
	memcpy(sn->name, name, len);
	list_add_tail(&sn->list, &sc->names);
	sc->count++;
	return true;
}

struct scan_dir {
	struct list_head list;
	struct dentry *dentry;		/* lower directory, referenced */
	struct dentry *parent;		/* lower directory it was found in, referenced; NULL: the start */
	char *path;			/* mount-relative, "" for the root */
	unsigned int depth;		/* 0 for the root */
	struct moobl_place self;	/* partition of the directory's own attributes */
	bool skip_self;			/* its own attributes belong to another scan */
	u64 inner;			/* domain of entries inside it; 0: none */
	bool inner_ok;			/* every directory from the domain down to it passes */
	struct dentry *dom;		/* lower domain directory, referenced, or NULL */
};

/* The domain directory against which index_load() decides a scanned directory's own place. */
static struct inode *self_dom(const struct scan_dir *sd)
{
	return sd->self.domain && sd->dom && sd->self.domain == sd->inner ? d_inode(sd->dom) : NULL;
}

/* One walk of a part of the lower tree. */
struct scan_job {
	struct super_block *sb;
	struct attr_buf buf;
	struct list_head stack;		/* directories still to read */
	unsigned int stop;		/* directories at this depth are not entered; 0: none such */
	bool index;			/* false: only collect the directories at depth stop */
	struct list_head found;		/* those directories, when !index */
	u64 started_ns;
	u64 started_cpu_ns;	/* build_cpu_ns() at the start */
	u32 work;		/* names, directories and index_load attempts combined */
	u32 work_limit;
};

/*
 * CPU time of the building task, as RLIMIT_CPU reads it. The scheduler brings it up to date at
 * each tick and context switch, so it lags by at most one tick; task_sched_runtime(), which adds
 * that pending part, is not exported to modules.
 */
static u64 build_cpu_ns(void)
{
	return READ_ONCE(current->se.sum_exec_runtime);
}

static int scan_check(struct scan_job *job, bool charge)
{
	if (build_cpu_ns() - job->started_cpu_ns > MOOBL_BUILD_CPU_NS ||
	    ktime_get_ns() - job->started_ns > MOOBL_BUILD_TIME_NS)
		return -ETIMEDOUT;
	if (charge) {
		if (job->work >= job->work_limit)
			return -E2BIG;
		job->work++;
	}
	return 0;
}

static void scan_dir_free(struct scan_dir *sd)
{
	dput(sd->dentry);
	dput(sd->parent);
	dput(sd->dom);
	kfree(sd->path);
	kfree(sd);
}

static void scan_list_free(struct list_head *head)
{
	while (!list_empty(head)) {
		struct scan_dir *sd = list_first_entry(head, struct scan_dir, list);

		list_del(&sd->list);
		scan_dir_free(sd);
	}
}

/* A child directory of the scan: its record takes cpath and goes on the stack. */
static int scan_push_dir(struct scan_job *job, struct scan_dir *cur, struct dentry *child,
			 char *cpath)
{
	struct moobl_index *ix = IX(job->sb);
	struct scan_dir *nd = kzalloc(sizeof(*nd), GFP_KERNEL_ACCOUNT);
	unsigned int dn = ix->domain_depth;

	if (!nd) {
		kfree(cpath);
		return -ENOMEM;
	}
	int err = 0;

	nd->dentry = dget(child);
	nd->parent = dget(cur->dentry);
	nd->path = cpath;
	nd->depth = cur->depth + 1;
	if (dn && nd->depth == dn) {
		nd->inner = d_inode(child)->i_ino;
		nd->inner_ok = true;
		nd->dom = dget(child);
	} else if (dn && nd->depth > dn) {
		struct inode *dom = d_inode(cur->dom);

		nd->dom = dget(cur->dom);
		nd->inner = cur->inner;
		nd->self.domain = cur->inner;
		nd->self.hetero = !cur->inner_ok;	/* the directory itself: index_load() */
		nd->inner_ok = cur->inner_ok &&
			       reach_ok(d_inode(child), dom, MOOBL_REACH_DIR, &err);
		if (err) {	/* an ACL that could not be read is not an answer */
			scan_dir_free(nd);
			return err;
		}
	}
	if (job->stop && nd->depth == job->stop) {
		if (!job->index) {
			list_add_tail(&nd->list, &job->found);
			return 0;
		}
		/* a domain directory: its own attributes belong outside, its content to its domain */
		err = scan_check(job, true);
		if (!err)
			err = index_load(job->sb, child, cur->dentry, &nd->self,
					 self_dom(nd), cpath, NULL, &job->buf);
		scan_dir_free(nd);
		return err;
	}
	list_add(&nd->list, &job->stack);
	return 0;
}

/* A child regular file of the scan: its attributes go into the index; frees cpath. */
static int scan_file(struct scan_job *job, struct scan_dir *cur, struct dentry *child, char *cpath)
{
	struct moobl_place fpl = { .domain = cur->inner, .hetero = cur->inner && !cur->inner_ok };
	int err;

	err = scan_check(job, true);
	if (!err)
		err = index_load(job->sb, child, cur->dentry, &fpl,
				 cur->inner ? d_inode(cur->dom) : NULL, cpath, NULL, &job->buf);
	kfree(cpath);
	return err;
}

/* One name read from a scanned directory: a directory is queued, a regular file indexed. */
static int scan_child(struct scan_job *job, struct scan_dir *cur, struct scan_name *sn)
{
	struct dentry *child = moobl_lookup_one_unlocked(sn->name, cur->dentry, sn->len);
	char *cpath;
	int err = 0;

	if (IS_ERR(child))	/* ENOENT: the directory died after its names were read (R2-10) */
		return PTR_ERR(child) == -ENOENT ? 0 : PTR_ERR(child);
	if (d_really_is_negative(child) || !(d_is_dir(child) || d_is_reg(child)))
		goto out;
	if (!job->index && !d_is_dir(child))
		goto out;
	err = moobl_other_device(job->sb, child);
	if (err) {
		if (err > 0)
			pr_info_once("moobfs_layer: a directory on another device (a btrfs subvolume) inside the lower tree is left out\n");
		err = err < 0 ? err : 0;
		goto out;
	}
	if (moobl_casefolded(child))	/* refused by lookups, so out of the answers too */
		goto out;
	if (IX(job->sb)->domain_depth && cur->depth >= MOOBL_MAX_DEPTH) {
		/*
		 * Beyond the depth where_is() can walk, the write paths place nothing: a chmod there
		 * sets no fallback and a write is not applied. What they cannot keep current is not
		 * indexed either (journal 0156).
		 */
		pr_info_once("moobfs_layer: names more than %d components below the mount root are left out of the index\n",
			     MOOBL_MAX_DEPTH);
		goto out;
	}
	cpath = kasprintf(GFP_KERNEL_ACCOUNT, "%s%s%.*s", cur->path,
			  cur->path[0] ? "/" : "", sn->len,
			  sn->name);
	if (!cpath) {
		err = -ENOMEM;
		goto out;
	}
	if (d_is_dir(child))
		err = scan_push_dir(job, cur, child, cpath);
	else
		err = scan_file(job, cur, child, cpath);
out:
	dput(child);
	return err;
}

/* Walks what is on job->stack, with the mounter's credentials already in effect. */
static int scan_run(struct scan_job *job)
{
	struct moobl_sb *sbi = MOOBL_SB(job->sb);
	int err = 0;

	while (!list_empty(&job->stack) && !err) {
		struct scan_dir *cur = list_first_entry(&job->stack, struct scan_dir, list);
		struct path dpath = { .mnt = sbi->lower.mnt, .dentry = cur->dentry };
		struct scan_ctx sc = { .ctx.actor = scan_actor, .names = LIST_HEAD_INIT(sc.names),
				       .work = &job->work, .work_limit = job->work_limit };
		struct scan_name *sn, *tmp;
		struct file *dir;

		list_del(&cur->list);
		err = scan_check(job, true);
		if (err)
			goto drop;
		if (fatal_signal_pending(current)) {
			err = -EINTR;
			goto drop;
		}
		cond_resched();
		if (job->index && !cur->skip_self) {
			err = scan_check(job, true);
			if (!err)
				err = index_load(job->sb, cur->dentry, cur->parent, &cur->self,
						 self_dom(cur), cur->path, NULL, &job->buf);
			if (err)
				goto drop;
		}
		dir = dentry_open(&dpath, O_RDONLY | O_DIRECTORY, sbi->creds);
		if (IS_ERR(dir)) {
			/* removed since its name was read: nothing below it is left */
			err = PTR_ERR(dir) == -ENOENT && !IS_ROOT(cur->dentry) ? 0 : PTR_ERR(dir);
			goto drop;
		}
		for (;;) {	/* one batch of names at a time; the file keeps the position */
			bool full;

			sc.count = 0;
			err = scan_check(job, false);
			if (err)
				break;
			err = iterate_dir(dir, &sc.ctx);
			if (err == -ENOENT && !IS_ROOT(cur->dentry))
				err = 0;
			if (!err)
				err = sc.err;
			full = sc.count == MOOBL_SCAN_BATCH;
			list_for_each_entry_safe(sn, tmp, &sc.names, list) {
				if (!err)
					err = scan_child(job, cur, sn);
				list_del(&sn->list);
				kfree(sn);
			}
			if (err || !full)
				break;
			if (fatal_signal_pending(current)) {
				err = -EINTR;
				break;
			}
			cond_resched();
		}
		fput(dir);
drop:
		scan_dir_free(cur);
	}
	scan_list_free(&job->stack);
	return err;
}

static int scan_job_init(struct scan_job *job, struct super_block *sb)
{
	job->sb = sb;
	job->started_ns = ktime_get_ns();
	job->started_cpu_ns = build_cpu_ns();
	job->work = 0;
	job->work_limit = IX(sb)->build_work_limit;
	INIT_LIST_HEAD(&job->stack);
	INIT_LIST_HEAD(&job->found);
	job->stop = 0;
	job->index = true;
	return attr_buf_init(&job->buf);
}

/* Queues the directory a scan starts from; path is copied. */
static int scan_start(struct scan_job *job, struct dentry *lower, const char *path,
		      unsigned int depth, bool domain_root)
{
	struct scan_dir *sd = kzalloc(sizeof(*sd), GFP_KERNEL_ACCOUNT);

	if (!sd)
		return -ENOMEM;
	sd->path = kstrdup(path, GFP_KERNEL_ACCOUNT);
	if (!sd->path) {
		kfree(sd);
		return -ENOMEM;
	}
	sd->dentry = dget(lower);
	sd->depth = depth;
	if (domain_root) {
		sd->skip_self = true;
		sd->inner = d_inode(lower)->i_ino;
		sd->inner_ok = true;
		sd->dom = dget(lower);
	}
	list_add(&sd->list, &job->stack);
	return 0;
}

/* Scans again the directories of the side list; takes what each entry holds. */
static int scan_moved(struct scan_job *job, struct list_head *todo, struct dentry *domlower,
		      u64 domain)
{
	struct moved_dir *md;
	int err = 0;

	list_for_each_entry(md, todo, list) {
		struct scan_dir *sd;

		err = scan_check(job, false);
		if (err)
			break;

		if (!domain && job->stop && md->depth == job->stop) {
			/* a domain directory: only its own attributes belong outside */
			err = scan_check(job, true);
			if (!err)
				err = index_load(job->sb, md->lower, NULL, &md->self, NULL,
						 md->path, NULL, &job->buf);
			if (err)
				break;
			continue;
		}
		sd = kzalloc(sizeof(*sd), GFP_KERNEL_ACCOUNT);
		if (!sd) {
			err = -ENOMEM;
			break;
		}
		sd->dentry = md->lower;
		sd->path = md->path;
		md->lower = NULL;
		md->path = NULL;
		sd->depth = md->depth;
		sd->self = md->self;
		if (domain) {
			sd->inner = domain;
			sd->inner_ok = md->inner_ok;
			sd->dom = dget(domlower);
		}
		/* in the order of the renames: the last name a directory was given is scanned last */
		list_add_tail(&sd->list, &job->stack);
	}
	if (err) {
		scan_list_free(&job->stack);
		return err;
	}
	return scan_run(job);
}

/*
 * The generation of renames of domain directories and those above them, to sample before a
 * name is taken. The rename hook raises it under the lock after the lower rename, so a name
 * read from the lower tree after this sample is the new one or the build ends stale.
 */
static u64 rename_gen(struct moobl_index *ix)
{
	unsigned int nofs = ix_read_lock(ix);
	u64 gen = ix->top_gen;

	ix_read_unlock(ix, nofs);
	return gen;
}

/*
 * Makes sure the domain whose directory is lower (mount-relative path) is built, building it
 * if it is not; domain 0 is what belongs to no domain, read from the lower root down to the
 * domain directories. Callers of a domain being built wait for it. When the build does not fit
 * the index budget and may_release is set, this fsuid's least recently queried domains
 * are released until it fits. Another fsuid's domain is left built. Returns -EAGAIN when
 * the domain kept changing under the build, -ENOMEM also
 * when it does not fit the budget; after a failure nothing of the domain is left in the index.
 * gen is ix->top_gen as sampled before path was taken (rename_gen()): a rename of the domain
 * directory or one above it after that sample leaves the build stale, never fresh under the
 * old name (issue #110).
 */
static int domain_ensure_dom(struct super_block *sb, struct moobl_domain *dom, struct dentry *lower,
			     u64 domain, const char *path, u64 gen, bool may_release)
{
	struct moobl_sb *sbi = MOOBL_SB(sb);
	struct moobl_index *ix = &sbi->index;
	const struct cred *old;
	struct scan_job job;
	/*
	 * Filesystem uid of the query, before the mounter credentials
	 * override it. Real uid stays 0 when a process only drops euid.
	 */
	kuid_t builder = current_fsuid();
	unsigned int nofs, released = 0;
	u64 t0, used0, refused = 0;
	bool again = false;	/* the allowance also paid for a rescan or another attempt */
	int tries, err;

	if (domain_fresh_for(ix, dom, lower)) {
		WRITE_ONCE(dom->used_at, jiffies);
		return 0;
	}
	if (mutex_lock_killable(&dom->build))
		return -EINTR;
	if (domain_fresh_for(ix, dom, lower)) {
		WRITE_ONCE(dom->used_at, jiffies);
		mutex_unlock(&dom->build);
		return 0;
	}
	/* The legacy whole-mount QUERY without domains keeps its existing admission contract. */
	err = domain ? build_admit(ix) : 0;
	if (err) {
		mutex_unlock(&dom->build);
		return err;
	}
	err = scan_job_init(&job, sb);
	if (err) {
		mutex_unlock(&dom->build);
		return err;
	}
	if (READ_ONCE(dom->state) == MOOBL_DOM_BUILT) {
		/* stale: taken down with no query running on it, then built as if never built */
		down_write(&ix->query_sem);
		nofs = ix_write_lock(ix);
		domain_takedown(ix, dom, domain);
		ix_write_unlock(ix, nofs);
		up_write(&ix->query_sem);
	}
	job.stop = domain ? 0 : ix->domain_depth;
	t0 = ktime_get_ns();
	used0 = READ_ONCE(ix->used);
	old = override_creds(sbi->creds);
	for (tries = 0; tries < MOOBL_BUILD_TRIES; tries++) {
		LIST_HEAD(todo);
		unsigned int rounds;

		if (tries || released)
			again = true;
		err = scan_check(&job, false);
		if (err)
			break;
		nofs = ix_write_lock(ix);
		WRITE_ONCE(dom->state, MOOBL_DOM_BUILDING);
		refused = ix->refusals;	/* a build of another domain cannot clear what follows */
		dom->restart = false;
		dom->top_gen = gen;
		WRITE_ONCE(dom->lower_gen, READ_ONCE(d_inode(lower)->i_generation));
		ix_write_unlock(ix, nofs);
		err = scan_start(&job, lower, path, domain ? ix->domain_depth : 0, domain != 0);
		if (!err)
			err = scan_run(&job);
		/* the side list: directories renamed meanwhile, until none is left under the lock */
		for (rounds = 0;; rounds++) {
			nofs = ix_write_lock(ix);
			if (!err && (dom->restart ||
				     (rounds == MOOBL_MOVED_ROUNDS && !list_empty(&dom->moved))))
				err = -EAGAIN;
			if (err || list_empty(&dom->moved))
				break;
			list_splice_init(&dom->moved, &todo);
			ix_write_unlock(ix, nofs);
			again = true;
			err = scan_moved(&job, &todo, lower, domain);
			moved_list_free(&todo);
		}
		/* still under the lock: no rename can be recorded between the check and the state */
		list_splice_init(&dom->moved, &todo);
		if (err) {
			domain_drop(ix, domain);
			WRITE_ONCE(dom->state, MOOBL_DOM_NONE);
		} else {
			WRITE_ONCE(dom->built_uid, from_kuid(&init_user_ns, builder));
			WRITE_ONCE(dom->has_builder, 1);
			WRITE_ONCE(dom->used_at, jiffies);
			WRITE_ONCE(dom->state, MOOBL_DOM_BUILT);
			dom->paths_stale = false;	/* every renamed directory was scanned again */
			WRITE_ONCE(dom->lost, false);	/* every update meanwhile is in the build */
			ix->domains_built++;
			ix->builds++;
		}
		/*
		 * over the budget: release this uid's least recently queried domain, or else one of a
		 * uid over its share while this one is under its (ADR-0027)
		 */
		if (err == -ENOMEM && ix->refusals != refused && may_release &&
		    released < MOOBL_BUDGET_RELEASES) {
			u32 uid = from_kuid(&init_user_ns, builder);

			ix_write_unlock(ix, nofs);
			moved_list_free(&todo);
			if (domain_release(ix, dom, false, MOOBL_REL_OWN, uid) ||
			    domain_release(ix, dom, false, MOOBL_REL_LEND, uid)) {
				released++;
				tries--;
				continue;
			}
			break;
		}
		ix_write_unlock(ix, nofs);
		moved_list_free(&todo);
		if (err != -EAGAIN)
			break;
	}
	revert_creds(old);
	attr_buf_free(&job.buf);
	/*
	 * ADR-0043: E2BIG says the domain is too large for index_build_work, so only a build that
	 * reached the allowance in its first walk returns it. When writes made it rescan renamed
	 * directories or start again, the same exhausted allowance is the domain changing: EAGAIN.
	 * The allowance itself stays one per build, as ADR-0019 set.
	 */
	if (err == -E2BIG && again)
		err = -EAGAIN;
	trace_moobfs_domain_build(ix->dev, domain, err, min_t(int, tries + 1, MOOBL_BUILD_TRIES),
				  released, (s64)(READ_ONCE(ix->used) - used0), ktime_get_ns() - t0);
	mutex_unlock(&dom->build);
	/* the caller gets the errno and the tracepoint above has each build; the log, once (0221) */
	if (err && err != -EINTR)
		pr_warn_once("moobfs_layer: building the index of a domain failed (%d)\n", err);
	return err;
}

/*
 * A build that failed before it began (EDQUOT from the admission, a signal, no memory) leaves a
 * record with nothing in it. Nobody else holding it, it is marked as a removed one is, and
 * domain_unpin() drops it: otherwise each refused query on another directory left one, outside
 * the index budget and the shrinker, until unmount (stage-3 review #2 C2, journal 0312). A
 * later query makes a new one, as domain_get() does for any directory without a record.
 */
static void domain_forget_unbuilt(struct moobl_index *ix, struct moobl_domain *dom)
{
	unsigned int nofs = ix_write_lock(ix);

	/* two references: ix->domains and the caller's */
	if (dom->state == MOOBL_DOM_NONE && !dom->gone && list_empty(&dom->moved) &&
	    refcount_read(&dom->ref) == 2) {
		dom->gone = true;
		ix->domains_gone++;
	}
	ix_write_unlock(ix, nofs);
}

/* domain_ensure_dom() on the record of domain, which it holds for the build (issue #113). */
static int domain_ensure(struct super_block *sb, struct dentry *lower, u64 domain, const char *path,
			 u64 gen, bool may_release)
{
	struct moobl_index *ix = IX(sb);
	struct moobl_domain *dom = domain_get(ix, domain);
	int err;

	if (!dom)
		return -ENOMEM;
	err = domain_ensure_dom(sb, dom, lower, domain, path, gen, may_release);
	if (err && dom != &ix->outside)
		domain_forget_unbuilt(ix, dom);
	domain_unpin(ix, dom);
	return err;
}

/* Everything, for the mount-wide QUERY: what is outside the domains, then every domain. */
static int domain_ensure_all(struct super_block *sb)
{
	struct moobl_sb *sbi = MOOBL_SB(sb);
	struct moobl_index *ix = &sbi->index;
	const struct cred *old;
	struct scan_job job;
	struct scan_dir *sd;
	u64 gen = rename_gen(ix);	/* before the scan reads the names of the domains */
	int err;

	/* no release over the budget: this query needs every domain at once */
	err = domain_ensure(sb, sbi->lower.dentry, 0, "", gen, false);
	if (err || !ix->domain_depth)
		return err;
	err = scan_job_init(&job, sb);
	if (err)
		return err;
	job.stop = ix->domain_depth;
	job.index = false;
	old = override_creds(sbi->creds);
	err = scan_start(&job, sbi->lower.dentry, "", 0, false);
	if (!err)
		err = scan_run(&job);
	revert_creds(old);
	list_for_each_entry(sd, &job.found, list) {
		if (err)
			break;
		err = domain_ensure(sb, sd->dentry, d_inode(sd->dentry)->i_ino, sd->path, gen, false);
	}
	scan_list_free(&job.found);
	attr_buf_free(&job.buf);
	return err;
}

/* Mount: nothing is read but whether the lower root answers listxattr. */
void moobl_index_mount(struct super_block *sb)
{
	struct moobl_sb *sbi = MOOBL_SB(sb);
	const struct cred *old;
	ssize_t probe;

	if (!sbi->index.enabled)
		return;
	old = override_creds(sbi->creds);
	probe = vfs_listxattr(sbi->lower.dentry, NULL, 0);
	revert_creds(old);
	sbi->index.xattr_ok = probe >= 0 || probe == -ENODATA;
}

void moobl_index_init(struct super_block *sb, u64 budget, bool enabled, unsigned int domain_depth,
		      unsigned int idle, u32 build_work_limit)
{
	struct moobl_index *ix = IX(sb);

	ix->sb = sb;
	/* a cursor carries the value of the entry it stopped at */
	BUILD_BUG_ON(MOOB_ATTR_STRING_MAX > MOOB_QUERY_VALUE_MAX);
	/* every byte of a term is a named field that term_check() reads (ADR-0026) */
	BUILD_BUG_ON(sizeof(struct moob_query_term) !=
		     offsetof(struct moob_query_term, pad) + sizeof_field(struct moob_query_term, pad));
	/* QUERY3 (ADR-0014): no implicit padding, the same layout on 32- and 64-bit callers */
	BUILD_BUG_ON(sizeof(struct moob_query2) % sizeof(u64));
	BUILD_BUG_ON(offsetof(struct moob_query3, values) != sizeof(struct moob_query2));
	BUILD_BUG_ON(offsetof(struct moob_query3, pad2) !=
		     offsetof(struct moob_query3, proj) + sizeof_field(struct moob_query3, proj));
	BUILD_BUG_ON(sizeof(struct moob_query3) !=
		     offsetof(struct moob_query3, reserved) + sizeof_field(struct moob_query3, reserved));
	BUILD_BUG_ON(sizeof(struct moob_value_head) != 4);
	BUILD_BUG_ON(sizeof(struct moob_query3_result) !=
		     offsetof(struct moob_query3_result, path) + MOOB_QUERY_PATH_MAX);
	init_rwsem(&ix->lock);
	/* teach lockdep that reclaim takes this lock, so it reports an allocation outside a NOFS scope */
	fs_reclaim_acquire(GFP_KERNEL);
	might_lock(&ix->lock);
	fs_reclaim_release(GFP_KERNEL);
	ix->names = RB_ROOT;
	xa_init(&ix->inodes);
	xa_init(&ix->fallback);
	xa_init(&ix->domains);
	init_rwsem(&ix->query_sem);
	spin_lock_init(&ix->build_rate_lock);
	ix->build_window = jiffies;
	INIT_LIST_HEAD(&ix->loaders);
	mutex_init(&ix->outside.build);
	INIT_LIST_HEAD(&ix->outside.moved);
	ix->domain_depth = domain_depth;
	get_random_bytes(&ix->cursor_key, sizeof(ix->cursor_key));
	ix->budget = budget;
	ix->idle = idle;
	ix->build_work_limit = build_work_limit;
	ix->dev = sb->s_dev;
	ix->enabled = enabled;
	ix->initialized = true;
}

/*
 * What the shrinker can free: an estimate in pages, the index memory shared out evenly among
 * the built domains, times the number of those not used in the last ix->idle seconds. The
 * index does not count its memory per domain.
 */
static unsigned long moobl_shrink_count(struct shrinker *s, struct shrink_control *sc)
{
	struct moobl_index *ix = s->private_data;
	unsigned long idle = reclaim_idle(ix), n = 0, idx;
	u32 built = READ_ONCE(ix->domains_built);
	struct moobl_domain *dom;

	if (!built)
		return SHRINK_EMPTY;
	if (READ_ONCE(ix->outside.state) == MOOBL_DOM_BUILT &&
	    time_after_eq(jiffies, READ_ONCE(ix->outside.used_at) + idle))
		n++;
	rcu_read_lock();	/* records are freed with RCU (issue #113) */
	xa_for_each(&ix->domains, idx, dom)
		if (READ_ONCE(dom->state) == MOOBL_DOM_BUILT &&
		    time_after_eq(jiffies, READ_ONCE(dom->used_at) + idle))
			n++;
	rcu_read_unlock();
	if (!n)
		return SHRINK_EMPTY;
	return max_t(unsigned long, 1, div_u64(READ_ONCE(ix->used), PAGE_SIZE) * n / built);
}

/*
 * Releases built domains, least recently queried first, until about nr_to_scan pages are
 * freed. Without __GFP_FS the caller may hold filesystem locks of this mount; nothing is tried.
 */
static unsigned long moobl_shrink_scan(struct shrinker *s, struct shrink_control *sc)
{
	struct moobl_index *ix = s->private_data;
	unsigned long freed = 0;

	if (!(sc->gfp_mask & __GFP_FS))
		return SHRINK_STOP;
	while (freed < sc->nr_to_scan) {
		u64 before = READ_ONCE(ix->used), after;

		if (!domain_release(ix, NULL, true, MOOBL_REL_ANY, 0))
			break;
		after = READ_ONCE(ix->used);
		freed += max_t(unsigned long, 1, div_u64(before > after ? before - after : 0, PAGE_SIZE));
	}
	return freed ? freed : SHRINK_STOP;
}

int moobl_index_shrinker_start(struct super_block *sb)
{
	struct moobl_index *ix = IX(sb);

	if (!ix->enabled)
		return 0;
	ix->shrinker = shrinker_alloc(0, "moobfs-index:%u:%u", MAJOR(sb->s_dev), MINOR(sb->s_dev));
	if (!ix->shrinker)
		return -ENOMEM;
	ix->shrinker->count_objects = moobl_shrink_count;
	ix->shrinker->scan_objects = moobl_shrink_scan;
	ix->shrinker->seeks = DEFAULT_SEEKS;
	ix->shrinker->private_data = ix;
	shrinker_register(ix->shrinker);
	return 0;
}

void moobl_index_destroy(struct super_block *sb)
{
	unsigned int nofs;
	struct moobl_index *ix = IX(sb);
	struct moobl_ix_inode *rec;
	struct moobl_domain *dom;
	unsigned long ino;

	if (!ix->initialized)
		return;	/* fill_super failed before the index existed */
	shrinker_free(ix->shrinker);	/* waits for a scan that is running */
	nofs = ix_write_lock(ix);
	xa_for_each(&ix->inodes, ino, rec) {
		struct moobl_ix_entry *e, *tmp;

		list_for_each_entry_safe(e, tmp, &rec->entries, by_ino)
			entry_free(ix, e);
		inode_rec_put_if_empty(ix, rec);
		cond_resched();	/* every inode of the mount, at unmount (journal 0120) */
	}
	xa_destroy(&ix->inodes);
	xa_destroy(&ix->fallback);
	xa_for_each(&ix->domains, ino, dom) {
		atomic_long_dec(&domain_records);
		kfree(dom);	/* no holder is left at unmount */
	}
	xa_destroy(&ix->domains);
	ix_write_unlock(ix, nofs);
}

/* ---- updates from main.c ------------------------------------------------ */

/* The largest buffer ix_dentry_path() tries: about 4,000 names of NAME_MAX bytes. */
#define MOOBL_PATH_BUF_MAX (1U << 20)

/*
 * The name of dentry as dentry_path_raw() gives it, in *bufp, which the caller frees with
 * kvfree() (also on an error). One page first; a longer name is tried again in a buffer twice as
 * large, up to MOOBL_PATH_BUF_MAX, as tomoyo_realpath_from_path() does. The scan of a build
 * names a record with kasprintf() and no bound (scan_child()), so with one page only a write
 * through the layer dropped a name longer than a page that the build had recorded, and the same
 * file was answered with and without its name (V3, journal 0335). May sleep.
 */
static char *ix_dentry_path(struct dentry *dentry, char **bufp)
{
	unsigned int len = PAGE_SIZE;
	char *p;

	for (;;) {
		*bufp = kvmalloc(len, GFP_KERNEL_ACCOUNT);
		if (!*bufp)
			return ERR_PTR(-ENOMEM);
		p = dentry_path_raw(dentry, *bufp, len);
		if (p != ERR_PTR(-ENAMETOOLONG) || len >= MOOBL_PATH_BUF_MAX)
			return p;
		kvfree(*bufp);
		len *= 2;
	}
}

static void record_dentry_path(struct moobl_index *ix, struct moobl_ix_inode *rec,
			       struct dentry *dentry)
{
	char *buf;
	char *p = ix_dentry_path(dentry, &buf);

	lockdep_assert_held_write(&ix->lock);
	if (IS_ERR(p) || index_set_path(ix, rec, *p == '/' ? p + 1 : p)) {
		/* no name rather than the old one: QUERY then takes the dentry cache or none (0156) */
		if (rec->path)
			uncharge(ix, rec->domain, strlen(rec->path) + 1);
		kfree(rec->path);
		rec->path = NULL;
	}
	kvfree(buf);
}

int moobl_index_set(struct super_block *sb, struct dentry *dentry, const char *name,
		    const void *value, size_t size)
{
	unsigned int nofs;
	struct moobl_index *ix = IX(sb);
	struct inode *inode = d_inode(dentry);
	struct moobl_ix_inode *rec;
	struct moobl_place pl;
	bool made;
	u32 gen;
	int err;

	if (!ix->enabled)
		return 0;
	if (((const u8 *)value)[0] == MOOB_T_RAW) {
		/* raw is stored and never indexed: an indexed value it replaces must go */
		moobl_index_remove(sb, inode->i_ino, name);
		return 0;
	}
	/*
	 * A write that resolved its path before an unlink and ran after it (both under the
	 * inode lock): the file has no name left, and a record made now would stay for ever
	 * under the name it had. A file made with O_TMPFILE is read when it is linked in.
	 */
	if (!inode->i_nlink)
		return 0;
	nofs = place_and_lock(ix, dentry, &pl);
	index_touched(ix, inode->i_ino);
	if (!domain_live(ix, pl.domain)) {
		/* nothing to keep current: the build of the domain will read this value */
		ix_write_unlock(ix, nofs);
		return 0;
	}
	gen = READ_ONCE(moobl_lower_inode(inode)->i_generation);
	rec = xa_load(&ix->inodes, inode->i_ino);
	made = !rec || rec->gen != gen;	/* index_put() makes a new record */
	err = index_put(ix, inode->i_ino, gen, &pl, name, value, size);
	if (err) {
		/* the lower write already succeeded: the domain is built again by the next query */
		domain_lost(ix, pl.domain, err);
	} else {
		rec = xa_load(&ix->inodes, inode->i_ino);
		if (rec) {
			/*
			 * A built domain read every file, so a file with no record had no typed
			 * attribute; one being built may not have read this file yet (F1).
			 */
			if (made && domain_built(ix, pl.domain))
				rec->whole = true;
			record_dentry_path(ix, rec, dentry);
		}
	}
	ix_write_unlock(ix, nofs);
	return err;
}

void moobl_index_remove(struct super_block *sb, u64 ino, const char *name)
{
	unsigned int nofs;
	struct moobl_index *ix = IX(sb);
	struct moobl_ix_inode *rec;
	struct moobl_ix_entry *e;

	if (!ix->enabled)
		return;
	nofs = ix_write_lock(ix);
	index_touched(ix, ino);
	rec = xa_load(&ix->inodes, ino);
	if (rec) {
		e = entry_find(rec, name);
		if (e)
			entry_free(ix, e);
		inode_rec_put_if_empty(ix, rec);
	}
	ix_write_unlock(ix, nofs);
}

void moobl_index_drop_inode(struct super_block *sb, u64 ino)
{
	unsigned int nofs;
	struct moobl_index *ix = IX(sb);
	struct moobl_ix_inode *rec;
	struct moobl_ix_entry *e, *tmp;

	if (!ix->enabled)
		return;
	nofs = ix_write_lock(ix);
	index_touched(ix, ino);
	rec = xa_load(&ix->inodes, ino);
	if (rec) {
		list_for_each_entry_safe(e, tmp, &rec->entries, by_ino)
			entry_free(ix, e);
		inode_rec_put_if_empty(ix, rec);
	}
	ix_write_unlock(ix, nofs);
}

/*
 * One name of a file that keeps others went: an unlink, or a rename over it. Called before the
 * VFS unhashes dentry. A loader of the file reads it again and finds that name gone. A record
 * already stored under it, by a build that read the file through it, would make QUERY omit the
 * file once the dentry cache drops it (R2-2), so its domain is built again (F2, journal 0266).
 */
void moobl_index_unlinked(struct super_block *sb, struct dentry *dentry)
{
	struct moobl_index *ix = IX(sb);
	struct moobl_ix_inode *rec;
	struct moobl_domain *dom;
	char *buf, *p;
	unsigned int nofs;

	if (!ix->enabled || d_really_is_negative(dentry))
		return;
	p = ix_dentry_path(dentry, &buf);
	if (!IS_ERR(p) && *p == '/')
		p++;
	nofs = ix_write_lock(ix);
	index_touched(ix, d_inode(dentry)->i_ino);
	rec = xa_load(&ix->inodes, d_inode(dentry)->i_ino);
	/* without the name to compare, as if it were the recorded one */
	if (rec && rec->path && (IS_ERR(p) || !strcmp(rec->path, p))) {
		dom = rec->domain ? xa_load(&ix->domains, (unsigned long)rec->domain)
				  : &ix->outside;
		if (dom && dom->state == MOOBL_DOM_BUILDING)
			dom->restart = true;
		else if (dom && dom->state == MOOBL_DOM_BUILT)
			dom->paths_stale = true;	/* the next query builds it again */
	}
	ix_write_unlock(ix, nofs);
	kvfree(buf);
}

/*
 * A directory was removed (rmdir). If it was a domain, its fallback mark and its record go: until
 * issue #113 both stayed until unmount, so creating, querying and removing domain directories in a
 * loop grew the index outside its budget. The record is dropped at once when nobody holds it, and
 * otherwise by its last holder (domain_unpin) or by a later attempt (domain_reap_some).
 */
void moobl_index_dir_removed(struct super_block *sb, u64 ino)
{
	struct moobl_index *ix = IX(sb);
	struct moobl_domain *dom;
	unsigned int nofs;

	if (!ix->enabled || !ix->domain_depth || !ino)
		return;
	nofs = ix_write_lock(ix);
	xa_erase(&ix->fallback, (unsigned long)ino);
	dom = xa_load(&ix->domains, (unsigned long)ino);
	if (dom && !dom->gone) {
		dom->gone = true;
		ix->domains_gone++;
		if (dom->state == MOOBL_DOM_BUILT)
			WRITE_ONCE(dom->lost, true);	/* no answer from it while it waits */
	}
	ix_write_unlock(ix, nofs);
	if (dom)
		domain_reap(ix, ino);	/* dom may be gone by now: only the key is used */
}

/*
 * Whether rec holds every attribute of its file and its domain is built. The state of the
 * domain alone is not enough: a write in a domain being built makes a record with one
 * attribute, and if a rename then leaves the file to its hook (index_load() finds the name
 * changed), the build can end before the hook runs (F1, journal 0266).
 */
static bool rec_whole(struct moobl_index *ix, const struct moobl_ix_inode *rec)
{
	return rec->whole && domain_built(ix, rec->domain);
}

/*
 * A file that arrives in a built domain from one that is not (a rename, a new hard link) has
 * no record to move: its attributes are read from the lower filesystem. On failure the domain
 * is built again by the next query, as after any update that fails after the lower change.
 */
static void index_adopt(struct super_block *sb, struct dentry *lower, struct dentry *where,
			const struct moobl_place *pl)
{
	struct moobl_sb *sbi = MOOBL_SB(sb);
	struct moobl_index *ix = &sbi->index;
	const struct cred *old;
	struct attr_buf buf;
	unsigned int nofs;
	int err;

	err = attr_buf_init(&buf);
	if (!err) {
		old = override_creds(sbi->creds);
		err = index_load(sb, lower, NULL, pl, NULL, NULL, where, &buf);
		revert_creds(old);
		attr_buf_free(&buf);
	}
	if (err) {
		nofs = ix_write_lock(ix);
		domain_lost(ix, pl->domain, err);
		ix_write_unlock(ix, nofs);
	}
}

/*
 * What a build needs to scan a renamed directory again: where it now is (the rename target
 * where, before the VFS moves the dentries) and how it is placed. *target is the domain whose
 * build must do it, 0 for the part outside every domain. NULL when it cannot be described;
 * the caller then makes the build start again.
 */
static struct moved_dir *dir_moved_prepare(struct moobl_index *ix, struct dentry *moved,
					   struct dentry *where, u64 *target)
{
	unsigned int n = ix->domain_depth, k;
	struct moved_dir *md = NULL;
	struct dentry *domd;
	char *buf = NULL, *p;
	bool above;

	*target = 0;
	if (!where_is(where, n, &k, &domd))
		return NULL;
	if (n && k > n)
		*target = moobl_lower_inode(d_inode(domd))->i_ino;
	md = kzalloc(sizeof(*md), GFP_KERNEL_ACCOUNT);
	if (!md)
		goto fail;
	p = ix_dentry_path(where, &buf);
	if (IS_ERR(p))
		goto fail;
	md->path = kstrdup(*p == '/' ? p + 1 : p, GFP_KERNEL_ACCOUNT);
	if (!md->path)
		goto fail;
	md->depth = k;
	if (n && k > n) {
		struct inode *dom = moobl_lower_inode(d_inode(domd));

		place_dentry_above(ix, where, d_inode(moved), &md->self, &above);
		if (md->self.domain)	/* its own homogeneity is decided when it is read */
			md->self.hetero = !above;
		md->inner_ok = above && reach_ok(moobl_lower_inode(d_inode(moved)), dom,
						 MOOBL_REACH_DIR, NULL);
	}
	md->lower = dget(moobl_lower_dentry(moved));
	kvfree(buf);
	dput(domd);
	return md;
fail:
	kvfree(buf);
	kfree(md);
	dput(domd);
	return NULL;
}

/*
 * inode now lives at the name of where (the rename target dentry, called before the VFS
 * moves the dentries, so where already carries the new parent and name).
 */
void moobl_index_renamed(struct super_block *sb, struct dentry *moved, struct dentry *where)
{
	unsigned int nofs;
	struct moobl_index *ix = IX(sb);
	struct inode *inode = d_inode(moved);
	struct moobl_ix_inode *rec;
	struct moobl_ix_entry *e, *tmp;
	struct moobl_place pl;
	bool adopt = false;

	if (!ix->enabled)
		return;
	if (S_ISDIR(inode->i_mode)) {
		/*
		 * Same depth and domain (EXDEV otherwise): the recorded names went stale, and a
		 * build in progress may miss the subtree, so it is told to scan it again.
		 */
		struct moobl_domain *dom;
		struct moved_dir *md;
		u64 target;

		md = dir_moved_prepare(ix, moved, where, &target);
		nofs = ix_write_lock(ix);
		index_touched(ix, inode->i_ino);
		ix->move_gen++;
		ix->paths_stale = true;	/* descendants keep old names; QUERY uses the dentry cache */
		dom = target ? xa_load(&ix->domains, (unsigned long)target) : &ix->outside;
		if (!target && ix->domain_depth)
			ix->top_gen++;	/* a domain directory or one above: every recorded name below */
		if (dom)
			dom->paths_stale = true;	/* the next query builds it again (domain_fresh) */
		if (dom && dom->state == MOOBL_DOM_BUILDING) {
			if (md) {
				list_add_tail(&md->list, &dom->moved);
				md = NULL;
			} else {
				dom->restart = true;
			}
		}
		ix_write_unlock(ix, nofs);
		moved_dir_free(md);
		return;
	}
	place_dentry(ix, where, inode, &pl);	/* a file may change domain: move its entries */
	if (unlikely(READ_ONCE(rename_hook_delay_us)))
		fsleep(READ_ONCE(rename_hook_delay_us));
	nofs = ix_write_lock(ix);
	index_touched(ix, inode->i_ino);
	ix->move_gen++;
	rec = xa_load(&ix->inodes, inode->i_ino);
	if (!domain_live(ix, pl.domain)) {
		if (rec) {	/* it left the built part of the index */
			list_for_each_entry_safe(e, tmp, &rec->entries, by_ino)
				entry_free(ix, e);
			inode_rec_put_if_empty(ix, rec);
		}
	} else if (rec && rec_whole(ix, rec)) {
		record_dentry_path(ix, rec, where);
		if (rec_set_partition(ix, rec, &pl))
			inode_rec_put_if_empty(ix, rec);	/* emptied: nothing else frees it (R2-8) */
	} else {
		/*
		 * No record, or one that may hold only part of the file: in a domain being built
		 * a write creates the record of a file the scan has not reached, with the one
		 * attribute written. If such a file is then renamed, the scan no longer finds it
		 * where it read its name and leaves it to this path, which must read it whole.
		 */
		adopt = true;
	}
	ix_write_unlock(ix, nofs);
	if (adopt)
		index_adopt(sb, moobl_lower_dentry(moved), where, &pl);
}

/* new_dentry is a new hard link: in a built domain the file may have no record yet. */
void moobl_index_linked(struct super_block *sb, struct dentry *new_dentry)
{
	unsigned int nofs;
	struct moobl_index *ix = IX(sb);
	struct moobl_ix_inode *rec;
	struct moobl_place pl;
	bool adopt;

	if (!ix->enabled || d_really_is_negative(new_dentry))
		return;
	place_dentry(ix, new_dentry, NULL, &pl);
	nofs = ix_write_lock(ix);
	index_touched(ix, d_inode(new_dentry)->i_ino);
	ix->move_gen++;
	rec = xa_load(&ix->inodes, d_inode(new_dentry)->i_ino);
	adopt = domain_live(ix, pl.domain) && !(rec && rec_whole(ix, rec));
	ix_write_unlock(ix, nofs);
	if (adopt)
		index_adopt(sb, moobl_lower_dentry(new_dentry), new_dentry, &pl);
}

/*
 * A change of mode, owner, group, access ACL or link count. For a file or a directory
 * carrying attributes, its own partition is recomputed. For a directory inside a domain
 * (or the domain directory itself), every file below it may change homogeneity: rather
 * than walking the subtree, the domain falls back to per-result checks until the next
 * mount (docs/spec-query-v2.md §3; recorded in journal 0035).
 */
void moobl_index_perm_changed(struct super_block *sb, struct dentry *dentry)
{
	unsigned int nofs;
	struct moobl_index *ix = IX(sb);
	struct moobl_ix_inode *rec;
	struct moobl_place pl;
	unsigned int depth;
	u64 domain;

	if (!ix->enabled || !ix->domain_depth || d_really_is_negative(dentry))
		return;
	/* a removed directory has no files to check, and its rmdir already ran (issue #113) */
	if (d_is_dir(dentry) && !d_unlinked(dentry) && depth_and_domain(ix, dentry, &depth, &domain) &&
	    depth >= ix->domain_depth && domain)
		if (xa_err(xa_store(&ix->fallback, (unsigned long)domain, xa_mk_value(1),
				    GFP_KERNEL_ACCOUNT)))
			WRITE_ONCE(ix->fallback_all, true);	/* no memory to note it: check everywhere */
	nofs = place_and_lock(ix, dentry, &pl);
	index_touched(ix, d_inode(dentry)->i_ino);
	rec = xa_load(&ix->inodes, d_inode(dentry)->i_ino);
	if (rec && !domain_live(ix, pl.domain)) {
		/* A hard-link alias can be in a domain that has never been built. */
		domain_lost(ix, rec->domain, -ESTALE);
		rec_drop(ix, rec);
	} else if (rec && rec_set_partition(ix, rec, &pl)) {
		inode_rec_put_if_empty(ix, rec);	/* emptied: nothing else frees it (R2-8) */
	}
	ix_write_unlock(ix, nofs);
}

/*
 * A directory keeps its depth and domain across a rename, otherwise the partition of its
 * whole subtree would change: the caller returns EXDEV (docs/spec-query-v2.md §5).
 */
bool moobl_rename_crosses_domain(struct super_block *sb, struct dentry *old_dentry,
				 struct dentry *new_dentry)
{
	struct moobl_index *ix = IX(sb);
	unsigned int od, nd;
	u64 odom, ndom;

	if (!ix->enabled || !ix->domain_depth)
		return false;
	if (!depth_and_domain(ix, old_dentry, &od, &odom) ||
	    !depth_and_domain(ix, new_dentry, &nd, &ndom))
		return true;
	if (od == ix->domain_depth)
		odom = ndom = 0;	/* a domain directory itself: its domain is its own inode */
	return od != nd || odom != ndom;
}

/*
 * The domain a name of a non-directory is placed in (place_dentry_above()): 0 above every
 * domain, at the domain depth itself, or too deep to place.
 */
static u64 name_domain(struct moobl_index *ix, struct dentry *dentry)
{
	unsigned int k;
	u64 dom;

	if (!depth_and_domain(ix, dentry, &k, &dom) || k <= ix->domain_depth)
		return 0;
	return dom;
}

/*
 * A file has one record, placed in the domain of the name the last change came through: with a
 * name in each of two domains (or in a domain and in none) it would count in one of them only,
 * and the other would answer without it and without MOOB_QUERY2_OUT_UNEVALUATED (review
 * finding F1 of 2026-12-30, journal 0393). The caller refuses with EXDEV a hard link whose new
 * name is in another domain than the existing one, and a rename that would carry a name of a
 * file with more than one name into another domain (docs/spec-query-v2.md §5), as XFS and ext4
 * refuse a link or rename across project-quota trees (fs/xfs/xfs_inode.c, xfs_link()).
 */
bool moobl_link_crosses_domain(struct super_block *sb, struct dentry *old_dentry,
			       struct dentry *new_dentry)
{
	struct moobl_index *ix = IX(sb);

	if (!ix->enabled || !ix->domain_depth)
		return false;
	return name_domain(ix, old_dentry) != name_domain(ix, new_dentry);
}

/*
 * Instantiation takes the index lock only to drop a removed file's record, and eviction never
 * takes it (issue #117, ADR-0038): a record holds no pointer to the layer inode, which
 * result_path() finds by number in the inode cache when a result needs a name.
 *
 * The record's gen is read without the index lock, under RCU: records are freed with
 * kfree_rcu(), and gen never changes once a record is in ix->inodes (inode_rec_get() makes a
 * new record for a new generation). A record stored by a scan after this look carries the
 * lower inode's current generation, so it is not one to drop.
 */
void moobl_index_inode_cached(struct super_block *sb, struct inode *inode)
{
	u32 gen = READ_ONCE(moobl_lower_inode(inode)->i_generation);
	struct moobl_index *ix = IX(sb);
	struct moobl_ix_inode *rec;
	unsigned int nofs;
	bool stale;

	if (!ix->enabled)
		return;
	rcu_read_lock();
	rec = xa_load(&ix->inodes, inode->i_ino);
	stale = rec && READ_ONCE(rec->gen) != gen;
	rcu_read_unlock();
	if (!stale)
		return;
	nofs = ix_write_lock(ix);
	rec = xa_load(&ix->inodes, inode->i_ino);
	if (rec && rec->gen != gen)
		rec_drop(ix, rec);	/* a removed file's record: see inode_rec_get() */
	ix_write_unlock(ix, nofs);
}

/* ---- QUERY -------------------------------------------------------------- */

/* allowed: the term flags the caller's request version accepts (0 for the v1 QUERY). */
static int term_check(const struct moob_query_term *t, u8 allowed)
{
	size_t nlen = strnlen(t->name, sizeof(t->name));

	if (nlen == sizeof(t->name) || !moob_attr_name_ok(t->name, nlen) || (t->flags & ~allowed) ||
	    t->pad[0] || t->pad[1] || t->pad[2] || t->pad[3])
		return -EINVAL;
	if (t->op == MOOB_OP_EXISTS)	/* "exists or missing" would match everything */
		return (t->type || t->len || t->flags) ? -EINVAL : 0;
	if (t->op < MOOB_OP_EQ || t->op > MOOB_OP_PREFIX)
		return -EINVAL;
	switch (t->type) {
	case MOOB_T_STRING:
		if (t->len > MOOB_QUERY_VALUE_MAX || !moob_utf8_valid(t->value, t->len))
			return -EINVAL;
		return 0;
	case MOOB_T_INT64:
	case MOOB_T_TIME:
	case MOOB_T_DOUBLE:
		if (t->len != 8 || t->op == MOOB_OP_PREFIX)
			return -EINVAL;
		if (t->type == MOOB_T_DOUBLE) {
			u8 v[9] = { MOOB_T_DOUBLE };

			memcpy(v + 1, t->value, 8);
			if (moob_attr_validate(v, 9) != MOOB_ATTR_OK)
				return -EINVAL;
		}
		return 0;
	case MOOB_T_BOOL:
		if (t->len != 1 || t->value[0] > 1 || t->op == MOOB_OP_PREFIX)
			return -EINVAL;
		return 0;
	default:
		return -EINVAL;	/* raw values are not indexed and cannot be queried */
	}
}

static bool entry_matches(const struct moobl_ix_entry *e, const struct moob_query_term *t)
{
	int c;

	if (t->op == MOOB_OP_EXISTS)
		return true;
	if (e->type != t->type)
		return false;
	if (t->op == MOOB_OP_PREFIX)
		return e->len >= t->len && !memcmp(e->value, t->value, t->len);
	c = value_cmp(e->type, e->value, e->len, t->type, t->value, t->len);
	switch (t->op) {
	case MOOB_OP_EQ: return c == 0;
	case MOOB_OP_LT: return c < 0;
	case MOOB_OP_LE: return c <= 0;
	case MOOB_OP_GT: return c > 0;
	case MOOB_OP_GE: return c >= 0;
	default: return false;
	}
}

static bool inode_matches_rest(struct moobl_ix_inode *rec, const struct moob_query_term *terms,
			       u32 nterms, struct moobl_ix_name *const *tn)
{
	u32 i;

	for (i = 1; i < nterms; i++) {
		struct moobl_ix_entry *e = tn ? entry_find_node(rec, tn[i]) :
					   entry_find(rec, terms[i].name);

		if (!e) {
			if (!(terms[i].flags & MOOB_TERM_MISSING_OK))
				return false;
			continue;
		}
		if (!entry_matches(e, &terms[i]))
			return false;
	}
	return true;
}

/* Ordered scans walk the order attribute: every term is tested on the inode. */
static bool inode_matches_all(struct moobl_ix_inode *rec, const struct moob_query_term *terms,
			      u32 nterms, struct moobl_ix_name *const *tn)
{
	u32 i;

	for (i = 0; i < nterms; i++) {
		struct moobl_ix_entry *e = tn ? entry_find_node(rec, tn[i]) :
					   entry_find(rec, terms[i].name);

		if (!e) {
			if (!(terms[i].flags & MOOB_TERM_MISSING_OK))
				return false;
			continue;
		}
		if (!entry_matches(e, &terms[i]))
			return false;
	}
	return true;
}

/*
 * The name of rec, relative to the mount root: from the dentry cache when the inode is in
 * memory, else the name recorded at the scan. NULL when neither is known. *held and *held_inode
 * get references to drop once the index lock is released: dropping the last reference to an
 * unlinked file evicts its inode, which releases the lower inode and its blocks.
 */
/*
 * Whether the names recorded for rec's domain can be trusted. A directory rename leaves the
 * recorded names of everything below it stale; since ADR-0012 that is known per domain, and a
 * domain built after the rename has fresh names again.
 */
static bool paths_fresh(struct moobl_index *ix, const struct moobl_ix_inode *rec)
{
	struct moobl_domain *dom = rec->domain ? xa_load(&ix->domains, (unsigned long)rec->domain)
					       : &ix->outside;

	return dom && !dom->paths_stale && dom->top_gen == ix->top_gen;
}

static const char *result_path(struct moobl_index *ix, struct moobl_ix_inode *rec,
			       char *pathbuf, struct dentry **held, struct inode **held_inode)
{
	struct inode *upper;

	lockdep_assert_held(&ix->lock);
	*held = NULL;
	*held_inode = NULL;
	/*
	 * In a domain, the recorded name first, when the domain has had no directory renamed
	 * since it was built: a file in a domain has one name (target_ok() leaves linked files
	 * out), and every write path that names or renames it updates the record under the index
	 * lock (moobl_index_renamed() before the VFS moves the dentry). The inode cache, a lookup
	 * by number for every result since ADR-0038, cost about 75 ns a result (issue #68,
	 * journal 0313); it is now asked only when the recorded names may be stale, and outside
	 * the domains, where of two hard links the one in memory is named (step dcname).
	 */
	if (rec->domain && rec->path && paths_fresh(ix, rec))
		return rec->path;
	/* may sleep on an inode being freed or made; neither path takes the index lock */
	upper = moobl_find_cached_inode(ix->sb, rec->ino, rec->gen);
	*held_inode = upper;
	if (upper) {
		struct dentry *alias = d_find_alias(upper);

		if (alias) {
			char *p = dentry_path_raw(alias, pathbuf, PAGE_SIZE);

			*held = alias;
			if (!IS_ERR(p))
				return *p == '/' ? p + 1 : p;
		}
	}
	/* not in memory: the recorded name, if its domain's names are fresh */
	if (rec->path && paths_fresh(ix, rec))
		return rec->path;
	return NULL;
}

/*
 * Candidates are gathered under the index lock in bounded chunks, then checked
 * against the caller's own credentials with the lock released: the recorded
 * path is resolved through the VFS (search permission on every directory,
 * read permission on the file), the resolved object must belong to this mount
 * and carry the indexed inode number. Entries the caller may not reach are
 * omitted silently and do not count toward limit or truncated, so neither
 * existence nor count leaks. Operational failures (ENOMEM, EFAULT) are
 * returned, never turned into an empty answer. The scan resumes after each
 * chunk from the last (type, value, ino) key, which stays meaningful even if
 * the tree changed meanwhile, so the number of examined candidates is not
 * bounded by the result limit.
 */
#define MOOBL_QUERY_CHUNK 256U

/*
 * A chunk's walk checks every MOOBL_QUERY_YIELD_EVERY entries visited whether a writer waits
 * for the index lock or the CPU is wanted, and ends the chunk there if so (ADR-0048). A
 * rw_semaphore makes a writer wait for the readers holding it, and a chunk is bounded in
 * candidates, not in entries visited, with a path built for each candidate under the lock.
 * btrfs ends its read sections of commit_root_sem the same way (load_extent_tree_free()).
 * The chunk resumes from the key of the last entry it handled, so it yields only after
 * handling one: the scan moves forward whatever the writers do.
 */
#define MOOBL_QUERY_YIELD_EVERY 64U

static bool query_should_yield(struct moobl_index *ix, u32 visited)
{
	return visited % MOOBL_QUERY_YIELD_EVERY == 0 &&
	       (need_resched() || rwsem_is_contended(&ix->lock));
}

struct moobl_candidate {
	u64 ino;
	u32 gen;	/* the record's lower i_generation: the proof's identity, with ino */
	char *path;	/* mount-relative, or NULL when unknown */
	struct dentry *held;	/* dropped after the index lock, see result_path() */
	struct inode *held_inode;	/* likewise */
	u8 type;	/* scan key of the entry that produced it (QUERY2 cursors) */
	u16 len;
	u8 *value;
	bool ok;	/* a result: the caller may read it, or no check is asked */
	bool path_heap;	/* path, value, vals: kmalloc'ed, not taken from the chunk's arena */
	bool value_heap;
	bool vals_heap;
	u8 *vals;	/* QUERY3: one moob_value_head and payload per projected name, packed */
	u32 vlen;
	bool vpartial;	/* the record may lack attributes of its file (rec_whole) */
	u8 vdenied;	/* bit j: the per-result check refused proj[j] (labelling LSM) */
};

/*
 * The names and keys of a chunk's candidates, copied out of the index under its lock, live
 * only until the chunk's results are copied. They were one accounted kmalloc each (journal
 * 0180), about 250 ns a result in all (issue #68, journal 0313); they now come from one
 * accounted buffer per query, reused by every chunk, and only what does not fit is
 * kmalloc'ed.
 */
struct moobl_arena {
	char *buf;
	size_t size, used;
};

/* Average bytes a candidate takes in the arena: a path of a few names and a short key. */
#define MOOBL_ARENA_PER_CAND 128U

static void *arena_alloc(struct moobl_arena *a, size_t n, bool *heap)
{
	size_t need = ALIGN(n, sizeof(long));

	if (a->buf && a->size - a->used >= need) {
		void *p = a->buf + a->used;

		a->used += need;
		*heap = false;
		return p;
	}
	*heap = true;
	return kmalloc(n, GFP_KERNEL_ACCOUNT);
}

/* Frees what a candidate took outside the arena; the arena itself is reset per chunk. */
static void cand_free(struct moobl_candidate *c)
{
	if (c->path_heap)
		kfree(c->path);
	if (c->value_heap)
		kfree(c->value);
	if (c->vals_heap)
		kfree(c->vals);
	c->path = NULL;
	c->value = NULL;
	c->vals = NULL;
	c->path_heap = false;
	c->value_heap = false;
	c->vals_heap = false;
}

struct moobl_resume {
	u64 pdomain;		/* partition being scanned */
	bool phetero;
	bool valid;		/* the entry key below is set */
	u8 type;
	u16 len;
	u64 ino;
	int lead;		/* equality plan: index into leap_idx of the scanned run; -1: unset */
	u8 value[MOOB_QUERY_VALUE_MAX];
};

/*
 * Errors met while checking a candidate (ADR-0065 §2): a denial, or a sign that the recorded
 * path no longer reaches the file as it did (renamed, unlinked, replaced by a symbolic link
 * under LOOKUP_NO_SYMLINKS, covered by a mount under LOOKUP_NO_XDEV, longer than a walk takes),
 * leaves the candidate out, as POSIX nftw() and XFS bulkstat skip a denied or vanished entry.
 * Every other error is operational and goes back to caller_may_read()'s caller, which decides
 * whether it may be reported (query_check_error()).
 */
static bool check_err_omits(int err)
{
	switch (err) {
	case -EACCES:
	case -EPERM:
	case -ENOENT:
	case -ENOTDIR:
	case -ESTALE:
	case -ELOOP:
	case -EXDEV:
	case -ENAMETOOLONG:
		return true;
	}
	return false;
}

/*
 * The walk runs in the caller's mount namespace and can wait for as long as something the
 * caller controls decides: a FUSE filesystem mounted over a directory of the domain whose
 * daemon never answers (request_wait_answer, fs/fuse/dev.c, cannot be interrupted once the
 * request is read). So it runs with query_sem released (query_run, journal 0116), and it does
 * not leave this mount nor follow symbolic links: a result is on this mount under its
 * recorded name, and anything else would be refused below anyway.
 */
/*
 * Whether the caller may list every directory strictly between the queried directory top and
 * the result d: the lookup below asks search of each, and a search-only directory (0711) keeps
 * its names from those who cannot read it (journal 0215, ADR-0025). A result moved out from
 * under top meanwhile is refused. 1 = yes, 0 = no, or an operational error (check_err_omits).
 */
static int caller_may_list_above(struct dentry *top, struct dentry *d)
{
	struct dentry *p = dget_parent(d), *q;
	unsigned int i;
	int err, ok = 1;

	for (i = 0; p != top; i++) {
		if (IS_ROOT(p) || i >= MOOBL_MAX_DEPTH) {
			ok = 0;
			break;
		}
		err = inode_permission(&nop_mnt_idmap, d_inode(p), MAY_READ);
		if (err) {
			ok = check_err_omits(err) ? 0 : err;
			break;
		}
		q = dget_parent(p);
		dput(p);
		p = q;
	}
	dput(p);
	return ok;
}

/*
 * 1 = readable, 0 = inaccessible/stale, < 0 = an operational error (ENOMEM, EIO, ...) met at
 * *stage, for query_check_error() to decide. The directories checked must be the ones the
 * recorded path went through: a rename between the lookup and the walk above would check
 * another chain. A positive answer therefore holds only if no rename happened meanwhile
 * (rename_lock, as where_is() and path lookup use it); otherwise it is decided again, and left
 * out after a few tries, as a stale result is.
 */
/*
 * Whether the caller may read the attribute name of the file at d, as getxattr(2) would decide:
 * an inode-labelling LSM may allow reading a file's contents and refuse its attributes (SELinux
 * "getattr"), so the read check above does not answer it (stage-3 review #2 C1, journal 0312).
 * vfs_getxattr() runs the same checks as the system call, on the layer and, through the
 * layer's handler, on the lower; it authorizes (xattr_permission(), the LSM hook) before it
 * reads anything, so an error after a denial cannot reach here. 1 yes, 0 no, or an operational
 * error.
 */
static int caller_may_getxattr(struct dentry *d, const char *name)
{
	char full[XATTR_NAME_MAX + 1];
	ssize_t n;

	if (snprintf(full, sizeof(full), MOOB_ATTR_PREFIX "%s", name) >= (int)sizeof(full))
		return 0;
	n = vfs_getxattr(&nop_mnt_idmap, d, full, NULL, 0);
	if (n >= 0 || n == -ENODATA)
		return 1;
	return check_err_omits(n) ? 0 : n;
}

/* Every attribute the query reads of the file at d: its terms and the order (may be NULL). */
static int caller_may_get_terms(struct dentry *d, const struct moob_query_term *terms,
				u32 nterms, const char *order)
{
	int ok = 1;
	u32 i;

	for (i = 0; i < nterms && ok == 1; i++)
		ok = caller_may_getxattr(d, terms[i].name);
	if (ok == 1 && order)
		ok = caller_may_getxattr(d, order);
	return ok;
}

/* The projected names of a QUERY3 the caller may not read: bit j of *denied for proj[j]. */
static int caller_may_get_proj(struct dentry *d, const char (*proj)[MOOB_QUERY_NAME_MAX + 1],
			       u32 nproj, u8 *denied)
{
	int ok;
	u32 j;

	*denied = 0;
	for (j = 0; j < nproj; j++) {
		ok = caller_may_getxattr(d, proj[j]);
		if (ok < 0)
			return ok;
		if (!ok)
			*denied |= (u8)BIT(j);
	}
	return 1;
}

/*
 * terms, nterms and order: the attributes to authorize as getxattr would; NULL terms: none.
 * With terms, each of the nproj projected names is authorized too; one the caller may not read
 * sets its bit in *denied (its value is returned absent), and does not refuse the result.
 * Without perms (a scoped query on a homogeneous domain, spec-query-v2 §4.7), only the proof
 * that path, walked down from the descriptor at one moment, reaches the inode (ino, gen): no
 * read, listing or attribute check (terms must then be NULL). The generation is the lower
 * inode's, as in the record: a number freed and reused by another file is not that file
 * (review of E14, F1); a generation changed since (FS_IOC_SETVERSION) costs completeness only.
 */
static int caller_may_read(struct file *file, struct super_block *sb, const char *path, u64 ino,
			   u32 gen, bool perms, const struct moob_query_term *terms, u32 nterms,
			   const char *order, const char (*proj)[MOOB_QUERY_NAME_MAX + 1], u32 nproj,
			   u8 *denied, enum moobl_check_stage *stage)
{
	struct path p;
	unsigned int seq, tries;
	int err, ok = 0;

	lockdep_assert_not_held(&IX(sb)->query_sem);
	if (!path || !*path)
		return false;
	for (tries = 0; tries < 4; tries++) {
		seq = read_seqbegin(&rename_lock);
		*stage = MOOBL_CHECK_LOOKUP;
		err = vfs_path_lookup(file->f_path.dentry, file->f_path.mnt, path,
				      LOOKUP_NO_XDEV | LOOKUP_NO_SYMLINKS, &p);
		if (err) {
			ok = check_err_omits(err) ? 0 : err;
			goto decided;
		}
		ok = 0;
		if (p.mnt == file->f_path.mnt && p.dentry->d_sb == sb && d_inode(p.dentry) &&
		    d_inode(p.dentry)->i_ino == ino &&
		    READ_ONCE(moobl_lower_inode(d_inode(p.dentry))->i_generation) == gen) {
			ok = 1;
			if (perms) {
				*stage = MOOBL_CHECK_PERMISSION;
				err = inode_permission(&nop_mnt_idmap, d_inode(p.dentry), MAY_READ);
				ok = !err ? 1 : check_err_omits(err) ? 0 : err;
			}
			if (ok == 1 && perms) {
				*stage = MOOBL_CHECK_LIST;
				ok = caller_may_list_above(file->f_path.dentry, p.dentry);
			}
			if (ok == 1 && terms) {
				*stage = MOOBL_CHECK_GETXATTR;
				ok = caller_may_get_terms(p.dentry, terms, nterms, order);
			}
			if (ok == 1 && terms)
				ok = caller_may_get_proj(p.dentry, proj, nproj, denied);
		}
		path_put(&p);
decided:
		/*
		 * A positive answer, and an error that may be reported, hold only for the chain the
		 * lookup went through; ENOMEM and EINTR refuse the call whatever the chain.
		 */
		if (!ok || ok == -ENOMEM || ok == -EINTR || !read_seqretry(&rename_lock, seq))
			return ok;
		cond_resched();
	}
	return 0;
}

/* First entry strictly after the resume key, or the first entry when no key. */
static struct rb_node *first_after(struct moobl_ix_name *nm, const struct moobl_resume *r)
{
	struct rb_node *n = nm->entries.rb_node, *best = NULL;

	if (!r->valid)
		return rb_first(&nm->entries);
	while (n) {
		struct moobl_ix_entry *e = rb_entry(n, struct moobl_ix_entry, node);

		if (entry_cmp(e, r->type, r->value, r->len, r->ino) > 0) {
			best = n;
			n = n->rb_left;
		} else {
			n = n->rb_right;
		}
	}
	return best;
}

/* Last entry strictly before the resume key (descending scans). */
static struct rb_node *last_before(struct moobl_ix_name *nm, const struct moobl_resume *r)
{
	struct rb_node *n = nm->entries.rb_node, *best = NULL;

	while (n) {
		struct moobl_ix_entry *e = rb_entry(n, struct moobl_ix_entry, node);

		if (entry_cmp(e, r->type, r->value, r->len, r->ino) < 0) {
			best = n;
			n = n->rb_right;
		} else {
			n = n->rb_left;
		}
	}
	return best;
}

/* Ordered scans: the first (ascending) or last (descending) entry of the order type. */
static struct rb_node *seek_type(struct moobl_ix_name *nm, u8 type, bool desc)
{
	struct rb_node *n = nm->entries.rb_node, *best = NULL;

	while (n) {
		struct moobl_ix_entry *e = rb_entry(n, struct moobl_ix_entry, node);
		bool go_left = desc ? e->type > type : e->type >= type;

		if (go_left) {
			if (!desc)
				best = n;
			n = n->rb_left;
		} else {
			if (desc)
				best = n;
			n = n->rb_right;
		}
	}
	return best;
}

/*
 * Where the scan of the first term starts and where it can stop. Entries are ordered by
 * (type, value, ino), so every op except EXISTS matches a contiguous run: EQ, GE, GT and
 * PREFIX start at the first entry whose (type, value) is not below the term; LT and LE start
 * at the first entry of the term's type. EXISTS keeps the full scan.
 */
static struct rb_node *seek_first(struct moobl_ix_name *nm, const struct moob_query_term *t)
{
	struct rb_node *n = nm->entries.rb_node, *best = NULL;

	if (t->op == MOOB_OP_EXISTS)
		return rb_first(&nm->entries);
	while (n) {
		struct moobl_ix_entry *e = rb_entry(n, struct moobl_ix_entry, node);
		int c;

		if (t->op == MOOB_OP_LT || t->op == MOOB_OP_LE)
			c = e->type < t->type ? -1 : 0;
		else
			c = value_cmp(e->type, e->value, e->len, t->type, t->value, t->len);
		if (c >= 0) {
			best = n;
			n = n->rb_left;
		} else {
			n = n->rb_right;
		}
	}
	return best;
}

/* True when no entry at or after e (in tree order) can match the term. */
static bool past_end(const struct moobl_ix_entry *e, const struct moob_query_term *t)
{
	int c;

	if (t->op == MOOB_OP_EXISTS)
		return false;
	if (e->type != t->type)
		return e->type > t->type;
	c = value_cmp(e->type, e->value, e->len, t->type, t->value, t->len);
	switch (t->op) {
	case MOOB_OP_EQ:
	case MOOB_OP_LE:
		return c > 0;
	case MOOB_OP_LT:
		return c >= 0;
	case MOOB_OP_PREFIX:
		/* strings with a given prefix form one run starting at the prefix itself */
		return c > 0 && !(e->len >= t->len && !memcmp(e->value, t->value, t->len));
	default:
		return false;
	}
}

/* What a query scans and how its results are authorized and named. */
struct moobl_qscope {
	bool all;		/* v1: every partition of terms[0].name */
	u64 domain;		/* QUERY2: the domain's homogeneous partition */
	bool check;		/* authorize each result with the caller's credentials */
	bool xattrs;		/* with check: also each attribute asked, as getxattr would */
	unsigned int strip;	/* leading path components dropped from mount-relative paths */
	const char *scan;	/* attribute tree walked: order_by, or terms[0].name */
	bool ordered;		/* walk the order_type run of scan; test every term */
	bool desc;
	u8 otype;
	bool leap;		/* intersect the equality terms below by leapfrog (spec §4.4) */
	u8 nleap;
	u8 leap_idx[MOOB_QUERY_MAX_TERMS];	/* equality terms; the first one leads */
	const char *prefix;	/* QUERY2: the descriptor's mount-relative path (domain or scope) */
	size_t plen;		/* its length; 0 when there is no domain (v1) */
	bool scoped;		/* MOOB_QUERY2_F_SCOPED: every result proven by a lookup (§4.7) */
	struct dentry *ddir;	/* QUERY2: the domain directory, to pin its domain again */
	u32 nproj;		/* QUERY3: names whose values go with each result; 0 otherwise */
	const char (*proj)[MOOB_QUERY_NAME_MAX + 1];
};

/*
 * An operational error met while checking a candidate (ADR-0065, option E). ENOMEM and EINTR
 * refuse the call, as they always have (journal 0178; spec-query-v2, "First query"). Any other
 * error refuses the call only where the caller is already entitled to the file without the
 * failing step: a scoped query on a homogeneous domain (no per-result permissions: whoever
 * traverses the domain directory may read the file and list the way to it, spec-query-v2
 * §4.7), or an error from getxattr, which runs after the read and listing checks passed and
 * after its own authorization. Elsewhere the right is not known, and refusing would tell the
 * caller that a file matching its terms exists: the candidate is left out, as a denied one is
 * (fail closed, as plocate hides a path on any failing access()). The tracepoint, readable by
 * root only, makes either visible to the administrator; nothing is printed, since a log line
 * timed with the query would be the same signal where dmesg is readable by all.
 */
static int query_check_error(struct super_block *sb, const struct moobl_qscope *sc, int err,
			     enum moobl_check_stage stage)
{
	bool entitled = !sc->check || stage == MOOBL_CHECK_GETXATTR;

	if (err == -ENOMEM || err == -EINTR)
		return err;
	trace_moobfs_query_check_error(sb->s_dev, sc->all ? 0 : sc->domain, err, stage, entitled);
	return entitled ? err : 0;
}

/* Path relative to the scope: the mount-relative path without its first `strip` names. */
static const char *scope_path(const char *path, unsigned int strip)
{
	while (strip--) {
		path = strchr(path, '/');
		if (!path)
			return NULL;
		path++;
	}
	return *path ? path : NULL;
}

/*
 * QUERY3: the values of the projected names for rec, copied out of the index under its lock as
 * the result's name is, packed as the caller receives them (docs/spec-query-v2.md §4.6). A name
 * the record has no typed entry for is absent: not carried, raw or invalid. The same entries
 * the terms were tested on, so a result and its values agree.
 */
static int cand_values(struct moobl_index *ix, struct moobl_ix_inode *rec,
		       const struct moobl_qscope *sc, struct moobl_candidate *c,
		       struct moobl_arena *arena)
{
	struct moobl_ix_entry *e[MOOB_PROJ_MAX];
	struct moob_value_head h = { 0 };
	size_t len = 0;
	u8 *p;
	u32 j;

	lockdep_assert_held(&ix->lock);
	for (j = 0; j < sc->nproj; j++) {
		e[j] = entry_find(rec, sc->proj[j]);
		len += sizeof(h) + (e[j] ? e[j]->len : 0);
	}
	p = arena_alloc(arena, len, &c->vals_heap);
	if (!p)
		return -ENOMEM;
	c->vals = p;
	c->vlen = (u32)len;
	c->vpartial = !rec_whole(ix, rec);
	for (j = 0; j < sc->nproj; j++) {
		h.type = e[j] ? e[j]->type : MOOB_VALUE_ABSENT;
		h.len = e[j] ? e[j]->len : 0;
		memcpy(p, &h, sizeof(h));
		p += sizeof(h);
		if (e[j]) {
			memcpy(p, e[j]->value, e[j]->len);
			p += e[j]->len;
		}
	}
	return 0;
}

/*
 * Records the inode of e as a candidate; with want_key, also e's scan key for the cursor.
 * Returns 1, with nothing to release, when a scoped query leaves the inode out at once.
 */
static int add_candidate(struct moobl_index *ix, struct moobl_ix_entry *e,
			 const struct moobl_qscope *sc, struct moobl_candidate *c, char *pathbuf,
			 struct moobl_arena *arena, bool want_key)
{
	const char *path;
	int err = 0;

	lockdep_assert_held(&ix->lock);
	path = result_path(ix, e->owner, pathbuf, &c->held, &c->held_inode);
	c->ino = e->owner->ino;
	c->gen = e->owner->gen;
	c->path = NULL;
	c->value = NULL;
	c->vals = NULL;
	c->vlen = 0;
	c->vpartial = false;
	c->vdenied = 0;
	if (!path && sc->scoped && !c->held && !c->held_inode)
		return 1;	/* a name not known is not given in a scoped answer (§4.7) */
	if (path) {
		const char *rel;

		/*
		 * A name outside the queried domain is the old name of a file whose rename has
		 * passed its hook but whose dentry the VFS has not moved yet; it belongs to another
		 * domain and is not given (stage-3 review #1 R7, journal 0312).
		 */
		if (sc->plen && (strncmp(path, sc->prefix, sc->plen) || path[sc->plen] != '/'))
			path = "";
		rel = scope_path(path, sc->strip);
		/*
		 * Scoped (spec-query-v2 §4.7, ADR-0054 section 4): a name that is not below the
		 * scope's is a pre-filter's refusal; it costs completeness only, since what passes is
		 * proven by a lookup from the scope with the index lock released. A candidate that
		 * holds nothing to release is not kept, so that it takes no room in the chunk.
		 */
		if (!rel && sc->scoped && !c->held && !c->held_inode)
			return 1;

		/* the whole name: the permission check resolves it; only the reply is cut */
		if (rel) {
			size_t len = strlen(rel) + 1;

			c->path = arena_alloc(arena, len, &c->path_heap);
			if (c->path)
				memcpy(c->path, rel, len);
			else
				err = -ENOMEM;
		}
	}
	if (want_key) {
		c->type = e->type;
		c->len = e->len;
		c->value = arena_alloc(arena, max_t(u16, e->len, 1), &c->value_heap);
		if (c->value)
			memcpy(c->value, e->value, e->len);
		else
			err = -ENOMEM;
	}
	if (sc->nproj && cand_values(ix, e->owner, sc, c, arena))
		err = -ENOMEM;
	return err;
}

/* First entry of the equality run of t whose inode is >= ino, or NULL past the run. */
static struct moobl_ix_entry *seek_eq(struct moobl_ix_name *nm, const struct moob_query_term *t,
				      u64 ino)
{
	struct rb_node *n = nm->entries.rb_node;
	struct moobl_ix_entry *best = NULL;

	while (n) {
		struct moobl_ix_entry *e = rb_entry(n, struct moobl_ix_entry, node);

		if (entry_cmp(e, t->type, t->value, t->len, ino) >= 0) {
			best = e;
			n = n->rb_left;
		} else {
			n = n->rb_right;
		}
	}
	if (!best || best->type != t->type ||
	    value_cmp(best->type, best->value, best->len, t->type, t->value, t->len))
		return NULL;
	return best;
}

/* True while e is still inside the equality run of t. */
static bool in_eq_run(const struct moobl_ix_entry *e, const struct moob_query_term *t)
{
	return e->type == t->type &&
	       !value_cmp(e->type, e->value, e->len, t->type, t->value, t->len);
}

/*
 * Equality plan (docs/spec-query-v2.md §4.4, revised by journal 0044): inside one value, the
 * entries of an equality term are ordered by inode. Once per call, the runs of all equality
 * terms are walked in lockstep from the resume inode until the first one ends: that one is
 * the shortest, at a cost proportional to it. Then that run alone is scanned and every term is
 * tested on each inode. Results come in inode order whichever run leads, so a call resumes
 * after the last inode only. The first implementation (journal 0037) was a leapfrog with one
 * tree seek per step; on the benchmark host it was 2.7 to 3.6 times slower than scanning a
 * short run, and only faster when the first term's run was long. Called with the index lock
 * held for reading.
 */
static int leap_collect(struct moobl_index *ix, const struct moobl_qscope *sc,
			const struct moob_query_term *terms, u32 nterms,
			struct moobl_resume *resume, struct moobl_candidate *cand, u32 *ncand,
			u32 cap, char *pathbuf, struct moobl_arena *arena, bool want_key,
			bool *more, bool *yielded)
{
	struct moobl_ix_name *nm[MOOB_QUERY_MAX_TERMS];
	struct moobl_ix_name *tn[MOOB_QUERY_MAX_TERMS];
	struct rb_node *it[MOOB_QUERY_MAX_TERMS];
	const struct moob_query_term *lt;
	struct moobl_ix_entry *e;
	u64 x = 0;
	u32 k, visited = 0;

	lockdep_assert_held(&ix->lock);
	for (k = 0; k < nterms; k++)
		tn[k] = name_find(ix, terms[k].name, sc->domain, false);

	if (resume->valid) {
		if (resume->ino == U64_MAX)
			return 0;
		x = resume->ino + 1;
	}
	for (k = 0; k < sc->nleap; k++) {
		nm[k] = name_find(ix, terms[sc->leap_idx[k]].name, sc->domain, false);
		if (!nm[k])
			return 0;
	}
	if (resume->lead < 0) {
		for (k = 0; k < sc->nleap; k++) {
			e = seek_eq(nm[k], &terms[sc->leap_idx[k]], x);
			if (!e)
				return 0;	/* an empty run: the intersection is empty */
			it[k] = &e->node;
		}
		while (resume->lead < 0) {
			for (k = 0; k < sc->nleap; k++) {
				struct rb_node *n = rb_next(it[k]);

				if (!n || !in_eq_run(rb_entry(n, struct moobl_ix_entry, node),
						     &terms[sc->leap_idx[k]])) {
					resume->lead = (int)k;	/* the first run to end */
					break;
				}
				it[k] = n;
			}
			/*
			 * The lockstep walk holds the lock too, for as long as the shortest run
			 * (journal 0323, R1). When a writer waits, the first run leads: any run gives
			 * the same answer, and the chunk ends with the lead chosen, so the next chunk
			 * starts the scan and the query still moves forward (ADR-0048 decision 2).
			 */
			if (resume->lead < 0 && query_should_yield(ix, ++visited)) {
				resume->lead = 0;
				*more = true;
				*yielded = true;
				return 0;
			}
		}
	}
	lt = &terms[sc->leap_idx[resume->lead]];
	for (e = seek_eq(nm[resume->lead], lt, x); e;) {
		struct rb_node *n;

		resume->valid = true;
		resume->type = e->type;
		resume->len = e->len;
		resume->ino = e->owner->ino;
		memcpy(resume->value, e->value, e->len);
		if (inode_matches_all(e->owner, terms, nterms, tn)) {
			int err = add_candidate(ix, e, sc, &cand[*ncand], pathbuf, arena, want_key);

			if (err <= 0)
				(*ncand)++;
			if (err < 0)
				return err;
			if (*ncand == cap) {
				*more = true;
				return 0;
			}
		}
		/* e is handled and is the resume key: the chunk may end here (ADR-0048) */
		if (query_should_yield(ix, ++visited)) {
			*more = true;
			*yielded = true;
			return 0;
		}
		n = rb_next(&e->node);
		e = n ? rb_entry(n, struct moobl_ix_entry, node) : NULL;
		if (e && !in_eq_run(e, lt))
			e = NULL;
	}
	return 0;
}

/* Fills one result record from a candidate; last gets its scan key (cursor). */
static void put_result(struct moob_query_result *one, const struct moobl_candidate *c,
		       struct moobl_resume *last)
{
	memset(one, 0, sizeof(*one));
	one->ino = c->ino;
	if (c->path) {
		size_t len = strlen(c->path);

		if (len >= MOOB_QUERY_PATH_MAX) {
			one->flags = MOOB_RES_PATH_TRUNCATED;
			len = MOOB_QUERY_PATH_MAX - 1;
		}
		one->path_len = (u32)len;
		memcpy(one->path, c->path, len);	/* the record is zeroed: NUL follows */
	} else {
		one->flags = MOOB_RES_PATH_UNKNOWN;
	}
	if (last) {
		last->valid = true;
		last->type = c->type;
		last->len = c->len;
		last->ino = c->ino;
		memcpy(last->value, c->value, c->len);
	}
}

/* QUERY3 output, gathered in kernel memory like the results (results_to_user). */
struct moobl_vout {
	struct moob_query3_result *res;	/* base.limit records */
	u8 *buf;			/* the values, copied to the caller's values buffer */
	u32 size;			/* its capacity: the caller's values_size */
	u32 used;
	u32 nproj;
	struct moob_query_result one;	/* put_result()'s record, rewritten as version 3 */
};

/* Bytes c's values take as returned; with out, writes them, a refused name as absent. */
static u32 vals_emit(const struct moobl_candidate *c, u32 nproj, u8 *out)
{
	const u8 *p = c->vals;
	struct moob_value_head h;
	u32 j, n = 0;

	/* a candidate of a QUERY3 has its values (cand_values() failing fails the query) */
	if (WARN_ON_ONCE(!p))
		return 0;
	for (j = 0; j < nproj; j++) {
		memcpy(&h, p, sizeof(h));
		p += sizeof(h);
		if (c->vdenied & BIT(j)) {
			p += h.len;
			h.type = MOOB_VALUE_ABSENT;
			h.len = 0;
		}
		if (out) {
			memcpy(out + n, &h, sizeof(h));
			memcpy(out + n + sizeof(h), p, h.len);
		}
		n += (u32)sizeof(h) + h.len;
		p += h.len;
	}
	return n;
}

/* Fills result idx of a QUERY3 and appends its values; the caller checked that they fit. */
static void put_result3(struct moobl_vout *vo, u32 idx, const struct moobl_candidate *c,
			struct moobl_resume *last)
{
	struct moob_query3_result *r = &vo->res[idx];

	put_result(&vo->one, c, last);
	r->ino = vo->one.ino;
	r->flags = vo->one.flags;
	if (c->vpartial || c->vdenied)
		r->flags |= MOOB_RES_VALUES_INCOMPLETE;
	r->path_len = vo->one.path_len;
	memcpy(r->path, vo->one.path, sizeof(r->path));
	r->values_off = vo->used;
	r->values_len = vals_emit(c, vo->nproj, vo->buf + vo->used);
	vo->used += r->values_len;
}

/*
 * Results reach the caller only here, once ix->query_sem is released. A copy to user space can
 * wait on a page fault for as long as whoever backs that memory decides, and a query must not
 * hold up the queries of every other user of the mount meanwhile: a writer of query_sem (a
 * rebuild, a release over the budget) would wait for it, and new readers behind the writer
 * (journal 0105). btrfs's search ioctl avoids faulting under its locks for a related reason
 * (commit a48b73eca4ce).
 */
static int results_to_user(struct moobl_index *ix, u64 uptr, const struct moob_query_result *k,
			   u32 n)
{
	lockdep_assert_not_held(&ix->query_sem);
	if (n && copy_to_user(u64_to_user_ptr(uptr), k, (size_t)n * sizeof(*k)))
		return -EFAULT;
	return 0;
}

static long query2_pin(struct super_block *sb, struct dentry *ddir, u64 domain);

/*
 * Takes query_sem for reading again after the per-result checks of a chunk ran without it,
 * and makes sure what the query reads is still there. QUERY2: its domain may have been taken
 * down meanwhile (a rebuild after a directory rename, a release over the budget); it is built
 * and pinned again, and the scan resumes from its key as after any concurrent change. v1
 * reads every partition: if any was taken down, the answer could silently lack it, so the
 * query fails with EAGAIN as when its first pin did not hold (do_query). Returns with
 * query_sem held for reading in every case, as its callers expect.
 */
static long query_repin(struct super_block *sb, struct file *file, const struct moobl_qscope *sc,
			u64 gen)
{
	struct moobl_index *ix = IX(sb);
	struct moobl_domain *dom;
	long err;

	down_read(&ix->query_sem);
	if (sc->all)
		return READ_ONCE(ix->drop_gen) == gen ? 0 : -EAGAIN;
	dom = xa_load(&ix->domains, (unsigned long)sc->domain);
	if (dom && domain_fresh_for(ix, dom, moobl_lower_dentry(sc->ddir)))
		return 0;
	up_read(&ix->query_sem);
	err = query2_pin(sb, sc->ddir, sc->domain);
	if (err)
		down_read(&ix->query_sem);
	return err;
}

/*
 * Runs one query, with query_sem held for reading by the caller. start (may be NULL) resumes
 * strictly after (or, descending, before) a scan key; last (may be NULL) receives the key of
 * the last result returned. With per-result checks, query_sem is released while a chunk is
 * checked and taken again before the next one (query_repin): a check walks paths with the
 * caller's credentials and can wait on anything the caller mounted, and a wait with
 * query_sem held would stop every query of the mount once a writer queues behind it
 * (rwsem_down_read_slowpath), the class of finding F7 (journal 0116).
 * QUERY3 (vo not NULL) writes vo->res instead of kres, and a result whose values do not fit
 * in vo->buf ends the page as the limit does, or gives ERANGE when it would be the first.
 */
static long query_run(struct super_block *sb, struct file *file,
		      const struct moob_query_term *terms, u32 nterms, u32 limit,
		      struct moob_query_result *kres, struct moobl_vout *vo,
		      const struct moobl_qscope *sc, const struct moobl_resume *start,
		      struct moobl_resume *last, u32 *count_out, u32 *truncated_out)
{
	unsigned int nofs;
	struct moobl_index *ix = IX(sb);
	struct moobl_candidate *cand;
	struct moobl_resume *resume;
	struct moobl_arena arena = { 0 };
	char *pathbuf;
	struct moobl_ix_name *tn_buf[MOOB_QUERY_MAX_TERMS];
	struct moobl_ix_name **tn = sc->all ? NULL : tn_buf;
	u32 i, count = 0, truncated = 0, grow = 0;
	/* each candidate resolved from the descriptor with query_sem released (§4.2, §4.7) */
	bool prove = sc->check || sc->scoped;
	bool exhausted = false;
	long err = 0;

	cand = kcalloc(MOOBL_QUERY_CHUNK, sizeof(*cand), GFP_KERNEL_ACCOUNT);
	resume = kzalloc(sizeof(*resume), GFP_KERNEL_ACCOUNT);
	pathbuf = (char *)__get_free_page(GFP_KERNEL_ACCOUNT);
	if (!cand || !resume || !pathbuf) {
		err = -ENOMEM;
		goto out;
	}
	/* sized for the first chunk; without it every copy falls back to kmalloc */
	arena.size = MOOBL_ARENA_PER_CAND *
		     (prove ? MOOBL_QUERY_CHUNK : min_t(u32, MOOBL_QUERY_CHUNK, limit + 1));
	arena.buf = kvmalloc(arena.size, GFP_KERNEL_ACCOUNT);
	if (!arena.buf)
		arena.size = 0;
	if (start)
		*resume = *start;
	resume->lead = -1;
	resume->pdomain = sc->all ? resume->pdomain : sc->domain;
	if (last)
		last->valid = false;
	while (!exhausted && !err) {
		struct moobl_ix_name *nm;
		struct moobl_ix_entry *seen = NULL;
		struct rb_node *n;
		u32 ncand = 0, nres = count, visited = 0;
		bool more = false, yielded = false, hopped = false;
		/*
		 * A chunk needs at most the results still missing plus one (that one only sets
		 * truncated): without per-result checks every candidate is a result, and gathering a
		 * full chunk for a small limit walked far past the answer (journal 0048). With them,
		 * a full chunk was gathered and checked whatever the limit, so an ordered top 20 of a
		 * domain in fallback paid up to 256 checks (journal 0316). The chunk starts at what is
		 * missing and doubles after each chunk whose checks refused a candidate, up to
		 * MOOBL_QUERY_CHUNK, so that a run of refusals still takes few chunks (journal 0319).
		 */
		u32 cap = min_t(u32, MOOBL_QUERY_CHUNK, (limit - count + 1) << grow);

		nofs = ix_read_lock(ix);
		if (sc->leap) {
			err = leap_collect(ix, sc, terms, nterms, resume, cand, &ncand, cap, pathbuf,
					   &arena, last != NULL, &more, &yielded);
			goto chunk_done;
		}
		/*
		 * QUERY2: candidates all sit in the domain's homogeneous partition, so each term's
		 * attribute is one name node and entries are matched by pointer, not by strcmp
		 */
		if (!sc->all)
			for (i = 0; i < nterms; i++)
				tn[i] = name_find(ix, terms[i].name, sc->domain, false);
		nm = sc->all ? name_lower_bound(ix, sc->scan, resume->pdomain, resume->phetero)
			     : name_find(ix, sc->scan, sc->domain, false);
		if (nm && (nm->domain != resume->pdomain || nm->hetero != resume->phetero)) {
			resume->pdomain = nm->domain;	/* the partition we stopped in is gone */
			resume->phetero = nm->hetero;
			resume->valid = false;
		}
		if (!nm)
			n = NULL;
		else if (resume->valid)
			n = sc->desc ? last_before(nm, resume) : first_after(nm, resume);
		else
			n = sc->ordered ? seek_type(nm, sc->otype, sc->desc) : seek_first(nm, &terms[0]);
		while (nm && !err) {
			struct moobl_ix_entry *e;
			bool end, match;

			/*
			 * seen is handled and is the resume key, or a hop to the next partition was
			 * saved in resume: the chunk may end here (ADR-0048; hops: journal 0323, R1)
			 */
			if ((seen || hopped) && query_should_yield(ix, ++visited)) {
				more = true;
				yielded = true;
				break;
			}
			e = n ? rb_entry(n, struct moobl_ix_entry, node) : NULL;
			end = !e || (sc->ordered ? e->type != sc->otype : past_end(e, &terms[0]));
			if (end) {
				struct rb_node *next = sc->all ? rb_next(&nm->node) : NULL;
				struct moobl_ix_name *nx = next ? rb_entry(next, struct moobl_ix_name, node)
								: NULL;

				if (!nx || strcmp(nx->name, sc->scan))
					break;
				nm = nx;	/* v1: next partition of the same name */
				resume->pdomain = nm->domain;
				resume->phetero = nm->hetero;
				resume->valid = false;
				seen = NULL;
				hopped = true;
				n = seek_first(nm, &terms[0]);
				continue;
			}
			seen = e;	/* the resume key is copied from it when the chunk ends */
			n = sc->desc ? rb_prev(n) : rb_next(n);
			if (sc->ordered)
				match = inode_matches_all(e->owner, terms, nterms, tn);
			else
				match = entry_matches(e, &terms[0]) &&
					inode_matches_rest(e->owner, terms, nterms, tn);
			if (!match)
				continue;
			err = add_candidate(ix, e, sc, &cand[ncand], pathbuf, &arena, last != NULL);
			if (err > 0) {
				err = 0;	/* left out of a scoped answer at once */
				continue;
			}
			ncand++;
			if (ncand == cap) {
				more = true;
				break;
			}
		}
		if (seen) {
			resume->valid = true;
			resume->type = seen->type;
			resume->len = seen->len;
			resume->ino = seen->owner->ino;
			memcpy(resume->value, seen->value, seen->len);
		}
chunk_done:
		if (!more)
			exhausted = true;
		ix_read_unlock(ix, nofs);
		if (yielded)
			cond_resched();
		for (i = 0; i < ncand; i++) {
			dput(cand[i].held);
			cand[i].held = NULL;
			iput(cand[i].held_inode);
			cand[i].held_inode = NULL;
			cand[i].ok = !err && !prove;
		}
		if (!err && prove && ncand) {
			/* stable here: a takedown holds query_sem for writing */
			u64 gen = READ_ONCE(ix->drop_gen);
			long rerr;

			up_read(&ix->query_sem);
			for (i = 0; i < ncand && !err; i++) {
				enum moobl_check_stage stage = MOOBL_CHECK_LOOKUP;
				int readable = caller_may_read(file, sb, cand[i].path, cand[i].ino,
							       cand[i].gen, sc->check,
							       sc->xattrs ? terms : NULL, nterms,
							       sc->ordered ? sc->scan : NULL,
							       sc->proj, sc->nproj,
							       &cand[i].vdenied, &stage);

				if (readable < 0)
					readable = query_check_error(sb, sc, readable, stage);
				if (readable < 0)
					err = readable;
				else
					cand[i].ok = readable;
			}
			rerr = query_repin(sb, file, sc, gen);
			if (rerr && !err)
				err = rerr;
		}
		for (i = 0; i < ncand; i++) {
			bool ok = !err && cand[i].ok;

			if (ok && (truncated || count == limit)) {
				truncated = 1;
				exhausted = true;
			} else if (ok && vo &&
				   vo->size - vo->used < vals_emit(&cand[i], vo->nproj, NULL)) {
				if (count) {
					truncated = 1;
					exhausted = true;
				} else {
					err = -ERANGE;
				}
			} else if (ok && vo) {
				put_result3(vo, count, &cand[i], last);
				count++;
			} else if (ok) {
				put_result(&kres[count], &cand[i], last);
				count++;
			}
			cand_free(&cand[i]);
		}
		trace_moobfs_query_chunk(sb->s_dev, sc->all ? 0 : sc->domain, sc->check, cap, ncand,
					 count - nres, yielded);
		if (prove && count - nres < ncand && cap < MOOBL_QUERY_CHUNK)
			grow++;
		arena.used = 0;
	}
	*count_out = count;
	*truncated_out = truncated;
out:
	if (cand)
		for (i = 0; i < MOOBL_QUERY_CHUNK; i++) {
			dput(cand[i].held);
			iput(cand[i].held_inode);
			cand_free(&cand[i]);
		}
	kfree(cand);
	kvfree(arena.buf);
	kfree(resume);
	if (pathbuf)
		free_page((unsigned long)pathbuf);
	return err;
}

static bool lsm_labels(struct super_block *sb);

/* v1: every partition, each result checked; privileged when domains are on (spec §4.5). */
static long do_query(struct super_block *sb, struct file *file, void __user *arg)
{
	struct moobl_index *ix = IX(sb);
	struct moobl_qscope sc = { .all = true, .check = true };
	struct moob_query_result *kres = NULL;
	struct moob_query *q;
	u32 i;
	long err = 0;

	if (!ix->enabled)
		return -EOPNOTSUPP;	/* noindex (ENOSYS until journal 0050) */
	if (ix->domain_depth && !moobl_index_admin())
		return -EPERM;
	/* the request is read and checked before anything is built for it (journal 0105) */
	q = memdup_user(arg, sizeof(*q));
	if (IS_ERR(q))
		return PTR_ERR(q);
	if (q->version != MOOB_UAPI_VERSION || !q->nterms || q->nterms > MOOB_QUERY_MAX_TERMS ||
	    !q->limit || q->limit > MOOB_QUERY_MAX_LIMIT || q->flags || q->reserved[0] ||
	    q->reserved[1]) {
		err = -EINVAL;
		goto out;
	}
	for (i = 0; i < q->nterms && !err; i++)
		err = term_check(&q->terms[i], 0);
	if (err)
		goto out;
	kres = moobl_qbuf_get(file, (size_t)q->limit * sizeof(*kres));
	if (!kres) {
		err = -ENOMEM;
		goto out;
	}
	/* this query reads every partition: all built, and none taken down while it runs */
	for (i = 0;; i++) {
		u64 gen = READ_ONCE(ix->drop_gen);

		err = domain_ensure_all(sb);
		if (err)
			goto out;
		down_read(&ix->query_sem);
		if (READ_ONCE(ix->drop_gen) == gen)
			break;
		up_read(&ix->query_sem);
		if (i == 8) {
			err = -EAGAIN;
			goto out;
		}
	}
	sc.scan = q->terms[0].name;
	sc.xattrs = lsm_labels(sb);
	err = query_run(sb, file, q->terms, q->nterms, q->limit, kres, NULL, &sc, NULL, NULL,
			&q->count, &q->truncated);
	up_read(&ix->query_sem);
	if (!err)
		err = results_to_user(ix, q->results, kres, q->count);
	if (!err && copy_to_user(arg, q, sizeof(*q)))
		err = -EFAULT;
out:
	if (kres)
		moobl_qbuf_put(file, kres);
	kfree(q);
	return err;
}

static bool all_zero(const void *p, size_t n)
{
	const u8 *b = p;

	while (n--)
		if (*b++)
			return false;
	return true;
}

/*
 * QUERY2 cursor (docs/spec-query-v2.md §4.1): the scan key of the last result returned,
 * a hash of the query (domain, fallback state, order and terms; not the limit) and a MAC,
 * both keyed with a per-mount random key, so a cursor from another mount or query, a
 * corrupted one, or one issued before the domain fell back is refused with ESTALE. Values
 * longer than the inline space are recovered from the inode's current entry and must
 * still agree with the stored prefix and length.
 */
#define MOOBL_CURSOR_MAGIC 0xc2
#define MOOBL_CURSOR_INLINE 96

struct moobl_cursor {
	u8 magic;
	u8 type;
	u16 len;
	u8 pad[4];
	u64 ino;
	u64 qhash;
	u8 value[MOOBL_CURSOR_INLINE];
	u64 mac;
} __packed;

struct moobl_qhash_head {
	u64 domain;
	u64 scope_ino;		/* scoped: the scope's lower inode number and generation (§4.7) */
	u32 scope_gen;
	u8 fallback;
	u8 order;
	u8 order_type;
	u8 scoped;
	u32 nterms;
	char order_by[MOOB_QUERY_NAME_MAX + 1];
};

/*
 * scope: the lower inode of a scoped query's descriptor, NULL when not scoped. A cursor from
 * another scope, or from the same request without the flag, does not match: their answers
 * differ by the files below other directories and below mounts (ADR-0054 section 5).
 */
static int query_hash(struct moobl_index *ix, const struct moob_query2 *q, u64 domain,
		      bool fallback, struct inode *scope, u64 *out)
{
	size_t tsz = (size_t)q->nterms * sizeof(q->terms[0]);
	struct moobl_qhash_head *h = kzalloc(sizeof(*h) + tsz, GFP_KERNEL_ACCOUNT);

	if (!h)
		return -ENOMEM;
	h->domain = domain;
	if (scope) {
		h->scoped = 1;
		h->scope_ino = scope->i_ino;
		h->scope_gen = scope->i_generation;
	}
	h->fallback = fallback;
	h->order = q->order;
	h->order_type = q->order_type;
	h->nterms = q->nterms;
	memcpy(h->order_by, q->order_by, sizeof(h->order_by));
	memcpy(h + 1, q->terms, tsz);
	*out = siphash(h, sizeof(*h) + tsz, &ix->cursor_key);
	kfree(h);
	return 0;
}

static void cursor_encode(struct moobl_index *ix, u8 *out, const struct moobl_resume *r,
			  u64 qhash)
{
	struct moobl_cursor c;

	BUILD_BUG_ON(sizeof(c) != MOOB_QUERY2_CURSOR);
	memset(&c, 0, sizeof(c));
	c.magic = MOOBL_CURSOR_MAGIC;
	c.type = r->type;
	c.len = r->len;
	c.ino = r->ino;
	c.qhash = qhash;
	memcpy(c.value, r->value, min_t(u16, r->len, MOOBL_CURSOR_INLINE));
	c.mac = siphash(&c, offsetof(struct moobl_cursor, mac), &ix->cursor_key);
	memcpy(out, &c, sizeof(c));
}

static int cursor_decode(struct moobl_index *ix, const u8 *in, u64 qhash, const char *scan,
			 const struct moobl_qscope *sc, struct moobl_resume *r)
{
	unsigned int nofs;
	struct moobl_cursor c;

	memcpy(&c, in, sizeof(c));
	if (c.magic != MOOBL_CURSOR_MAGIC ||
	    c.mac != siphash(&c, offsetof(struct moobl_cursor, mac), &ix->cursor_key) ||
	    c.qhash != qhash || c.len > MOOB_QUERY_VALUE_MAX ||
	    (sc->ordered && c.type != sc->otype))
		return -ESTALE;
	r->valid = true;
	r->type = c.type;
	r->len = c.len;
	r->ino = c.ino;
	if (sc->leap) {
		r->len = 0;	/* the equality plan resumes after the inode, whichever run leads */
	} else if (c.len <= MOOBL_CURSOR_INLINE) {
		memcpy(r->value, c.value, c.len);
	} else {
		struct moobl_ix_inode *rec;
		struct moobl_ix_entry *e = NULL;
		int err = -ESTALE;

		nofs = ix_read_lock(ix);
		rec = xa_load(&ix->inodes, c.ino);
		if (rec)
			e = entry_find(rec, scan);
		if (e && e->type == c.type && e->len == c.len &&
		    !memcmp(e->value, c.value, MOOBL_CURSOR_INLINE)) {
			memcpy(r->value, e->value, e->len);
			err = 0;
		}
		ix_read_unlock(ix, nofs);
		if (err)
			return err;
	}
	return 0;
}

static int order_check(const struct moob_query2 *q)
{
	size_t n = strnlen(q->order_by, sizeof(q->order_by));

	if (!n)
		return (q->order || q->order_type || !q->nterms) ? -EINVAL : 0;
	if (n == sizeof(q->order_by) || !moob_attr_name_ok(q->order_by, n))
		return -EINVAL;
	if (q->order != MOOB_ORDER_ASC && q->order != MOOB_ORDER_DESC)
		return -EINVAL;
	switch (q->order_type) {
	case MOOB_T_STRING:
	case MOOB_T_INT64:
	case MOOB_T_DOUBLE:
	case MOOB_T_TIME:
		return 0;
	default:
		return -EINVAL;
	}
}

/*
 * The name of lower relative to the lower root, in buf (two pages). The layer's own dentry is
 * moved by the VFS only after the rename hook has raised the generation, so its name may still
 * be the old one after the sample; the lower dentry was moved before.
 */
static char *lower_rel_path(struct super_block *sb, struct dentry *lower, char *buf)
{
	char *root = dentry_path_raw(MOOBL_SB(sb)->lower.dentry, buf + PAGE_SIZE, PAGE_SIZE);
	char *p = dentry_path_raw(lower, buf, PAGE_SIZE);
	size_t n;

	if (IS_ERR(root))
		return root;
	if (IS_ERR(p))
		return p;
	n = strcmp(root, "/") ? strlen(root) : 0;
	if (strncmp(p, root, n) || (p[n] != '/' && p[n]))
		return ERR_PTR(-ESTALE);	/* no longer below the lower root */
	p += n;
	return *p == '/' ? p + 1 : p;
}

/*
 * QUERY2 on a domain directory (docs/spec-query-v2.md §4): the caller must be able to read
 * and traverse the domain directory now; results come from the domain's homogeneous
 * partition without per-result checks, unless a permission change inside the domain made
 * it fall back to them. With order_by the attribute's entries of order_type are walked in
 * the requested direction; a cursor resumes after the last result of a previous call.
 */
/*
 * The first query on a domain builds its part of the index (ADR-0012), and so does the first
 * one after a directory rename made it stale. Returns with ix->query_sem held for reading and
 * the domain built and fresh: it cannot be taken down until the caller releases the semaphore.
 */
static long query2_pin(struct super_block *sb, struct dentry *ddir, u64 domain)
{
	struct moobl_index *ix = IX(sb);
	struct dentry *lower = moobl_lower_dentry(ddir);
	struct moobl_domain *dom;
	char *buf, *p;
	long err = 0;
	int tries;
	u64 gen;

	for (tries = 0; tries < 8; tries++) {
		/* the record is read under query_sem: a removed one is dropped only without it */
		down_read(&ix->query_sem);
		dom = xa_load(&ix->domains, (unsigned long)domain);
		if (dom && domain_fresh_for(ix, dom, lower)) {
			WRITE_ONCE(dom->used_at, jiffies);
			return 0;
		}
		up_read(&ix->query_sem);
		/* a removed directory gets no record: nothing would ever drop it (issue #113) */
		if (d_unlinked(ddir))
			return -ENOENT;
		buf = (char *)__get_free_pages(GFP_KERNEL_ACCOUNT, 1);
		if (!buf)
			return -ENOMEM;
		gen = rename_gen(ix);
		p = lower_rel_path(sb, lower, buf);
		if (IS_ERR(p))
			err = PTR_ERR(p);
		else
			err = domain_ensure(sb, lower, domain, p, gen, true);
		free_pages((unsigned long)buf, 1);
		if (!err && d_unlinked(ddir)) {
			/* removed while it was built: its rmdir may have found no record yet */
			moobl_index_dir_removed(sb, domain);
			err = -ENOENT;
		}
		if (err)
			return err;
	}
	return -EAGAIN;	/* directories kept being renamed in it */
}

/* The directory a QUERY2, QUERY2_BATCH or QUERY3 is issued on, and its domain. */
struct moobl_qtarget {
	u64 domain;
	unsigned int depth;	/* the descriptor's: leading names stripped from mount-relative paths */
	bool below;		/* the descriptor is a directory below the domain directory (§4.7) */
	bool unreported;	/* F_REPORT from a caller that may not list ddir (§4.8) */
	struct dentry *ddir;	/* the domain directory, referenced: the descriptor's, or above it */
};

/*
 * A directory at the domain depth, or below it (a possible scope, §4.7): the domain directory
 * is its ancestor at that depth, found by the walk that finds every domain (where_is()). A
 * directory renamed keeps its depth and its domain (moobl_rename_crosses_domain()), so the
 * scope stays below that domain directory while it exists. No permission is checked here.
 */
static long query2_target(struct super_block *sb, struct file *file, struct moobl_qtarget *qt)
{
	struct moobl_index *ix = IX(sb);
	struct dentry *dom;
	unsigned int k;

	qt->ddir = NULL;
	qt->unreported = false;
	if (!ix->enabled || !ix->domain_depth)
		return -EOPNOTSUPP;	/* noindex (ENOSYS until journal 0050) or domains off */
	if (!d_is_dir(file->f_path.dentry) ||
	    !where_is(file->f_path.dentry, ix->domain_depth, &k, &dom))
		return -ENOTTY;
	if (k < ix->domain_depth || !dom || !d_really_is_positive(dom)) {
		dput(dom);
		return -ENOTTY;
	}
	qt->domain = moobl_lower_inode(d_inode(dom))->i_ino;
	qt->depth = k;
	qt->below = k > ix->domain_depth;
	qt->ddir = dom;
	return 0;
}

/*
 * spec-query-v2 §4.2 and §4.7: MAY_EXEC | MAY_READ on the descriptor's directory, the listing
 * check of the domain or of the scope; for a scope below the domain, also MAY_EXEC on the
 * domain directory, the condition under which the homogeneity rule promises that the caller can
 * read every file of the partition and list every directory above it (ADR-0054 section 2). A
 * check, not an open: no security module sees an open of the domain directory.
 */
static long query2_authorize(struct file *file, const struct moobl_qtarget *qt)
{
	if (inode_permission(&nop_mnt_idmap, file_inode(file), MAY_EXEC | MAY_READ))
		return -EACCES;
	if (qt->below && inode_permission(&nop_mnt_idmap, d_inode(qt->ddir), MAY_EXEC))
		return -EACCES;
	return 0;
}

/*
 * MAY_EXEC | MAY_READ, as on the domain directory of an unscoped request, on every directory
 * strictly between the domain directory and the scope (decision of 2026-12-18 on ADR-0054,
 * journal 0354): a scoped answer is then never wider than the unscoped answer on the domain
 * directory, in fallback as in a homogeneous domain. Once per call. The chain is the one of a
 * single moment (rename_lock, as where_is() reads it); a rename meanwhile decides it again,
 * and EAGAIN is returned if renames keep coming, as query2_pin() does. A directory renamed
 * keeps its depth and its domain, so the walk meets the domain directory unless the scope was
 * removed meanwhile, which is refused.
 */
static long query2_between(struct file *file, const struct moobl_qtarget *qt)
{
	struct dentry *p, *q;
	unsigned int seq, tries, i;
	long err;

	for (tries = 0; tries < 4; tries++) {
		seq = read_seqbegin(&rename_lock);
		err = 0;
		p = dget_parent(file->f_path.dentry);
		for (i = 0; p != qt->ddir; i++) {
			if (IS_ROOT(p) || i >= MOOBL_MAX_DEPTH ||
			    inode_permission(&nop_mnt_idmap, d_inode(p), MAY_EXEC | MAY_READ)) {
				err = -EACCES;
				break;
			}
			q = dget_parent(p);
			dput(p);
			p = q;
		}
		dput(p);
		if (!read_seqretry(&rename_lock, seq))
			return err;
		cond_resched();
	}
	return -EAGAIN;
}

/*
 * Once the request is read: whether it may run on this descriptor. The domain directory was
 * authorized before the request was read, as before §4.7; a directory below it needs the flag
 * (ENOTTY without it, as on a module that predates the flag), and is authorized only then:
 * the scope, the domain directory, and the directories between them. A scope already removed
 * gets ENOENT: every lookup from it would fail.
 *
 * With report (some request sets MOOB_QUERY2_F_REPORT), the domain's state goes only to a caller
 * that may list the domain directory (§4.8, ADR-0063 §B, review finding F2 of 2026-12-30): a
 * scoped caller needs only search permission on it, and is told "unreported" instead. An
 * unscoped caller passed MAY_READ on it in query2_authorize(). Checked only when asked, so that
 * a security module logs no denial for a request that did not ask.
 */
static long query2_scope(struct file *file, struct moobl_qtarget *qt, bool scoped, bool report)
{
	long err;

	if (qt->below && !scoped)
		return -ENOTTY;
	if (scoped && d_unlinked(file->f_path.dentry))
		return -ENOENT;
	if (!qt->below)
		return 0;
	err = query2_authorize(file, qt);
	if (!err)
		err = query2_between(file, qt);
	if (!err && report)
		qt->unreported = inode_permission(&nop_mnt_idmap, d_inode(qt->ddir), MAY_READ) != 0;
	return err;
}

static long query2_validate(const struct moob_query2 *q, u32 version)
{
	u32 i, plain = 0;
	long err;

	if (q->version != version || q->nterms > MOOB_QUERY_MAX_TERMS ||
	    !q->limit || q->limit > MOOB_QUERY_MAX_LIMIT ||
	    (q->flags & ~(MOOB_QUERY2_F_SCOPED | MOOB_QUERY2_F_REPORT)) ||
	    !all_zero(q->pad, sizeof(q->pad)) || !all_zero(q->reserved, sizeof(q->reserved)))
		return -EINVAL;
	err = order_check(q);
	for (i = 0; i < q->nterms && !err; i++) {
		err = term_check(&q->terms[i], MOOB_TERM_MISSING_OK);
		if (!(q->terms[i].flags & MOOB_TERM_MISSING_OK))
			plain++;
	}
	/* a scan needs one term that only matches carriers of its attribute (spec §4.1) */
	if (!err && !q->order_by[0] && !plain)
		err = -EINVAL;
	return err;
}

/*
 * An LSM that labels inodes (SELinux, Smack) decides access by labels the homogeneity rule
 * cannot see, so a partition built from mode bits and ACLs may hold files the policy hides from
 * the caller. With one active, every QUERY2 result is checked for the caller, as after a
 * permission change (finding F6 of ADR-0011, journal 0104). An LSM that keeps labels for an
 * inode names them in security_inode_listsecurity(); AppArmor and Landlock keep none.
 */
static bool lsm_labels(struct super_block *sb)
{
	return security_inode_listsecurity(d_inode(sb->s_root), NULL, 0) > 0;
}

/*
 * MOOB_QUERY2_F_REPORT (spec-query-v2 §4.8, ADR-0063 feature 1): whether the domain holds
 * records in its heterogeneous partition, which no query scans. One counter read, whatever the
 * terms, the scope or the caller: nothing about a file's values or about who may read it. Called
 * with query_sem held for reading on a built domain, which therefore cannot be taken down.
 */
static bool domain_unevaluated(struct moobl_index *ix, u64 domain)
{
	struct moobl_domain *dom = xa_load(&ix->domains, (unsigned long)domain);

	lockdep_assert_held_read(&ix->query_sem);
	return dom && READ_ONCE(dom->hetero);
}

/*
 * Runs a validated request (kernel copy) and fills its count, truncated and cursor. QUERY2
 * fills kres; QUERY3 passes its request as q3 (q is &q3->base) and fills vo instead.
 */
static long query2_exec(struct super_block *sb, struct file *file, struct moob_query2 *q,
			const struct moobl_qtarget *qt, struct moob_query_result *kres,
			const struct moob_query3 *q3, struct moobl_vout *vo)
{
	u64 domain = qt->domain;
	struct moobl_index *ix = IX(sb);
	struct moobl_qscope sc = { 0 };
	struct moobl_resume *start = NULL, *last = NULL;
	struct moob_query_term *t = NULL;
	char *dbuf = NULL;
	bool unevaluated, report;
	u64 qhash;
	u32 i;
	long err;

	sc.domain = domain;
	sc.strip = qt->depth;
	sc.ddir = qt->ddir;
	sc.scoped = q->flags & MOOB_QUERY2_F_SCOPED;
	sc.xattrs = lsm_labels(sb);
	sc.nproj = q3 ? q3->nproj : 0;
	sc.proj = q3 ? q3->proj : NULL;
	sc.check = READ_ONCE(ix->fallback_all) ||
		   xa_load(&ix->fallback, (unsigned long)domain) != NULL || sc.xattrs;
	sc.ordered = q->order_by[0] != '\0';
	sc.desc = q->order == MOOB_ORDER_DESC;
	sc.otype = q->order_type;
	err = query_hash(ix, q, domain, sc.check,
			 sc.scoped ? moobl_lower_inode(file_inode(file)) : NULL, &qhash);
	if (err)
		return err;
	/* execution copy of the terms: a plain scan must lead with a term without MISSING_OK */
	t = kmemdup(q->terms, sizeof(q->terms), GFP_KERNEL_ACCOUNT);
	start = kzalloc(sizeof(*start), GFP_KERNEL_ACCOUNT);
	last = kzalloc(sizeof(*last), GFP_KERNEL_ACCOUNT);
	dbuf = kmalloc(PATH_MAX, GFP_KERNEL_ACCOUNT);
	if (!t || !start || !last || !dbuf) {
		err = -ENOMEM;
		goto out;
	}
	/*
	 * the descriptor's own name, the domain's or the scope's, for the check of each result's
	 * name in add_candidate(): a pre-filter in a scoped query, proven by a lookup (§4.7)
	 */
	sc.prefix = dentry_path_raw(file->f_path.dentry, dbuf, PATH_MAX);
	if (IS_ERR(sc.prefix)) {
		err = PTR_ERR(sc.prefix);
		goto out;
	}
	if (*sc.prefix == '/')
		sc.prefix++;
	sc.plen = strlen(sc.prefix);
	if (!sc.ordered && (t[0].flags & MOOB_TERM_MISSING_OK)) {
		for (i = 1; i < q->nterms; i++)
			if (!(t[i].flags & MOOB_TERM_MISSING_OK)) {
				swap(t[0], t[i]);
				break;
			}
	}
	sc.scan = sc.ordered ? q->order_by : t[0].name;
	if (!sc.ordered) {
		for (i = 0; i < q->nterms; i++)
			if (t[i].op == MOOB_OP_EQ && !(t[i].flags & MOOB_TERM_MISSING_OK))
				sc.leap_idx[sc.nleap++] = (u8)i;
		sc.leap = sc.nleap >= 2;
		if (sc.leap)
			sc.scan = t[sc.leap_idx[0]].name;	/* cursor key: the lead term */
	}
	if (!all_zero(q->cursor, sizeof(q->cursor))) {
		err = cursor_decode(ix, q->cursor, qhash, sc.scan, &sc, start);
		if (err)
			goto out;
	}
	/*
	 * Sampled as the call begins and as it ends: query_run() may yield query_sem and the index
	 * lock between chunks, and a file that left the heterogeneous partition meanwhile may have
	 * been passed over by the scan. out_flags is ignored on input, like count and truncated,
	 * so that a reply can be reused for the next page (review finding F3 of 2026-12-30).
	 */
	report = (q->flags & MOOB_QUERY2_F_REPORT) && !qt->unreported;
	q->out_flags = 0;
	unevaluated = report && domain_unevaluated(ix, domain);
	err = query_run(sb, file, t, q->nterms, q->limit, kres, vo, &sc, start, last,
			&q->count, &q->truncated);
	if (err)
		goto out;
	if (report && (unevaluated || domain_unevaluated(ix, domain)))
		q->out_flags = MOOB_QUERY2_OUT_UNEVALUATED;
	else if ((q->flags & MOOB_QUERY2_F_REPORT) && qt->unreported)
		q->out_flags = MOOB_QUERY2_OUT_UNEVALUATED | MOOB_QUERY2_OUT_UNREPORTED;
	memset(q->cursor, 0, sizeof(q->cursor));
	if (q->truncated && last->valid)
		cursor_encode(ix, q->cursor, last, qhash);
out:
	kfree(t);
	kfree(start);
	kfree(last);
	kfree(dbuf);
	return err;
}

/*
 * One validated QUERY2: built and pinned, run into a kernel buffer, unpinned, and only then
 * copied to the caller (results_to_user).
 */
static long query2_one(struct super_block *sb, struct file *file, struct moob_query2 *q,
		       const struct moobl_qtarget *qt)
{
	struct moob_query_result *kres = moobl_qbuf_get(file, (size_t)q->limit * sizeof(*kres));
	long err;

	if (!kres)
		return -ENOMEM;
	err = query2_pin(sb, qt->ddir, qt->domain);
	if (!err) {
		err = query2_exec(sb, file, q, qt, kres, NULL, NULL);
		up_read(&IX(sb)->query_sem);
	}
	if (!err)
		err = results_to_user(IX(sb), q->results, kres, q->count);
	moobl_qbuf_put(file, kres);
	return err;
}

static long do_query2(struct super_block *sb, struct file *file, void __user *arg)
{
	struct moobl_qtarget qt;
	struct moob_query2 *q;
	long err;

	err = query2_target(sb, file, &qt);
	if (!err && !qt.below)
		err = query2_authorize(file, &qt);
	if (err)
		goto out_put;
	q = memdup_user(arg, sizeof(*q));
	if (IS_ERR(q)) {
		err = PTR_ERR(q);
		goto out_put;
	}
	err = query2_scope(file, &qt, q->flags & MOOB_QUERY2_F_SCOPED,
			   q->flags & MOOB_QUERY2_F_REPORT);
	if (!err)
		err = query2_validate(q, MOOB_QUERY2_VERSION);
	if (!err)
		err = query2_one(sb, file, q, &qt);
	if (!err && copy_to_user(arg, q, sizeof(*q)))
		err = -EFAULT;
	kfree(q);
out_put:
	dput(qt.ddir);
	return err;
}

/* Several QUERY2 requests on one domain: one permission check, all validated first (§4.3). */
static long do_query2_batch(struct super_block *sb, struct file *file, void __user *arg)
{
	struct moob_query2_batch b;
	struct moob_query2 *qs = NULL;
	struct moobl_qtarget qt;
	void __user *uq;
	u32 i, nscoped = 0;
	bool report = false;
	long err;

	err = query2_target(sb, file, &qt);
	if (!err && !qt.below)
		err = query2_authorize(file, &qt);
	if (err)
		goto out;
	if (copy_from_user(&b, arg, sizeof(b))) {
		err = -EFAULT;
		goto out;
	}
	if (b.version != MOOB_QUERY2_VERSION || !b.nqueries || b.nqueries > MOOB_QUERY2_BATCH_MAX ||
	    !all_zero(b.reserved, sizeof(b.reserved))) {
		err = -EINVAL;
		goto out;
	}
	uq = u64_to_user_ptr(b.queries);
	qs = kvmalloc_array(b.nqueries, sizeof(*qs), GFP_KERNEL_ACCOUNT);
	if (!qs) {
		err = -ENOMEM;
		goto out;
	}
	if (copy_from_user(qs, uq, b.nqueries * sizeof(*qs))) {
		err = -EFAULT;
		goto out;
	}
	/* every request scoped or none (§4.7): a mixed batch is refused before anything runs */
	for (i = 0; i < b.nqueries; i++) {
		if (qs[i].flags & MOOB_QUERY2_F_SCOPED)
			nscoped++;
		if (qs[i].flags & MOOB_QUERY2_F_REPORT)
			report = true;
	}
	err = nscoped && nscoped != b.nqueries ? -EINVAL :
	      query2_scope(file, &qt, nscoped, report);
	for (i = 0; i < b.nqueries && !err; i++)
		err = query2_validate(&qs[i], MOOB_QUERY2_VERSION);
	for (i = 0; i < b.nqueries && !err; i++)
		err = query2_one(sb, file, &qs[i], &qt);
	if (!err && copy_to_user(uq, qs, b.nqueries * sizeof(*qs)))
		err = -EFAULT;
out:
	kvfree(qs);
	dput(qt.ddir);
	return err;
}

/*
 * QUERY3 (docs/spec-query-v2.md §4.6): the base request as QUERY2 does, plus the projected
 * names (1..MOOB_PROJ_MAX, valid, each once, unused slots zero) and the values buffer.
 */
static long query3_validate(const struct moob_query3 *q)
{
	u32 i, j;
	long err;

	err = query2_validate(&q->base, MOOB_QUERY3_VERSION);
	if (err)
		return err;
	if (!q->nproj || q->nproj > MOOB_PROJ_MAX || q->pad || !all_zero(q->pad2, sizeof(q->pad2)) ||
	    !all_zero(q->reserved, sizeof(q->reserved)) || q->values_size > MOOB_QUERY3_VALUES_MAX ||
	    (!q->values && q->values_size))
		return -EINVAL;
	for (i = 0; i < MOOB_PROJ_MAX; i++) {
		size_t n = strnlen(q->proj[i], sizeof(q->proj[i]));

		if (i >= q->nproj) {
			if (!all_zero(q->proj[i], sizeof(q->proj[i])))
				return -EINVAL;
			continue;
		}
		if (n == sizeof(q->proj[i]) || !moob_attr_name_ok(q->proj[i], n) ||
		    !all_zero(q->proj[i] + n, sizeof(q->proj[i]) - n))
			return -EINVAL;
		for (j = 0; j < i; j++)
			if (!strcmp(q->proj[i], q->proj[j]))
				return -EINVAL;
	}
	return 0;
}

/*
 * One QUERY3: run as query2_one() runs a QUERY2, into one buffer kept with the file (the
 * records, then the values), and copied to the caller only after query_sem is released.
 */
static long do_query3(struct super_block *sb, struct file *file, void __user *arg)
{
	struct moobl_index *ix = IX(sb);
	struct moob_query3 *q;
	struct moobl_vout *vo = NULL;
	struct moobl_qtarget qt;
	size_t rsz;
	void *buf = NULL;
	long err;

	BUILD_BUG_ON(sizeof(struct moob_query3_result) % sizeof(u64));
	err = query2_target(sb, file, &qt);
	if (!err && !qt.below)
		err = query2_authorize(file, &qt);
	if (err) {
		dput(qt.ddir);
		return err;
	}
	q = memdup_user(arg, sizeof(*q));
	if (IS_ERR(q)) {
		dput(qt.ddir);
		return PTR_ERR(q);
	}
	err = query2_scope(file, &qt, q->base.flags & MOOB_QUERY2_F_SCOPED,
			   q->base.flags & MOOB_QUERY2_F_REPORT);
	if (!err)
		err = query3_validate(q);
	if (err)
		goto out;
	vo = kzalloc(sizeof(*vo), GFP_KERNEL_ACCOUNT);
	if (!vo) {
		err = -ENOMEM;
		goto out;
	}
	rsz = (size_t)q->base.limit * sizeof(*vo->res);
	buf = moobl_qbuf_get(file, rsz + q->values_size);
	if (!buf) {
		err = -ENOMEM;
		goto out;
	}
	vo->res = buf;
	vo->buf = (u8 *)buf + rsz;
	vo->size = q->values_size;
	vo->nproj = q->nproj;
	err = query2_pin(sb, qt.ddir, qt.domain);
	if (!err) {
		err = query2_exec(sb, file, &q->base, &qt, NULL, q, vo);
		up_read(&ix->query_sem);
	}
	lockdep_assert_not_held(&ix->query_sem);
	if (!err && q->base.count &&
	    copy_to_user(u64_to_user_ptr(q->base.results), vo->res,
			 (size_t)q->base.count * sizeof(*vo->res)))
		err = -EFAULT;
	if (!err && vo->used && copy_to_user(u64_to_user_ptr(q->values), vo->buf, vo->used))
		err = -EFAULT;
	q->values_used = vo->used;
	moobl_qbuf_put(file, buf);
	if (!err && copy_to_user(arg, q, sizeof(*q)))
		err = -EFAULT;
out:
	kfree(vo);
	kfree(q);
	dput(qt.ddir);
	return err;
}

static long do_get_info(struct super_block *sb, void __user *arg)
{
	unsigned int nofs;
	struct moobl_sb *sbi = MOOBL_SB(sb);
	struct moobl_index *ix = &sbi->index;
	struct moob_info info;
	const char *fs = sbi->lower.dentry->d_sb->s_type->name;
	bool admin = moobl_index_admin();

	memset(&info, 0, sizeof(info));
	info.uapi_version = MOOB_UAPI_VERSION;
	info.format_version = MOOB_ATTR_FORMAT_VERSION;
	info.attr_name_max = MOOB_ATTR_NAME_MAX;
	info.attr_string_max = MOOB_ATTR_STRING_MAX;
	info.attr_raw_max = MOOB_ATTR_RAW_MAX;
	info.attr_max_per_file = MOOB_ATTR_MAX_PER_FILE;
	strscpy(info.lower_fs, fs, sizeof(info.lower_fs));
	/* Capabilities are advertised from the lower filesystem type, not probed. */
	if (!strcmp(fs, "btrfs"))
		info.caps |= MOOB_CAP_REFLINK | MOOB_CAP_DATA_CHECKSUMS | MOOB_CAP_SNAPSHOTS;
	else if (!strcmp(fs, "xfs") || !strcmp(fs, "ocfs2") || !strcmp(fs, "bcachefs"))
		info.caps |= MOOB_CAP_REFLINK;
	if (sbi->nolinks)
		info.flags |= MOOB_FLAG_NOLINKS;
	nofs = ix_read_lock(ix);
	if (ix->xattr_ok)
		info.caps |= MOOB_CAP_XATTR;
	if (!ix->enabled)
		info.flags |= MOOB_FLAG_INDEX_OFF;
	/*
	 * With domains, a rename anywhere on the mount sets it, also in a domain the caller cannot
	 * traverse, and domains rebuild themselves after one (ADR-0012): administrators only, as
	 * the counters (stage-3 review #1 R4, journal 0312). Unchanged on a single-user mount.
	 */
	if (ix->paths_stale && (admin || !ix->domain_depth))
		info.flags |= MOOB_FLAG_PATHS_STALE;
	if (ix->incomplete)
		info.flags |= MOOB_FLAG_INDEX_INCOMPLETE;
	info.index_budget = ix->budget;
	info.domain_depth = ix->domain_depth;
	if (ix->enabled)
		info.flags |= MOOB_FLAG_ON_DEMAND;
	if (ix->domain_depth)
		info.flags |= MOOB_FLAG_DOMAINS;
	/* the request flag is accepted wherever QUERY2 is (spec-query-v2 §4.7) */
	if (ix->enabled && ix->domain_depth)
		info.flags |= MOOB_FLAG_QUERY_SCOPED | MOOB_FLAG_QUERY_REPORT;
	/* The counters sum every user's memories: administrators only (ADR-0011, F1). */
	if (admin) {
		info.flags |= MOOB_FLAG_COUNTERS;
		info.index_used = ix->used;
		info.index_entries = ix->entries;
		info.index_inodes = ix->inode_count;
		info.heterogeneous = ix->hetero_count;
		info.domains_built = ix->domains_built;
		info.domain_builds = ix->builds;
		info.domain_releases = ix->releases;
	}
	ix_read_unlock(ix, nofs);
	if (admin) {
		unsigned long idx;
		void *v;

		xa_for_each(&ix->fallback, idx, v)
			info.fallback_domains++;
	}
	return copy_to_user(arg, &info, sizeof(info)) ? -EFAULT : 0;
}

long moobl_root_ioctl(struct file *file, unsigned int cmd, unsigned long arg)
{
	struct super_block *sb = file_inode(file)->i_sb;

	if (cmd == MOOB_IOC_QUERY2)
		return do_query2(sb, file, (void __user *)arg);
	if (cmd == MOOB_IOC_QUERY2_BATCH)
		return do_query2_batch(sb, file, (void __user *)arg);
	if (cmd == MOOB_IOC_QUERY3)
		return do_query3(sb, file, (void __user *)arg);
	if (file->f_path.dentry != sb->s_root)
		return -ENOTTY;
	switch (cmd) {
	case MOOB_IOC_QUERY:
		return do_query(sb, file, (void __user *)arg);
	case MOOB_IOC_GET_INFO:
		return do_get_info(sb, (void __user *)arg);
	default:
		return -ENOTTY;
	}
}
