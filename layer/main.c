// SPDX-License-Identifier: GPL-2.0-only
/*
 * MoobFS memory layer: a stacked filesystem over one directory of a lower filesystem (ext4,
 * btrfs or XFS). This file holds the pass-through (inodes, dentries, name, file and directory
 * operations, typed attribute validation, mount); index.c holds the attribute index and the
 * query ioctls. Stacking approach: ADR-0007; credential model: ADR-0011.
 *
 * Patterns follow fs/ecryptfs (one upper inode per lower inode, lower path
 * kept in dentry fsdata) and fs/overlayfs (I/O delegated through
 * fs/backing-file.c, mounter credentials for backing I/O).
 */
#include <linux/module.h>
#include <linux/fs.h>
#include <linux/fs_context.h>
#include <linux/fs_parser.h>
#include <linux/fs_stack.h>
#include <linux/backing-file.h>
#include <linux/namei.h>
#include <linux/mount.h>
#include <linux/file.h>
#include <linux/mm.h>
#include <linux/slab.h>
#include <linux/statfs.h>
#include <linux/cred.h>
#include <linux/uio.h>
#include <linux/splice.h>
#include <linux/seq_file.h>
#include <linux/xattr.h>
#include <linux/fiemap.h>
#include <linux/fileattr.h>
#include <linux/posix_acl.h>
#include <linux/posix_acl_xattr.h>
#include <linux/delay.h>
#include "moobfs_attr.h"

#include "moobl.h"
#include "moobl_compat.h"
#include "moobfs_ioctl.h"

static struct kmem_cache *moobl_inode_cache;

/*
 * Attribute copy for unlocked paths (getattr, revalidate, after I/O). It
 * deliberately leaves i_nlink alone: set_nlink() is not safe against
 * concurrent callers and corrupts the superblock's remove count when two
 * CPUs race on the same inode. Link counts change only in the name
 * operations below, which the VFS serializes with the parent's lock.
 */
#define MOOBL_COPY_I_FLAGS (S_SYNC | S_NOATIME | S_APPEND | S_IMMUTABLE)

static void moobl_copy_attr(struct inode *dest, const struct inode *src)
{
	dest->i_mode = src->i_mode;
	dest->i_uid = src->i_uid;
	dest->i_gid = src->i_gid;
	dest->i_rdev = src->i_rdev;
	dest->i_blkbits = src->i_blkbits;
	/* only the flags the VFS enforces on this inode; the rest describe the lower's own state */
	inode_set_flags(dest, src->i_flags & MOOBL_COPY_I_FLAGS, MOOBL_COPY_I_FLAGS);
	fsstack_copy_attr_times(dest, src);
	fsstack_copy_inode_size(dest, (struct inode *)src);
}

/*
 * moobl_copy_attr() and the link count, where fsstack_copy_attr_all() was used: that one copies
 * the lower's whole i_flags word, which journal 0079 masks everywhere else (V8, journal 0155).
 */
static void moobl_copy_attr_nlink(struct inode *dest, const struct inode *src)
{
	moobl_copy_attr(dest, src);
	set_nlink(dest, src->i_nlink);
}

static int moobl_set_lower_path(struct dentry *dentry, struct vfsmount *mnt,
				struct dentry *lower_dentry)
{
	struct moobl_dentry *info = kzalloc(sizeof(*info), GFP_KERNEL);

	if (!info)
		return -ENOMEM;
	info->lower.mnt = mntget(mnt);
	info->lower.dentry = lower_dentry;	/* reference transferred */
	dentry->d_fsdata = info;
	return 0;
}

/* ---- inodes ----------------------------------------------------------- */

static const struct inode_operations moobl_dir_iops;
static const struct inode_operations moobl_file_iops;
static const struct inode_operations moobl_special_iops;
static const struct inode_operations moobl_symlink_iops;
static const struct file_operations moobl_dir_fops;
static const struct file_operations moobl_file_fops;

/*
 * An open file of the layer: the lower file, the credentials of its writes (moobl_wcred_get),
 * and the buffer its queries fill before copying out (moobl_qbuf_get)
 */
struct moobl_file {
	struct file *real;
	spinlock_t lock;
	const struct cred *wcred;	/* last write credentials built, or NULL */
	void *qbuf;			/* kept between queries, qcap bytes */
	size_t qcap;
	bool qbusy;			/* qbuf lent to a query now */
};

static struct file *moobl_real(const struct file *file)
{
	return ((struct moobl_file *)file->private_data)->real;
}

/*
 * F_SETFL changes the layer file after open; the backing file must follow it. O_NOATIME too,
 * beyond overlayfs's mask: the lower's mount decides access times (journal 0079), open passes the
 * flag to the backing file once the VFS checked ownership on the layer inode, and setfl() makes
 * the same check before a later change (V7, journal 0155; journal 0224).
 */
#define MOOBL_SETFL_MASK (O_APPEND | O_NONBLOCK | O_NDELAY | O_DIRECT | O_NOATIME)

static int moobl_sync_flags(struct file *file)
{
	struct file *real = moobl_real(file);
	unsigned int flags = READ_ONCE(file->f_flags) & MOOBL_SETFL_MASK;
	int err;

	if (!((flags ^ READ_ONCE(real->f_flags)) & MOOBL_SETFL_MASK))
		return 0;
	if (((flags ^ real->f_flags) & O_APPEND) && IS_APPEND(file_inode(real)))
		return -EPERM;
	if ((flags & O_DIRECT) && !(real->f_mode & FMODE_CAN_ODIRECT))
		return -EINVAL;
	if (real->f_op->check_flags) {
		err = real->f_op->check_flags(flags);
		if (err)
			return err;
	}
	spin_lock(&real->f_lock);
	real->f_flags = (real->f_flags & ~MOOBL_SETFL_MASK) | flags;
	real->f_iocb_flags = iocb_flags(real);
	spin_unlock(&real->f_lock);
	return 0;
}

static const struct address_space_operations moobl_aops = {
	/* Data never lives in this mapping; mmap is delegated to the lower file. */
	.direct_IO = noop_direct_IO,
};

static int moobl_inode_test(struct inode *inode, void *lower)
{
	return moobl_lower_inode(inode) == lower;
}

static int moobl_inode_set(struct inode *inode, void *data)
{
	struct inode *lower = data;

	MOOBL_I(inode)->lower = lower;
	moobl_copy_attr_nlink(inode, lower);
	fsstack_copy_inode_size(inode, lower);
	inode->i_ino = lower->i_ino;
	/* with i_ino, what moobl_find_cached_inode() matches: a layer field, see there */
	inode->i_generation = READ_ONCE(lower->i_generation);
#ifdef CONFIG_FS_POSIX_ACL
	/*
	 * ACLs are the lower's. The VFS would otherwise remember here the first one it
	 * read and return it after the lower's changed.
	 */
	inode->i_acl = ACL_DONT_CACHE;
	inode->i_default_acl = ACL_DONT_CACHE;
#endif
	inode->i_mapping->a_ops = &moobl_aops;
	if (S_ISDIR(inode->i_mode)) {
		inode->i_op = &moobl_dir_iops;
		inode->i_fop = &moobl_dir_fops;
	} else if (S_ISREG(inode->i_mode)) {
		inode->i_op = &moobl_file_iops;
		inode->i_fop = &moobl_file_fops;
	} else if (S_ISLNK(inode->i_mode)) {
		inode->i_op = &moobl_symlink_iops;
	} else {
		/*
		 * Devices, FIFOs and sockets. Devices cannot be opened (SB_I_NODEV); a FIFO or a
		 * socket opened through the layer is its own endpoint, not the lower's (V9, 0155).
		 */
		inode->i_op = &moobl_special_iops;
		init_special_inode(inode, inode->i_mode, lower->i_rdev);
	}
	return 0;
}

/* Returns a referenced upper inode for the lower inode, taking a reference on lower. */
static struct inode *moobl_get_inode(struct super_block *sb, struct inode *lower)
{
	struct inode *inode;

	if (lower->i_sb != MOOBL_SB(sb)->lower.dentry->d_sb)
		return ERR_PTR(-EXDEV);
	ihold(lower);
	/* hashed by inode number, so that moobl_find_cached_inode() can find it from a record */
	inode = iget5_locked(sb, lower->i_ino, moobl_inode_test, moobl_inode_set, lower);
	if (!inode) {
		iput(lower);
		return ERR_PTR(-ENOMEM);
	}
	if (!moobl_inode_is_new(inode)) {
		iput(lower);	/* existing upper inode already holds its reference */
	} else {
		unlock_new_inode(inode);
		moobl_index_inode_cached(sb, inode);
	}
	return inode;
}

struct moobl_ino_gen {
	u64 ino;
	u32 gen;
};

/*
 * find_inode() calls the test before it checks I_FREEING, and an inode being evicted may
 * already have dropped its lower inode (moobl_evict_inode), so the test reads only fields of
 * the layer inode itself, whose memory stays valid under the RCU walk of the hash.
 */
static int moobl_ino_gen_test(struct inode *inode, void *data)
{
	const struct moobl_ino_gen *k = data;

	return inode->i_ino == k->ino && inode->i_generation == k->gen;
}

/*
 * The layer inode of lower inode (ino, gen) if it is in memory, referenced; NULL otherwise.
 * May sleep: ilookup5() waits for an inode being made or freed. An inode whose lower
 * generation changed after it was made (FS_IOC_SETVERSION on ext4) is not found; the caller
 * then uses the recorded name. The lower filesystem's numbers are unique within the one lower
 * superblock moobl_get_inode() accepts, except across btrfs subvolumes, which the index keys
 * by number alone in any case.
 */
struct inode *moobl_find_cached_inode(struct super_block *sb, u64 ino, u32 gen)
{
	struct moobl_ino_gen k = { .ino = ino, .gen = gen };

	return ilookup5(sb, ino, moobl_ino_gen_test, &k);
}

static struct inode *moobl_alloc_inode(struct super_block *sb)
{
	struct moobl_inode *mi = alloc_inode_sb(sb, moobl_inode_cache, GFP_KERNEL);

	if (!mi)
		return NULL;
	mi->lower = NULL;
	return &mi->vfs_inode;
}

static void moobl_free_inode(struct inode *inode)
{
	kmem_cache_free(moobl_inode_cache, MOOBL_I(inode));
}

/*
 * Called under inode->i_lock on the last reference. A layer inode whose lower inode has no link
 * left (removed behind the layer) is evicted at once, which drops the reference that otherwise
 * keeps the lower inode, and its blocks, until memory reclaim (V5, journal 0155). Linked inodes
 * keep the default caching: overlayfs and FUSE evict every inode (generic_delete_inode), which
 * would also cost the index the upper link of every inode that loses its dentries (journal 0224).
 */
static int moobl_drop_inode(struct inode *inode)
{
	struct inode *lower = moobl_lower_inode(inode);

	return moobl_generic_drop(inode) || (lower && !READ_ONCE(lower->i_nlink));
}

static void moobl_evict_inode(struct inode *inode)
{
	truncate_inode_pages_final(&inode->i_data);
	clear_inode(inode);
	if (moobl_lower_inode(inode))
		iput(moobl_lower_inode(inode));	/* the index holds no pointer to inode (ADR-0038) */
}

static int moobl_statfs(struct dentry *dentry, struct kstatfs *buf)
{
	int err = vfs_statfs(moobl_lower_path(dentry), buf);

	if (!err)
		buf->f_type = MOOBL_SUPER_MAGIC;
	return err;
}

