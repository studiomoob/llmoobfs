/* SPDX-License-Identifier: GPL-2.0-only */
/*
 * Multi-mode harness (roadmap E4, journal 0331), in the manner of unionmount-testsuite: one fixed
 * operation script, run on the plain lower, through the layer and through the layer over a
 * read-only lower, each result normalized, and the modes compared. The step multimode of
 * vm/suite.sh (vm/suite-multimode.sh) runs it on ext4, btrfs and XFS.
 *
 *   multimode run <a|b|ab> <root>     run phase a (build the tree), b (operate on it) or both
 *                                     under <root>; one line per operation ("op <tag> <what>:
 *                                     <result>"), then the dump of <root>
 *   multimode dump <root>             only the dump: one line per name, sorted, with type, mode,
 *                                     owner, link count, size, a content hash or link target and
 *                                     every user.* and trusted.* attribute in hex
 *   multimode compare <rw|ro|same> <base> <other>
 *                                     compare two outputs line by line; a difference is accepted
 *                                     only when the table below lists it for that pair (rw: the
 *                                     plain lower against the layer; ro: a read-only plain lower
 *                                     against the layer over it; same: no difference at all).
 *                                     Prints MULTIMODE_EXPECTED for each accepted difference with
 *                                     the document that states it, MULTIMODE_DIFF for any other;
 *                                     exits 1 if there is one.
 *
 * The layer is mounted with its default options (domain_depth=1): d1 and d2 below the root are
 * two domains. Results that are not compared, on purpose: inode and device numbers (the layer
 * reports the lower's inode number on its own device, docs/research-stacked-fs-kernel-rules.md
 * R-INODE-4), timestamps, block counts, and security.* attributes (labels belong to the LSM).
 * Everything runs as root; credentials are the subject of other steps.
 */
#define _GNU_SOURCE
#include <sys/types.h>
#include <sys/stat.h>
#include <sys/mman.h>
#include <sys/xattr.h>
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include "moobfs_attr.h"

#ifndef RENAME_NOREPLACE
#define RENAME_NOREPLACE (1 << 0)
#endif
#ifndef RENAME_EXCHANGE
#define RENAME_EXCHANGE (1 << 1)
#endif

/* ---------------------------------------------------------------- results */

static const char *errname(int e)
{
	static char buf[16];

	switch (e) {
#define E(x) case x: return #x
	E(EPERM); E(ENOENT); E(EIO); E(EBADF); E(EACCES); E(EBUSY); E(EEXIST); E(EXDEV);
	E(ENODEV); E(ENOTDIR); E(EISDIR); E(EINVAL); E(ENOSPC); E(EROFS); E(EMLINK);
	E(ERANGE); E(ENAMETOOLONG); E(ENOTEMPTY); E(ELOOP); E(ENODATA); E(EOPNOTSUPP);
	E(ENOTTY); E(EFBIG); E(E2BIG); E(ENOMEM); E(ESTALE); E(EREMOTE); E(ETXTBSY);
#undef E
	}
	snprintf(buf, sizeof(buf), "E%d", e);
	return buf;
}

static void op(const char *tag, const char *what, const char *result)
{
	printf("op %s %s: %s\n", tag, what, result);
}

/* "ok" for rc >= 0, else the errno name */
static void op_rc(const char *tag, const char *what, long rc)
{
	op(tag, what, rc < 0 ? errname(errno) : "ok");
}

static uint64_t fnv(uint64_t h, const unsigned char *p, size_t n)
{
	while (n--) {
		h ^= *p++;
		h *= 0x100000001b3ULL;
	}
	return h;
}

static void hex(char *out, size_t outsz, const unsigned char *p, size_t n)
{
	size_t i;

	out[0] = 0;
	for (i = 0; i < n && 2 * i + 3 <= outsz; i++)
		sprintf(out + 2 * i, "%02x", p[i]);
}

