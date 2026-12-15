/* SPDX-License-Identifier: GPL-2.0-only */
/*
 * e10fs: the FUSE opponent of roadmap item E10 (docs/e10-fuse-comparison-plan.md). A passthrough
 * file system over a lower directory, on libfuse's low-level API, that keeps the same typed
 * attributes ("user.moob.*", validated by common/attr.c) in an in-memory index keyed like the
 * layer's: one partition per top-level directory (a domain, domain_depth=1), and in each one an
 * ordered set per attribute name of (type, value, inode). A domain is built on its first query
 * and kept current by the operations that pass through the daemon, as the layer keeps its index
 * current inside the VFS operations. Changes made directly on the lower are not seen until a
 * restart, the layer's non-promise 2. Queries arrive through the control file of bench/e10/e10.h.
 *
 * Structure after libfuse's example/passthrough_ll.c and example/passthrough_hp.cc (an O_PATH
 * descriptor per inode, operations by *at() and /proc/self/fd, the passthrough of regular files
 * on libfuse >= 3.17 and Linux >= 6.9, -o default_permissions so the kernel checks every path
 * operation with the caller's full credentials, FUSE_CAP_POSIX_ACL so it applies ACLs too). Files
 * and directories are created with the caller's fsuid, fsgid and groups, so they belong to the
 * caller and the lower checks the parent as the caller.
 *
 * What the kernel does not decide is who may see a query's answer. --authz chooses how the
 * daemon decides it:
 *   none     no check (negative control of the property test; never safe with several users)
 *   emul     the caller's uid, gid and groups (fuse_req_ctx(), fuse_req_getgroups(), which reads
 *            /proc/<pid>/task/<pid>/status) against mode bits and POSIX ACLs, as
 *            generic_permission() does; no capabilities, user namespaces or LSM
 *   kernel   the worker thread takes the caller's fsuid, fsgid and groups for the query, and asks
 *            the lower with faccessat(AT_EACCESS): ACLs as the kernel reads them, but still no
 *            capabilities of the caller, and the daemon's own LSM context
 *   self     the daemon runs as the one user it serves (no allow_other) and asks the lower as
 *            itself: the per-user daemon; it checks every result, since another user's daemon
 *            may have changed a file it indexed
 * As in the layer, an entry that passes the homogeneity rule of docs/spec-query-v2.md §3 (the
 * port of reach_ok() from tools/moobfs-index.c) is answered after one check of the domain; any
 * other entry, and every entry of a domain whose directories changed permissions since it was
 * built (the layer's fallback), gets its own check: read and search of every directory on the
 * way, read of the entry (ADR-0025).
 *
 *   e10fs [--authz none|emul|kernel|self] [--passthrough] [--uring] [--threads N]
 *         [--timeout SECONDS] [--debug] LOWER MOUNTPOINT
 *
 * Runs in the foreground; prints "E10FS_READY ..." once mounted and "E10FS_INIT ..." with what
 * the kernel granted. SIGTERM or fusermount3 -u unmounts.
 */
#define _GNU_SOURCE
#ifndef FUSE_USE_VERSION
#define FUSE_USE_VERSION 312
#endif
#include <fuse_lowlevel.h>
#include <sys/stat.h>
#include <sys/statvfs.h>
#include <sys/xattr.h>
#include <sys/syscall.h>
#include <sys/resource.h>
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <pthread.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include "moobfs_attr.h"
#include "moobfs_ioctl.h"
#include "ext-acl.h"
#include "e10.h"

#define E10_LIBFUSE_AT_LEAST(maj, min) \
	(FUSE_MAJOR_VERSION > (maj) || (FUSE_MAJOR_VERSION == (maj) && FUSE_MINOR_VERSION >= (min)))
#define E10_HAS_PASSTHROUGH E10_LIBFUSE_AT_LEAST(3, 17)
#define E10_HAS_URING E10_LIBFUSE_AT_LEAST(3, 18)
#define E10_MAX_GROUPS 256

enum authz { AZ_NONE, AZ_EMUL, AZ_KERNEL, AZ_SELF };
static const char *const authz_names[] = { "none", "emul", "kernel", "self" };

static struct {
	const char *lower;
	int rootfd;			/* O_RDONLY | O_DIRECTORY on the lower root: queries and builds */
	enum authz authz;
	int passthrough, uring, privileged, debug, threads;
	double timeout;
} cfg = { .threads = -1, .timeout = 86400.0 };

/* ---- inodes ---------------------------------------------------------------------------- */

struct e10_inode {
	struct e10_inode *next;		/* hash chain */
	int fd;				/* O_PATH */
	dev_t dev;
	ino_t ino;
	uint64_t nlookup;
	int backing_id;			/* passthrough, shared by the opens of this inode */
	char *path;			/* relative to the root, "" for the root; one name of the inode */
};

#define ITAB_SIZE 65536U
static struct e10_inode *itab[ITAB_SIZE];
static pthread_mutex_t itab_lock = PTHREAD_MUTEX_INITIALIZER;
static struct e10_inode root_inode, ctl_inode;

static size_t ihash(dev_t d, ino_t i)
{
	return (size_t)(((uint64_t)i ^ ((uint64_t)d * 0x9e3779b97f4a7c15ULL)) & (ITAB_SIZE - 1));
}

static struct e10_inode *get_inode(fuse_ino_t ino)
{
	return ino == FUSE_ROOT_ID ? &root_inode : (struct e10_inode *)(uintptr_t)ino;
}

static int is_ctl(fuse_ino_t ino)
{
	return get_inode(ino) == &ctl_inode;
}

static char *join(const char *dir, const char *name)
{
	size_t a = strlen(dir), b = strlen(name);
	char *p = malloc(a + b + 2);

	if (!p)
		return NULL;
	if (a) {
		memcpy(p, dir, a);
		p[a++] = '/';
	}
	memcpy(p + a, name, b + 1);
	return p;
}

static void procpath(char *buf, size_t n, int fd)
{
	snprintf(buf, n, "/proc/self/fd/%d", fd);
}

static char *inode_path_dup(struct e10_inode *n)
{
	char *p;

	pthread_mutex_lock(&itab_lock);
	p = strdup(n->path ? n->path : "");
	pthread_mutex_unlock(&itab_lock);
	return p;
}

/* ---- the caller's credentials for creation (see the header) ------------------------------ */

static int caller_groups(fuse_req_t req, gid_t *list)
{
	int n = fuse_req_getgroups(req, E10_MAX_GROUPS, list);

	return n < 0 || n > E10_MAX_GROUPS ? 0 : n;
}

/* Thread-scoped on Linux: the raw system calls, not glibc's setgroups(), which changes every
 * thread of the process. A change of fsuid away from 0 drops the file-system capabilities of the
 * thread (cap_task_fix_setuid()); the change back to 0 restores them. */
static int creds_enter(fuse_req_t req)
{
	const struct fuse_ctx *c = fuse_req_ctx(req);
	gid_t g[E10_MAX_GROUPS];
	int n;

	if (!cfg.privileged)
		return 0;
	n = caller_groups(req, g);
	if (syscall(SYS_setgroups, (size_t)n, g))
		return 0;
	syscall(SYS_setfsgid, c->gid);
	syscall(SYS_setfsuid, c->uid);
	return 1;
}

static void creds_leave(int on)
{
	if (!on)
		return;
	syscall(SYS_setfsuid, 0);
	syscall(SYS_setfsgid, 0);
	syscall(SYS_setgroups, (size_t)0, NULL);
}

/* ---- the index --------------------------------------------------------------------------- */

struct av {				/* one indexable typed value */
	char name[MOOB_QUERY_NAME_MAX + 1];
	uint8_t type;
	uint16_t len;
	uint8_t *val;			/* payload without the type byte */
};

struct ent {
	struct ent *hnext;
	uint64_t ino;
	char *path;			/* relative to the root, domain included */
	int ok;				/* passes the homogeneity rule */
	int nav;
	struct av *av;
};

struct aset {				/* ordered by (type, value, ino) */
	char name[MOOB_QUERY_NAME_MAX + 1];
	size_t n, cap;
	struct ent **v;
};

#define DOM_BUCKETS 16384U
struct dom {
	char name[E10_DOMAIN_MAX + 1];
	int built, fallback;
	struct stat st;
	int acl;
	struct ent *tab[DOM_BUCKETS];
	size_t nent;
	struct aset *sets;
	size_t nsets;
};

static pthread_rwlock_t ixlock = PTHREAD_RWLOCK_INITIALIZER;
static struct dom **doms;
static size_t ndoms;

static int value_cmp(int type, const uint8_t *a, size_t alen, const uint8_t *b, size_t blen)
{
	/* the oracle's order (tools/moobfs-index.c): signed integers, IEEE total order with
	 * -0.0 below +0.0, bool, and memcmp then length for strings */
	switch (type) {
	case MOOB_T_INT64: case MOOB_T_TIME: {
		int64_t x = (int64_t)moob_attr_get64(a), y = (int64_t)moob_attr_get64(b);
		return x < y ? -1 : x > y ? 1 : 0;
	}
	case MOOB_T_DOUBLE: {
		ma_u64 xb = moob_attr_get64(a), yb = moob_attr_get64(b);
		ma_u64 x = (xb >> 63) ? ~xb : (xb | (1ULL << 63));
		ma_u64 y = (yb >> 63) ? ~yb : (yb | (1ULL << 63));
		return x < y ? -1 : x > y ? 1 : 0;
	}
	case MOOB_T_BOOL:
		return a[0] < b[0] ? -1 : a[0] > b[0] ? 1 : 0;
	default: {
		int c = memcmp(a, b, alen < blen ? alen : blen);
		if (c)
			return c;
		return alen < blen ? -1 : alen > blen ? 1 : 0;
	}
	}
}