static int moobl_show_options(struct seq_file *m, struct dentry *root)
{
	seq_puts(m, ",lower=");
	seq_path(m, &MOOBL_SB(root->d_sb)->lower, " \t\n\\,");
	if (MOOBL_SB(root->d_sb)->nolinks)
		seq_puts(m, ",nolinks");
	if (!MOOBL_SB(root->d_sb)->index.enabled)
		seq_puts(m, ",noindex");
	else if (MOOBL_SB(root->d_sb)->index.budget != MOOBL_INDEX_BUDGET_DEFAULT)
		seq_printf(m, ",index_budget=%llu", MOOBL_SB(root->d_sb)->index.budget);
	if (MOOBL_SB(root->d_sb)->index.domain_depth != 1)
		seq_printf(m, ",domain_depth=%u", MOOBL_SB(root->d_sb)->index.domain_depth);
	if (MOOBL_SB(root->d_sb)->index.enabled &&
	    MOOBL_SB(root->d_sb)->index.idle != MOOBL_INDEX_IDLE_DEFAULT)
		seq_printf(m, ",index_idle=%u", MOOBL_SB(root->d_sb)->index.idle);
	if (MOOBL_SB(root->d_sb)->index.enabled &&
	    MOOBL_SB(root->d_sb)->index.build_work_limit != MOOBL_BUILD_WORK_DEFAULT)
		seq_printf(m, ",index_build_work=%u", MOOBL_SB(root->d_sb)->index.build_work_limit);
	return 0;
}

/*
 * syncfs(2) on the layer has to reach the lower filesystem, which holds every page and all
 * metadata. sync(2) visits the lower superblock by itself, so the layer is skipped there
 * (SB_I_SKIP_SYNC) and this runs for syncfs, and for the final sync of an unmount.
 */
static int moobl_sync_fs(struct super_block *sb, int wait)
{
	struct moobl_sb *sbi = MOOBL_SB(sb);
	struct super_block *lower_sb;
	int err;

	if (!wait || !sbi || !sbi->lower.dentry)
		return 0;
	lower_sb = sbi->lower.dentry->d_sb;
	down_read(&lower_sb->s_umount);
	err = sync_filesystem(lower_sb);
	up_read(&lower_sb->s_umount);
	return err;
}

static const struct super_operations moobl_sops = {
	.alloc_inode = moobl_alloc_inode,
	.free_inode = moobl_free_inode,
	.drop_inode = moobl_drop_inode,
	.evict_inode = moobl_evict_inode,
	.statfs = moobl_statfs,
	.sync_fs = moobl_sync_fs,
	.show_options = moobl_show_options,
};

/* ---- dentries --------------------------------------------------------- */

/*
 * RCU-walk revalidation: no locks, no references, no sleeping. The answer is "valid" only
 * in the plain case: the lower filesystem has no revalidation of its own, the lower dentry
 * is still hashed, and the upper dentry agrees with it (positive and mapped to the same
 * lower inode with a link, or both negative). Anything else returns -ECHILD and the VFS
 * retries in ref-walk, which runs the full check below. Safe because moobl_dentry is
 * freed with call_rcu and lower dentries of local filesystems are freed after a grace
 * period, and the lower pointer is published with WRITE_ONCE in moobl_instantiate.
 * Attributes are not copied here; getattr and the name operations refresh them.
 */
static int moobl_d_revalidate_rcu(struct dentry *dentry)
{
	struct moobl_dentry *info = READ_ONCE(dentry->d_fsdata);
	struct dentry *lower;
	struct inode *inode, *lower_inode;

	if (!info)
		return -ECHILD;
	lower = READ_ONCE(info->lower.dentry);
	if (!lower || (READ_ONCE(lower->d_flags) & DCACHE_OP_REVALIDATE) || d_unhashed(lower))
		return -ECHILD;
	inode = d_inode_rcu(dentry);
	lower_inode = d_inode_rcu(lower);
	if (inode) {
		if (!lower_inode || moobl_lower_inode(inode) != lower_inode || !READ_ONCE(inode->i_nlink))
			return -ECHILD;
	} else if (lower_inode) {
		return -ECHILD;
	}
	return 1;
}

static int moobl_d_revalidate(struct dentry *dentry, unsigned int flags)
{
	struct dentry *lower;
	int rc = 1;

	if (flags & LOOKUP_RCU)
		return moobl_d_revalidate_rcu(dentry);
	/*
	 * Ref-walk runs without the parent's lock, so moobl_instantiate() can swap a negative
	 * dentry's lower dentry and drop the old one meanwhile. The old one is freed only after a
	 * grace period: read it under RCU and hold it for the checks below (review item 3,
	 * journal 0120). A lower dentry already dead was replaced: look up again.
	 */
	rcu_read_lock();
	lower = READ_ONCE(((struct moobl_dentry *)dentry->d_fsdata)->lower.dentry);
	if (!lockref_get_not_dead(&lower->d_lockref)) {
		rcu_read_unlock();
		return 0;
	}
	rcu_read_unlock();
	if (lower->d_flags & DCACHE_OP_REVALIDATE)
		rc = moobl_lower_d_revalidate(lower, flags);
	/*
	 * The checks of the RCU path, which used to fall back to this one and get a yes: a lower
	 * dentry removed behind the layer, a different lower inode, a negative upper dentry over a
	 * positive lower one (a failed instantiation, R2-4; V4, M5 of journal 0155).
	 */
	if (rc > 0 && d_unhashed(lower)) {
		rc = 0;
	} else if (rc > 0 && d_really_is_positive(dentry)) {
		struct inode *inode = d_inode(dentry);

		if (d_inode(lower) != moobl_lower_inode(inode)) {
			rc = 0;
		} else {
			moobl_copy_attr(inode, moobl_lower_inode(inode));
			if (!inode->i_nlink)
				rc = 0;
		}
	} else if (rc > 0 && d_really_is_positive(lower)) {
		rc = 0;
	}
	dput(lower);
	return rc;
}

static void moobl_dentry_free_rcu(struct rcu_head *head)
{
	kfree(container_of(head, struct moobl_dentry, rcu));
}

static void moobl_d_release(struct dentry *dentry)
{
	struct moobl_dentry *info = dentry->d_fsdata;

	if (info) {
		path_put(&info->lower);
		call_rcu(&info->rcu, moobl_dentry_free_rcu);
	}
}

#if MOOBL_VFS_70
/* 7.0 and 7.3 pass the parent and the name, which the layer does not need: its lower has both */
static int moobl_d_revalidate_73(struct inode *dir, const struct qstr *name,
				 struct dentry *dentry, unsigned int flags)
{
	return moobl_d_revalidate(dentry, flags);
}
#define MOOBL_D_REVALIDATE moobl_d_revalidate_73
#else
#define MOOBL_D_REVALIDATE moobl_d_revalidate
#endif

static const struct dentry_operations moobl_dops = {
	.d_revalidate = MOOBL_D_REVALIDATE,
	.d_release = moobl_d_release,
};

/* ---- directory inode operations --------------------------------------- */

/*
 * 1 when lower is a directory on another device than the lower root, 0 when not, or an error.
 * A btrfs subvolume below the root is the usual case: it is a separate filesystem with its own
 * anonymous device, and it numbers its inodes from the start again, while the index and the
 * layer's inode cache identify a file by its inode number alone, so it cannot be entered. Every
 * inode of a subvolume reports the subvolume's device, so checking directories is enough. The
 * device is the one getattr reports (st_dev), not i_sb->s_dev, which btrfs subvolumes share.
 * The lower root may itself be a subvolume; it is never looked up.
 */
int moobl_other_device(struct super_block *sb, struct dentry *lower)
{
	struct path p = { .mnt = MOOBL_SB(sb)->lower.mnt, .dentry = lower };
	struct kstat st;
	int err;

	if (!d_is_dir(lower))
		return 0;
	err = vfs_getattr_nosec(&p, &st, STATX_BASIC_STATS, AT_STATX_DONT_SYNC);
	if (err)
		return err;
	return st.dev != MOOBL_SB(sb)->lower_dev;
}

/*
 * The layer's dentry cache compares names byte for byte, while a casefolded lower directory
 * (ext4, f2fs, tmpfs with casefold) answers a name in any case: two layer dentries would stand for
 * one lower entry, and a negative one could hide a file. A casefolded directory and every name in
 * it are refused, as overlayfs refuses a layer whose casefolding differs (issue #95).
 */
bool moobl_casefolded(struct dentry *lower)
{
	struct inode *inode = d_inode(lower);

	return inode && S_ISDIR(inode->i_mode) && IS_CASEFOLDED(inode);
}

/*
 * A name the layer cannot represent exists on the lower, so lookup fails with an error rather
 * than a negative dentry, which would let a creation try the name again (vfs.rst, lookup). The
 * errnos are overlayfs's for the same cases (fs/overlayfs/namei.c, ovl_lookup_single()): a
 * casefolded directory is EREMOTE, like any lower object overlayfs does not support; a directory
 * that became casefolded behind the layer after it was entered is ESTALE. A btrfs subvolume
 * stays EXDEV, what a lookup that may not cross into another filesystem returns
 * (RESOLVE_NO_XDEV, fs/namei.c). A caller can reach these at will, so the log says it once per
 * module load; the errno says it every time (M4, journal 0221). lower is the parent's lower
 * dentry when parent is true, the looked-up one otherwise.
 */
static int moobl_lookup_refused(struct super_block *sb, struct dentry *lower, bool parent)
{
	int err;

	if (moobl_casefolded(lower)) {
		pr_info_once("moobfs_layer: a casefolded lower directory is refused\n");
		return parent ? -ESTALE : -EREMOTE;
	}
	if (parent)
		return 0;
	err = moobl_other_device(sb, lower);
	return err > 0 ? -EXDEV : err;
}

static struct dentry *moobl_lookup(struct inode *dir, struct dentry *dentry,
				   unsigned int flags)
{
	struct path *parent = moobl_lower_path(dentry->d_parent);
	struct dentry *lower_dentry;
	struct inode *lower_inode, *inode;
	int err;

	if (dentry->d_name.len > NAME_MAX)
		return ERR_PTR(-ENAMETOOLONG);
	err = moobl_lookup_refused(dir->i_sb, parent->dentry, true);
	if (err)
		return ERR_PTR(err);
	lower_dentry = moobl_lookup_one_unlocked(dentry->d_name.name, parent->dentry,
						 dentry->d_name.len);
	if (IS_ERR(lower_dentry))
		return ERR_CAST(lower_dentry);
	err = moobl_lookup_refused(dir->i_sb, lower_dentry, false);
	if (err) {
		dput(lower_dentry);
		return ERR_PTR(err);
	}
	err = moobl_set_lower_path(dentry, parent->mnt, lower_dentry);
	if (err) {
		dput(lower_dentry);
		return ERR_PTR(err);
	}
	fsstack_copy_attr_atime(dir, d_inode(parent->dentry));
	lower_inode = READ_ONCE(lower_dentry->d_inode);
	if (!lower_inode) {
		d_add(dentry, NULL);
		return NULL;
	}
	inode = moobl_get_inode(dir->i_sb, lower_inode);
	if (IS_ERR(inode))
		return ERR_CAST(inode);
	return d_splice_alias(inode, dentry);
}

/*
 * Lock the lower parent and re-lookup the lower child under that lock, as
 * ecryptfs does, so the dentry used for the mutation is current.
 */
/*
 * Write access on the lower mount, around every change the layer makes to the lower (journal
 * 0117). The system call took write access on the layer's mount only; without this a change
 * through the layer would ignore a read-only lower mount and the freeze of the lower
 * filesystem (ext4 warns when a transaction starts on a frozen filesystem). Order, as
 * overlayfs does with ovl_want_write(): the layer's own inode locks (taken by the VFS), then
 * the lower's freeze protection, then the lower's inode locks.
 */
static int moobl_want_write(struct super_block *sb)
{
	return mnt_want_write(MOOBL_SB(sb)->lower.mnt);
}

static void moobl_drop_write(struct super_block *sb)
{
	mnt_drop_write(MOOBL_SB(sb)->lower.mnt);
}

static int moobl_lock_parent(struct dentry *dentry, struct dentry **lower_dentry,
			     struct inode **lower_dir)
{
	struct dentry *lower_parent = moobl_lower_dentry(dentry->d_parent);
	int err = moobl_want_write(dentry->d_sb);

	if (err)
		return err;
	*lower_dir = d_inode(lower_parent);
	inode_lock_nested(*lower_dir, I_MUTEX_PARENT);
	*lower_dentry = moobl_lookup_one(dentry->d_name.name, lower_parent,
					 dentry->d_name.len);
	if (IS_ERR(*lower_dentry)) {
		inode_unlock(*lower_dir);
		moobl_drop_write(dentry->d_sb);
		return PTR_ERR(*lower_dentry);
	}
	return 0;
}