/* the content of a file: "size=<n> fnv=<hash>", or the errno name */
static int content(const char *path, char *out, size_t outsz)
{
	unsigned char buf[65536];
	uint64_t h = 0xcbf29ce484222325ULL;
	long long total = 0;
	ssize_t n;
	int fd = open(path, O_RDONLY | O_NOFOLLOW);

	if (fd < 0)
		return -1;
	while ((n = read(fd, buf, sizeof(buf))) > 0) {
		h = fnv(h, buf, (size_t)n);
		total += n;
	}
	close(fd);
	if (n < 0)
		return -1;
	snprintf(out, outsz, "size=%lld fnv=%016llx", total, (unsigned long long)h);
	return 0;
}

static int cmpstr(const void *a, const void *b)
{
	return strcmp(*(char *const *)a, *(char *const *)b);
}

/* user.* and trusted.* names of path (not followed), sorted, each with its value in hex */
static void xattrs(const char *path, int values, char *out, size_t outsz)
{
	char list[65536], *names[512], val[8192], h[2 * 8192 + 1];
	ssize_t len = llistxattr(path, list, sizeof(list));
	size_t n = 0, used = 0;
	char *p;

	out[0] = 0;
	if (len < 0) {
		snprintf(out, outsz, "%s", errname(errno));
		return;
	}
	for (p = list; p < list + len && n < 512; p += strlen(p) + 1)
		if (!strncmp(p, "user.", 5) || !strncmp(p, "trusted.", 8))
			names[n++] = p;
	qsort(names, n, sizeof(names[0]), cmpstr);
	for (size_t i = 0; i < n; i++) {
		int w;

		if (values) {
			ssize_t vl = lgetxattr(path, names[i], val, sizeof(val));

			if (vl < 0)
				snprintf(h, sizeof(h), "%s", errname(errno));
			else
				hex(h, sizeof(h), (unsigned char *)val, (size_t)vl);
			w = snprintf(out + used, outsz - used, "%s%s=%s", i ? "," : "", names[i], h);
		} else {
			w = snprintf(out + used, outsz - used, "%s%s", i ? "," : "", names[i]);
		}
		if (w < 0 || (size_t)w >= outsz - used)
			break;
		used += (size_t)w;
	}
}

/* the entries of a directory as "name/d_type", sorted ("." and ".." included) */
static void listing(const char *tag, const char *dir)
{
	char *names[256], what[512], out[16384];
	size_t n = 0, used = 0;
	struct dirent *d;
	DIR *dp = opendir(dir);

	snprintf(what, sizeof(what), "readdir %s", dir);
	if (!dp) {
		op(tag, what, errname(errno));
		return;
	}
	while ((d = readdir(dp)) && n < 256) {
		char *e = malloc(strlen(d->d_name) + 8);

		if (!e)
			exit(2);
		sprintf(e, "%s/%u", d->d_name, (unsigned int)d->d_type);
		names[n++] = e;
	}
	closedir(dp);
	qsort(names, n, sizeof(names[0]), cmpstr);
	strcpy(out, "ok");
	used = 2;
	for (size_t i = 0; i < n; i++) {
		int w = snprintf(out + used, sizeof(out) - used, " %s", names[i]);

		if (w > 0 && (size_t)w < sizeof(out) - used)
			used += (size_t)w;
		free(names[i]);
	}
	op(tag, what, out);
}

/* ---------------------------------------------------------------- dump */

static void dump_one(const char *path)
{
	struct stat st;
	char extra[8192], xa[65536];
	char type;

	if (lstat(path, &st) < 0) {
		printf("dump %s %s\n", path, errname(errno));
		return;
	}
	extra[0] = 0;
	switch (st.st_mode & S_IFMT) {
	case S_IFREG:
		type = 'f';
		if (content(path, extra, sizeof(extra)) < 0)
			snprintf(extra, sizeof(extra), "content=%s", errname(errno));
		break;
	case S_IFDIR:
		type = 'd';
		snprintf(extra, sizeof(extra), "size=%lld", (long long)st.st_size);
		break;
	case S_IFLNK: {
		char t[4096];
		ssize_t n = readlink(path, t, sizeof(t) - 1);

		type = 'l';
		if (n < 0)
			snprintf(extra, sizeof(extra), "target=%s", errname(errno));
		else {
			t[n] = 0;
			snprintf(extra, sizeof(extra), "size=%lld target=%s", (long long)st.st_size, t);
		}
		break;
	}
	case S_IFIFO:
		type = 'p';
		break;
	default:
		type = '?';
		break;
	}
	xattrs(path, 1, xa, sizeof(xa));
	printf("dump %s %c %04o %u:%u nlink=%lu %s xattrs=%s\n", path, type,
	       (unsigned int)(st.st_mode & 07777), (unsigned int)st.st_uid, (unsigned int)st.st_gid,
	       (unsigned long)st.st_nlink, extra, xa);
}