static const struct av *ent_av(const struct ent *e, const char *name)
{
	int i;

	for (i = 0; i < e->nav; i++)
		if (!strcmp(e->av[i].name, name))
			return &e->av[i];
	return NULL;
}

static struct aset *dom_set(struct dom *d, const char *name, int create)
{
	size_t i;
	struct aset *s;

	for (i = 0; i < d->nsets; i++)
		if (!strcmp(d->sets[i].name, name))
			return &d->sets[i];
	if (!create)
		return NULL;
	s = realloc(d->sets, (d->nsets + 1) * sizeof *s);
	if (!s)
		return NULL;
	d->sets = s;
	s = &d->sets[d->nsets++];
	memset(s, 0, sizeof *s);
	snprintf(s->name, sizeof s->name, "%s", name);
	return s;
}

/* key of set member i against (type, value, ino); ino 0 with cmp_ino 0 compares values only */
static int key_cmp(const struct aset *s, size_t i, uint8_t type, const uint8_t *v, size_t len,
		   uint64_t ino, int cmp_ino)
{
	const struct ent *e = s->v[i];
	const struct av *a = ent_av(e, s->name);
	int c;

	if (a->type != type)
		return a->type < type ? -1 : 1;
	c = value_cmp(type, a->val, a->len, v, len);
	if (c || !cmp_ino)
		return c;
	return e->ino < ino ? -1 : e->ino > ino ? 1 : 0;
}

static size_t set_lb(const struct aset *s, uint8_t type, const uint8_t *v, size_t len, uint64_t ino,
		     int cmp_ino, int upper)
{
	size_t lo = 0, hi = s->n;

	while (lo < hi) {
		size_t mid = lo + (hi - lo) / 2;
		int c = key_cmp(s, mid, type, v, len, ino, cmp_ino);

		if (upper ? c <= 0 : c < 0)
			lo = mid + 1;
		else
			hi = mid;
	}
	return lo;
}

static size_t type_bound(const struct aset *s, uint8_t type, int upper)
{
	size_t lo = 0, hi = s->n;

	while (lo < hi) {
		size_t mid = lo + (hi - lo) / 2;
		uint8_t t = ent_av(s->v[mid], s->name)->type;

		if (upper ? t <= type : t < type)
			lo = mid + 1;
		else
			hi = mid;
	}
	return lo;
}

static int set_insert(struct dom *d, const char *name, struct ent *e)
{
	struct aset *s = dom_set(d, name, 1);
	const struct av *a = ent_av(e, name);
	size_t pos;

	if (!s || !a)
		return -1;
	if (s->n == s->cap) {
		size_t cap = s->cap ? s->cap * 2 : 64;
		struct ent **v = realloc(s->v, cap * sizeof *v);

		if (!v)
			return -1;
		s->v = v;
		s->cap = cap;
	}
	pos = set_lb(s, a->type, a->val, a->len, e->ino, 1, 0);
	memmove(s->v + pos + 1, s->v + pos, (s->n - pos) * sizeof *s->v);
	s->v[pos] = e;
	s->n++;
	return 0;
}

static void set_remove(struct dom *d, const char *name, struct ent *e)
{
	struct aset *s = dom_set(d, name, 0);
	const struct av *a = ent_av(e, name);
	size_t pos;

	if (!s || !a)
		return;
	pos = set_lb(s, a->type, a->val, a->len, e->ino, 1, 0);
	if (pos < s->n && s->v[pos] == e) {
		memmove(s->v + pos, s->v + pos + 1, (s->n - pos - 1) * sizeof *s->v);
		s->n--;
	}
}

static struct ent *ent_find(struct dom *d, uint64_t ino)
{
	struct ent *e;

	for (e = d->tab[ino % DOM_BUCKETS]; e; e = e->hnext)
		if (e->ino == ino)
			return e;
	return NULL;
}

static void ent_free(struct ent *e)
{
	int i;

	for (i = 0; i < e->nav; i++)
		free(e->av[i].val);
	free(e->av);
	free(e->path);
	free(e);
}

static void ent_remove(struct dom *d, struct ent *e)
{
	struct ent **pp;
	int i;

	for (i = 0; i < e->nav; i++)
		set_remove(d, e->av[i].name, e);
	for (pp = &d->tab[e->ino % DOM_BUCKETS]; *pp; pp = &(*pp)->hnext)
		if (*pp == e) {
			*pp = e->hnext;
			break;
		}
	d->nent--;
	ent_free(e);
}

/* Sets or clears one attribute of e from the raw xattr value (type byte first); value NULL or
 * invalid or raw: the attribute is missing for the index, as in the oracle. */
static void ent_set_attr(struct dom *d, struct ent *e, const char *name, const uint8_t *value, size_t size)
{
	const struct av *old = ent_av(e, name);
	int i;

	if (old) {
		set_remove(d, name, e);
		i = (int)(old - e->av);
		free(e->av[i].val);
		e->av[i] = e->av[--e->nav];
	}
	if (!value || moob_attr_validate(value, size) != MOOB_ATTR_OK || value[0] == MOOB_T_RAW ||
	    strlen(name) > MOOB_QUERY_NAME_MAX || size - 1 > UINT16_MAX)
		return;
	{
		struct av *nav = realloc(e->av, (size_t)(e->nav + 1) * sizeof *nav);
		struct av *a;

		if (!nav)
			return;
		e->av = nav;
		a = &e->av[e->nav];
		memset(a, 0, sizeof *a);
		snprintf(a->name, sizeof a->name, "%s", name);
		a->type = value[0];
		a->len = (uint16_t)(size - 1);
		a->val = malloc(size > 1 ? size - 1 : 1);
		if (!a->val)
			return;
		memcpy(a->val, value + 1, size - 1);
		e->nav++;
		set_insert(d, name, e);
	}
}

/* Reads every typed attribute of the inode at path (relative to the lower root). */
static void ent_load_attrs(struct dom *d, struct ent *e)
{
	char lpath[PATH_MAX + 64], names[65536], *p;
	uint8_t val[MOOB_ATTR_VALUE_MAX + 1];
	ssize_t n, v;

	snprintf(lpath, sizeof lpath, "%s/%s", cfg.lower, e->path);
	n = llistxattr(lpath, names, sizeof names);
	if (n <= 0)
		return;
	for (p = names; p < names + n; p += strlen(p) + 1) {
		if (strncmp(p, MOOB_ATTR_PREFIX, MOOB_ATTR_PREFIX_LEN))
			continue;
		v = lgetxattr(lpath, p, val, sizeof val);
		if (v > 0)
			ent_set_attr(d, e, p + MOOB_ATTR_PREFIX_LEN, val, (size_t)v);
	}
}

static struct ent *ent_add(struct dom *d, uint64_t ino, const char *path, int ok)
{
	struct ent *e = calloc(1, sizeof *e);

	if (!e)
		return NULL;
	e->ino = ino;
	e->path = strdup(path);
	e->ok = ok;
	if (!e->path) {
		free(e);
		return NULL;
	}
	e->hnext = d->tab[ino % DOM_BUCKETS];
	d->tab[ino % DOM_BUCKETS] = e;
	d->nent++;
	return e;
}

/* ext_acl() of layer/index.c, through tools/ext-acl.h */
static int ext_acl_at(const char *path, mode_t mode)
{
	unsigned char buf[1024];
	ssize_t n = lgetxattr(path, "system.posix_acl_access", buf, sizeof buf);

	return moob_ext_acl_bytes(buf, n, n < 0 ? errno : 0, mode);
}

/* reach_ok() of tools/moobfs-index.c against this domain */
static int reach_ok(const struct dom *d, const struct stat *st, int acl, int want_read)
{
	mode_t u = want_read ? S_IRUSR : S_IRUSR | S_IXUSR;
	mode_t g = want_read ? S_IRGRP : S_IRGRP | S_IXGRP;
	mode_t o = want_read ? S_IROTH : S_IROTH | S_IXOTH;

	if (!acl && (st->st_mode & (u | g | o)) == (u | g | o))
		return 1;
	if (acl || d->acl || st->st_uid != d->st.st_uid || st->st_gid != d->st.st_gid)
		return 0;
	if ((d->st.st_mode & S_IXUSR) && (st->st_mode & u) != u)
		return 0;
	if ((d->st.st_mode & S_IXGRP) && (st->st_mode & g) != g)
		return 0;
	if ((d->st.st_mode & S_IXOTH) && (st->st_mode & o) != o)
		return 0;
	return 1;
}

/* The homogeneity of an entry now, from the lower: every directory strictly between the domain
 * and the entry lists and traverses, the entry reads, a regular file has one link. */