static void moobl_unlock_parent(struct dentry *dentry, struct dentry *lower_dentry,
				struct inode *lower_dir)
{
	dput(lower_dentry);
	inode_unlock(lower_dir);
	moobl_drop_write(dentry->d_sb);
}

static int moobl_instantiate(struct inode *dir, struct dentry *dentry,
			     struct dentry *lower_dentry, struct inode *lower_dir)
{
	struct moobl_dentry *info = dentry->d_fsdata;
	struct inode *inode;

	if (d_really_is_negative(lower_dentry))
		return -EIO;
	inode = moobl_get_inode(dir->i_sb, d_inode(lower_dentry));
	if (IS_ERR(inode))
		return PTR_ERR(inode);
	/*
	 * A negative upper dentry may still reference the lower dentry of a
	 * name that was unlinked and is now being recreated (SQLite does this
	 * with -wal and -shm). Point it at the dentry the new file lives in,
	 * otherwise later opens would reach the deleted lower inode.
	 */
	if (info->lower.dentry != lower_dentry) {
		struct dentry *stale = info->lower.dentry;

		/*
		 * published for lockless readers (both paths of moobl_d_revalidate); the
		 * stale dentry stays valid for them until the end of the grace period
		 */
		WRITE_ONCE(info->lower.dentry, dget(lower_dentry));
		dput(stale);
	}
	fsstack_copy_attr_times(dir, lower_dir);
	fsstack_copy_inode_size(dir, lower_dir);
	d_instantiate(dentry, inode);
	return 0;
}

static int moobl_create(moobl_idmap *idmap, struct inode *dir,
			struct dentry *dentry, umode_t mode, bool excl)
{
	struct dentry *lower_dentry;
	struct inode *lower_dir;
	int err;

	err = moobl_lock_parent(dentry, &lower_dentry, &lower_dir);
	if (err)
		return err;
	err = moobl_vfs_create(lower_dir, lower_dentry, mode, excl);
	if (!err) {
		err = moobl_instantiate(dir, dentry, lower_dentry, lower_dir);
		if (err)	/* undo the lower file, as ecryptfs_do_create() does (R2-4) */
			vfs_unlink(&nop_mnt_idmap, lower_dir, lower_dentry, NULL);
	}
	moobl_unlock_parent(dentry, lower_dentry, lower_dir);
	if (err && d_really_is_negative(dentry))
		d_drop(dentry);
	return err;
}

#if MOOBL_CREATE_73
/*
 * 7.3's .create has no excl: the VFS creates only names it found negative under the parent's
 * lock (porting.rst), and moobl_vfs_create() has no excl to pass on. 7.0 still passes excl and
 * installs moobl_create itself (moobl_compat.h checks the type of ->create).
 */
static int moobl_create_73(moobl_idmap *idmap, struct inode *dir, struct dentry *dentry,
			   umode_t mode)
{
	return moobl_create(idmap, dir, dentry, mode, true);
}
#define MOOBL_CREATE moobl_create_73
#else
#define MOOBL_CREATE moobl_create
#endif

static int moobl_mkdir(moobl_idmap *idmap, struct inode *dir,
		       struct dentry *dentry, umode_t mode)
{
	struct dentry *lower_dentry;
	struct inode *lower_dir;
	int err;

	err = moobl_lock_parent(dentry, &lower_dentry, &lower_dir);
	if (err)
		return err;
#if MOOBL_VFS_70
	{
		/*
		 * On error vfs_mkdir() has unlocked lower_dir and dropped lower_dentry already
		 * (porting.rst; fs/namei.c, vfs_mkdir()), so only the write access is left to
		 * release. On success it returns the dentry the directory is in, which may not be
		 * the one passed, as ovl_do_mkdir()'s callers use it (fs/overlayfs/dir.c).
		 */
		struct dentry *de = vfs_mkdir(&nop_mnt_idmap, lower_dir, lower_dentry, mode, NULL);

		if (IS_ERR(de)) {
			moobl_drop_write(dentry->d_sb);
			if (d_really_is_negative(dentry))
				d_drop(dentry);	/* as below (R2-4) */
			return PTR_ERR(de);
		}
		lower_dentry = de;
		err = 0;
	}
#else
	err = vfs_mkdir(&nop_mnt_idmap, lower_dir, lower_dentry, mode);
#endif
	if (!err)
		err = moobl_instantiate(dir, dentry, lower_dentry, lower_dir);
	if (!err)
		set_nlink(dir, lower_dir->i_nlink);
	moobl_unlock_parent(dentry, lower_dentry, lower_dir);
	if (err && d_really_is_negative(dentry))
		d_drop(dentry);	/* the next lookup finds what the lower holds (R2-4) */
	return err;
}

#if MOOBL_VFS_70
/* .mkdir returns a dentry since 7.0: NULL when the one passed was instantiated, as here */
static struct dentry *moobl_mkdir_73(moobl_idmap *idmap, struct inode *dir,
				     struct dentry *dentry, umode_t mode)
{
	return ERR_PTR(moobl_mkdir(idmap, dir, dentry, mode));
}
#define MOOBL_MKDIR moobl_mkdir_73
#else
#define MOOBL_MKDIR moobl_mkdir
#endif

static int moobl_unlink(struct inode *dir, struct dentry *dentry)
{
	struct inode *inode = d_inode(dentry);
	struct dentry *lower_dentry;
	struct inode *lower_dir;
	int err;

	err = moobl_lock_parent(dentry, &lower_dentry, &lower_dir);
	if (err)
		return err;
	dget(lower_dentry);	/* keep the lower dentry from going negative under us */
	if (d_unhashed(lower_dentry) || d_really_is_negative(lower_dentry))
		err = -ENOENT;
	else
		err = vfs_unlink(&nop_mnt_idmap, lower_dir, lower_dentry, NULL);
	if (!err) {
		fsstack_copy_attr_times(dir, lower_dir);
		set_nlink(inode, moobl_lower_inode(inode)->i_nlink);
		inode_set_ctime_to_ts(inode, inode_get_ctime(dir));
	}
	dput(lower_dentry);
	moobl_unlock_parent(dentry, lower_dentry, lower_dir);
	if (!err && !inode->i_nlink)
		moobl_index_drop_inode(dir->i_sb, inode->i_ino);
	else if (!err)
		moobl_index_unlinked(dir->i_sb, dentry);	/* other names left (F2) */
	return err;
}

static int moobl_rmdir(struct inode *dir, struct dentry *dentry)
{
	struct dentry *lower_dentry;
	struct inode *lower_dir;
	int err;

	err = moobl_lock_parent(dentry, &lower_dentry, &lower_dir);
	if (err)
		return err;
	dget(lower_dentry);
	if (d_unhashed(lower_dentry) || d_really_is_negative(lower_dentry))
		err = -ENOENT;
	else
		err = moobl_vfs_rmdir(lower_dir, lower_dentry);
	if (!err) {
		fsstack_copy_attr_times(dir, lower_dir);
		set_nlink(dir, lower_dir->i_nlink);
		clear_nlink(d_inode(dentry));
	}
	dput(lower_dentry);
	moobl_unlock_parent(dentry, lower_dentry, lower_dir);
	if (!err) {
		moobl_index_drop_inode(dir->i_sb, d_inode(dentry)->i_ino);
		moobl_index_dir_removed(dir->i_sb, d_inode(dentry)->i_ino);
		d_drop(dentry);
	}
	return err;
}

/*
 * For tests only (vm/suite.sh step renamewin, journal 0312): microseconds a successful rename
 * waits after its index hook and before it returns, that is before the VFS moves the dentries,
 * so that a test can query inside that window. 0, the default, adds nothing.
 */
static unsigned int rename_end_delay_us;
module_param(rename_end_delay_us, uint, 0644);
MODULE_PARM_DESC(rename_end_delay_us, "tests only: microseconds a rename waits after its index hook, before the VFS moves the dentries");

static int moobl_rename(moobl_idmap *idmap, struct inode *old_dir,
			struct dentry *old_dentry, struct inode *new_dir,
			struct dentry *new_dentry, unsigned int flags)
{
	struct dentry *lower_old_dir = moobl_lower_dentry(old_dentry->d_parent);
	struct dentry *lower_new_dir = moobl_lower_dentry(new_dentry->d_parent);
	struct dentry *lower_old = dget(moobl_lower_dentry(old_dentry));
	struct dentry *lower_new = NULL;
	struct inode *target = d_inode(new_dentry);
#if MOOBL_VFS_70
	struct qstr new_name = QSTR_LEN(new_dentry->d_name.name, new_dentry->d_name.len);
	struct renamedata rd = {
		.mnt_idmap = &nop_mnt_idmap,
		.old_parent = lower_old_dir,
		.new_parent = lower_new_dir,
		.flags = flags,
	};
#else
	struct dentry *trap;
	struct renamedata rd = {
		.old_mnt_idmap = &nop_mnt_idmap,
		.old_dir = d_inode(lower_old_dir),
		.old_dentry = lower_old,
		.new_mnt_idmap = &nop_mnt_idmap,
		.new_dir = d_inode(lower_new_dir),
		.flags = flags,
	};
#endif
	int err;