static void dump_tree(const char *dir)
{
	struct dirent **ents;
	int n = scandir(dir, &ents, NULL, alphasort);

	dump_one(dir);
	if (n < 0)
		return;
	for (int i = 0; i < n; i++) {
		char path[4096];
		struct stat st;

		if (strcmp(ents[i]->d_name, ".") && strcmp(ents[i]->d_name, "..")) {
			snprintf(path, sizeof(path), "%s/%s", dir, ents[i]->d_name);
			if (lstat(path, &st) == 0 && S_ISDIR(st.st_mode))
				dump_tree(path);
			else
				dump_one(path);
		}
		free(ents[i]);
	}
	free(ents);
}

/* ---------------------------------------------------------------- typed values */

static size_t le64(unsigned char *v, int type, uint64_t x)
{
	v[0] = (unsigned char)type;
	for (int i = 0; i < 8; i++)
		v[1 + i] = (unsigned char)(x >> (8 * i));
	return 9;
}

static size_t tstr(unsigned char *v, const char *s)
{
	v[0] = MOOB_T_STRING;
	memcpy(v + 1, s, strlen(s));
	return 1 + strlen(s);
}

static uint64_t dbits(double d)
{
	uint64_t u;

	memcpy(&u, &d, sizeof(u));
	return u;
}

static void set(const char *tag, const char *path, const char *name, const void *v, size_t n,
		int flags)
{
	char what[512];

	snprintf(what, sizeof(what), "setxattr %s %s%s", path, name,
		 flags == XATTR_CREATE ? " create" : flags == XATTR_REPLACE ? " replace" : "");
	op_rc(tag, what, lsetxattr(path, name, v, n, flags));
}

static void rmx(const char *tag, const char *path, const char *name)
{
	char what[512];

	snprintf(what, sizeof(what), "removexattr %s %s", path, name);
	op_rc(tag, what, lremovexattr(path, name));
}

static void get(const char *tag, const char *path, const char *name, size_t bufsz)
{
	char what[512], val[4096], out[2 * 4096 + 8];
	ssize_t n;

	snprintf(what, sizeof(what), "getxattr %s %s size %zu", path, name, bufsz);
	n = lgetxattr(path, name, bufsz ? val : NULL, bufsz);
	if (n < 0) {
		op(tag, what, errname(errno));
		return;
	}
	if (!bufsz) {
		snprintf(out, sizeof(out), "ok len=%zd", n);
	} else {
		strcpy(out, "ok ");
		hex(out + 3, sizeof(out) - 3, (unsigned char *)val, (size_t)n);
	}
	op(tag, what, out);
}

/* ---------------------------------------------------------------- the script */

/* create path with mode, write len bytes of a pattern seeded by seed */
static void mkfile(const char *tag, const char *path, mode_t mode, size_t len, unsigned seed)
{
	char what[512];
	unsigned char *buf = malloc(len ? len : 1);
	int fd;

	if (!buf)
		exit(2);
	for (size_t i = 0; i < len; i++)
		buf[i] = (unsigned char)((i * 31 + seed) & 0xff);
	snprintf(what, sizeof(what), "create %s %04o write %zu", path, (unsigned int)mode, len);
	fd = open(path, O_CREAT | O_EXCL | O_WRONLY, mode);
	if (fd < 0) {
		op(tag, what, errname(errno));
	} else {
		ssize_t n = len ? write(fd, buf, len) : 0;

		if (n < 0)
			op(tag, what, errname(errno));
		else if ((size_t)n != len)
			op(tag, what, "short-write");
		else
			op(tag, what, "ok");
		close(fd);
	}
	free(buf);
}