static int ok_now(const struct dom *d, const char *path)
{
	char lpath[PATH_MAX + 64];
	size_t dl = strlen(d->name), i;
	struct stat st;
	int ok = 1;

	for (i = dl + 1; path[i] && ok; i++) {
		if (path[i] != '/')
			continue;
		snprintf(lpath, sizeof lpath, "%s/%.*s", cfg.lower, (int)i, path);
		if (lstat(lpath, &st) || !reach_ok(d, &st, ext_acl_at(lpath, st.st_mode), 0))
			ok = 0;
	}
	snprintf(lpath, sizeof lpath, "%s/%s", cfg.lower, path);
	if (!ok || lstat(lpath, &st))
		return 0;
	if (S_ISREG(st.st_mode) && st.st_nlink > 1)
		return 0;
	return reach_ok(d, &st, ext_acl_at(lpath, st.st_mode), 1);
}

static void build_dir(struct dom *d, const char *rel, int chain_ok)
{
	char lpath[PATH_MAX + 64];
	struct dirent *de;
	DIR *dp;

	snprintf(lpath, sizeof lpath, "%s/%s", cfg.lower, rel);
	dp = opendir(lpath);
	if (!dp)
		return;
	while ((de = readdir(dp))) {
		char *path;
		struct stat st;
		int acl, ok;
		struct ent *e;

		if (!strcmp(de->d_name, ".") || !strcmp(de->d_name, ".."))
			continue;
		path = join(rel, de->d_name);
		if (!path)
			continue;
		snprintf(lpath, sizeof lpath, "%s/%s", cfg.lower, path);
		if (lstat(lpath, &st) || !(S_ISREG(st.st_mode) || S_ISDIR(st.st_mode))) {
			free(path);
			continue;
		}
		acl = ext_acl_at(lpath, st.st_mode);
		ok = chain_ok && reach_ok(d, &st, acl, 1) && !(S_ISREG(st.st_mode) && st.st_nlink > 1);
		e = ent_add(d, (uint64_t)st.st_ino, path, ok);
		if (e)
			ent_load_attrs(d, e);
		if (S_ISDIR(st.st_mode))
			build_dir(d, path, chain_ok && reach_ok(d, &st, acl, 0));
		free(path);
	}
	closedir(dp);
}

static void dom_clear(struct dom *d)
{
	size_t i;

	for (i = 0; i < DOM_BUCKETS; i++)
		while (d->tab[i]) {
			struct ent *e = d->tab[i];

			d->tab[i] = e->hnext;
			ent_free(e);
		}
	for (i = 0; i < d->nsets; i++)
		free(d->sets[i].v);
	free(d->sets);
	d->sets = NULL;
	d->nsets = 0;
	d->nent = 0;
	d->built = 0;
	d->fallback = 0;
}

/* under the write lock */
static struct dom *dom_get(const char *name, int create)
{
	struct dom *d, **nd;
	size_t i;

	for (i = 0; i < ndoms; i++)
		if (!strcmp(doms[i]->name, name))
			return doms[i];
	if (!create)
		return NULL;
	d = calloc(1, sizeof *d);
	nd = realloc(doms, (ndoms + 1) * sizeof *nd);
	if (!d || !nd) {
		free(d);
		if (nd)
			doms = nd;
		return NULL;
	}
	doms = nd;
	snprintf(d->name, sizeof d->name, "%s", name);
	doms[ndoms++] = d;
	return d;
}

static int dom_build(struct dom *d)
{
	char lpath[PATH_MAX + 64];

	snprintf(lpath, sizeof lpath, "%s/%s", cfg.lower, d->name);
	if (lstat(lpath, &d->st))
		return -errno;
	if (!S_ISDIR(d->st.st_mode))
		return -ENOTDIR;
	d->acl = ext_acl_at(lpath, d->st.st_mode);
	build_dir(d, d->name, 1);
	d->built = 1;
	return 0;
}

/* the built domain of a path (its first component), under the write lock; NULL if none */
static struct dom *dom_of(const char *path, int *is_domain_dir)
{
	char name[E10_DOMAIN_MAX + 1];
	const char *slash = strchr(path, '/');
	size_t n = slash ? (size_t)(slash - path) : strlen(path);
	struct dom *d;

	if (!n || n > E10_DOMAIN_MAX)
		return NULL;
	memcpy(name, path, n);
	name[n] = 0;
	d = dom_get(name, 0);
	if (is_domain_dir)
		*is_domain_dir = !slash;
	return d && d->built ? d : NULL;
}

/* ---- index hooks, called after the lower operation succeeded ---------------------------- */

static void hook_attr(struct e10_inode *n, const char *xname, const uint8_t *value, size_t size)
{
	char *path;
	struct dom *d;
	struct stat st;
	int isdom;

	if (strncmp(xname, MOOB_ATTR_PREFIX, MOOB_ATTR_PREFIX_LEN))
		return;
	path = inode_path_dup(n);
	if (!path)
		return;
	pthread_rwlock_wrlock(&ixlock);
	d = dom_of(path, &isdom);
	if (d && !isdom && !fstatat(n->fd, "", &st, AT_EMPTY_PATH | AT_SYMLINK_NOFOLLOW)) {
		struct ent *e = ent_find(d, (uint64_t)st.st_ino);

		if (!e && (e = ent_add(d, (uint64_t)st.st_ino, path, ok_now(d, path))))
			ent_load_attrs(d, e);
		else if (e)
			ent_set_attr(d, e, xname + MOOB_ATTR_PREFIX_LEN, value, size);
	}
	pthread_rwlock_unlock(&ixlock);
	free(path);
}

/* mode, owner or ACL of an inode changed: a directory switches its domain to per-result checks
 * (the layer's fallback); the domain directory itself makes the domain be built again */
static void hook_perm(struct e10_inode *n)
{
	char *path = inode_path_dup(n);
	struct stat st;
	struct dom *d;
	int isdom;

	if (!path)
		return;
	pthread_rwlock_wrlock(&ixlock);
	d = dom_of(path, &isdom);
	if (d && !fstatat(n->fd, "", &st, AT_EMPTY_PATH | AT_SYMLINK_NOFOLLOW)) {
		if (isdom) {
			dom_clear(d);
		} else if (S_ISDIR(st.st_mode)) {
			d->fallback = 1;
		} else {
			struct ent *e = ent_find(d, (uint64_t)st.st_ino);

			if (e)
				e->ok = ok_now(d, path);
		}
	}
	pthread_rwlock_unlock(&ixlock);
	free(path);
}

static void hook_create(const char *path, const struct stat *st)
{
	struct dom *d;
	int isdom;

	pthread_rwlock_wrlock(&ixlock);
	d = dom_of(path, &isdom);
	if (d && !isdom && !ent_find(d, (uint64_t)st->st_ino))
		ent_add(d, (uint64_t)st->st_ino, path, ok_now(d, path));
	pthread_rwlock_unlock(&ixlock);
}

static void hook_unlink(const char *path, const struct stat *st)
{
	struct dom *d;
	int isdom;

	pthread_rwlock_wrlock(&ixlock);
	d = dom_of(path, &isdom);
	if (d && isdom) {
		dom_clear(d);
	} else if (d) {
		struct ent *e = ent_find(d, (uint64_t)st->st_ino);

		if (e && (S_ISDIR(st->st_mode) || st->st_nlink <= 1))
			ent_remove(d, e);
		else if (e)
			e->ok = 0;
	}
	pthread_rwlock_unlock(&ixlock);
}

static void hook_rename(const char *from, const char *to, const struct stat *st, int exchange)
{
	struct dom *a, *b;
	int adom, bdom;

	pthread_rwlock_wrlock(&ixlock);
	a = dom_of(from, &adom);
	b = dom_of(to, &bdom);
	if (exchange || adom || bdom || S_ISDIR(st->st_mode)) {
		/* a directory carries its subtree's paths and homogeneity: build again on demand */
		if (a)
			dom_clear(a);
		if (b)
			dom_clear(b);
	} else if (a && a == b) {
		struct ent *e = ent_find(a, (uint64_t)st->st_ino);
		char *np = strdup(to);

		if (e && np) {
			free(e->path);
			e->path = np;
			e->ok = ok_now(a, to);
		} else {
			free(np);
		}
	} else {
		struct ent *e = a ? ent_find(a, (uint64_t)st->st_ino) : NULL;

		if (e)
			ent_remove(a, e);
		if (b && !ent_find(b, (uint64_t)st->st_ino) &&
		    (e = ent_add(b, (uint64_t)st->st_ino, to, ok_now(b, to))))
			ent_load_attrs(b, e);
	}
	pthread_rwlock_unlock(&ixlock);
}

/* ---- the query ------------------------------------------------------------------------- */

struct caller {
	uid_t uid;
	gid_t gid;
	int ng;
	gid_t g[E10_MAX_GROUPS];
};

static int in_group(const struct caller *c, gid_t g)
{
	int i;

	if (c->gid == g)
		return 1;
	for (i = 0; i < c->ng; i++)
		if (c->g[i] == g)
			return 1;
	return 0;
}

/* generic_permission() and posix_acl_permission() from user space: mode bits, ACL entries with
 * their mask, the caller's uid, gid and groups. uid 0 is taken to hold CAP_DAC_OVERRIDE. */