	/* RENAME_WHITEOUT would make a device node through a layer that refuses mknod (V6, 0155) */
	if (flags & ~(RENAME_NOREPLACE | RENAME_EXCHANGE)) {
		err = -EINVAL;
		goto out_put;
	}
	/*
	 * A directory may not move to another domain or depth: its subtree's partition would
	 * change (docs/spec-query-v2.md §5); like a cross-device rename, mv copies instead. Nor
	 * may a name of a file with more than one name: its one record would count in one domain
	 * only (moobl_link_crosses_domain()). The VFS holds the inodes' locks, so nlink is stable.
	 */
	if ((d_is_dir(old_dentry) && moobl_rename_crosses_domain(old_dir->i_sb, old_dentry, new_dentry)) ||
	    ((flags & RENAME_EXCHANGE) && target && d_is_dir(new_dentry) &&
	     moobl_rename_crosses_domain(old_dir->i_sb, new_dentry, old_dentry)) ||
	    (!d_is_dir(old_dentry) && d_inode(old_dentry)->i_nlink > 1 &&
	     moobl_link_crosses_domain(old_dir->i_sb, old_dentry, new_dentry)) ||
	    ((flags & RENAME_EXCHANGE) && target && !d_is_dir(new_dentry) && target->i_nlink > 1 &&
	     moobl_link_crosses_domain(old_dir->i_sb, new_dentry, old_dentry))) {
		err = -EXDEV;
		goto out_put;
	}
	err = moobl_want_write(old_dir->i_sb);
	if (err)
		goto out_put;
#if MOOBL_VFS_70
	/*
	 * lock_rename() is gone (porting.rst). start_renaming_dentry() locks the parents (by the
	 * lower source's current parent, then refuses with EINVAL a source moved away from
	 * lower_old_dir or unhashed), looks up the target under the locks with the caller's search
	 * permission, as lookup_one_len() did, and refuses the traps: EINVAL when the source is an
	 * ancestor of the target, ENOTEMPTY (EINVAL for an exchange) the other way round
	 * (fs/namei.c, __start_renaming_dentry()). Its lookup also refuses, with EEXIST, a positive
	 * target under RENAME_NOREPLACE, and with ENOENT a negative one under RENAME_EXCHANGE;
	 * those reach it only when the lower changed behind the layer, where 6.12 gives ESTALE
	 * below (journal 0275). end_renaming() drops the locks and its references.
	 */
	err = start_renaming_dentry(&rd, 0, lower_old, &new_name);
	if (err)
		goto out_drop;
	lower_new = rd.new_dentry;
#else
	trap = lock_rename(lower_old_dir, lower_new_dir);
	if (IS_ERR(trap)) {
		err = PTR_ERR(trap);
		goto out_drop;
	}
	/*
	 * Re-look up the target under the parents' locks, as create does (moobl_lock_parent): a
	 * negative upper dentry left by an unlink still references the unhashed lower dentry of
	 * the deleted file, and renaming onto that name (write a temporary file, then rename it
	 * over the old name) would otherwise fail with EINVAL.
	 */
	lower_new = lookup_one_len(new_dentry->d_name.name, lower_new_dir, new_dentry->d_name.len);
	if (IS_ERR(lower_new)) {
		err = PTR_ERR(lower_new);
		lower_new = NULL;
		goto out_unlock;
	}
	rd.new_dentry = lower_new;
#endif
	/* the lower tree changed behind the layer: refuse instead of acting on another file */
	err = -ESTALE;
	if (d_really_is_positive(new_dentry) != d_really_is_positive(lower_new))
		goto out_unlock;
	if (target && moobl_lower_inode(target) != d_inode(lower_new))
		goto out_unlock;
	err = -EINVAL;
	if (lower_old->d_parent != lower_old_dir || lower_new->d_parent != lower_new_dir)
		goto out_unlock;
	if (d_unhashed(lower_old) || d_unhashed(lower_new))
		goto out_unlock;
#if !MOOBL_VFS_70
	if (trap == lower_old)
		goto out_unlock;
	err = -ENOTEMPTY;
	if (trap == lower_new)
		goto out_unlock;
#endif
	err = vfs_rename(&rd);
	if (err)
		goto out_unlock;
	/* Name operations hold the parents' locks: link counts may be copied here. */
	if (target)
		moobl_copy_attr_nlink(target, moobl_lower_inode(target));
	moobl_copy_attr_nlink(new_dir, d_inode(lower_new_dir));
	if (new_dir != old_dir)
		moobl_copy_attr_nlink(old_dir, d_inode(lower_old_dir));
	if ((flags & RENAME_EXCHANGE) && target)
		moobl_copy_attr_nlink(d_inode(old_dentry),
				      moobl_lower_inode(d_inode(old_dentry)));
	/* A replaced file or directory is gone, unless other names still link to the file. */
	if (target && !(flags & RENAME_EXCHANGE) &&
	    (S_ISDIR(target->i_mode) || !moobl_lower_inode(target)->i_nlink))
		moobl_index_drop_inode(old_dir->i_sb, target->i_ino);
	else if (target && !(flags & RENAME_EXCHANGE))
		moobl_index_unlinked(old_dir->i_sb, new_dentry);	/* other names left (F2) */
	/* The VFS moves the dentries after this returns: place each inode at its new name. */
	moobl_index_renamed(old_dir->i_sb, old_dentry, new_dentry);
	if ((flags & RENAME_EXCHANGE) && target)
		moobl_index_renamed(old_dir->i_sb, new_dentry, old_dentry);
out_unlock:
#if MOOBL_VFS_70
	end_renaming(&rd);
	lower_new = NULL;	/* end_renaming() dropped it */
#else
	unlock_rename(lower_old_dir, lower_new_dir);
#endif
	if (!err) {
		moobl_index_selfcheck(old_dir->i_sb, old_dentry);
		if ((flags & RENAME_EXCHANGE) && target)
			moobl_index_selfcheck(old_dir->i_sb, new_dentry);
		if (unlikely(READ_ONCE(rename_end_delay_us)))
			fsleep(READ_ONCE(rename_end_delay_us));
	}
out_drop:
	moobl_drop_write(old_dir->i_sb);
out_put:
	if (lower_new)
		dput(lower_new);
	dput(lower_old);
	return err;
}

static int moobl_link(struct dentry *old_dentry, struct inode *dir, struct dentry *new_dentry)
{
	struct inode *inode = d_inode(old_dentry);
	struct dentry *lower_old = moobl_lower_dentry(old_dentry);
	struct dentry *lower_dentry;
	struct inode *lower_dir;
	bool linked;
	int err;

	if (MOOBL_SB(dir->i_sb)->nolinks)
		return -EPERM;
	/* the one record of the file would count in one of the two domains only (spec §5) */
	if (moobl_link_crosses_domain(dir->i_sb, old_dentry, new_dentry))
		return -EXDEV;
	err = moobl_lock_parent(new_dentry, &lower_dentry, &lower_dir);
	if (err)
		return err;
	err = vfs_link(lower_old, &nop_mnt_idmap, lower_dir, lower_dentry, NULL);
	linked = !err;
	if (!err)
		err = moobl_instantiate(dir, new_dentry, lower_dentry, lower_dir);
	if (linked)	/* the lower link exists even when the upper inode could not be made */
		set_nlink(inode, moobl_lower_inode(inode)->i_nlink);
	moobl_unlock_parent(new_dentry, lower_dentry, lower_dir);
	if (!err)
		moobl_index_linked(dir->i_sb, new_dentry);
	if (linked)
		moobl_index_perm_changed(dir->i_sb, old_dentry);	/* nlink > 1: heterogeneous */
	if (!err)
		moobl_index_selfcheck(dir->i_sb, new_dentry);
	if (err && d_really_is_negative(new_dentry))
		d_drop(new_dentry);	/* the next lookup finds the new lower link (R2-4) */
	return err;
}

static int moobl_symlink(moobl_idmap *idmap, struct inode *dir,
			 struct dentry *dentry, const char *symname)
{
	struct dentry *lower_dentry;
	struct inode *lower_dir;
	int err;

	if (MOOBL_SB(dir->i_sb)->nolinks)
		return -EPERM;
	err = moobl_lock_parent(dentry, &lower_dentry, &lower_dir);
	if (err)
		return err;
	err = moobl_vfs_symlink(lower_dir, lower_dentry, symname);
	if (!err)
		err = moobl_instantiate(dir, dentry, lower_dentry, lower_dir);
	moobl_unlock_parent(dentry, lower_dentry, lower_dir);
	if (err && d_really_is_negative(dentry))
		d_drop(dentry);	/* the next lookup finds what the lower holds (R2-4) */
	return err;
}

static const char *moobl_get_link(struct dentry *dentry, struct inode *inode,
				  struct delayed_call *done)
{
	if (!dentry)
		return ERR_PTR(-ECHILD);
	fsstack_copy_attr_atime(inode, moobl_lower_inode(inode));
	return vfs_get_link(moobl_lower_dentry(dentry), done);
}

static int moobl_fiemap(struct inode *inode, struct fiemap_extent_info *fieinfo,
			u64 start, u64 len)
{
	struct inode *lower = moobl_lower_inode(inode);
	const struct cred *old;
	int err;

	if (!lower->i_op->fiemap)
		return -EOPNOTSUPP;
	old = override_creds(MOOBL_SB(inode->i_sb)->creds);
	err = lower->i_op->fiemap(lower, fieinfo, start, len);
	revert_creds(old);
	return err;
}

/*
 * File flags (lsattr, chattr, FS_IOC_FS[GS]ETXATTR) are the lower's. Both calls run with the
 * caller's credentials, so the lower decides who may change what (owner, CAP_LINUX_IMMUTABLE).
 */
static int moobl_fileattr_get(struct dentry *dentry, struct moobl_kattr *fa)
{
	return vfs_fileattr_get(moobl_lower_dentry(dentry), fa);
}

static int moobl_fileattr_set(moobl_idmap *idmap, struct dentry *dentry,
			      struct moobl_kattr *fa)
{
	struct dentry *lower = moobl_lower_dentry(dentry);
	struct moobl_kattr old = {};
	int err;

	err = vfs_fileattr_get(lower, &old);
	if (err)
		return err;
	/* names in this dentry cache are case-sensitive; a lower directory must stay so */
	if (fa->flags_valid && ((fa->flags ^ old.flags) & FS_CASEFOLD_FL))
		return -EOPNOTSUPP;
	err = moobl_want_write(dentry->d_sb);
	if (err)
		return err;
	/*
	 * vfs_fileattr_set() takes the lower i_rwsem and reads the lower flags again under it, as
	 * ecryptfs_fileattr_set() and ovl_real_fileattr_set() rely on; the check above reads them
	 * unlocked, so it judges this request, not a change made behind the layer (M8, 0221).
	 */
	err = vfs_fileattr_set(&nop_mnt_idmap, lower, fa);
	moobl_drop_write(dentry->d_sb);
	if (!err)
		moobl_copy_attr(d_inode(dentry), d_inode(lower));
	return err;
}

/* ---- POSIX ACLs: delegated to the lower dentry, as ecryptfs does ------------- */

static struct posix_acl *moobl_get_acl(moobl_idmap *idmap, struct dentry *dentry, int type)
{
	return vfs_get_acl(&nop_mnt_idmap, moobl_lower_dentry(dentry), posix_acl_xattr_name(type));
}

static int moobl_set_acl(moobl_idmap *idmap, struct dentry *dentry,
			 struct posix_acl *acl, int type)
{
	struct dentry *lower = moobl_lower_dentry(dentry);
	int err;

	err = moobl_want_write(dentry->d_sb);
	if (err)
		return err;
	if (acl)
		err = vfs_set_acl(&nop_mnt_idmap, lower, posix_acl_xattr_name(type), acl);
	else
		err = vfs_remove_acl(&nop_mnt_idmap, lower, posix_acl_xattr_name(type));
	moobl_drop_write(dentry->d_sb);
	if (!err) {
		moobl_copy_attr(d_inode(dentry), d_inode(lower));
		if (type == ACL_TYPE_ACCESS) {
			moobl_index_perm_changed(dentry->d_sb, dentry);
			moobl_index_selfcheck(dentry->d_sb, dentry);
		}
	}
	return err;
}

/* ---- extended attributes: pass-through, with typed user.moob.* validated on write ---- */

static ssize_t moobl_listxattr(struct dentry *dentry, char *list, size_t size)
{
	ssize_t ret = vfs_listxattr(moobl_lower_dentry(dentry), list, size);

	if (ret >= 0)
		fsstack_copy_attr_atime(d_inode(dentry), moobl_lower_inode(d_inode(dentry)));
	return ret;
}

/*
 * security.* is read with the mounter's credentials, as overlayfs does (ovl_xattr_get): an LSM
 * reads an inode's label through this handler when the inode is set up, with the credentials
 * of whoever reached the file first, and a confined first caller would leave the inode
 * unlabelled (journal 0104). A caller's own read was checked against this inode by the VFS
 * before the handler ran. Every other name is read with the caller's credentials.
 */
static int moobl_xattr_get(const struct xattr_handler *handler, struct dentry *dentry,
			   struct inode *inode, const char *name, void *value, size_t size)
{
	const char *full = xattr_full_name(handler, name);
	const struct cred *old;
	int ret;

	if (strncmp(full, XATTR_SECURITY_PREFIX, XATTR_SECURITY_PREFIX_LEN))
		return vfs_getxattr(&nop_mnt_idmap, moobl_lower_dentry(dentry), full, value, size);
	old = override_creds(MOOBL_SB(inode->i_sb)->creds);
	ret = vfs_getxattr(&nop_mnt_idmap, moobl_lower_dentry(dentry), full, value, size);
	revert_creds(old);
	return ret;
}

/*
 * Count the typed attributes already present on the lower inode. Bounded by
 * the lower filesystem's own listxattr limits; runs only when a new typed
 * attribute is being created.
 */
static int moobl_count_typed(struct dentry *lower)
{
	ssize_t len;
	char *list, *p;
	int count = 0;

	len = vfs_listxattr(lower, NULL, 0);
	if (len <= 0)
		return len < 0 ? (int)len : 0;
	list = kvmalloc(len, GFP_KERNEL);
	if (!list)
		return -ENOMEM;
	len = vfs_listxattr(lower, list, len);
	if (len < 0) {
		kvfree(list);
		return (int)len;
	}
	for (p = list; p < list + len; p += strlen(p) + 1)
		if (!strncmp(p, MOOB_ATTR_PREFIX, MOOB_ATTR_PREFIX_LEN) &&
		    !moob_attr_name_reserved(p + MOOB_ATTR_PREFIX_LEN,
					     strlen(p) - MOOB_ATTR_PREFIX_LEN))
			count++;
	kvfree(list);
	return count;
}

