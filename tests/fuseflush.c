/* SPDX-License-Identifier: GPL-2.0-only */
/*
 * fuseflush: a FUSE filesystem with one file, f, whose daemon writes to a log the uid of every
 * FUSE_FLUSH it receives (review item M8.3, journals 0221 and 0323). Stacked under the layer as
 * its lower, it shows with which credentials moobl_flush() calls the lower's ->flush: FUSE
 * stamps a flush with the fsuid of the task that sends it (fuse_force_creds(), fs/fuse/dev.c).
 * ext4, btrfs and XFS have no ->flush, so no supported lower can show it.
 *
 *   fuseflush <mount point> <ready file> <log file>
 *
 * Mounts on <mount point>, creates <ready file> once INIT is answered, and appends
 * "flush uid=U" to <log file> for each flush. It answers what a lookup, stat, open, read of
 * an empty file and close need; other requests get ENOSYS. It exits when unmounted. No
 * libfuse: the protocol of <linux/fuse.h> directly, as tests/fusestall.c.
 */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <linux/fuse.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mount.h>
#include <sys/stat.h>
#include <unistd.h>

static char buf[FUSE_MIN_READ_BUFFER + 65536];
static int fd;

static void reply(const struct fuse_in_header *in, int err, const void *body, size_t len)
{
	char out[sizeof(struct fuse_out_header) + 512];
	struct fuse_out_header *h = (struct fuse_out_header *)out;

	if (len > sizeof(out) - sizeof(*h))
		exit(1);
	memset(out, 0, sizeof(out));
	h->len = (uint32_t)(sizeof(*h) + len);
	h->error = -err;
	h->unique = in->unique;
	if (len)
		memcpy(out + sizeof(*h), body, len);
	if (write(fd, out, h->len) != (ssize_t)h->len && errno != ENOENT)
		exit(1);	/* ENOENT: the request was interrupted */
}

static void fill_attr(struct fuse_attr *a, uint64_t ino)
{
	memset(a, 0, sizeof(*a));
	a->ino = ino;
	a->mode = ino == FUSE_ROOT_ID ? S_IFDIR | 0755 : S_IFREG | 0666;
	a->nlink = ino == FUSE_ROOT_ID ? 2 : 1;
	a->blksize = 4096;
}

int main(int argc, char **argv)
{
	char opts[128];
	int ready = 0;
	FILE *log;

	if (argc != 4)
		return 2;
	log = fopen(argv[3], "a");
	if (!log)
		return 2;
	setvbuf(log, NULL, _IOLBF, 0);
	fd = open("/dev/fuse", O_RDWR | O_CLOEXEC);
	if (fd < 0) {
		perror("/dev/fuse");
		return 2;
	}
	snprintf(opts, sizeof opts, "fd=%d,rootmode=40000,user_id=0,group_id=0,allow_other", fd);
	if (mount("fuseflush", argv[1], "fuse", MS_NOSUID | MS_NODEV, opts)) {
		perror("mount");
		return 2;
	}
	for (;;) {
		struct fuse_in_header *in = (struct fuse_in_header *)buf;
		const char *arg = buf + sizeof(*in);
		ssize_t n = read(fd, buf, sizeof buf);

		if (n < 0 && (errno == EINTR || errno == EAGAIN))
			continue;
		if (n < (ssize_t)sizeof(*in))
			return n < 0 ? 1 : 0;	/* ENODEV: unmounted */
		switch (in->opcode) {
		case FUSE_INIT: {
			struct fuse_init_out o;

			memset(&o, 0, sizeof(o));
			o.major = FUSE_KERNEL_VERSION;
			o.minor = FUSE_KERNEL_MINOR_VERSION;
			o.max_write = 4096;
			o.max_readahead = 4096;
			reply(in, 0, &o, sizeof(o));
			if (!ready) {
				int r = open(argv[2], O_CREAT | O_WRONLY | O_CLOEXEC, 0644);

				if (r < 0 || close(r))
					return 1;
				ready = 1;
			}
			break;
		}
		case FUSE_LOOKUP: {
			struct fuse_entry_out o;

			if (in->nodeid != FUSE_ROOT_ID || strcmp(arg, "f")) {
				reply(in, ENOENT, NULL, 0);
				break;
			}
			memset(&o, 0, sizeof(o));
			o.nodeid = 2;
			o.generation = 1;
			fill_attr(&o.attr, 2);
			reply(in, 0, &o, sizeof(o));
			break;
		}
		case FUSE_GETATTR: {
			struct fuse_attr_out o;

			memset(&o, 0, sizeof(o));
			fill_attr(&o.attr, in->nodeid);
			reply(in, 0, &o, sizeof(o));
			break;
		}
		case FUSE_OPEN:
		case FUSE_OPENDIR: {
			struct fuse_open_out o;

			memset(&o, 0, sizeof(o));
			o.fh = 1;
			reply(in, 0, &o, sizeof(o));
			break;
		}
		case FUSE_READ:
		case FUSE_READDIR:	/* an empty file, and a directory read as empty */
			reply(in, 0, NULL, 0);
			break;
		case FUSE_FLUSH:
			fprintf(log, "flush uid=%u\n", in->uid);
			reply(in, 0, NULL, 0);
			break;
		case FUSE_RELEASE:
		case FUSE_RELEASEDIR:
		case FUSE_ACCESS:
			reply(in, 0, NULL, 0);
			break;
		case FUSE_GETXATTR:
			reply(in, ENODATA, NULL, 0);
			break;
		case FUSE_LISTXATTR: {
			const struct fuse_getxattr_in *g = (const void *)arg;
			struct fuse_getxattr_out o;

			if (g->size) {
				reply(in, 0, NULL, 0);
				break;
			}
			memset(&o, 0, sizeof(o));
			reply(in, 0, &o, sizeof(o));
			break;
		}
		case FUSE_STATFS: {
			struct fuse_statfs_out o;

			memset(&o, 0, sizeof(o));
			o.st.bsize = 4096;
			o.st.frsize = 4096;
			o.st.namelen = 255;
			reply(in, 0, &o, sizeof(o));
			break;
		}
		case FUSE_FORGET:
		case FUSE_BATCH_FORGET:
		case FUSE_INTERRUPT:
			break;	/* no reply */
		default:
			reply(in, ENOSYS, NULL, 0);
		}
	}
}