static int emul_perm(const struct caller *c, const char *lpath, unsigned int want)
{
	unsigned char acl[1024];
	struct stat st;
	ssize_t n;
	unsigned int mask = 07, other = 0, i;
	int found = 0;

	if (lstat(lpath, &st))
		return 0;
	if (c->uid == 0)
		return 1;
	if (st.st_uid == c->uid)
		return (((unsigned int)st.st_mode >> 6) & want) == want;
	n = lgetxattr(lpath, "system.posix_acl_access", acl, sizeof acl);
	if (n >= 4 && !((n - 4) % 8) && acl[0] == 2) {
		for (i = 4; i < (unsigned int)n; i += 8) {
			unsigned int tag = (unsigned int)acl[i] | (unsigned int)acl[i + 1] << 8;
			unsigned int perm = ((unsigned int)acl[i + 2] | (unsigned int)acl[i + 3] << 8) & 07u;

			if (tag == 0x10)
				mask = perm;
			else if (tag == 0x20)
				other = perm;
		}
		for (i = 4; i < (unsigned int)n; i += 8) {
			unsigned int tag = (unsigned int)acl[i] | (unsigned int)acl[i + 1] << 8;
			unsigned int perm = ((unsigned int)acl[i + 2] | (unsigned int)acl[i + 3] << 8) & 07u;
			uint32_t id = (uint32_t)acl[i + 4] | (uint32_t)acl[i + 5] << 8 |
				      (uint32_t)acl[i + 6] << 16 | (uint32_t)acl[i + 7] << 24;

			if (tag == 0x02 && id == c->uid)	/* ACL_USER */
				return ((perm & mask) & want) == want;
		}
		for (i = 4; i < (unsigned int)n; i += 8) {
			unsigned int tag = (unsigned int)acl[i] | (unsigned int)acl[i + 1] << 8;
			unsigned int perm = ((unsigned int)acl[i + 2] | (unsigned int)acl[i + 3] << 8) & 07u;
			uint32_t id = (uint32_t)acl[i + 4] | (uint32_t)acl[i + 5] << 8 |
				      (uint32_t)acl[i + 6] << 16 | (uint32_t)acl[i + 7] << 24;
			gid_t g = tag == 0x04 ? st.st_gid : (gid_t)id;

			if ((tag == 0x04 || tag == 0x08) && in_group(c, g)) {	/* GROUP_OBJ, GROUP */
				found = 1;
				if (((perm & mask) & want) == want)
					return 1;
			}
		}
		if (found)
			return 0;
		return (other & want) == want;
	}
	if (in_group(c, st.st_gid))
		return (((unsigned int)st.st_mode >> 3) & want) == want;
	return ((unsigned int)st.st_mode & want) == want;
}

/* May the caller do want (R_OK|X_OK bits) on path (relative to the lower root, "" the root)? */
static int may(const struct caller *c, const char *path, unsigned int want)
{
	char lpath[PATH_MAX + 64];

	switch (cfg.authz) {
	case AZ_NONE:
		return 1;
	case AZ_EMUL:
		snprintf(lpath, sizeof lpath, "%s/%s", cfg.lower, path);
		return emul_perm(c, lpath, want);
	default:	/* kernel (credentials already switched) and self */
		return !faccessat(cfg.rootfd, path[0] ? path : ".", (int)want, AT_EACCESS | AT_SYMLINK_NOFOLLOW);
	}
}

/* per-query cache of directory verdicts */
#define DCACHE 512U
struct dcache {
	char *path[DCACHE];
	int ok[DCACHE];
	unsigned int n;
};

static int dir_ok(const struct caller *c, struct dcache *dc, const char *path, size_t len)
{
	char buf[PATH_MAX];
	unsigned int i;
	int ok;

	if (len >= sizeof buf)
		return 0;
	memcpy(buf, path, len);
	buf[len] = 0;
	for (i = 0; i < dc->n; i++)
		if (!strcmp(dc->path[i], buf))
			return dc->ok[i];
	ok = may(c, buf, R_OK | X_OK);
	if (dc->n < DCACHE && (dc->path[dc->n] = strdup(buf)))
		dc->ok[dc->n++] = ok;
	return ok;
}

/* read and search of every directory below the domain on the way, read of the entry */
static int entry_visible(const struct caller *c, struct dcache *dc, const struct dom *d, const char *path)
{
	size_t i;

	for (i = strlen(d->name) + 1; path[i]; i++)
		if (path[i] == '/' && !dir_ok(c, dc, path, i))
			return 0;
	return may(c, path, R_OK);
}

static int term_ok(const struct ent *e, const struct moob_query_term *t)
{
	const struct av *a = ent_av(e, t->name);
	int c;

	if (!a)
		return (t->flags & MOOB_TERM_MISSING_OK) ? 1 : 0;
	if (t->op == MOOB_OP_EXISTS)
		return 1;
	if (a->type != t->type)
		return 0;
	if (t->op == MOOB_OP_PREFIX)
		return a->len >= t->len && !memcmp(a->val, t->value, t->len);
	c = value_cmp(t->type, a->val, a->len, t->value, t->len);
	switch (t->op) {
	case MOOB_OP_EQ: return c == 0;
	case MOOB_OP_LT: return c < 0;
	case MOOB_OP_LE: return c <= 0;
	case MOOB_OP_GT: return c > 0;
	case MOOB_OP_GE: return c >= 0;
	}
	return 0;
}

/* the members of s that a term can match: [*lo, *hi) */
static void term_range(const struct aset *s, const struct moob_query_term *t, size_t *lo, size_t *hi)
{
	size_t tlo, thi;

	if (t->op == MOOB_OP_EXISTS) {
		*lo = 0;
		*hi = s->n;
		return;
	}
	tlo = type_bound(s, t->type, 0);
	thi = type_bound(s, t->type, 1);
	switch (t->op) {
	case MOOB_OP_EQ:
		*lo = set_lb(s, t->type, t->value, t->len, 0, 0, 0);
		*hi = set_lb(s, t->type, t->value, t->len, 0, 0, 1);
		break;
	case MOOB_OP_LT: *lo = tlo; *hi = set_lb(s, t->type, t->value, t->len, 0, 0, 0); break;
	case MOOB_OP_LE: *lo = tlo; *hi = set_lb(s, t->type, t->value, t->len, 0, 0, 1); break;
	case MOOB_OP_GT: *lo = set_lb(s, t->type, t->value, t->len, 0, 0, 1); *hi = thi; break;
	case MOOB_OP_GE: *lo = set_lb(s, t->type, t->value, t->len, 0, 0, 0); *hi = thi; break;
	case MOOB_OP_PREFIX: {
		size_t a = set_lb(s, t->type, t->value, t->len, 0, 0, 0), b = thi;

		*lo = a;
		while (a < b) {	/* the members with the prefix are contiguous from *lo */
			size_t mid = a + (b - a) / 2;
			const struct av *v = ent_av(s->v[mid], s->name);

			if (v->len >= t->len && !memcmp(v->val, t->value, t->len))
				a = mid + 1;
			else
				b = mid;
		}
		*hi = a;
		break;
	}
	default:
		*lo = *hi = 0;
	}
}

struct qhandle {			/* one open of the control file */
	uid_t uid;
	char *buf;
	size_t len, cap;
};

static int out_put(struct qhandle *h, const void *p, size_t n)
{
	if (h->len + n > h->cap) {
		size_t cap = h->cap ? h->cap : 4096;
		char *b;

		while (cap < h->len + n)
			cap *= 2;
		b = realloc(h->buf, cap);
		if (!b)
			return -1;
		h->buf = b;
		h->cap = cap;
	}
	memcpy(h->buf + h->len, p, n);
	h->len += n;
	return 0;
}

static int emit(struct qhandle *h, const struct ent *e)
{
	uint16_t len = (uint16_t)(strlen(e->path) < MOOB_QUERY_PATH_MAX ? strlen(e->path) : MOOB_QUERY_PATH_MAX - 1);

	return out_put(h, &e->ino, sizeof e->ino) || out_put(h, &len, sizeof len) || out_put(h, e->path, len);
}

static int valid_req(const struct e10_req *r)
{
	const struct moob_query2 *q = &r->q;
	size_t dl = strnlen(r->domain, sizeof r->domain);
	uint32_t i;

	if (dl == 0 || dl == sizeof r->domain || strchr(r->domain, '/') || !strcmp(r->domain, ".") ||
	    !strcmp(r->domain, "..") || !strcmp(r->domain, E10_CTL_NAME))
		return 0;
	if (q->nterms > MOOB_QUERY_MAX_TERMS || q->limit < 1 || q->limit > MOOB_QUERY_MAX_LIMIT)
		return 0;
	if (!q->nterms && !q->order_by[0])
		return 0;
	if (q->order_by[0] && (q->order != MOOB_ORDER_ASC && q->order != MOOB_ORDER_DESC))
		return 0;
	for (i = 0; i < q->nterms; i++)
		if (q->terms[i].op < MOOB_OP_EQ || q->terms[i].op > MOOB_OP_EXISTS ||
		    q->terms[i].len > MOOB_QUERY_VALUE_MAX || !memchr(q->terms[i].name, 0, sizeof q->terms[i].name))
			return 0;
	return 1;
}