static void phase_a(void)
{
	unsigned char v[64];

	op_rc("A01", "mkdir d1 0755", mkdir("d1", 0755));
	op_rc("A02", "mkdir d2 0755", mkdir("d2", 0755));
	op_rc("A03", "mkdir d1/sub 0755", mkdir("d1/sub", 0755));
	op_rc("A04", "mkdir d1/empty 0700", mkdir("d1/empty", 0700));
	mkfile("A05", "d1/f1", 0644, 3000, 1);
	mkfile("A06", "d1/f2", 0600, 10, 2);
	mkfile("A07", "d1/sub/g", 0644, 100, 3);
	mkfile("A08", "d1/big", 0644, 70000, 4);
	mkfile("A09", "d2/h", 0644, 0, 5);
	op_rc("A10", "symlink f1 d1/s1", symlink("f1", "d1/s1"));
	set("A11", "d1/f1", "user.moob.kind", v, tstr(v, "decision"), 0);
	set("A12", "d1/f1", "user.moob.n", v, le64(v, MOOB_T_INT64, 42), 0);
	set("A13", "d1/f1", "user.moob.score", v, le64(v, MOOB_T_DOUBLE, dbits(0.5)), 0);
	v[0] = MOOB_T_BOOL;
	v[1] = 1;
	set("A14", "d1/f1", "user.moob.pinned", v, 2, 0);
	set("A15", "d1/f1", "user.moob.created", v, le64(v, MOOB_T_TIME, 1760000000000000000ULL), 0);
	v[0] = MOOB_T_RAW;
	memcpy(v + 1, "\x00\xff\x10", 3);
	set("A16", "d1/f1", "user.moob.blob", v, 4, 0);
	set("A17", "d1/f1", "user.plain", "text", 4, 0);
	set("A18", "d1/f1", "trusted.mm", "t", 1, 0);
	set("A19", "d1", "user.moob.dkind", v, tstr(v, "dom"), 0);
}