/* Typed attribute rules of docs/spec-m2.md §3.5, applied before the lower write. */
static int moobl_typed_check(struct dentry *lower, const char *full, const void *value,
			     size_t size)
{
	const char *name = full + MOOB_ATTR_PREFIX_LEN;
	size_t nlen = strlen(name);
	int err;

	if (moob_attr_name_reserved(name, nlen))
		return -EPERM;	/* user.moob.format belongs to the tools, on the lower root */
	if (!moob_attr_name_ok(name, nlen))
		return -EINVAL;
	if (!value)
		return 0;	/* removal of a well-named attribute */
	if (size > MOOB_ATTR_VALUE_MAX || moob_attr_validate(value, size) != MOOB_ATTR_OK)
		return -EINVAL;
	/*
	 * Whether the attribute exists already (a replacement does not count toward the limit).
	 * Read without a permission check: the VFS authorized the write on the layer's inode, and
	 * vfs_getxattr() would ask read permission, refusing a typed attribute on a write-only
	 * file the lower itself accepts (review item 7, journal 0120).
	 */
	err = __vfs_getxattr(lower, d_inode(lower), full, NULL, 0);
	if (err == -ENODATA) {
		err = moobl_count_typed(lower);
		if (err < 0)
			return err;
		if (err >= MOOB_ATTR_MAX_PER_FILE)
			return -ENOSPC;
	} else if (err < 0 && err != -ERANGE) {
		return err;
	}
	return 0;
}

static int moobl_xattr_set(const struct xattr_handler *handler, moobl_idmap *idmap,
			   struct dentry *dentry, struct inode *inode, const char *name,
			   const void *value, size_t size, int flags)
{
	struct dentry *lower = moobl_lower_dentry(dentry);
	const char *full = xattr_full_name(handler, name);
	int err;

	bool typed = !strncmp(full, MOOB_ATTR_PREFIX, MOOB_ATTR_PREFIX_LEN);

	if (typed) {
		err = moobl_typed_check(lower, full, value, size);
		if (err)
			return err;
	}
	err = moobl_want_write(dentry->d_sb);
	if (err)
		return err;
	/*
	 * Both with the caller's credentials, so that the lower decides on its inode as it is now
	 * (cap_inode_removexattr() asks for CAP_SETFCAP over the lower's current owner, which may
	 * have changed behind this inode). The kernel's own removal of file capabilities when an
	 * ordinary user changes the file (ATTR_KILL_PRIV) does not come here: moobl_setattr()
	 * leaves it to the lower's setattr.
	 */
	if (value)
		err = vfs_setxattr(&nop_mnt_idmap, lower, full, value, size, flags);
	else
		err = vfs_removexattr(&nop_mnt_idmap, lower, full);
	moobl_drop_write(dentry->d_sb);
	if (err)
		return err;
	moobl_copy_attr(inode, d_inode(lower));
	if (typed) {
		if (value)
			moobl_index_set(inode->i_sb, dentry, full + MOOB_ATTR_PREFIX_LEN, value, size);
		else
			moobl_index_remove(inode->i_sb, inode->i_ino, full + MOOB_ATTR_PREFIX_LEN);
		moobl_index_selfcheck(inode->i_sb, dentry);
	}
	return 0;
}

static const struct xattr_handler moobl_xattr_handler = {
	.prefix = "",	/* every namespace; permission checks happen in the VFS and below */
	.get = moobl_xattr_get,
	.set = moobl_xattr_set,
};

static const struct xattr_handler * const moobl_xattr_handlers[] = {
	&moobl_xattr_handler,
	NULL
};

/* ---- attribute operations shared by files and directories -------------- */

#define MOOBL_STATX_ATTRS (STATX_ATTR_COMPRESSED | STATX_ATTR_IMMUTABLE | \
			   STATX_ATTR_APPEND | STATX_ATTR_NODUMP | \
			   STATX_ATTR_ENCRYPTED | STATX_ATTR_VERITY | STATX_ATTR_DAX)

/*
 * statx fields of the lower that hold through the layer, whose data is the lower's (V3, journal
 * 0155): O_DIRECT alignment, atomic write units and the subvolume. overlayfs starts from the
 * lower's kstat; this copies them where the layer builds its own (journal 0224).
 */
static void moobl_statx_lower(struct kstat *stat, const struct kstat *lower)
{
	if (lower->result_mask & STATX_DIOALIGN) {
		stat->dio_mem_align = lower->dio_mem_align;
		stat->dio_offset_align = lower->dio_offset_align;
		stat->result_mask |= STATX_DIOALIGN;
	}
	if (lower->result_mask & STATX_WRITE_ATOMIC) {
		stat->atomic_write_unit_min = lower->atomic_write_unit_min;
		stat->atomic_write_unit_max = lower->atomic_write_unit_max;
		stat->atomic_write_segments_max = lower->atomic_write_segments_max;
		stat->result_mask |= STATX_WRITE_ATOMIC;
	}
	if (lower->result_mask & STATX_SUBVOL) {
		stat->subvol = lower->subvol;
		stat->result_mask |= STATX_SUBVOL;
	}
}

/*
 * The lower's security hook runs as the caller on every call (ADR-0040): vfs_getattr() calls
 * security_inode_getattr() on the lower path, then vfs_getattr_nosec(). The hook on the layer's
 * inode is not enough: that inode's label is read under the mounter's credentials (journal
 * 0104), and when the mounter may not read it the inode keeps the mount's default label, which a
 * caller the lower refuses may be allowed. Until ADR-0040 this followed ovl_do_getattr(), which
 * skips the lower's hook for a call marked AT_GETATTR_NOSEC; in Linux 6.12 every call from the
 * VFS carries the flag (fs/stat.c), and 7.0 and 7.3 have no flag, so the lower was never asked.
 * vfs_getattr() of 6.12 refuses the flag; it is cleared here, not passed down.
 */
static int moobl_lower_getattr(const struct path *path, struct kstat *stat, u32 request_mask,
			       unsigned int flags)
{
#if MOOBL_VFS_70
	return vfs_getattr(path, stat, request_mask, flags);
#else
	return vfs_getattr(path, stat, request_mask, flags & ~AT_GETATTR_NOSEC);
#endif
}

static int moobl_getattr(moobl_idmap *idmap, const struct path *path,
			 struct kstat *stat, u32 request_mask, unsigned int flags)
{
	struct dentry *dentry = path->dentry;
	struct inode *inode = d_inode(dentry);
	struct kstat lower_stat;
	int err;

	err = moobl_lower_getattr(moobl_lower_path(dentry), &lower_stat, request_mask, flags);
	if (err)
		return err;
	moobl_copy_attr(inode, moobl_lower_inode(inode));
	generic_fillattr(&nop_mnt_idmap, request_mask, inode, stat);
	/*
	 * The size the lower's getattr reports, as ovl_getattr() does, not its inode's i_size: XFS
	 * keeps a directory's size in i_disk_size, reports XFS_ISIZE() in xfs_vn_getattr() and sets
	 * the VFS i_size only in xfs_setup_inode() (fs/xfs/xfs_iops.c; journal 0331).
	 */
	if (lower_stat.result_mask & STATX_SIZE)
		stat->size = lower_stat.size;
	stat->blocks = lower_stat.blocks;
	stat->blksize = lower_stat.blksize;
	/* what statx reports beyond stat: the lower's file flags and its creation time */
	stat->attributes |= lower_stat.attributes & MOOBL_STATX_ATTRS;
	stat->attributes_mask |= lower_stat.attributes_mask & MOOBL_STATX_ATTRS;
	if (lower_stat.result_mask & STATX_BTIME) {
		stat->btime = lower_stat.btime;
		stat->result_mask |= STATX_BTIME;
	}
	moobl_statx_lower(stat, &lower_stat);
	return 0;
}

static int moobl_setattr(moobl_idmap *idmap, struct dentry *dentry,
			 struct iattr *ia)
{
	struct inode *inode = d_inode(dentry);
	struct dentry *lower_dentry = moobl_lower_dentry(dentry);
	struct inode *lower_inode = d_inode(lower_dentry);
	struct iattr lower_ia = *ia;
	bool size = ia->ia_valid & ATTR_SIZE;
	int err;

	/*
	 * File capabilities and other security markings are cleared by the lower's setattr, which
	 * gets ATTR_KILL_PRIV in lower_ia and removes them from its own inode
	 * (setattr_prepare(), cap_inode_killpriv()), after its own checks of the change. Cleared
	 * here, setattr_prepare() would remove them through moobl_xattr_set(), which a removal
	 * the kernel makes on behalf of an ordinary user cannot pass with the caller's
	 * credentials, and before the lower had checked the change at all.
	 */
	ia->ia_valid &= ~ATTR_KILL_PRIV;
	err = setattr_prepare(&nop_mnt_idmap, dentry, ia);
	if (err)
		return err;
	if (ia->ia_valid & ATTR_FILE)
		lower_ia.ia_file = moobl_real(ia->ia_file);
	/*
	 * A write or truncate of a set-user-ID or set-group-ID file arrives with
	 * ATTR_KILL_S*ID and the ATTR_MODE the VFS derived from it. notify_change()
	 * refuses that pair with BUG(); the lower call derives the mode again.
	 */
	if (lower_ia.ia_valid & (ATTR_KILL_SUID | ATTR_KILL_SGID))
		lower_ia.ia_valid &= ~ATTR_MODE;
	/*
	 * A size change takes write access to the lower inode, as ovl_setattr() does to the
	 * upper: the VFS took it on the layer's inode only (vfs_truncate(), handle_truncate()), and
	 * the lower's notify_change() does not ask, so a file the lower denies writes to (a
	 * running program, ETXTBSY) would be truncated through the layer. An open file for
	 * writing already holds write access to the lower (backing_file_open()), so ftruncate()
	 * is unaffected.
	 */
	if (size) {
		/* vfs_truncate() and do_ftruncate() refuse it; they asked this inode's flags */
		if (IS_APPEND(lower_inode))
			return -EPERM;
		err = get_write_access(lower_inode);
		if (err)
			return err;
	}
	err = moobl_want_write(dentry->d_sb);
	if (err)
		goto out_put_write;
	inode_lock(lower_inode);
	err = notify_change(&nop_mnt_idmap, lower_dentry, &lower_ia, NULL);
	inode_unlock(lower_inode);
	moobl_drop_write(dentry->d_sb);
out_put_write:
	if (size)
		put_write_access(lower_inode);
	if (!err) {
		moobl_copy_attr(inode, lower_inode);
		if (ia->ia_valid & (ATTR_MODE | ATTR_UID | ATTR_GID)) {
			moobl_index_perm_changed(dentry->d_sb, dentry);
			moobl_index_selfcheck(dentry->d_sb, dentry);
		}
	}
	return err;
}

static int moobl_permission(moobl_idmap *idmap, struct inode *inode, int mask)
{
	return inode_permission(&nop_mnt_idmap, moobl_lower_inode(inode), mask);
}

static const struct inode_operations moobl_dir_iops = {
	.lookup = moobl_lookup,
	.create = MOOBL_CREATE,
	.mkdir = MOOBL_MKDIR,
	.unlink = moobl_unlink,
	.rmdir = moobl_rmdir,
	.rename = moobl_rename,
	.link = moobl_link,
	.symlink = moobl_symlink,
	.getattr = moobl_getattr,
	.setattr = moobl_setattr,
	.permission = moobl_permission,
	.listxattr = moobl_listxattr,
	.get_acl = moobl_get_acl,
	.set_acl = moobl_set_acl,
	.fileattr_get = moobl_fileattr_get,
	.fileattr_set = moobl_fileattr_set,
};

static const struct inode_operations moobl_file_iops = {
	.getattr = moobl_getattr,
	.setattr = moobl_setattr,
	.permission = moobl_permission,
	.listxattr = moobl_listxattr,
	.fiemap = moobl_fiemap,
	.get_acl = moobl_get_acl,
	.set_acl = moobl_set_acl,
	.fileattr_get = moobl_fileattr_get,
	.fileattr_set = moobl_fileattr_set,
};

static const struct inode_operations moobl_symlink_iops = {
	.get_link = moobl_get_link,
	.getattr = moobl_getattr,
	.setattr = moobl_setattr,
	.permission = moobl_permission,
	.listxattr = moobl_listxattr,
};