/* Runs one request with the identity of the request that carries it; fills h. */
static void run_query(fuse_req_t req, const struct e10_req *r, struct qhandle *h)
{
	const struct fuse_ctx *ctx = fuse_req_ctx(req);
	struct e10_rep_hdr hdr = { .magic = E10_REP_MAGIC };
	struct caller c = { .uid = ctx->uid, .gid = ctx->gid };
	struct dcache dc = { .n = 0 };
	const struct moob_query2 *q = &r->q;
	const struct aset *drv = NULL;
	size_t lo = 0, hi = 0, i;
	struct dom *d;
	int switched = 0, desc = 0;
	uint32_t t;

	h->len = 0;
	out_put(h, &hdr, sizeof hdr);
	if (r->kind == E10_REQ_NULL)
		goto done;
	if (!valid_req(r)) {
		hdr.err = -EINVAL;
		goto done;
	}
	if (cfg.authz == AZ_EMUL || cfg.authz == AZ_KERNEL)
		c.ng = caller_groups(req, c.g);
	if (cfg.authz == AZ_KERNEL) {
		if (syscall(SYS_setgroups, (size_t)c.ng, c.g)) {
			hdr.err = -EPERM;
			goto done;
		}
		syscall(SYS_setfsgid, c.gid);
		syscall(SYS_setfsuid, c.uid);
		switched = 1;
	}
	/* the domain: search on the root, read and search on the domain directory */
	if (!may(&c, "", X_OK) || !may(&c, r->domain, R_OK | X_OK)) {
		hdr.err = -EACCES;
		goto done;
	}
	pthread_rwlock_rdlock(&ixlock);
	d = dom_get(r->domain, 0);
	if (!d || !d->built) {
		pthread_rwlock_unlock(&ixlock);
		pthread_rwlock_wrlock(&ixlock);
		d = dom_get(r->domain, 1);
		if (d && !d->built) {
			/* the build reads the lower as the daemon, as the layer's build does as the mounter */
			if (switched) {
				syscall(SYS_setfsuid, 0);
				syscall(SYS_setfsgid, 0);
			}
			hdr.err = dom_build(d);
			if (switched) {
				syscall(SYS_setfsgid, c.gid);
				syscall(SYS_setfsuid, c.uid);
			}
			if (hdr.err)
				dom_clear(d);
		}
		pthread_rwlock_unlock(&ixlock);
		if (!d) {
			hdr.err = -ENOMEM;
			goto done;
		}
		if (hdr.err)
			goto done;
		pthread_rwlock_rdlock(&ixlock);
	}
	/* the driver: the order attribute, else the narrowest term that cannot match a missing one */
	if (q->order_by[0]) {
		drv = dom_set(d, q->order_by, 0);
		if (drv) {
			lo = type_bound(drv, q->order_type, 0);
			hi = type_bound(drv, q->order_type, 1);
		}
		desc = q->order == MOOB_ORDER_DESC;
	} else {
		for (t = 0; t < q->nterms; t++) {
			const struct aset *s;
			size_t a = 0, b = 0;

			if (q->terms[t].flags & MOOB_TERM_MISSING_OK)
				continue;
			s = dom_set(d, q->terms[t].name, 0);
			if (s)
				term_range(s, &q->terms[t], &a, &b);
			if (!drv || b - a < hi - lo || !s) {
				drv = s;
				lo = a;
				hi = b;
			}
			if (!s)
				break;	/* nobody has the attribute: no answer */
		}
	}
	if (drv || q->order_by[0] || q->nterms) {
		size_t k, n = drv ? hi - lo : 0;
		int scan_all = !drv && !q->order_by[0];
		size_t bucket = 0;
		const struct ent *be = NULL;

		if (scan_all) {	/* every term may match a missing attribute: walk every entry */
			for (t = 0; t < q->nterms; t++)
				if (!(q->terms[t].flags & MOOB_TERM_MISSING_OK))
					scan_all = 0;
		}
		for (k = 0; ; k++) {
			const struct ent *e;

			if (scan_all) {
				while (!be && bucket < DOM_BUCKETS)
					be = d->tab[bucket++];
				if (!be)
					break;
				e = be;
				be = be->hnext;
			} else {
				if (k >= n)
					break;
				e = drv->v[desc ? hi - 1 - k : lo + k];
			}
			for (t = 0; t < q->nterms; t++)
				if (!term_ok(e, &q->terms[t]))
					break;
			if (t < q->nterms)
				continue;
			/* the per-user daemon never sees the other users' changes: it checks every result */
			if ((!e->ok || d->fallback || cfg.authz == AZ_SELF) && !entry_visible(&c, &dc, d, e->path))
				continue;
			if (hdr.count == q->limit) {
				hdr.truncated = 1;
				break;
			}
			if (emit(h, e)) {
				hdr.err = -ENOMEM;
				break;
			}
			hdr.count++;
		}
	}
	pthread_rwlock_unlock(&ixlock);
done:
	if (switched) {
		syscall(SYS_setfsuid, 0);
		syscall(SYS_setfsgid, 0);
		syscall(SYS_setgroups, (size_t)0, NULL);
	}
	for (i = 0; i < dc.n; i++)
		free(dc.path[i]);
	if (hdr.err) {
		hdr.count = hdr.truncated = 0;
		h->len = sizeof hdr;
	}
	hdr.bytes = h->len;
	memcpy(h->buf, &hdr, sizeof hdr);
}

/* ---- FUSE operations ------------------------------------------------------------------- */

static void ctl_attr(struct stat *st)
{
	memset(st, 0, sizeof *st);
	st->st_ino = 2;
	st->st_mode = S_IFREG | 0666;
	st->st_nlink = 1;
}

static int do_lookup(fuse_ino_t parent, const char *name, struct fuse_entry_param *e)
{
	struct e10_inode *p = get_inode(parent), *n;
	struct stat st;
	size_t h;
	int fd;

	memset(e, 0, sizeof *e);
	e->attr_timeout = cfg.timeout;
	e->entry_timeout = cfg.timeout;
	if (parent == FUSE_ROOT_ID && !strcmp(name, E10_CTL_NAME)) {
		ctl_attr(&e->attr);
		e->ino = (fuse_ino_t)(uintptr_t)&ctl_inode;
		e->attr_timeout = e->entry_timeout = 0;
		return 0;
	}
	fd = openat(p->fd, name, O_PATH | O_NOFOLLOW | O_CLOEXEC);
	if (fd < 0)
		return errno;
	if (fstatat(fd, "", &st, AT_EMPTY_PATH | AT_SYMLINK_NOFOLLOW)) {
		int err = errno;

		close(fd);
		return err;
	}
	h = ihash(st.st_dev, st.st_ino);
	pthread_mutex_lock(&itab_lock);
	for (n = itab[h]; n; n = n->next)
		if (n->dev == st.st_dev && n->ino == st.st_ino)
			break;
	if (n) {
		n->nlookup++;
		close(fd);
	} else {
		n = calloc(1, sizeof *n);
		if (!n || !(n->path = join(p->path, name))) {
			pthread_mutex_unlock(&itab_lock);
			free(n);
			close(fd);
			return ENOMEM;
		}
		n->fd = fd;
		n->dev = st.st_dev;
		n->ino = st.st_ino;
		n->nlookup = 1;
		n->next = itab[h];
		itab[h] = n;
	}
	pthread_mutex_unlock(&itab_lock);
	e->ino = (fuse_ino_t)(uintptr_t)n;
	e->attr = st;
	return 0;
}

static void e_lookup(fuse_req_t req, fuse_ino_t parent, const char *name)
{
	struct fuse_entry_param e;
	int err = do_lookup(parent, name, &e);

	if (err)
		fuse_reply_err(req, err);
	else
		fuse_reply_entry(req, &e);
}

static void forget_one(fuse_req_t req, fuse_ino_t ino, uint64_t nlookup)
{
	struct e10_inode *n = get_inode(ino), **pp;

	(void)req;
	if (n == &root_inode || n == &ctl_inode)
		return;
	pthread_mutex_lock(&itab_lock);
	if (n->nlookup > nlookup) {
		n->nlookup -= nlookup;
		pthread_mutex_unlock(&itab_lock);
		return;
	}
	for (pp = &itab[ihash(n->dev, n->ino)]; *pp; pp = &(*pp)->next)
		if (*pp == n) {
			*pp = n->next;
			break;
		}
	pthread_mutex_unlock(&itab_lock);
#if E10_HAS_PASSTHROUGH
	if (n->backing_id > 0)
		fuse_passthrough_close(req, n->backing_id);
#endif
	close(n->fd);
	free(n->path);
	free(n);
}

static void e_forget(fuse_req_t req, fuse_ino_t ino, uint64_t nlookup)
{
	forget_one(req, ino, nlookup);
	fuse_reply_none(req);
}

static void e_forget_multi(fuse_req_t req, size_t count, struct fuse_forget_data *forgets)
{
	size_t i;

	for (i = 0; i < count; i++)
		forget_one(req, (fuse_ino_t)forgets[i].ino, forgets[i].nlookup);
	fuse_reply_none(req);
}

static void e_getattr(fuse_req_t req, fuse_ino_t ino, struct fuse_file_info *fi)
{
	struct stat st;

	(void)fi;
	if (is_ctl(ino)) {
		ctl_attr(&st);
		fuse_reply_attr(req, &st, 0);
		return;
	}
	if (fstatat(get_inode(ino)->fd, "", &st, AT_EMPTY_PATH | AT_SYMLINK_NOFOLLOW))
		fuse_reply_err(req, errno);
	else
		fuse_reply_attr(req, &st, cfg.timeout);
}