static void phase_b(void)
{
	unsigned char v[64];
	char out[512];
	int fd;

	/* attributes */
	get("B01", "d1/f1", "user.moob.kind", 4096);
	get("B02", "d1/f1", "user.moob.n", 4096);
	{
		char xa[65536], res[65536 + 4];

		xattrs("d1/f1", 0, xa, sizeof(xa));
		snprintf(res, sizeof(res), "%s%s", xa[0] == 'E' ? "" : "ok ", xa);
		op("B03", "listxattr d1/f1", res);
	}
	get("B04", "d1/f1", "user.moob.missing", 4096);
	get("B05", "d1/f1", "user.moob.kind", 0);
	get("B06", "d1/f1", "user.moob.kind", 2);
	set("B07", "d1/f1", "user.moob.kind", v, tstr(v, "note"), XATTR_REPLACE);
	set("B08", "d1/f1", "user.moob.newone", v, tstr(v, "x"), XATTR_REPLACE);
	set("B09", "d1/f1", "user.moob.kind", v, tstr(v, "y"), XATTR_CREATE);
	/* typed rules: refused through the layer only (expected differences) */
	set("B10", "d1/f1", "user.moob.Bad", v, tstr(v, "x"), 0);
	rmx("B11", "d1/f1", "user.moob.Bad");
	set("B12", "d1/f1", "user.moob.text", "hello", 5, 0);
	rmx("B13", "d1/f1", "user.moob.text");
	set("B14", "d1/f1", "user.moob.format", v, tstr(v, "1"), 0);
	rmx("B15", "d1/f1", "user.moob.format");
	set("B16", "d1/f1", "user.moob.nan", v, le64(v, MOOB_T_DOUBLE, dbits(NAN)), 0);
	rmx("B17", "d1/f1", "user.moob.nan");
	set("B18", "d1/s1", "user.x", "1", 1, 0);
	rmx("B19", "d1/f1", "user.plain");
	rmx("B20", "d1/f1", "user.plain");
	set("B21", "d2", "user.moob.dkind", v, tstr(v, "other"), 0);
	get("B22", "d1", "user.moob.dkind", 4096);

	/* names and data */
	listing("B23", "d1");
	listing("B24", ".");
	fd = open("d1/f1", O_CREAT | O_EXCL | O_WRONLY, 0644);
	op_rc("B25", "create-excl d1/f1", fd);
	if (fd >= 0)
		close(fd);
	mkfile("B26", "d1/new", 0640, 3, 6);
	fd = open("d1/new", O_WRONLY);
	op_rc("B27", "pwrite d1/new at 10", fd < 0 ? -1 : pwrite(fd, "xyz", 3, 10));
	if (fd >= 0)
		close(fd);
	fd = open("d1/new", O_WRONLY | O_APPEND);
	op_rc("B28", "append d1/new", fd < 0 ? -1 : write(fd, "tail", 4));
	if (fd >= 0)
		close(fd);
	op("B29", "read d1/new", content("d1/new", out, sizeof(out)) < 0 ? errname(errno) : out);
	op_rc("B30", "rename d1/new d1/renamed", rename("d1/new", "d1/renamed"));
	op_rc("B31", "rename d1/f2 d2/f2 (file to another domain)", rename("d1/f2", "d2/f2"));
	op_rc("B32", "rename d1/sub d2/sub (directory to another domain)", rename("d1/sub", "d2/sub"));
	op_rc("B33", "rename d2/sub d1/sub (back)", rename("d2/sub", "d1/sub"));
	op_rc("B34", "rename d1/sub d1/sub2", rename("d1/sub", "d1/sub2"));
	op_rc("B35", "renameat2 noreplace d1/renamed d1/f1",
	      renameat2(AT_FDCWD, "d1/renamed", AT_FDCWD, "d1/f1", RENAME_NOREPLACE));
	op_rc("B36", "renameat2 exchange d1/renamed d1/sub2/g",
	      renameat2(AT_FDCWD, "d1/renamed", AT_FDCWD, "d1/sub2/g", RENAME_EXCHANGE));
	op_rc("B37", "rename d1/sub2 d1/sub2/x (into itself)", rename("d1/sub2", "d1/sub2/x"));
	op_rc("B38", "rename d1/empty d1/sub2 (over a non-empty directory)", rename("d1/empty", "d1/sub2"));
	op_rc("B39", "link d1/f1 d1/f1.link", link("d1/f1", "d1/f1.link"));
	op_rc("B40", "link d1/sub2 d1/dirlink", link("d1/sub2", "d1/dirlink"));
	op_rc("B41", "link d1/missing d1/x", link("d1/missing", "d1/x"));
	op_rc("B42", "link d1/f1 d2/f1.other (to another domain)", link("d1/f1", "d2/f1.other"));
	op_rc("B43", "unlink d2/f1.other", unlink("d2/f1.other"));
	op_rc("B44", "unlink d1/missing", unlink("d1/missing"));
	op_rc("B45", "unlink d1/sub2", unlink("d1/sub2"));
	op_rc("B46", "rmdir d1/sub2", rmdir("d1/sub2"));
	op_rc("B47", "rmdir d1/empty", rmdir("d1/empty"));
	op_rc("B48", "rmdir d1/f1", rmdir("d1/f1"));
	op_rc("B49", "mkdir d1/f1", mkdir("d1/f1", 0755));
	op_rc("B50", "symlink ../d2/h d1/s2", symlink("../d2/h", "d1/s2"));
	{
		char t[256];
		ssize_t n = readlink("d1/s2", t, sizeof(t) - 1);

		if (n >= 0) {
			t[n] = 0;
			snprintf(out, sizeof(out), "ok %s", t);
		}
		op("B51", "readlink d1/s2", n < 0 ? errname(errno) : out);
	}

	/* metadata */
	op_rc("B52", "chmod d1/f1 0640", chmod("d1/f1", 0640));
	op_rc("B53", "chown d1/sub2/g 1001:1002", chown("d1/sub2/g", 1001, 1002));
	op_rc("B54", "chmod d1/big 04755", chmod("d1/big", 04755));
	op_rc("B55", "chown d1/big 1001:-1 (clears set-user-ID)", chown("d1/big", 1001, (gid_t)-1));
	op_rc("B56", "lchown d1/s1 1001:1001", lchown("d1/s1", 1001, 1001));
	op_rc("B57", "chmod d1 0711", chmod("d1", 0711));

	/* sizes and mappings */
	op_rc("B58", "truncate d1/big 100000", truncate("d1/big", 100000));
	op_rc("B59", "truncate d1/big 5000", truncate("d1/big", 5000));
	fd = open("d1/sub2/g", O_WRONLY);
	op_rc("B60", "ftruncate d1/sub2/g 2", fd < 0 ? -1 : ftruncate(fd, 2));
	if (fd >= 0)
		close(fd);
	fd = open("d1/big", O_RDWR);
	if (fd < 0) {
		op("B61", "mmap shared write d1/big 4096", errname(errno));
	} else {
		unsigned char *m = mmap(NULL, 4096, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);

		if (m == MAP_FAILED) {
			op("B61", "mmap shared write d1/big 4096", errname(errno));
		} else {
			for (int i = 0; i < 4096; i++)
				m[i] = (unsigned char)(255 - (i & 0xff));
			op_rc("B61", "mmap shared write d1/big 4096", msync(m, 4096, MS_SYNC));
			munmap(m, 4096);
		}
		close(fd);
	}
	op("B62", "read d1/big", content("d1/big", out, sizeof(out)) < 0 ? errname(errno) : out);
	fd = open("d1/fa", O_CREAT | O_EXCL | O_WRONLY, 0644);
	op_rc("B63", "fallocate d1/fa 16384", fd < 0 ? -1 : fallocate(fd, 0, 0, 16384));
	if (fd >= 0)
		close(fd);

	/* what the layer does not offer (expected differences) */
	op_rc("B64", "mkfifo d1/fifo", mkfifo("d1/fifo", 0644));
	op_rc("B65", "unlink d1/fifo", unlink("d1/fifo"));
	fd = open("d1", O_TMPFILE | O_RDWR, 0600);
	op_rc("B66", "open d1 O_TMPFILE", fd);
	if (fd >= 0)
		close(fd);

	listing("B67", "d1");
	listing("B68", "d2");
}