static const struct inode_operations moobl_special_iops = {
	.getattr = moobl_getattr,
	.setattr = moobl_setattr,
	.permission = moobl_permission,
	.listxattr = moobl_listxattr,
};

/* ---- regular file operations ------------------------------------------ */

static void moobl_file_accessed(struct file *file)
{
	if (!(file->f_flags & O_NOATIME))
		touch_atime(&file->f_path);
}

static void moobl_file_modified(struct file *file)
{
	struct inode *inode = file_inode(file);

	moobl_copy_attr(inode, moobl_lower_inode(inode));
}

#if MOOBL_VFS_70
/* end_write gets the layer file's kiocb since 7.0 (fs/backing-file.c), as ovl_file_end_write() */
static void moobl_file_end_write(struct kiocb *iocb, ssize_t ret)
{
	moobl_file_modified(iocb->ki_filp);
}
#else
static void moobl_file_end_write(struct file *file, loff_t pos, ssize_t ret)
{
	moobl_file_modified(file);
}
#endif

/*
 * Write credentials (finding F4, journal 0132). Writes run with the mounter's credentials but
 * with the writer's fsuid, fsgid and groups: ext4 grants its reserved blocks by the fsuid and
 * groups of the task that allocates (ext4_has_free_clusters(), the reserve owner being uid 0 by
 * default), so with the mounter's own a write by an ordinary user could spend the reserve. They
 * are built as overlayfs builds the credentials of a creation (ovl_create_or_link()) and kept
 * while the same identity writes.
 *
 * They also carry CAP_FSETID only when the writer has it. The lower clears set-user-ID and
 * set-group-ID on a write unless the task has that capability (setattr_should_drop_suidgid()),
 * and the layer's own file_remove_privs() judges a mode its inode may hold from before a chmod
 * made on the lower (an RCU-walk revalidation copies nothing, and S_NOSEC stays set): with the
 * mounter's capability the bit survived a write the lower would have cleared for this writer.
 */
static bool moobl_wcred_fits(const struct cred *c, const struct cred *cur, bool fsetid)
{
	return uid_eq(c->fsuid, cur->fsuid) && gid_eq(c->fsgid, cur->fsgid) &&
	       c->group_info == cur->group_info && !!cap_raised(c->cap_effective, CAP_FSETID) == fsetid;
}

/* The credentials a write of the current task runs with; put_cred() them after the call. */
static const struct cred *moobl_wcred_get(struct file *file)
{
	const struct cred *mnt = MOOBL_SB(file_inode(file)->i_sb)->creds;
	const struct cred *cur = current_cred(), *old, *c;
	struct moobl_file *mf = file->private_data;
	bool fsetid = cap_raised(mnt->cap_effective, CAP_FSETID) &&
		      ns_capable_noaudit(&init_user_ns, CAP_FSETID);
	struct cred *wc;

	if (moobl_wcred_fits(mnt, cur, fsetid))
		return get_cred(mnt);
	spin_lock(&mf->lock);
	c = mf->wcred;
	if (c && moobl_wcred_fits(c, cur, fsetid)) {
		get_cred(c);
		spin_unlock(&mf->lock);
		return c;
	}
	spin_unlock(&mf->lock);
	old = override_creds(mnt);
	wc = prepare_creds();
	revert_creds(old);
	if (!wc)
		return ERR_PTR(-ENOMEM);
	wc->fsuid = cur->fsuid;
	wc->fsgid = cur->fsgid;
	set_groups(wc, cur->group_info);
	if (!fsetid)
		cap_lower(wc->cap_effective, CAP_FSETID);
	spin_lock(&mf->lock);
	old = mf->wcred;
	mf->wcred = get_cred(wc);
	spin_unlock(&mf->lock);
	if (old)
		put_cred(old);
	return wc;
}

static int moobl_file_init(struct file *file, struct file *real)
{
	struct moobl_file *mf = kmalloc(sizeof(*mf), GFP_KERNEL);

	if (!mf)
		return -ENOMEM;
	mf->real = real;
	spin_lock_init(&mf->lock);
	mf->wcred = NULL;
	mf->qbuf = NULL;
	mf->qcap = 0;
	mf->qbusy = false;
	file->private_data = mf;
	return 0;
}

/*
 * A buffer of size bytes for a query's results (and, for QUERY3, its values). The results are copied to the caller only after query_sem is
 * released (journal 0105), so they are first gathered in kernel memory; allocating that for
 * the requested limit on every call (up to 4096 records of 272 bytes, a vmalloc) doubled the
 * latency of a query (journal 0139). The buffer is kept with the open file and reused; a
 * query made while another one on the same file holds it gets a buffer of its own. Every
 * record a query returns is written in full first (put_result), and only the values a query
 * writes are copied out (values_used), so nothing of an earlier query reaches the caller.
 */
void *moobl_qbuf_get(struct file *file, size_t size)
{
	struct moobl_file *mf = file->private_data;
	void *old = NULL, *buf;

	spin_lock(&mf->lock);
	if (mf->qbusy) {
		spin_unlock(&mf->lock);
		return kvmalloc(size, GFP_KERNEL_ACCOUNT);
	}
	mf->qbusy = true;
	if (mf->qcap >= size) {
		spin_unlock(&mf->lock);
		return mf->qbuf;
	}
	old = mf->qbuf;
	mf->qbuf = NULL;
	mf->qcap = 0;
	spin_unlock(&mf->lock);
	kvfree(old);
	buf = kvmalloc(size, GFP_KERNEL_ACCOUNT);
	spin_lock(&mf->lock);
	if (buf) {
		mf->qbuf = buf;
		mf->qcap = size;
	} else {
		mf->qbusy = false;
	}
	spin_unlock(&mf->lock);
	return buf;
}

void moobl_qbuf_put(struct file *file, void *buf)
{
	struct moobl_file *mf = file->private_data;

	spin_lock(&mf->lock);
	if (buf && buf == mf->qbuf) {
		mf->qbusy = false;
		buf = NULL;
	}
	spin_unlock(&mf->lock);
	kvfree(buf);
}

#if MOOBL_VFS_70
/* since 7.0 the helpers find the layer file in the kiocb or the VMA, not in ctx->user_file */
#define MOOBL_CTX(file) {						\
	.cred = MOOBL_SB(file_inode(file)->i_sb)->creds,		\
	.accessed = moobl_file_accessed,				\
	.end_write = moobl_file_end_write,				\
}
#else
#define MOOBL_CTX(file) {						\
	.cred = MOOBL_SB(file_inode(file)->i_sb)->creds,		\
	.user_file = (file),						\
	.accessed = moobl_file_accessed,				\
	.end_write = moobl_file_end_write,				\
}
#endif

/*
 * backing_file_open() takes the user file since the 6.12 stable backport of the backing-file LSM
 * hooks; the v6.12 tag takes the user path. Every kernel the module is built for
 * (scripts/supported-kernels) has the new form, and no other is supported (docs/compatibility.md):
 * a kernel with the old one fails here with a message instead of a pointer-type error (M8, 0221).
 */
static_assert(__same_type(backing_file_open,
			  struct file *(const struct file *, int, const struct path *,
					const struct cred *)),
	      "moobfs_layer needs backing_file_open(const struct file *, ...): see docs/compatibility.md");

/*
 * The lower file is opened as the mounter, under override_creds() as overlayfs does
 * (ovl_open_realfile()): an LSM gives a file the identity of the task that allocates it (SELinux:
 * current_sid() in selinux_file_alloc_security()), not of the credentials passed in, and reads,
 * writes and directory reads then run as the mounter. Opened as the caller, the file carried the
 * caller's SID, and a confined mounter needed "fd use" on every caller's domain (journal 0286).
 */
static int moobl_open(struct inode *inode, struct file *file)
{
	struct path *lower = moobl_lower_path(file->f_path.dentry);
	const struct cred *old;
	struct file *realfile;
	int err;

	/*
	 * may_open() checked append-only on this inode, whose flags can be stale when the lower
	 * file was made append-only behind it (an RCU-walk revalidation does not refresh them);
	 * the same check on the lower inode, as the VFS makes it there (fs/namei.c, may_open()).
	 */
	if (IS_APPEND(d_inode(lower->dentry)) &&
	    (((file->f_mode & FMODE_WRITE) && !(file->f_flags & O_APPEND)) ||
	     (file->f_flags & O_TRUNC)))
		return -EPERM;
	/* Creation and truncation were handled by the VFS before open. */
	file->f_flags &= ~(O_CREAT | O_EXCL | O_NOCTTY | O_TRUNC);
	old = override_creds(MOOBL_SB(inode->i_sb)->creds);
	realfile = backing_file_open(file, file->f_flags, lower, current_cred());
	revert_creds(old);
	if (IS_ERR(realfile))
		return PTR_ERR(realfile);
	err = moobl_file_init(file, realfile);
	if (err)
		fput(realfile);
	return err;
}

static int moobl_release(struct inode *inode, struct file *file)
{
	struct moobl_file *mf = file->private_data;

	fput(mf->real);
	if (mf->wcred)
		put_cred(mf->wcred);
	kvfree(mf->qbuf);
	kfree(mf);
	return 0;
}

static ssize_t moobl_read_iter(struct kiocb *iocb, struct iov_iter *iter)
{
	struct file *file = iocb->ki_filp;
	struct backing_file_ctx ctx = MOOBL_CTX(file);
	int err;

	if (!iov_iter_count(iter))
		return 0;
	err = moobl_sync_flags(file);
	if (err)
		return err;
	return backing_file_read_iter(moobl_real(file), iter, iocb,
				      iocb->ki_flags, &ctx);
}

static ssize_t moobl_write_iter(struct kiocb *iocb, struct iov_iter *iter)
{
	struct file *file = iocb->ki_filp;
	struct file *real = moobl_real(file);
	struct backing_file_ctx ctx = MOOBL_CTX(file);
	struct inode *inode = file_inode(file);
	ssize_t ret;

	if (!iov_iter_count(iter))
		return 0;
	ret = moobl_sync_flags(file);
	if (ret)
		return ret;
	/*
	 * RWF_NOAPPEND clears IOCB_APPEND once kiocb_set_rw_flags() found this inode not
	 * append-only, but its flags can be stale. The lower decides, as upstream 19b18e01d036
	 * checks the backing file in backing_file_write_iter(): without it, an asynchronous write
	 * (Linux AIO, io_uring) lands at its offset in an append-only lower, and a synchronous one
	 * appends where the lower refuses (kernels without the backport, docs/references.md).
	 */
	if ((real->f_flags & O_APPEND) && !(iocb->ki_flags & IOCB_APPEND) &&
	    IS_APPEND(file_inode(real)))
		return -EPERM;
	ctx.cred = moobl_wcred_get(file);
	if (IS_ERR(ctx.cred))
		return PTR_ERR(ctx.cred);
	inode_lock(inode);
	ret = file_remove_privs(file);
	if (!ret)
		ret = backing_file_write_iter(real, iter, iocb, iocb->ki_flags, &ctx);
	inode_unlock(inode);
	put_cred(ctx.cred);
	return ret;
}

static ssize_t moobl_splice_read(struct file *in, loff_t *ppos,
				 struct pipe_inode_info *pipe, size_t len,
				 unsigned int flags)
{
	struct backing_file_ctx ctx = MOOBL_CTX(in);
	int err = moobl_sync_flags(in);

	if (err)
		return err;

#if MOOBL_VFS_70
	{
		/* the splice helpers take a kiocb of the layer file, built as ovl_splice_read() */
		struct kiocb iocb;
		ssize_t ret;

		init_sync_kiocb(&iocb, in);
		iocb.ki_pos = *ppos;
		ret = backing_file_splice_read(moobl_real(in), &iocb, pipe, len, flags, &ctx);
		*ppos = iocb.ki_pos;
		return ret;
	}
#else
	return backing_file_splice_read(moobl_real(in), ppos, pipe, len, flags, &ctx);
#endif
}