static void e_setattr(fuse_req_t req, fuse_ino_t ino, struct stat *attr, int valid, struct fuse_file_info *fi)
{
	struct e10_inode *n = get_inode(ino);
	char pp[64];
	int rc = 0;

	if (is_ctl(ino)) {
		fuse_reply_err(req, EPERM);
		return;
	}
	procpath(pp, sizeof pp, n->fd);
	if (valid & FUSE_SET_ATTR_MODE)
		rc = fi ? fchmod((int)fi->fh, attr->st_mode) : chmod(pp, attr->st_mode);
	if (!rc && (valid & (FUSE_SET_ATTR_UID | FUSE_SET_ATTR_GID)))
		rc = fchownat(n->fd, "", (valid & FUSE_SET_ATTR_UID) ? attr->st_uid : (uid_t)-1,
			      (valid & FUSE_SET_ATTR_GID) ? attr->st_gid : (gid_t)-1,
			      AT_EMPTY_PATH | AT_SYMLINK_NOFOLLOW);
	if (!rc && (valid & FUSE_SET_ATTR_SIZE))
		rc = fi ? ftruncate((int)fi->fh, attr->st_size) : truncate(pp, attr->st_size);
	if (!rc && (valid & (FUSE_SET_ATTR_ATIME | FUSE_SET_ATTR_MTIME))) {
		struct timespec tv[2] = { { .tv_nsec = UTIME_OMIT }, { .tv_nsec = UTIME_OMIT } };

		if (valid & FUSE_SET_ATTR_ATIME_NOW)
			tv[0].tv_nsec = UTIME_NOW;
		else if (valid & FUSE_SET_ATTR_ATIME)
			tv[0] = attr->st_atim;
		if (valid & FUSE_SET_ATTR_MTIME_NOW)
			tv[1].tv_nsec = UTIME_NOW;
		else if (valid & FUSE_SET_ATTR_MTIME)
			tv[1] = attr->st_mtim;
		rc = fi ? futimens((int)fi->fh, tv) : utimensat(AT_FDCWD, pp, tv, 0);
	}
	if (rc) {
		fuse_reply_err(req, errno);
		return;
	}
	if (valid & (FUSE_SET_ATTR_MODE | FUSE_SET_ATTR_UID | FUSE_SET_ATTR_GID))
		hook_perm(n);
	e_getattr(req, ino, fi);
}

static void e_mkdir(fuse_req_t req, fuse_ino_t parent, const char *name, mode_t mode)
{
	struct fuse_entry_param e;
	int on = creds_enter(req), rc = mkdirat(get_inode(parent)->fd, name, mode), err = errno;

	creds_leave(on);
	if (rc) {
		fuse_reply_err(req, err);
		return;
	}
	err = do_lookup(parent, name, &e);
	if (err)
		fuse_reply_err(req, err);
	else
		fuse_reply_entry(req, &e);
}

static void e_unlink_common(fuse_req_t req, fuse_ino_t parent, const char *name, int flags)
{
	struct e10_inode *p = get_inode(parent);
	struct stat st;
	char *path;

	if (parent == FUSE_ROOT_ID && !strcmp(name, E10_CTL_NAME)) {
		fuse_reply_err(req, EPERM);
		return;
	}
	if (fstatat(p->fd, name, &st, AT_SYMLINK_NOFOLLOW)) {
		fuse_reply_err(req, errno);
		return;
	}
	if (unlinkat(p->fd, name, flags)) {
		fuse_reply_err(req, errno);
		return;
	}
	path = inode_path_dup(p);
	if (path) {
		char *full = join(path, name);

		if (full)
			hook_unlink(full, &st);
		free(full);
		free(path);
	}
	fuse_reply_err(req, 0);
}

static void e_unlink(fuse_req_t req, fuse_ino_t parent, const char *name)
{
	e_unlink_common(req, parent, name, 0);
}

static void e_rmdir(fuse_req_t req, fuse_ino_t parent, const char *name)
{
	e_unlink_common(req, parent, name, AT_REMOVEDIR);
}

/* every known inode at or below old takes the new prefix */
static void rename_paths(const char *from, const char *to)
{
	size_t fl = strlen(from), i;

	pthread_mutex_lock(&itab_lock);
	for (i = 0; i < ITAB_SIZE; i++) {
		struct e10_inode *n;

		for (n = itab[i]; n; n = n->next) {
			if (strncmp(n->path, from, fl) || (n->path[fl] && n->path[fl] != '/'))
				continue;
			{
				char *np = malloc(strlen(to) + strlen(n->path) - fl + 1);

				if (!np)
					continue;
				sprintf(np, "%s%s", to, n->path + fl);
				free(n->path);
				n->path = np;
			}
		}
	}
	pthread_mutex_unlock(&itab_lock);
}

static void e_rename(fuse_req_t req, fuse_ino_t parent, const char *name, fuse_ino_t newparent,
		     const char *newname, unsigned int flags)
{
	struct e10_inode *p = get_inode(parent), *np = get_inode(newparent);
	struct stat st, tst;
	char *pp, *npp, *from = NULL, *to = NULL;
	int target = 0;

	if (is_ctl(parent) || is_ctl(newparent) ||
	    (parent == FUSE_ROOT_ID && !strcmp(name, E10_CTL_NAME)) ||
	    (newparent == FUSE_ROOT_ID && !strcmp(newname, E10_CTL_NAME))) {
		fuse_reply_err(req, EPERM);
		return;
	}
	if (fstatat(p->fd, name, &st, AT_SYMLINK_NOFOLLOW)) {
		fuse_reply_err(req, errno);
		return;
	}
	target = !fstatat(np->fd, newname, &tst, AT_SYMLINK_NOFOLLOW);
	if (syscall(SYS_renameat2, p->fd, name, np->fd, newname, flags)) {
		fuse_reply_err(req, errno);
		return;
	}
	pp = inode_path_dup(p);
	npp = inode_path_dup(np);
	if (pp && npp && (from = join(pp, name)) && (to = join(npp, newname))) {
		if (target && !(flags & RENAME_EXCHANGE) && (tst.st_dev != st.st_dev || tst.st_ino != st.st_ino))
			hook_unlink(to, &tst);
		rename_paths(from, to);
		hook_rename(from, to, &st, (flags & RENAME_EXCHANGE) != 0);
	}
	free(from);
	free(to);
	free(pp);
	free(npp);
	fuse_reply_err(req, 0);
}

/* With the writeback cache the kernel may read a file opened for writing only, and it applies
 * O_APPEND itself (passthrough_hp.cc does the same). */
static int open_flags(int flags)
{
	if (cfg.timeout > 0 && !cfg.passthrough) {
		if ((flags & O_ACCMODE) == O_WRONLY)
			flags = (flags & ~O_ACCMODE) | O_RDWR;
		flags &= ~O_APPEND;
	}
	return flags;
}

static void setup_passthrough(fuse_req_t req, struct e10_inode *n, int fd, struct fuse_file_info *fi)
{
#if E10_HAS_PASSTHROUGH
	if (!cfg.passthrough)
		return;
	pthread_mutex_lock(&itab_lock);
	if (n->backing_id <= 0)
		n->backing_id = fuse_passthrough_open(req, fd);
	if (n->backing_id > 0) {
		fi->backing_id = n->backing_id;
		fi->keep_cache = 0;
	}
	pthread_mutex_unlock(&itab_lock);
#else
	(void)req; (void)n; (void)fd; (void)fi;
#endif
}

static void e_create(fuse_req_t req, fuse_ino_t parent, const char *name, mode_t mode, struct fuse_file_info *fi)
{
	struct fuse_entry_param e;
	int on, fd, err;

	if (parent == FUSE_ROOT_ID && !strcmp(name, E10_CTL_NAME)) {
		fuse_reply_err(req, EEXIST);
		return;
	}
	on = creds_enter(req);
	fd = openat(get_inode(parent)->fd, name, (open_flags(fi->flags) | O_CREAT | O_CLOEXEC) & ~O_NOFOLLOW, mode);
	err = errno;
	creds_leave(on);
	if (fd < 0) {
		fuse_reply_err(req, err);
		return;
	}
	err = do_lookup(parent, name, &e);
	if (err) {
		close(fd);
		fuse_reply_err(req, err);
		return;
	}
	fi->fh = (uint64_t)fd;
	setup_passthrough(req, get_inode(e.ino), fd, fi);
	{
		char *path = inode_path_dup(get_inode(e.ino));

		if (path)
			hook_create(path, &e.attr);
		free(path);
	}
	fuse_reply_create(req, &e, fi);
}

static void e_open(fuse_req_t req, fuse_ino_t ino, struct fuse_file_info *fi)
{
	struct e10_inode *n = get_inode(ino);
	char pp[64];
	int fd;

	if (n == &ctl_inode) {
		struct qhandle *h = calloc(1, sizeof *h);

		if (h && !(h->buf = malloc(4096))) {
			free(h);
			h = NULL;
		}
		if (!h) {
			fuse_reply_err(req, ENOMEM);
			return;
		}
		h->cap = 4096;
		h->uid = fuse_req_ctx(req)->uid;
		fi->fh = (uint64_t)(uintptr_t)h;
		fi->direct_io = 1;
		fi->nonseekable = 0;
		fuse_reply_open(req, fi);
		return;
	}
	procpath(pp, sizeof pp, n->fd);
	fd = open(pp, (open_flags(fi->flags) & ~(O_NOFOLLOW | O_CREAT)) | O_CLOEXEC);
	if (fd < 0) {
		fuse_reply_err(req, errno);
		return;
	}
	fi->fh = (uint64_t)fd;
	fi->keep_cache = cfg.timeout > 0;
	setup_passthrough(req, n, fd, fi);
	fuse_reply_open(req, fi);
}