/* ---------------------------------------------------------------- expected differences */

struct expect {
	const char *tag;	/* operation tag; NULL: any operation */
	const char *pair;	/* rw or ro */
	const char *base;	/* result on the plain lower */
	const char *other;	/* result through the layer */
	const char *source;	/* the document that states it */
};

#define SRC_NAME "REQ-ATTR-001 (docs/client-contract.md section 4): a name outside [a-z0-9_.] under user.moob. is refused with EINVAL through the layer"
#define SRC_VALUE "REQ-ATTR-002 (docs/client-contract.md section 4): a value without a valid type byte and payload is refused with EINVAL through the layer"
#define SRC_RESERVED "REQ-ATTR-001: user.moob.format is reserved, EPERM through the layer"
#define SRC_DOMAIN "REQ-DOMAIN-001 (docs/client-contract.md section 2): a directory renamed into another domain fails with EXDEV (default domain_depth=1)"
#define SRC_LINK "REQ-DOMAIN-001 (docs/spec-query-v2.md section 5, journal 0393): a hard link into another domain fails with EXDEV"
#define SRC_MKNOD "journals 0075 and 0155: the layer offers no mknod/mkfifo (no .mknod, EPERM)"
#define SRC_TMPFILE "journal 0075: the layer offers no O_TMPFILE (no .tmpfile, EOPNOTSUPP)"
#define SRC_RO "R-LOWER-4 (docs/research-stacked-fs-kernel-rules.md): the layer's own mount is not read-only; the lower refuses the write, after the checks the VFS and the layer make first"