static ssize_t moobl_splice_write(struct pipe_inode_info *pipe, struct file *out,
				  loff_t *ppos, size_t len, unsigned int flags)
{
	struct backing_file_ctx ctx = MOOBL_CTX(out);
	struct inode *inode = file_inode(out);
	ssize_t ret;

	ret = moobl_sync_flags(out);
	if (ret)
		return ret;
	/*
	 * splice() and do_splice_direct() refuse an O_APPEND output, but on the layer file's
	 * flags; with an F_SETFL racing with this call, the lower file can hold O_APPEND when that
	 * check passed. Upstream 19b18e01d036 makes the same check in backing_file_splice_write().
	 */
	if ((moobl_real(out)->f_flags & O_APPEND) && IS_APPEND(file_inode(moobl_real(out))))
		return -EPERM;
	ctx.cred = moobl_wcred_get(out);
	if (IS_ERR(ctx.cred))
		return PTR_ERR(ctx.cred);
	inode_lock(inode);
	ret = file_remove_privs(out);
#if MOOBL_VFS_70
	if (!ret) {
		/* a kiocb of the layer file, as ovl_splice_write() builds it */
		struct kiocb iocb;

		init_sync_kiocb(&iocb, out);
		iocb.ki_pos = *ppos;
		ret = backing_file_splice_write(pipe, moobl_real(out), &iocb, len, flags, &ctx);
		*ppos = iocb.ki_pos;
	}
#else
	if (!ret)
		ret = backing_file_splice_write(pipe, moobl_real(out), ppos, len,
						flags, &ctx);
#endif
	inode_unlock(inode);
	put_cred(ctx.cred);
	return ret;
}

static int moobl_mmap(struct file *file, struct vm_area_struct *vma)
{
	struct backing_file_ctx ctx = MOOBL_CTX(file);
	int err = moobl_sync_flags(file);

	if (err)
		return err;
	/*
	 * do_mmap() refuses a shared mapping of a writable file on an append-only inode, but it
	 * asked this inode's flags; the lower's are the current ones. VM_SHARED is set only for a
	 * shared mapping of a file open for writing, the case do_mmap() refuses.
	 */
	if ((vma->vm_flags & VM_SHARED) && IS_APPEND(file_inode(moobl_real(file))))
		return -EACCES;

	return backing_file_mmap(moobl_real(file), vma, &ctx);
}

static int moobl_fsync(struct file *file, loff_t start, loff_t end, int datasync)
{
	const struct cred *old = override_creds(MOOBL_SB(file_inode(file)->i_sb)->creds);
	int err = vfs_fsync_range(moobl_real(file), start, end, datasync);

	revert_creds(old);
	return err;
}

/* Advice and readahead(2) act on the page cache, which only the lower file has (V1, journal 0155). */
static int moobl_fadvise(struct file *file, loff_t offset, loff_t len, int advice)
{
	const struct cred *old = override_creds(MOOBL_SB(file_inode(file)->i_sb)->creds);
	int err = vfs_fadvise(moobl_real(file), offset, len, advice);

	revert_creds(old);
	return err;
}

static loff_t moobl_llseek(struct file *file, loff_t offset, int whence)
{
	struct file *real = moobl_real(file);
	struct inode *inode = file_inode(file);
	loff_t ret;

	if (offset == 0) {
		if (whence == SEEK_CUR)
			return file->f_pos;
		if (whence == SEEK_SET)
			return vfs_setpos(file, 0, 0);
	}
	inode_lock(inode);
	real->f_pos = file->f_pos;
	ret = vfs_llseek(real, offset, whence);
	file->f_pos = real->f_pos;
	inode_unlock(inode);
	return ret;
}

static long moobl_fallocate(struct file *file, int mode, loff_t offset, loff_t len)
{
	struct inode *inode = file_inode(file);
	const struct cred *old, *wc;
	long ret;

	wc = moobl_wcred_get(file);
	if (IS_ERR(wc))
		return PTR_ERR(wc);
	inode_lock(inode);
	ret = file_remove_privs(file);
	if (!ret) {
		old = override_creds(wc);
		ret = vfs_fallocate(moobl_real(file), mode, offset, len);
		revert_creds(old);
		moobl_file_modified(file);
	}
	inode_unlock(inode);
	put_cred(wc);
	return ret;
}

/*
 * A clone or a copy checks the backing files' flags again (generic_file_rw_checks() refuses an
 * output file open with O_APPEND), so both follow F_SETFL first, as for a read or a write, and
 * as ovl_real_fdget() does for each file in ovl_copyfile(). Clearing O_APPEND on an append-only
 * lower inode stays refused (moobl_sync_flags()).
 */
static int moobl_sync_files(struct file *in, struct file *out)
{
	int err = moobl_sync_flags(in);

	return err ? err : moobl_sync_flags(out);
}

static loff_t moobl_remap_file_range(struct file *in, loff_t pos_in, struct file *out,
				     loff_t pos_out, loff_t len, unsigned int flags)
{
	struct inode *inode_out = file_inode(out);
	const struct cred *old, *wc;
	loff_t ret;

	if (file_inode(in)->i_sb != inode_out->i_sb)
		return -EXDEV;
	ret = moobl_sync_files(in, out);
	if (ret)
		return ret;
	wc = moobl_wcred_get(out);
	if (IS_ERR(wc))
		return PTR_ERR(wc);
	if (!(flags & REMAP_FILE_DEDUP)) {
		/*
		 * A clone changes the content. The lower call runs with the mounter's
		 * credentials, which keep set-user-ID, set-group-ID and file capabilities,
		 * so they are dropped here with the caller's, as for a write. A dedupe
		 * leaves the content as it was. The lock is held across the lower call, as
		 * for a write.
		 */
		inode_lock(inode_out);
		ret = file_remove_privs(out);
		if (ret)
			goto unlock;
	}
	old = override_creds(wc);
	if (flags & REMAP_FILE_DEDUP)
		ret = vfs_dedupe_file_range_one(moobl_real(in), pos_in, moobl_real(out),
						pos_out, len, flags);
	else
		ret = vfs_clone_file_range(moobl_real(in), pos_in, moobl_real(out),
					   pos_out, len, flags);
	revert_creds(old);
	moobl_file_modified(out);
unlock:
	if (!(flags & REMAP_FILE_DEDUP))
		inode_unlock(inode_out);
	put_cred(wc);
	return ret;
}

static ssize_t moobl_copy_file_range(struct file *in, loff_t pos_in, struct file *out,
				     loff_t pos_out, size_t len, unsigned int flags)
{
	const struct cred *old, *wc;
	ssize_t ret;

	if (file_inode(in)->i_sb != file_inode(out)->i_sb)
		return -EXDEV;
	ret = moobl_sync_files(in, out);
	if (ret)
		return ret;
	wc = moobl_wcred_get(out);
	if (IS_ERR(wc))
		return PTR_ERR(wc);
	/* as for a clone: drop the privileges of the target with the caller's credentials */
	inode_lock(file_inode(out));
	ret = file_remove_privs(out);
	if (ret)
		goto unlock;
	old = override_creds(wc);
	ret = vfs_copy_file_range(moobl_real(in), pos_in, moobl_real(out), pos_out,
				  len, flags);
	revert_creds(old);
	moobl_file_modified(out);
unlock:
	inode_unlock(file_inode(out));
	put_cred(wc);
	return ret;
}

/* With the mounter's credentials, as the other delegated I/O and as ovl_flush() (M8, 0221). */
static int moobl_flush(struct file *file, fl_owner_t id)
{
	struct file *real = moobl_real(file);
	const struct cred *old;
	int err = 0;

	if (real->f_op->flush) {
		old = override_creds(MOOBL_SB(file_inode(file)->i_sb)->creds);
		err = real->f_op->flush(real, id);
		revert_creds(old);
	}
	return err;
}

static const struct file_operations moobl_file_fops = {
	.open = moobl_open,
	.release = moobl_release,
	.llseek = moobl_llseek,
	.read_iter = moobl_read_iter,
	.write_iter = moobl_write_iter,
	.splice_read = moobl_splice_read,
	.splice_write = moobl_splice_write,
	.mmap = moobl_mmap,
	.fsync = moobl_fsync,
	.fadvise = moobl_fadvise,
	.fallocate = moobl_fallocate,
	.flush = moobl_flush,
	.remap_file_range = moobl_remap_file_range,
	.copy_file_range = moobl_copy_file_range,
#if MOOBL_VFS_70
	/*
	 * 7.0 and 7.3 refuse leases with EINVAL when ->setlease is NULL, where 6.12 fell back to
	 * generic_setlease() (porting.rst; fs/locks.c, kernel_setlease()): set it, as overlayfs
	 * does (fs/overlayfs/file.c). Directories keep none, so a lease on one stays refused, as
	 * vfs_setlease() refuses it on 6.12.
	 */
	.setlease = generic_setlease,
#endif
};

/* ---- directory file operations ---------------------------------------- */

/* As the mounter, like moobl_open() and ovl_dir_open_realfile() (journal 0286). */
static int moobl_dir_open(struct inode *inode, struct file *file)
{
	const struct cred *old = override_creds(MOOBL_SB(inode->i_sb)->creds);
	struct file *real = dentry_open(moobl_lower_path(file->f_path.dentry),
					O_RDONLY | O_DIRECTORY, current_cred());
	int err;

	revert_creds(old);
	if (IS_ERR(real))
		return PTR_ERR(real);
	err = moobl_file_init(file, real);
	if (err)
		fput(real);
	return err;
}

/*
 * Directory reads are data operations on an open file: like read(2) on a file they run with the
 * mounter's credentials (ADR-0011), the caller having been checked when it opened the layer's
 * directory. Without the switch, an LSM saw the caller in iterate_dir()'s
 * security_file_permission() against the lower directory's label, which ADR-0011 does not say
 * (review item 8, journal 0120); overlayfs reads directories the same way.
 */
static int moobl_iterate(struct file *file, struct dir_context *ctx)
{
	struct file *real = moobl_real(file);
	const struct cred *old;
	int err;

	real->f_pos = ctx->pos;
	old = override_creds(MOOBL_SB(file_inode(file)->i_sb)->creds);
	err = iterate_dir(real, ctx);
	revert_creds(old);
	ctx->pos = real->f_pos;
	fsstack_copy_attr_atime(file_inode(file), file_inode(real));
	return err;
}

static loff_t moobl_dir_llseek(struct file *file, loff_t offset, int whence)
{
	struct file *real = moobl_real(file);
	loff_t ret;

	inode_lock(file_inode(file));
	ret = vfs_llseek(real, offset, whence);
	if (ret >= 0)
		file->f_pos = ret;
	inode_unlock(file_inode(file));
	return ret;
}

static const struct file_operations moobl_dir_fops = {
	.open = moobl_dir_open,
	.release = moobl_release,
	.iterate_shared = moobl_iterate,
	.llseek = moobl_dir_llseek,
	.read = generic_read_dir,
	.fsync = moobl_fsync,
	.unlocked_ioctl = moobl_root_ioctl,
	.compat_ioctl = compat_ptr_ioctl,
};

/* ---- mount ------------------------------------------------------------- */

struct moobl_fc {
	char *lower;
	bool nolinks;
	bool noindex;
	u64 index_budget;
	int domain_depth;		/* -1: default */
	int index_idle;			/* -1: default */
	u32 index_build_work;		/* 0: default */
};

enum { Opt_lower, Opt_nolinks, Opt_noindex, Opt_index_budget, Opt_domain_depth,
	Opt_index_idle, Opt_index_build_work };

static const struct fs_parameter_spec moobl_params[] = {
	fsparam_string("lower", Opt_lower),
	fsparam_flag("nolinks", Opt_nolinks),
	fsparam_flag("noindex", Opt_noindex),
	fsparam_string("index_budget", Opt_index_budget),
	fsparam_u32("domain_depth", Opt_domain_depth),
	fsparam_u32("index_idle", Opt_index_idle),
	fsparam_u32("index_build_work", Opt_index_build_work),
	{}
};

/*
 * An option given on remount through the new mount API, already parsed into ctx: accepted when
 * it equals the mounted value, refused otherwise. libmount sends every option of the mount's
 * mountinfo line again on "mount -o remount,ro" (fspick, then fsconfig for each), so refusing
 * them all made every remount fail with util-linux 2.41 (journal 0118); a change is still
 * never accepted and dropped (journal 0106). NFS compares in the same way
 * (nfs_compare_remount_data). lower= is compared as the directory it resolves to, since
 * mountinfo prints it with seq_path.
 */