static void e_read(fuse_req_t req, fuse_ino_t ino, size_t size, off_t off, struct fuse_file_info *fi)
{
	if (is_ctl(ino)) {
		struct qhandle *h = (struct qhandle *)(uintptr_t)fi->fh;

		if (h->uid != fuse_req_ctx(req)->uid) {
			fuse_reply_err(req, EACCES);
			return;
		}
		if (off < 0 || (size_t)off >= h->len)
			fuse_reply_buf(req, NULL, 0);
		else
			fuse_reply_buf(req, h->buf + off, h->len - (size_t)off < size ? h->len - (size_t)off : size);
		return;
	}
	{
		struct fuse_bufvec buf = FUSE_BUFVEC_INIT(size);

		buf.buf[0].flags = (enum fuse_buf_flags)(FUSE_BUF_IS_FD | FUSE_BUF_FD_SEEK);
		buf.buf[0].fd = (int)fi->fh;
		buf.buf[0].pos = off;
		fuse_reply_data(req, &buf, FUSE_BUF_SPLICE_MOVE);
	}
}

static void e_write(fuse_req_t req, fuse_ino_t ino, const char *data, size_t size, off_t off,
		    struct fuse_file_info *fi)
{
	ssize_t n;

	if (is_ctl(ino)) {
		struct qhandle *h = (struct qhandle *)(uintptr_t)fi->fh;
		struct e10_req r;

		if (size != sizeof r || off != 0) {
			fuse_reply_err(req, EINVAL);
			return;
		}
		memcpy(&r, data, sizeof r);
		if (r.magic != E10_REQ_MAGIC) {
			fuse_reply_err(req, EINVAL);
			return;
		}
		h->uid = fuse_req_ctx(req)->uid;
		run_query(req, &r, h);
		fuse_reply_write(req, size);
		return;
	}
	n = pwrite((int)fi->fh, data, size, off);
	if (n < 0)
		fuse_reply_err(req, errno);
	else
		fuse_reply_write(req, (size_t)n);
}

static void e_flush(fuse_req_t req, fuse_ino_t ino, struct fuse_file_info *fi)
{
	if (!is_ctl(ino))
		close(dup((int)fi->fh));
	fuse_reply_err(req, 0);
}

static void e_release(fuse_req_t req, fuse_ino_t ino, struct fuse_file_info *fi)
{
	if (is_ctl(ino)) {
		struct qhandle *h = (struct qhandle *)(uintptr_t)fi->fh;

		free(h->buf);
		free(h);
	} else {
		close((int)fi->fh);
	}
	fuse_reply_err(req, 0);
}

static void e_fsync(fuse_req_t req, fuse_ino_t ino, int datasync, struct fuse_file_info *fi)
{
	int rc = is_ctl(ino) ? 0 : datasync ? fdatasync((int)fi->fh) : fsync((int)fi->fh);

	fuse_reply_err(req, rc ? errno : 0);
}

struct dirh {
	DIR *dp;
	off_t offset;
	struct dirent *entry;
};

static void e_opendir(fuse_req_t req, fuse_ino_t ino, struct fuse_file_info *fi)
{
	struct dirh *d = calloc(1, sizeof *d);
	int fd;

	if (!d || is_ctl(ino)) {
		free(d);
		fuse_reply_err(req, d ? ENOTDIR : ENOMEM);
		return;
	}
	fd = openat(get_inode(ino)->fd, ".", O_RDONLY | O_DIRECTORY | O_CLOEXEC);
	if (fd < 0 || !(d->dp = fdopendir(fd))) {
		int err = errno;

		if (fd >= 0)
			close(fd);
		free(d);
		fuse_reply_err(req, err);
		return;
	}
	fi->fh = (uint64_t)(uintptr_t)d;
	fi->keep_cache = cfg.timeout > 0;
	fuse_reply_open(req, fi);
}

static void e_readdir(fuse_req_t req, fuse_ino_t ino, size_t size, off_t off, struct fuse_file_info *fi)
{
	struct dirh *d = (struct dirh *)(uintptr_t)fi->fh;
	char *buf = calloc(1, size ? size : 1), *p = buf;
	size_t rem = size;

	(void)ino;
	if (!buf) {
		fuse_reply_err(req, ENOMEM);
		return;
	}
	if (off != d->offset) {
		seekdir(d->dp, off);
		d->entry = NULL;
		d->offset = off;
	}
	for (;;) {
		struct stat st;
		size_t sz;
		off_t next;

		if (!d->entry) {
			errno = 0;
			d->entry = readdir(d->dp);
			if (!d->entry) {
				if (errno && p == buf) {
					free(buf);
					fuse_reply_err(req, errno);
					return;
				}
				break;
			}
		}
		memset(&st, 0, sizeof st);
		st.st_ino = d->entry->d_ino;
		st.st_mode = (mode_t)((unsigned int)d->entry->d_type << 12);
		next = d->entry->d_off;
		sz = fuse_add_direntry(req, p, rem, d->entry->d_name, &st, next);
		if (sz > rem)
			break;
		p += sz;
		rem -= sz;
		d->entry = NULL;
		d->offset = next;
	}
	fuse_reply_buf(req, buf, size - rem);
	free(buf);
}

static void e_releasedir(fuse_req_t req, fuse_ino_t ino, struct fuse_file_info *fi)
{
	struct dirh *d = (struct dirh *)(uintptr_t)fi->fh;

	(void)ino;
	closedir(d->dp);
	free(d);
	fuse_reply_err(req, 0);
}

static void e_fsyncdir(fuse_req_t req, fuse_ino_t ino, int datasync, struct fuse_file_info *fi)
{
	struct dirh *d = (struct dirh *)(uintptr_t)fi->fh;
	int fd = dirfd(d->dp), rc = datasync ? fdatasync(fd) : fsync(fd);

	(void)ino;
	fuse_reply_err(req, rc ? errno : 0);
}

static void e_statfs(fuse_req_t req, fuse_ino_t ino)
{
	struct statvfs sv;

	(void)ino;
	if (fstatvfs(cfg.rootfd, &sv))
		fuse_reply_err(req, errno);
	else
		fuse_reply_statfs(req, &sv);
}

/* The control file has no attributes: ENODATA, not ENOTSUP, since the kernel reads its ACL
 * (FUSE_CAP_POSIX_ACL) and fails the open on any other error (__fuse_get_acl() in fs/fuse/acl.c). */
static int xattr_inode(fuse_req_t req, fuse_ino_t ino, char *pp, size_t n)
{
	if (is_ctl(ino)) {
		fuse_reply_err(req, ENODATA);
		return -1;
	}
	procpath(pp, n, get_inode(ino)->fd);
	return 0;
}

static void e_setxattr(fuse_req_t req, fuse_ino_t ino, const char *name, const char *value,
		       size_t size, int flags)
{
	char pp[64];

	if (xattr_inode(req, ino, pp, sizeof pp))
		return;
	if (!strncmp(name, MOOB_ATTR_PREFIX, MOOB_ATTR_PREFIX_LEN)) {
		/* the layer's write-time validation, with the same code (promise 4 of ADR-0011) */
		const char *an = name + MOOB_ATTR_PREFIX_LEN;

		if (moob_attr_name_reserved(an, strlen(an)) && ino == FUSE_ROOT_ID) {
			fuse_reply_err(req, EPERM);
			return;
		}
		if (!moob_attr_name_ok(an, strlen(an)) ||
		    moob_attr_validate((const ma_u8 *)value, size) != MOOB_ATTR_OK) {
			fuse_reply_err(req, EINVAL);
			return;
		}
	}
	if (setxattr(pp, name, value, size, flags)) {
		fuse_reply_err(req, errno);
		return;
	}
	if (!strcmp(name, "system.posix_acl_access"))
		hook_perm(get_inode(ino));
	else
		hook_attr(get_inode(ino), name, (const uint8_t *)value, size);
	fuse_reply_err(req, 0);
}

/*
 * The one-trip channel (bench/e10/e10.h): the request in the name, the answer as the value. The
 * answer buffer is per worker thread and reused, as the two-trip channel reuses one per open.
 */
static __thread struct qhandle xq;
static pthread_key_t xq_key;		/* frees xq when libfuse retires an idle worker */
static pthread_once_t xq_once = PTHREAD_ONCE_INIT;

static void xq_free(void *p)
{
	free(p);
}

static void xq_init(void)
{
	pthread_key_create(&xq_key, xq_free);
}

static void ctl_getxattr(fuse_req_t req, const char *name, size_t size)
{
	struct e10_req r;
	char *old = xq.buf;

	pthread_once(&xq_once, xq_init);
	if (e10_req_decode(name + sizeof(E10_XATTR_PREFIX) - 1, &r)) {
		fuse_reply_err(req, EINVAL);
		return;
	}
	run_query(req, &r, &xq);
	if (xq.buf != old)
		pthread_setspecific(xq_key, xq.buf);
	if (!size)
		fuse_reply_xattr(req, xq.len);
	else if (xq.len > size)
		fuse_reply_err(req, ERANGE);
	else
		fuse_reply_buf(req, xq.buf, xq.len);
}