static const struct expect expected[] = {
	{ "B10", "rw", "ok", "EINVAL", SRC_NAME },
	{ "B11", "rw", "ok", "EINVAL", SRC_NAME },
	{ "B12", "rw", "ok", "EINVAL", SRC_VALUE },
	{ "B13", "rw", "ok", "ENODATA", "follows B12: the refused value never reached the lower" },
	{ "B14", "rw", "ok", "EPERM", SRC_RESERVED },
	{ "B15", "rw", "ok", "EPERM", SRC_RESERVED },
	{ "B16", "rw", "ok", "EINVAL", SRC_VALUE " (a NaN double)" },
	{ "B17", "rw", "ok", "ENODATA", "follows B16: the refused value never reached the lower" },
	{ "B32", "rw", "ok", "EXDEV", SRC_DOMAIN },
	{ "B33", "rw", "ok", "ENOENT", "follows B32: the directory did not move" },
	{ "B42", "rw", "ok", "EXDEV", SRC_LINK },
	{ "B43", "rw", "ok", "ENOENT", "follows B42: the second name was not made" },
	{ "B64", "rw", "ok", "EPERM", SRC_MKNOD },
	{ "B65", "rw", "ok", "ENOENT", "follows B64: no FIFO was made" },
	{ "B66", "rw", "ok", "EOPNOTSUPP", SRC_TMPFILE },
	/* read-only lower: the layer's refusals come before the lower's EROFS */
	{ "B10", "ro", "EROFS", "EINVAL", SRC_NAME "; " SRC_RO },
	{ "B11", "ro", "EROFS", "EINVAL", SRC_NAME "; " SRC_RO },
	{ "B12", "ro", "EROFS", "EINVAL", SRC_VALUE "; " SRC_RO },
	{ "B14", "ro", "EROFS", "EPERM", SRC_RESERVED "; " SRC_RO },
	{ "B15", "ro", "EROFS", "EPERM", SRC_RESERVED "; " SRC_RO },
	{ "B16", "ro", "EROFS", "EINVAL", SRC_VALUE "; " SRC_RO },
	{ "B32", "ro", "EROFS", "EXDEV", SRC_DOMAIN "; " SRC_RO },
	{ "B42", "ro", "EROFS", "EXDEV", SRC_LINK "; " SRC_RO },
	{ "B64", "ro", "EROFS", "EPERM", SRC_MKNOD "; " SRC_RO },
	{ "B66", "ro", "EROFS", "EOPNOTSUPP", SRC_TMPFILE "; " SRC_RO },
	/* a lookup or type check the VFS makes on the layer's writable mount, before the lower */
	{ NULL, "ro", "EROFS", "ENOENT", SRC_RO },
	{ NULL, "ro", "EROFS", "EEXIST", SRC_RO },
	{ NULL, "ro", "EROFS", "ENOTDIR", SRC_RO },
	{ NULL, "ro", "EROFS", "EISDIR", SRC_RO },
	{ NULL, "ro", "EROFS", "EPERM", SRC_RO },
	{ NULL, "ro", "EROFS", "EINVAL", SRC_RO },
};

static char **readlines(const char *file, size_t *count)
{
	FILE *f = fopen(file, "r");
	char **v = NULL, *line = NULL;
	size_t cap = 0, n = 0, lcap = 0;
	ssize_t len;

	if (!f) {
		perror(file);
		exit(2);
	}
	while ((len = getline(&line, &lcap, f)) >= 0) {
		if (len && line[len - 1] == '\n')
			line[len - 1] = 0;
		if (strncmp(line, "op ", 3) && strncmp(line, "dump ", 5))
			continue;	/* only the results; anything else is commentary */
		if (n == cap) {
			cap = cap ? 2 * cap : 256;
			v = realloc(v, cap * sizeof(*v));
			if (!v)
				exit(2);
		}
		v[n++] = strdup(line);
	}
	free(line);
	fclose(f);
	*count = n;
	return v;
}