static int moobl_reconf_same(struct fs_context *fc, struct moobl_fc *ctx, int opt,
			     const char *key)
{
	struct moobl_sb *sbi = MOOBL_SB(fc->root->d_sb);
	struct path p;
	bool same;
	int err;

	switch (opt) {
	case Opt_lower:
		err = kern_path(ctx->lower, LOOKUP_FOLLOW | LOOKUP_DIRECTORY, &p);
		if (err == -ENOMEM)
			return err;
		same = !err && path_equal(&p, &sbi->lower);
		if (!err)
			path_put(&p);
		break;
	case Opt_nolinks:
		same = sbi->nolinks;
		break;
	case Opt_noindex:
		same = !sbi->index.enabled;
		break;
	case Opt_index_budget:
		same = ctx->index_budget == sbi->index.budget;
		break;
	case Opt_domain_depth:
		same = (unsigned int)ctx->domain_depth == sbi->index.domain_depth;
		break;
	case Opt_index_idle:
		same = (unsigned int)ctx->index_idle == sbi->index.idle;
		break;
	case Opt_index_build_work:
		same = ctx->index_build_work == sbi->index.build_work_limit;
		break;
	default:
		same = false;
	}
	return same ? 0 : invalfc(fc, "%s cannot be changed on remount", key);
}

static int moobl_parse_param(struct fs_context *fc, struct fs_parameter *param)
{
	struct moobl_fc *ctx = fc->fs_private;
	struct fs_parse_result result;
	int opt;

	/*
	 * No option can change on remount (read-only and read-write are the VFS's). As overlayfs
	 * does, the old mount(2) API passes the current options again and they are ignored. The
	 * new API is told about a change instead of having it accepted and dropped (journal
	 * 0106), and an option repeated with its current value is accepted (journal 0118).
	 */
	if (fc->purpose == FS_CONTEXT_FOR_RECONFIGURE && fc->oldapi)
		return 0;
	opt = fs_parse(fc, moobl_params, param, &result);
	if (opt < 0)
		return opt;
	switch (opt) {
	case Opt_lower:
		kfree(ctx->lower);
		ctx->lower = param->string;
		param->string = NULL;
		break;
	case Opt_nolinks:
		ctx->nolinks = true;
		break;
	case Opt_noindex:
		ctx->noindex = true;
		break;
	case Opt_index_budget: {
		char *end;
		u64 v = memparse(param->string, &end);

		if (*end || v < (1ULL << 20) || v > (4ULL << 30))
			return invalfc(fc, "index_budget must be between 1M and 4G");
		ctx->index_budget = v;
		break;
	}
	case Opt_domain_depth:
		if (result.uint_32 > 8)
			return invalfc(fc, "domain_depth must be between 0 and 8");
		ctx->domain_depth = (int)result.uint_32;
		break;
	case Opt_index_idle:
		if (result.uint_32 > 86400)
			return invalfc(fc, "index_idle must be between 0 and 86400 seconds");
		ctx->index_idle = (int)result.uint_32;
		break;
	case Opt_index_build_work:
		if (result.uint_32 < MOOBL_BUILD_WORK_MIN ||
		    result.uint_32 > MOOBL_BUILD_WORK_MAX)
			return invalfc(fc, "index_build_work must be between 1024 and 65536");
		ctx->index_build_work = result.uint_32;
		break;
	}
	if (fc->purpose == FS_CONTEXT_FOR_RECONFIGURE)
		return moobl_reconf_same(fc, ctx, opt, param->key);
	return 0;
}

static int moobl_fill_super(struct super_block *sb, struct fs_context *fc)
{
	struct moobl_fc *ctx = fc->fs_private;
	struct moobl_sb *sbi;
	struct inode *root_inode;
	struct dentry *root, *lower_root;
	struct cred *cred;
	int err;

	if (!ctx->lower)
		return invalfc(fc, "lower= is required");
	sbi = kzalloc(sizeof(*sbi), GFP_KERNEL);
	if (!sbi)
		return -ENOMEM;
	sb->s_fs_info = sbi;
	/* Initialize the index state first: kill_sb tears it down on every failure path. */
	moobl_index_init(sb, ctx->index_budget ? ctx->index_budget : MOOBL_INDEX_BUDGET_DEFAULT,
			 !ctx->noindex, ctx->domain_depth < 0 ? 1 : (unsigned int)ctx->domain_depth,
			 ctx->index_idle < 0 ? MOOBL_INDEX_IDLE_DEFAULT : (unsigned int)ctx->index_idle,
			 ctx->index_build_work ? ctx->index_build_work : MOOBL_BUILD_WORK_DEFAULT);
	err = kern_path(ctx->lower, LOOKUP_FOLLOW | LOOKUP_DIRECTORY, &sbi->lower);
	if (err) {
		/* the walk's own error: ENOENT, ENOTDIR, EACCES, or ENOMEM, not always EINVAL */
		errorfc(fc, "cannot resolve lower directory");
		return err;
	}
	if (sbi->lower.dentry->d_sb->s_magic == MOOBL_SUPER_MAGIC)
		return invalfc(fc, "lower cannot be another moobfs_layer mount");
	/*
	 * The layer passes the lower's ids through unmapped (nop_mnt_idmap): on an idmapped
	 * lower mount its checks would use the on-disk ids, not the ones that mount shows, and a
	 * caller could act on files the lower mount gives to someone else (journal 0117).
	 */
	if (is_idmapped_mnt(sbi->lower.mnt))
		return invalfc(fc, "lower cannot be an idmapped mount");
	if (moobl_casefolded(sbi->lower.dentry))
		return invalfc(fc, "lower cannot be a casefolded directory");
	sb->s_stack_depth = sbi->lower.dentry->d_sb->s_stack_depth + 1;
	{
		struct kstat st;

		err = vfs_getattr_nosec(&sbi->lower, &st, STATX_BASIC_STATS, AT_STATX_DONT_SYNC);
		if (err)
			return err;
		sbi->lower_dev = st.dev;
	}
	if (sb->s_stack_depth > FILESYSTEM_MAX_STACK_DEPTH)
		return invalfc(fc, "maximum filesystem stacking depth exceeded");
	cred = prepare_creds();
	if (!cred)
		return -ENOMEM;
	/* Delegated work never overrides disk quota limits or uses reserved space. */
	cap_lower(cred->cap_effective, CAP_SYS_RESOURCE);
	sbi->creds = cred;
	sbi->nolinks = ctx->nolinks;
	sb->s_xattr = moobl_xattr_handlers;
	{
		/* Refuse a lower tree written by a newer encoding; absence is fine. */
		u8 marker[16];
		int n = vfs_getxattr(&nop_mnt_idmap, sbi->lower.dentry,
				     MOOB_ATTR_PREFIX MOOB_ATTR_FORMAT_NAME, marker, sizeof(marker));

		if (n > 0) {
			unsigned int version = moob_attr_parse_format(marker, n);

			if (!version || version > MOOB_ATTR_FORMAT_VERSION)
				return invalfc(fc, "lower tree uses an unsupported moobfs attribute format");
		} else if (n == 0 || n == -ERANGE) {
			/* An empty marker, or one longer than any version number, is not a version. */
			return invalfc(fc, "lower tree uses an unsupported moobfs attribute format");
		} else if (n == -EOPNOTSUPP) {
			pr_info("moobfs_layer: lower filesystem has no user xattr support; typed attributes unavailable\n");
		} else if (n != -ENODATA) {
			errorfc(fc, "cannot read the moobfs format marker on the lower root");
			return n;
		}
	}
	sb->s_magic = MOOBL_SUPER_MAGIC;
	sb->s_op = &moobl_sops;
	moobl_set_d_op(sb, &moobl_dops);
	sb->s_maxbytes = sbi->lower.dentry->d_sb->s_maxbytes;
	sb->s_time_gran = sbi->lower.dentry->d_sb->s_time_gran;
	sb->s_blocksize = sbi->lower.dentry->d_sb->s_blocksize;
	sb->s_blocksize_bits = sbi->lower.dentry->d_sb->s_blocksize_bits;
	sb->s_flags |= SB_NOSEC;	/* lower enforces suid/sgid clearing */
	if (sbi->lower.dentry->d_sb->s_flags & SB_POSIXACL)
		sb->s_flags |= SB_POSIXACL;	/* ACL xattrs route to get_acl/set_acl, delegated below */
	sb->s_iflags |= SB_I_NOEXEC | SB_I_NODEV | SB_I_SKIP_SYNC;

	root_inode = moobl_get_inode(sb, d_inode(sbi->lower.dentry));
	if (IS_ERR(root_inode))
		return PTR_ERR(root_inode);
	root = d_make_root(root_inode);
	if (!root)
		return -ENOMEM;
	sb->s_root = root;
	/*
	 * moobl_set_lower_path() takes the reference only when it succeeds: on failure it is
	 * dropped here, or the lower root stays pinned after the mount fails (found by syzkaller
	 * with an allocation fault, journal 0112).
	 */
	lower_root = dget(sbi->lower.dentry);
	err = moobl_set_lower_path(root, sbi->lower.mnt, lower_root);
	if (err) {
		dput(lower_root);
		return err;
	}
	err = moobl_index_shrinker_start(sb);
	if (err)
		return err;
	moobl_index_mount(sb);
	return 0;
}

static int moobl_get_tree(struct fs_context *fc)
{
	return get_tree_nodev(fc, moobl_fill_super);
}

static void moobl_free_fc(struct fs_context *fc)
{
	struct moobl_fc *ctx = fc->fs_private;

	if (ctx) {
		kfree(ctx->lower);
		kfree(ctx);
	}
}

static const struct fs_context_operations moobl_context_ops = {
	.parse_param = moobl_parse_param,
	.get_tree = moobl_get_tree,
	.free = moobl_free_fc,
};

static int moobl_init_fs_context(struct fs_context *fc)
{
	struct moobl_fc *ctx = kzalloc(sizeof(*ctx), GFP_KERNEL);

	if (!ctx)
		return -ENOMEM;
	ctx->domain_depth = -1;
	ctx->index_idle = -1;
	fc->fs_private = ctx;
	fc->ops = &moobl_context_ops;
	return 0;
}

static void moobl_kill_sb(struct super_block *sb)
{
	struct moobl_sb *sbi = sb->s_fs_info;

	kill_anon_super(sb);
	if (sbi) {
		moobl_index_destroy(sb);
		if (sbi->creds)
			put_cred(sbi->creds);
		path_put(&sbi->lower);
		kfree(sbi);
	}
}

static struct file_system_type moobl_fs_type = {
	.owner = THIS_MODULE,
	.name = MOOBL_NAME,
	.init_fs_context = moobl_init_fs_context,
	.parameters = moobl_params,
	.kill_sb = moobl_kill_sb,
};
MODULE_ALIAS_FS(MOOBL_NAME);

static void moobl_inode_init_once(void *obj)
{
	inode_init_once(&((struct moobl_inode *)obj)->vfs_inode);
}

static int __init moobl_init(void)
{
	int err;

	moobl_inode_cache = kmem_cache_create("moobl_inode", sizeof(struct moobl_inode),
					      0, SLAB_RECLAIM_ACCOUNT | SLAB_ACCOUNT,
					      moobl_inode_init_once);
	if (!moobl_inode_cache)
		return -ENOMEM;
	err = register_filesystem(&moobl_fs_type);
	if (err)
		kmem_cache_destroy(moobl_inode_cache);
	return err;
}

static void __exit moobl_exit(void)
{
	unregister_filesystem(&moobl_fs_type);
	rcu_barrier();
	kmem_cache_destroy(moobl_inode_cache);
}

module_init(moobl_init);
module_exit(moobl_exit);
MODULE_LICENSE("GPL");
MODULE_AUTHOR("Studio Moob");
MODULE_VERSION("0.8.0");
MODULE_DESCRIPTION("MoobFS memory layer: stacked filesystem with a typed attribute index");