static void e_getxattr(fuse_req_t req, fuse_ino_t ino, const char *name, size_t size)
{
	char pp[64], *buf;
	ssize_t n;

	if (is_ctl(ino) && !strncmp(name, E10_XATTR_PREFIX, sizeof(E10_XATTR_PREFIX) - 1)) {
		ctl_getxattr(req, name, size);
		return;
	}
	if (xattr_inode(req, ino, pp, sizeof pp))
		return;
	if (!size) {
		n = getxattr(pp, name, NULL, 0);
		if (n < 0)
			fuse_reply_err(req, errno);
		else
			fuse_reply_xattr(req, (size_t)n);
		return;
	}
	buf = malloc(size);
	if (!buf) {
		fuse_reply_err(req, ENOMEM);
		return;
	}
	n = getxattr(pp, name, buf, size);
	if (n < 0)
		fuse_reply_err(req, errno);
	else
		fuse_reply_buf(req, buf, (size_t)n);
	free(buf);
}

static void e_listxattr(fuse_req_t req, fuse_ino_t ino, size_t size)
{
	char pp[64], *buf;
	ssize_t n;

	if (is_ctl(ino)) {
		if (size)
			fuse_reply_buf(req, NULL, 0);
		else
			fuse_reply_xattr(req, 0);
		return;
	}
	if (xattr_inode(req, ino, pp, sizeof pp))
		return;
	if (!size) {
		n = listxattr(pp, NULL, 0);
		if (n < 0)
			fuse_reply_err(req, errno);
		else
			fuse_reply_xattr(req, (size_t)n);
		return;
	}
	buf = malloc(size);
	if (!buf) {
		fuse_reply_err(req, ENOMEM);
		return;
	}
	n = listxattr(pp, buf, size);
	if (n < 0)
		fuse_reply_err(req, errno);
	else
		fuse_reply_buf(req, buf, (size_t)n);
	free(buf);
}

static void e_removexattr(fuse_req_t req, fuse_ino_t ino, const char *name)
{
	char pp[64];

	if (xattr_inode(req, ino, pp, sizeof pp))
		return;
	if (removexattr(pp, name)) {
		fuse_reply_err(req, errno);
		return;
	}
	if (!strcmp(name, "system.posix_acl_access"))
		hook_perm(get_inode(ino));
	else
		hook_attr(get_inode(ino), name, NULL, 0);
	fuse_reply_err(req, 0);
}

#if E10_LIBFUSE_AT_LEAST(3, 17)
static int want(struct fuse_conn_info *c, uint64_t f)
{
	return fuse_set_feature_flag(c, f);
}
#else
static int want(struct fuse_conn_info *c, uint64_t f)
{
	if (!(c->capable & (unsigned int)f))
		return 0;
	c->want |= (unsigned int)f;
	return 1;
}
#endif

static void e_init(void *userdata, struct fuse_conn_info *conn)
{
	int acl, pt = 0;

	(void)userdata;
	acl = want(conn, FUSE_CAP_POSIX_ACL);
#if E10_HAS_PASSTHROUGH
	if (cfg.passthrough && !(pt = want(conn, FUSE_CAP_PASSTHROUGH)))
		cfg.passthrough = 0;
#else
	cfg.passthrough = 0;
#endif
	if (cfg.timeout > 0 && !cfg.passthrough)
		want(conn, FUSE_CAP_WRITEBACK_CACHE);	/* as passthrough_hp: they conflict */
	want(conn, FUSE_CAP_SPLICE_READ);
	want(conn, FUSE_CAP_SPLICE_WRITE);
	want(conn, FUSE_CAP_SPLICE_MOVE);
	printf("E10FS_INIT proto=%u.%u posix_acl=%d passthrough=%d uring_requested=%d\n",
	       conn->proto_major, conn->proto_minor, acl, pt, cfg.uring);
	fflush(stdout);
}

static const struct fuse_lowlevel_ops ops = {
	.init = e_init,
	.lookup = e_lookup,
	.forget = e_forget,
	.forget_multi = e_forget_multi,
	.getattr = e_getattr,
	.setattr = e_setattr,
	.mkdir = e_mkdir,
	.unlink = e_unlink,
	.rmdir = e_rmdir,
	.rename = e_rename,
	.create = e_create,
	.open = e_open,
	.read = e_read,
	.write = e_write,
	.flush = e_flush,
	.release = e_release,
	.fsync = e_fsync,
	.opendir = e_opendir,
	.readdir = e_readdir,
	.releasedir = e_releasedir,
	.fsyncdir = e_fsyncdir,
	.statfs = e_statfs,
	.setxattr = e_setxattr,
	.getxattr = e_getxattr,
	.listxattr = e_listxattr,
	.removexattr = e_removexattr,
};

static void usage(void)
{
	fprintf(stderr, "usage: e10fs [--authz none|emul|kernel|self] [--passthrough] [--uring] [--threads N]\n"
			"             [--timeout SECONDS] [--debug] LOWER MOUNTPOINT\n");
	exit(64);
}

int main(int argc, char **argv)
{
	struct fuse_args args = FUSE_ARGS_INIT(0, NULL);
	struct fuse_loop_config *lc;
	struct fuse_session *se;
	struct rlimit rl;
	char opts[256];
	int a, rc = 1, authz = -1;

	for (a = 1; a < argc && argv[a][0] == '-' && argv[a][1] == '-'; a++) {
		if (!strcmp(argv[a], "--authz") && a + 1 < argc) {
			for (authz = 0; authz < 4 && strcmp(argv[a + 1], authz_names[authz]); authz++)
				;
			if (authz == 4)
				usage();
			a++;
		} else if (!strcmp(argv[a], "--passthrough")) {
			cfg.passthrough = 1;
		} else if (!strcmp(argv[a], "--uring")) {
			cfg.uring = 1;
		} else if (!strcmp(argv[a], "--threads") && a + 1 < argc) {
			cfg.threads = atoi(argv[++a]);
		} else if (!strcmp(argv[a], "--timeout") && a + 1 < argc) {
			cfg.timeout = atof(argv[++a]);
		} else if (!strcmp(argv[a], "--debug")) {
			cfg.debug = 1;
		} else {
			usage();
		}
	}
	if (argc - a != 2)
		usage();
	cfg.lower = argv[a];
	cfg.privileged = geteuid() == 0;
	cfg.authz = authz >= 0 ? (enum authz)authz : cfg.privileged ? AZ_KERNEL : AZ_SELF;
	if (cfg.authz == AZ_KERNEL && !cfg.privileged) {
		fprintf(stderr, "e10fs: --authz kernel switches credentials and needs root\n");
		return 64;
	}
	if (cfg.authz == AZ_SELF && cfg.privileged) {
		fprintf(stderr, "e10fs: --authz self is the per-user daemon; run it as that user\n");
		return 64;
	}
#if !E10_HAS_PASSTHROUGH
	if (cfg.passthrough)
		fprintf(stderr, "e10fs: libfuse %d.%d has no passthrough API (3.17); running without\n",
			FUSE_MAJOR_VERSION, FUSE_MINOR_VERSION);
	cfg.passthrough = 0;
#endif
#if !E10_HAS_URING
	if (cfg.uring) {
		fprintf(stderr, "e10fs: libfuse %d.%d has no io_uring transport (3.18); see bench/e10/libfuse-build.sh\n",
			FUSE_MAJOR_VERSION, FUSE_MINOR_VERSION);
		return 64;
	}
#endif
	if (!getrlimit(RLIMIT_NOFILE, &rl)) {
		rl.rlim_cur = rl.rlim_max;
		setrlimit(RLIMIT_NOFILE, &rl);
	}
	root_inode.fd = open(cfg.lower, O_PATH | O_CLOEXEC);
	cfg.rootfd = open(cfg.lower, O_RDONLY | O_DIRECTORY | O_CLOEXEC);
	root_inode.path = strdup("");
	root_inode.nlookup = 2;
	if (root_inode.fd < 0 || cfg.rootfd < 0 || !root_inode.path) {
		perror(cfg.lower);
		return 1;
	}
	snprintf(opts, sizeof opts, "default_permissions,fsname=e10fs,subtype=e10%s%s",
		 cfg.privileged ? ",allow_other" : "", cfg.uring ? ",io_uring" : "");
	if (fuse_opt_add_arg(&args, argv[0]) || fuse_opt_add_arg(&args, "-o") || fuse_opt_add_arg(&args, opts) ||
	    (cfg.debug && fuse_opt_add_arg(&args, "-odebug")))
		return 1;
	se = fuse_session_new(&args, &ops, sizeof ops, NULL);
	if (!se)
		return 1;
	if (fuse_set_signal_handlers(se))
		goto out_session;
	umask(0);
	if (fuse_session_mount(se, argv[a + 1]))
		goto out_signals;
	printf("E10FS_READY pid=%d authz=%s passthrough_requested=%d uring=%d libfuse=%d.%d lower=%s\n",
	       (int)getpid(), authz_names[cfg.authz], cfg.passthrough, cfg.uring,
	       FUSE_MAJOR_VERSION, FUSE_MINOR_VERSION, cfg.lower);
	fflush(stdout);
	lc = fuse_loop_cfg_create();
	if (!lc)
		goto out_unmount;
	if (cfg.threads > 0)
		fuse_loop_cfg_set_max_threads(lc, (unsigned int)cfg.threads);
	rc = fuse_session_loop_mt(se, lc) ? 1 : 0;
	fuse_loop_cfg_destroy(lc);
out_unmount:
	fuse_session_unmount(se);
out_signals:
	fuse_remove_signal_handlers(se);
out_session:
	fuse_session_destroy(se);
	fuse_opt_free_args(&args);
	return rc;
}