/* the key of a line: "op <tag>" or "dump <path>"; the rest is the value */
static void split(const char *line, char *key, size_t ksz, const char **value)
{
	const char *sp = strchr(line, ' ');
	const char *end = sp ? strchr(sp + 1, ' ') : NULL;
	size_t n = end ? (size_t)(end - line) : strlen(line);

	if (n >= ksz)
		n = ksz - 1;
	memcpy(key, line, n);
	key[n] = 0;
	*value = end ? end + 1 : "";
}

static const char *result_of(const char *value)
{
	const char *r = strstr(value, ": ");

	return r ? r + 2 : value;
}

static int compare(const char *pair, const char *fa, const char *fb)
{
	size_t na, nb, i, nexp = 0, ndiff = 0;
	char **a = readlines(fa, &na), **b = readlines(fb, &nb);

	if (strcmp(pair, "rw") && strcmp(pair, "ro") && strcmp(pair, "same")) {
		fprintf(stderr, "unknown pair %s\n", pair);
		return 2;
	}
	if (!na) {
		printf("MULTIMODE_DIFF: %s holds no result\n", fa);
		return 1;
	}
	for (i = 0; i < na || i < nb; i++) {
		char ka[4096], kb[4096];
		const char *va, *vb, *ra, *rb;
		const struct expect *e = NULL;

		if (i >= na || i >= nb) {
			printf("MULTIMODE_DIFF: line %zu only in %s: %s\n", i + 1, i >= na ? fb : fa,
			       i >= na ? b[i] : a[i]);
			ndiff++;
			continue;
		}
		if (!strcmp(a[i], b[i]))
			continue;
		split(a[i], ka, sizeof(ka), &va);
		split(b[i], kb, sizeof(kb), &vb);
		ra = result_of(va);
		rb = result_of(vb);
		if (!strcmp(ka, kb) && !strncmp(ka, "op ", 3) && strcmp(pair, "same")) {
			for (size_t k = 0; k < sizeof(expected) / sizeof(expected[0]); k++) {
				const struct expect *x = &expected[k];

				if (strcmp(x->pair, pair) || strcmp(x->base, ra) || strcmp(x->other, rb))
					continue;
				if (x->tag && strcmp(x->tag, ka + 3))
					continue;
				e = x;
				break;
			}
		}
		if (e) {
			printf("MULTIMODE_EXPECTED: %.*s: %s, through the layer %s: %s\n",
			       (int)(ra - 2 - (a[i] + 3)), a[i] + 3, ra, rb, e->source);
			nexp++;
		} else {
			printf("MULTIMODE_DIFF:\n  %s\n  %s\n", a[i], b[i]);
			ndiff++;
		}
	}
	printf("MULTIMODE_COMPARED: %s, %zu lines, %zu expected differences, %zu other differences\n",
	       pair, na, nexp, ndiff);
	return ndiff ? 1 : 0;
}

int main(int argc, char **argv)
{
	umask(0);
	if (argc == 4 && !strcmp(argv[1], "run")) {
		const char *ph = argv[2];

		if (strcmp(ph, "a") && strcmp(ph, "b") && strcmp(ph, "ab"))
			goto usage;
		if (chdir(argv[3]) < 0) {
			perror(argv[3]);
			return 2;
		}
		if (strchr(ph, 'a'))
			phase_a();
		if (strchr(ph, 'b'))
			phase_b();
		dump_tree(".");
		return fflush(stdout) ? 2 : 0;
	}
	if (argc == 3 && !strcmp(argv[1], "dump")) {
		if (chdir(argv[2]) < 0) {
			perror(argv[2]);
			return 2;
		}
		dump_tree(".");
		return fflush(stdout) ? 2 : 0;
	}
	if (argc == 5 && !strcmp(argv[1], "compare"))
		return compare(argv[2], argv[3], argv[4]);
usage:
	fprintf(stderr, "usage: multimode run <a|b|ab> <root> | dump <root> | compare <rw|ro|same> <base> <other>\n");
	return 64;
}
