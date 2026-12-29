/* SPDX-License-Identifier: GPL-2.0-only */
/*
 * Helpers for the suite step scopedquery (roadmap E14, ADR-0054, docs/spec-query-v2.md §4.7):
 * QUERY2, QUERY2_BATCH and QUERY3 with MOOB_QUERY2_F_SCOPED.
 *   scoped q [-n] [-l LIMIT] [-L READDIR] <dir> <attr> <value> <proj>
 *       With -L, first confine this process with Landlock (READ_FILE and READ_DIR handled, both
 *       allowed beneath READDIR only). Open <dir> O_RDONLY ("open ok" or "open error <errno>"),
 *       then issue on it, with the flag (without it under -n): QUERY2 (<attr> eq string
 *       <value>), paged LIMIT results at a time (default 64) by its cursor; QUERY2_BATCH (that
 *       request and <proj> exists, one page of 256 each); QUERY3 (QUERY2's request projecting
 *       <proj>), paged as QUERY2. Prints "q2 <path>", "batch<i> <path>", "q3 <path> <value>"
 *       per result, "<ioctl> truncated" for a batch page that did not hold everything, or
 *       "<ioctl> error <errno>". A result with no name (MOOB_RES_PATH_UNKNOWN or an empty path)
 *       prints "<ioctl> unknown-name"; with the flag, the exit status is then 3, since a scoped
 *       answer leaves such results out (spec §4.7).
 *   scoped errors <root> <above|-> <domain> <scope> <scope2> <file> <newdir> <attr> <value>
 *       Invalid inputs, the order of errors, and cursor checks, one "<case> <errno>" line each
 *       (0 for success). <scope> must hold at least two results of the request; it is renamed
 *       to <scope>-mv and back between two pages of one cursor. <newdir> is made, opened,
 *       removed and then queried; so is the domain directory <root>/sc-newdom. Needs write
 *       access to <root> and to the parents of <newdir> and <scope>.
 *   scoped hold <dir> <path> <mode> <uid>
 *       As root: open <dir>, chmod <path> to octal <mode>, switch to uid and gid <uid> with no
 *       supplementary groups, then issue on the descriptor a scoped QUERY2 (attribute kind eq
 *       note), the same with an unknown flag bit, and one with an unreadable request. Prints
 *       "hold <errno>[ <path>...]", "hold-invalid <errno>" and "hold-efault <errno>": a process
 *       that holds the scope from before a setuid, and the order of EFAULT, EACCES and EINVAL.
 *   scoped race <domain> <secs> <attr> <proj> [drop]
 *       As root, for <secs> seconds: one child swaps <domain>/a and <domain>/b with
 *       RENAME_EXCHANGE, and every third round renames <domain>/a to <domain>/t and back;
 *       another moves the files <domain>/c/m* into whichever directory is named a and back.
 *       Meanwhile the parent, on one descriptor of <domain>/a opened at the start, pages scoped
 *       QUERY3s (<attr> exists, projecting <proj>, two results a page). Each file's <proj> names
 *       its home directory (a, b or m). The descriptor's own value (a, or b when an earlier race
 *       left the two swapped) is read by one scoped QUERY3 before anything moves. Prints "race
 *       own=<a|b> queries=<n> estale=<n> eagain=<n> refused=<n> results=<n> a=<n> m=<n>
 *       foreign=<n> errors=<n>": refused counts pagings refused whole by the build's limits
 *       (ETIMEDOUT, E2BIG, ENOMEM; spec §9), which cost completeness only; a counts the own value's results, foreign those whose value is neither
 *       the own value nor m, files of the other directory given to a caller bounded by the
 *       descriptor's inode (ADR-0054 section 12, test 6).
 *       With drop, a third child also writes 2 to /proc/sys/vm/drop_caches every 2 ms, and the
 *       parent issues an unflagged QUERY2 on <domain> after each scoped paging; the line then
 *       ends with " unknown=<n> unflagged_unknown=<n>": results without a name in the scoped
 *       answers (must be 0, spec §4.7) and in the unflagged ones (what the scoped rule left
 *       out under the same conditions).
 *   scoped info <root>
 *       GET_INFO on the mount root: "scoped 1" when MOOB_FLAG_QUERY_SCOPED is set, else
 *       "scoped 0".
 */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <grp.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#include <sys/ioctl.h>
#include <sys/prctl.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <sys/wait.h>
#include <linux/fs.h>
#include <linux/landlock.h>
#include "../include/moobfs_attr.h"
#include "../include/moobfs_ioctl.h"

#ifndef RENAME_EXCHANGE
#define RENAME_EXCHANGE (1 << 1)
#endif

#define LIMIT_MAX 256U

static const char *ename(int e)
{
	switch (e) {
	case 0: return "0";
	case EPERM: return "EPERM";
	case ENOENT: return "ENOENT";
	case EBADF: return "EBADF";
	case EIO: return "EIO";
	case EACCES: return "EACCES";
	case EFAULT: return "EFAULT";
	case EINVAL: return "EINVAL";
	case ENOTTY: return "ENOTTY";
	case EXDEV: return "EXDEV";
	case ESTALE: return "ESTALE";
	case EAGAIN: return "EAGAIN";
	case EOPNOTSUPP: return "EOPNOTSUPP";
	case ENOMEM: return "ENOMEM";
	case E2BIG: return "E2BIG";
	case ETIMEDOUT: return "ETIMEDOUT";
	default: {
		static char buf[32];

		snprintf(buf, sizeof(buf), "errno-%d", e);
		return buf;
	}
	}
}

static int term(struct moob_query_term *t, const char *name, const char *value)
{
	memset(t, 0, sizeof(*t));
	if (strlen(name) > MOOB_QUERY_NAME_MAX || (value && strlen(value) > MOOB_QUERY_VALUE_MAX))
		return -1;
	strcpy(t->name, name);
	if (value) {
		t->op = MOOB_OP_EQ;
		t->type = MOOB_T_STRING;
		t->len = (__u16)strlen(value);
		memcpy(t->value, value, t->len);
	} else {
		t->op = MOOB_OP_EXISTS;
	}
	return 0;
}

static struct moob_query_result res[3][LIMIT_MAX];
static struct moob_query3_result res3[LIMIT_MAX];
static unsigned char vals[LIMIT_MAX * 256];

static void base(struct moob_query2 *q, __u32 flags, __u32 limit, const char *attr,
		 const char *value)
{
	memset(q, 0, sizeof(*q));
	q->version = MOOB_QUERY2_VERSION;
	q->nterms = 1;
	q->limit = limit;
	q->flags = flags;
	if (term(&q->terms[0], attr, value))
		exit(64);
}

static unsigned long unknown;	/* results printed without a name */

static int nameless(__u32 flags, __u32 path_len)
{
	return (flags & MOOB_RES_PATH_UNKNOWN) || !path_len;
}

static void print_res(const char *tag, const struct moob_query_result *r, __u32 n)
{
	__u32 i;

	for (i = 0; i < n; i++) {
		if (nameless(r[i].flags, r[i].path_len)) {
			printf("%s unknown-name\n", tag);
			unknown++;
		} else {
			printf("%s %.*s\n", tag, (int)r[i].path_len, r[i].path);
		}
	}
}

/* The value of a QUERY3 result as text: a string, "-" when absent, "type=<n>" otherwise. */
static void q3_value(const struct moob_query3_result *r, char *out, size_t size)
{
	struct moob_value_head h;

	memcpy(&h, vals + r->values_off, sizeof(h));
	if (h.type == MOOB_T_STRING)
		snprintf(out, size, "%.*s", (int)h.len, (const char *)vals + r->values_off + sizeof(h));
	else if (h.type == MOOB_VALUE_ABSENT)
		snprintf(out, size, "-");
	else
		snprintf(out, size, "type=%u", h.type);
}

/* One QUERY3 page on fd; the cursor of q3 moves on. */
static int q3_page(int fd, struct moob_query3 *q3)
{
	q3->base.results = (__u64)(uintptr_t)res3;
	q3->values = (__u64)(uintptr_t)vals;
	q3->values_size = sizeof(vals);
	return ioctl(fd, MOOB_IOC_QUERY3, q3);
}

static int landlock_confine(const char *dir)
{
	struct landlock_ruleset_attr ra = {
		.handled_access_fs = LANDLOCK_ACCESS_FS_READ_FILE | LANDLOCK_ACCESS_FS_READ_DIR,
	};
	struct landlock_path_beneath_attr pb = { .allowed_access = ra.handled_access_fs };
	int abi = (int)syscall(SYS_landlock_create_ruleset, NULL, 0, LANDLOCK_CREATE_RULESET_VERSION);
	int rs;

	if (abi < 1) {
		perror("landlock unavailable");
		return 2;
	}
	rs = (int)syscall(SYS_landlock_create_ruleset, &ra, sizeof(ra), 0);
	pb.parent_fd = open(dir, O_PATH | O_CLOEXEC);
	if (rs < 0 || pb.parent_fd < 0 ||
	    syscall(SYS_landlock_add_rule, rs, LANDLOCK_RULE_PATH_BENEATH, &pb, 0) ||
	    prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0) || syscall(SYS_landlock_restrict_self, rs, 0)) {
		perror("landlock setup");
		return 2;
	}
	close(pb.parent_fd);
	close(rs);
	fprintf(stderr, "landlock ABI %d: read beneath %s only\n", abi, dir);
	return 0;
}

static int cmd_q(int argc, char **argv)
{
	__u32 flags = MOOB_QUERY2_F_SCOPED, limit = 64, i;
	const char *ll = NULL;
	struct moob_query2 q, qb[2];
	struct moob_query2_batch b;
	struct moob_query3 q3;
	int fd, opt;

	while ((opt = getopt(argc, argv, "nl:L:")) != -1) {
		switch (opt) {
		case 'n': flags = 0; break;
		case 'l': limit = (__u32)strtoul(optarg, NULL, 10); break;
		case 'L': ll = optarg; break;
		default: return 64;
		}
	}
	if (argc - optind != 4 || !limit || limit > LIMIT_MAX)
		return 64;
	if (ll && landlock_confine(ll))
		return 2;
	fd = open(argv[optind], O_RDONLY | O_DIRECTORY | O_CLOEXEC);
	if (fd < 0) {
		printf("open error %s\n", ename(errno));
		return 0;
	}
	printf("open ok\n");

	base(&q, flags, limit, argv[optind + 1], argv[optind + 2]);
	for (;;) {
		q.results = (__u64)(uintptr_t)res[0];
		if (ioctl(fd, MOOB_IOC_QUERY2, &q)) {
			printf("q2 error %s\n", ename(errno));
			break;
		}
		print_res("q2", res[0], q.count);
		if (!q.truncated)
			break;
	}

	base(&qb[0], flags, LIMIT_MAX, argv[optind + 1], argv[optind + 2]);
	qb[0].results = (__u64)(uintptr_t)res[1];
	base(&qb[1], flags, LIMIT_MAX, argv[optind + 3], NULL);
	qb[1].results = (__u64)(uintptr_t)res[2];
	memset(&b, 0, sizeof(b));
	b.version = MOOB_QUERY2_VERSION;
	b.nqueries = 2;
	b.queries = (__u64)(uintptr_t)qb;
	if (ioctl(fd, MOOB_IOC_QUERY2_BATCH, &b)) {
		printf("batch error %s\n", ename(errno));
	} else {
		for (i = 0; i < 2; i++) {
			char tag[8];

			snprintf(tag, sizeof(tag), "batch%u", i);
			print_res(tag, res[1 + i], qb[i].count);
			if (qb[i].truncated)
				printf("%s truncated\n", tag);
		}
	}

	memset(&q3, 0, sizeof(q3));
	base(&q3.base, flags, limit, argv[optind + 1], argv[optind + 2]);
	q3.base.version = MOOB_QUERY3_VERSION;
	q3.nproj = 1;
	strcpy(q3.proj[0], argv[optind + 3]);
	for (;;) {
		if (q3_page(fd, &q3)) {
			printf("q3 error %s\n", ename(errno));
			break;
		}
		for (i = 0; i < q3.base.count; i++) {
			char v[MOOB_QUERY_VALUE_MAX + 16];

			q3_value(&res3[i], v, sizeof(v));
			if (nameless(res3[i].flags, res3[i].path_len)) {
				printf("q3 unknown-name\n");
				unknown++;
			} else {
				printf("q3 %.*s %s\n", (int)res3[i].path_len, res3[i].path, v);
			}
		}
		if (!q3.base.truncated)
			break;
	}
	close(fd);
	return flags && unknown ? 3 : 0;
}

/* errno of one QUERY2 on fd, as text */
static const char *q2(int fd, struct moob_query2 *q)
{
	q->results = (__u64)(uintptr_t)res[0];
	return ioctl(fd, MOOB_IOC_QUERY2, q) ? ename(errno) : "0";
}

static const char *q2f(int fd, __u32 flags, const char *attr, const char *value)
{
	struct moob_query2 q;

	base(&q, flags, LIMIT_MAX, attr, value);
	return q2(fd, &q);
}

static const char *q3f(int fd, __u32 flags, const char *attr, const char *value)
{
	struct moob_query3 q3;

	memset(&q3, 0, sizeof(q3));
	base(&q3.base, flags, LIMIT_MAX, attr, value);
	q3.base.version = MOOB_QUERY3_VERSION;
	q3.nproj = 1;
	strcpy(q3.proj[0], attr);
	return q3_page(fd, &q3) ? ename(errno) : "0";
}

/* A two-request batch with the given flags; *untouched: the outputs were not written. */
static const char *batchf(int fd, __u32 f0, __u32 f1, const char *attr, const char *value,
			  int *untouched)
{
	struct moob_query2 qb[2];
	struct moob_query2_batch b;
	const char *r;

	base(&qb[0], f0, 8, attr, value);
	base(&qb[1], f1, 8, attr, value);
	qb[0].results = (__u64)(uintptr_t)res[1];
	qb[1].results = (__u64)(uintptr_t)res[2];
	qb[0].count = qb[1].count = 0xdeadbeef;
	memset(res[1], 0xa5, 8 * sizeof(res[1][0]));
	memset(&b, 0, sizeof(b));
	b.version = MOOB_QUERY2_VERSION;
	b.nqueries = 2;
	b.queries = (__u64)(uintptr_t)qb;
	r = ioctl(fd, MOOB_IOC_QUERY2_BATCH, &b) ? ename(errno) : "0";
	if (untouched)
		*untouched = qb[0].count == 0xdeadbeef && qb[1].count == 0xdeadbeef &&
			     ((unsigned char *)res[1])[0] == 0xa5;
	return r;
}

/* errno of a QUERY2_BATCH whose header has the given version, count and reserved byte */
static const char *batchhdr(int fd, __u32 version, __u32 n, __u8 reserved, void *queries)
{
	struct moob_query2 qb[1];
	struct moob_query2_batch b;

	base(&qb[0], 0, 8, "kind", "note");
	qb[0].results = (__u64)(uintptr_t)res[1];
	memset(&b, 0, sizeof(b));
	b.version = version;
	b.nqueries = n;
	b.reserved[0] = reserved;
	b.queries = (__u64)(uintptr_t)(queries ? queries : qb);
	return ioctl(fd, MOOB_IOC_QUERY2_BATCH, &b) ? ename(errno) : "0";
}

/* errno of a QUERY2 with the given flags and request version */
static const char *q2v(int fd, __u32 flags, __u32 version, const char *attr, const char *value)
{
	struct moob_query2 q;

	base(&q, flags, LIMIT_MAX, attr, value);
	q.version = version;
	return q2(fd, &q);
}

#define BADPTR ((void *)8)	/* an address no process maps: copy_from_user() fails */

static int opendir_fd(const char *p)
{
	int fd = open(p, O_RDONLY | O_DIRECTORY | O_CLOEXEC);

	if (fd < 0) {
		fprintf(stderr, "open %s: %s\n", p, strerror(errno));
		exit(1);
	}
	return fd;
}

static int cmd_errors(char **argv)
{
	const char *root = argv[0], *above = argv[1], *dom = argv[2], *scope = argv[3];
	const char *scope2 = argv[4], *file = argv[5], *newdir = argv[6];
	const char *attr = argv[7], *value = argv[8];
	struct moob_query2 q, c;
	int fr = opendir_fd(root), fd = opendir_fd(dom), fs = opendir_fd(scope);
	int fs2 = opendir_fd(scope2), ff, fo, fn, untouched;
	const char *r;

	printf("root-scoped %s\n", q2f(fr, MOOB_QUERY2_F_SCOPED, attr, value));
	if (strcmp(above, "-")) {
		int fa = opendir_fd(above);

		printf("above-scoped %s\n", q2f(fa, MOOB_QUERY2_F_SCOPED, attr, value));
		close(fa);
	}
	ff = open(file, O_RDONLY | O_CLOEXEC);
	printf("file-scoped %s\n", ff < 0 ? "open-failed" : q2f(ff, MOOB_QUERY2_F_SCOPED, attr, value));
	if (ff >= 0)
		close(ff);
	fo = open("/proc", O_RDONLY | O_DIRECTORY | O_CLOEXEC);
	printf("otherfs-scoped %s\n", q2f(fo, MOOB_QUERY2_F_SCOPED, attr, value));
	close(fo);
	printf("domain-unknown-bit %s\n", q2f(fd, 0x2, attr, value));
	printf("domain-scoped-unknown-bit %s\n", q2f(fd, MOOB_QUERY2_F_SCOPED | 0x2, attr, value));
	printf("scope-unknown-bit %s\n", q2f(fs, 0x2, attr, value));
	printf("scope-scoped-unknown-bit %s\n", q2f(fs, MOOB_QUERY2_F_SCOPED | 0x2, attr, value));
	printf("scope-unflagged-q2 %s\n", q2f(fs, 0, attr, value));
	printf("scope-unflagged-q3 %s\n", q3f(fs, 0, attr, value));
	printf("scope-unflagged-batch %s\n", batchf(fs, 0, 0, attr, value, NULL));
	printf("scope-mixed-batch %s\n", batchf(fs, MOOB_QUERY2_F_SCOPED, 0, attr, value, &untouched));
	printf("scope-mixed-batch-untouched %s\n", untouched ? "yes" : "no");
	printf("domain-mixed-batch %s\n", batchf(fd, 0, MOOB_QUERY2_F_SCOPED, attr, value, &untouched));
	printf("domain-mixed-batch-untouched %s\n", untouched ? "yes" : "no");
	printf("scope-scoped-q2 %s\n", q2f(fs, MOOB_QUERY2_F_SCOPED, attr, value));
	printf("scope-scoped-q3 %s\n", q3f(fs, MOOB_QUERY2_F_SCOPED, attr, value));
	printf("scope-scoped-batch %s\n",
	       batchf(fs, MOOB_QUERY2_F_SCOPED, MOOB_QUERY2_F_SCOPED, attr, value, NULL));
	printf("domain-scoped-q2 %s\n", q2f(fd, MOOB_QUERY2_F_SCOPED, attr, value));
	printf("domain-scoped-q3 %s\n", q3f(fd, MOOB_QUERY2_F_SCOPED, attr, value));
	printf("domain-scoped-batch %s\n",
	       batchf(fd, MOOB_QUERY2_F_SCOPED, MOOB_QUERY2_F_SCOPED, attr, value, NULL));
	printf("scope-unknown-bit-q3 %s\n", q3f(fs, 0x2, attr, value));
	printf("scope-scoped-unknown-bit-q3 %s\n", q3f(fs, MOOB_QUERY2_F_SCOPED | 0x2, attr, value));

	/*
	 * The order of errors (spec §4.7, decision of 2026-12-18): on D, authorization before the
	 * request is read, as before; on S the request is read first (EFAULT), then the flag
	 * decides (ENOTTY), then the request is validated (EINVAL). A batch header is read and
	 * checked before its requests.
	 */
	printf("domain-efault-q2 %s\n", ioctl(fd, MOOB_IOC_QUERY2, BADPTR) ? ename(errno) : "0");
	printf("scope-efault-q2 %s\n", ioctl(fs, MOOB_IOC_QUERY2, BADPTR) ? ename(errno) : "0");
	printf("scope-efault-q3 %s\n", ioctl(fs, MOOB_IOC_QUERY3, BADPTR) ? ename(errno) : "0");
	printf("scope-efault-batch %s\n",
	       ioctl(fs, MOOB_IOC_QUERY2_BATCH, BADPTR) ? ename(errno) : "0");
	printf("scope-batch-bad-version %s\n", batchhdr(fs, 99, 1, 0, NULL));
	printf("scope-batch-no-request %s\n", batchhdr(fs, MOOB_QUERY2_VERSION, 0, 0, NULL));
	printf("scope-batch-reserved %s\n", batchhdr(fs, MOOB_QUERY2_VERSION, 1, 1, NULL));
	printf("scope-batch-efault-requests %s\n",
	       batchhdr(fs, MOOB_QUERY2_VERSION, 1, 0, BADPTR));
	printf("scope-batch-control %s\n", batchhdr(fs, MOOB_QUERY2_VERSION, 1, 0, NULL));
	printf("scope-unflagged-bad-version %s\n", q2v(fs, 0, 99, attr, value));
	printf("scope-scoped-bad-version %s\n", q2v(fs, MOOB_QUERY2_F_SCOPED, 99, attr, value));

	/* cursors: scope to scope2, flagged to unflagged and back on the domain */
	base(&q, MOOB_QUERY2_F_SCOPED, 1, attr, value);
	r = q2(fs, &q);
	printf("cursor-scope-page1 %s truncated=%u\n", r, q.truncated);
	c = q;
	printf("cursor-scope-same %s\n", q2(fs, &c));
	c = q;
	printf("cursor-scope-other %s\n", q2(fs2, &c));
	base(&q, MOOB_QUERY2_F_SCOPED, 1, attr, value);
	r = q2(fd, &q);
	printf("cursor-domain-flagged-page1 %s truncated=%u\n", r, q.truncated);
	c = q;
	c.flags = 0;
	printf("cursor-domain-flagged-to-unflagged %s\n", q2(fd, &c));
	base(&q, 0, 1, attr, value);
	r = q2(fd, &q);
	printf("cursor-domain-unflagged-page1 %s truncated=%u\n", r, q.truncated);
	c = q;
	printf("cursor-domain-unflagged-same %s\n", q2(fd, &c));
	c = q;
	c.flags = MOOB_QUERY2_F_SCOPED;
	printf("cursor-domain-unflagged-to-flagged %s\n", q2(fd, &c));
	/* ADR-0054 section 5: the cursor names the scope's inode, not its name */
	{
		char mv[4096];

		snprintf(mv, sizeof(mv), "%s-mv", scope);
		base(&q, MOOB_QUERY2_F_SCOPED, 1, attr, value);
		r = q2(fs, &q);
		printf("cursor-rename-page1 %s truncated=%u\n", r, q.truncated);
		if (rename(scope, mv)) {
			perror(mv);
			return 1;
		}
		c = q;
		printf("cursor-scope-renamed %s\n", q2(fs, &c));
		if (rename(mv, scope)) {
			perror(scope);
			return 1;
		}
		c = q;
		printf("cursor-scope-renamed-back %s\n", q2(fs, &c));
	}

	/* O_PATH: refused by ioctl(2) itself */
	fo = open(scope, O_PATH | O_DIRECTORY | O_CLOEXEC);
	printf("scope-opath %s\n", q2f(fo, MOOB_QUERY2_F_SCOPED, attr, value));
	close(fo);

	/* a scope removed before the call */
	if (mkdir(newdir, 0755)) {
		perror(newdir);
		return 1;
	}
	fn = opendir_fd(newdir);
	if (rmdir(newdir)) {
		perror(newdir);
		return 1;
	}
	printf("removed-scoped %s\n", q2f(fn, MOOB_QUERY2_F_SCOPED, attr, value));
	printf("removed-unflagged %s\n", q2f(fn, 0, attr, value));
	close(fn);
	/* a domain directory removed before the call */
	{
		char nd[4096];

		snprintf(nd, sizeof(nd), "%s/sc-newdom", root);
		if (mkdir(nd, 0755)) {
			perror(nd);
			return 1;
		}
		fn = opendir_fd(nd);
		if (rmdir(nd)) {
			perror(nd);
			return 1;
		}
		printf("removed-domain-scoped %s\n", q2f(fn, MOOB_QUERY2_F_SCOPED, attr, value));
		printf("removed-domain-unflagged %s\n", q2f(fn, 0, attr, value));
		close(fn);
	}
	close(fr);
	close(fd);
	close(fs);
	close(fs2);
	return 0;
}

static int cmd_hold(char **argv)
{
	uid_t u = (uid_t)strtoul(argv[3], NULL, 10);
	int fd = opendir_fd(argv[0]);

	if (chmod(argv[1], (mode_t)strtoul(argv[2], NULL, 8))) {
		perror(argv[1]);
		return 1;
	}
	if (setgroups(0, NULL) || setresgid(u, u, u) || setresuid(u, u, u)) {
		perror("setuid");
		return 1;
	}
	{
		struct moob_query2 q;
		const char *r;
		__u32 i;

		base(&q, MOOB_QUERY2_F_SCOPED, LIMIT_MAX, "kind", "note");
		r = q2(fd, &q);
		printf("hold %s", r);
		for (i = 0; !strcmp(r, "0") && i < q.count; i++)
			printf(" %.*s", (int)res[0][i].path_len, res[0][i].path);
		printf("\n");
	}
	printf("hold-invalid %s\n", q2f(fd, MOOB_QUERY2_F_SCOPED | 0x2, "kind", "note"));
	printf("hold-efault %s\n", ioctl(fd, MOOB_IOC_QUERY2, BADPTR) ? ename(errno) : "0");
	return 0;
}

static volatile sig_atomic_t stop;

static void on_term(int sig)
{
	(void)sig;
	stop = 1;
}

static int child(void (*fn)(int), int dfd)
{
	pid_t p = fork();

	if (p == 0) {
		signal(SIGTERM, on_term);
		fn(dfd);
		_exit(0);
	}
	return p;
}

static void swapper(int dfd)
{
	unsigned long i;

	for (i = 0; !stop; i++) {
		if (i % 3 == 2) {
			if (!renameat(dfd, "a", dfd, "t"))
				renameat(dfd, "t", dfd, "a");
		} else {
			syscall(SYS_renameat2, dfd, "a", dfd, "b", RENAME_EXCHANGE);
		}
	}
}

static void mover(int dfd)
{
	char from[64], to[64];
	unsigned long i;

	for (i = 0; !stop; i++) {
		snprintf(from, sizeof(from), "c/m%lu", i % 4);
		snprintf(to, sizeof(to), "a/m%lu", i % 4);
		if (!renameat(dfd, from, dfd, to))
			renameat(dfd, to, dfd, from);
	}
}

static void dropper(int dfd)
{
	struct timespec ts = { 0, 2000000 };
	int fd = open("/proc/sys/vm/drop_caches", O_WRONLY | O_CLOEXEC);

	(void)dfd;
	if (fd < 0)
		return;
	while (!stop) {
		if (pwrite(fd, "2\n", 2, 0) < 0)
			break;
		nanosleep(&ts, NULL);
	}
	close(fd);
}

/* Results without a name in one unflagged QUERY2 on the domain, paged (drop mode). */
static unsigned long unflagged_unknown(int dfd, const char *attr)
{
	struct moob_query2 q;
	unsigned long n = 0;
	__u32 i;

	base(&q, 0, LIMIT_MAX, attr, NULL);
	for (;;) {
		if (q2(dfd, &q)[0] != '0')
			break;
		for (i = 0; i < q.count; i++)
			n += nameless(res[0][i].flags, res[0][i].path_len);
		if (!q.truncated)
			break;
	}
	return n;
}

static int cmd_race(char **argv, int drop)
{
	int dfd = opendir_fd(argv[0]), fs;
	unsigned long nq = 0, nres = 0, na = 0, nm = 0, foreign = 0, errs = 0, nstale = 0, nagain = 0;
	unsigned long nunk = 0, nunk_unflagged = 0, nrefused = 0;
	time_t end = time(NULL) + atoi(argv[1]);
	struct moob_query3 q3;
	pid_t p1, p2, p3 = 0;
	char own[MOOB_QUERY_VALUE_MAX + 16] = "";
	__u32 i;

	fs = openat(dfd, "a", O_RDONLY | O_DIRECTORY | O_CLOEXEC);
	if (fs < 0) {
		perror("a");
		return 1;
	}
	/*
	 * The directory named a now may be b's: an earlier race can end with the two swapped. Its
	 * own files' value is read before anything moves; a result of any other value but m is
	 * foreign.
	 */
	memset(&q3, 0, sizeof(q3));
	base(&q3.base, MOOB_QUERY2_F_SCOPED, LIMIT_MAX, argv[2], NULL);
	q3.base.version = MOOB_QUERY3_VERSION;
	q3.nproj = 1;
	strcpy(q3.proj[0], argv[3]);
	if (q3_page(fs, &q3)) {
		fprintf(stderr, "race: first QUERY3 %s\n", ename(errno));
		return 1;
	}
	for (i = 0; i < q3.base.count && !own[0]; i++) {
		q3_value(&res3[i], own, sizeof(own));
		if (!strcmp(own, "m") || !strcmp(own, "-"))
			own[0] = 0;
	}
	if (!own[0]) {
		fprintf(stderr, "race: no file of the scope's own before the race\n");
		return 1;
	}
	p1 = child(swapper, dfd);
	p2 = child(mover, dfd);
	if (drop)
		p3 = child(dropper, dfd);
	while (time(NULL) < end) {
		memset(&q3, 0, sizeof(q3));
		base(&q3.base, MOOB_QUERY2_F_SCOPED, 2, argv[2], NULL);
		q3.base.version = MOOB_QUERY3_VERSION;
		q3.nproj = 1;
		strcpy(q3.proj[0], argv[3]);
		for (;;) {
			if (q3_page(fs, &q3)) {
				if (errno == ESTALE) {
					nstale++;
				} else if (errno == EAGAIN) {
					nagain++;
				} else if (errno == ETIMEDOUT || errno == E2BIG || errno == ENOMEM) {
					/* a whole answer refused by the build's limits (spec §9) */
					nrefused++;
				} else {
					fprintf(stderr, "race: QUERY3 %s\n", ename(errno));
					errs++;
				}
				break;
			}
			for (i = 0; i < q3.base.count; i++) {
				char v[MOOB_QUERY_VALUE_MAX + 16];

				q3_value(&res3[i], v, sizeof(v));
				nres++;
				if (nameless(res3[i].flags, res3[i].path_len)) {
					nunk++;
					fprintf(stderr, "race: result without a name, value %s\n", v);
				}
				if (!strcmp(v, own)) {
					na++;
				} else if (!strcmp(v, "m")) {
					nm++;
				} else {
					foreign++;
					fprintf(stderr, "race: foreign %.*s %s\n", (int)res3[i].path_len,
						res3[i].path, v);
				}
			}
			if (!q3.base.truncated)
				break;
		}
		nq++;
		if (drop)
			nunk_unflagged += unflagged_unknown(dfd, argv[2]);
	}
	kill(p1, SIGTERM);
	kill(p2, SIGTERM);
	waitpid(p1, NULL, 0);
	waitpid(p2, NULL, 0);
	if (p3) {
		kill(p3, SIGTERM);
		waitpid(p3, NULL, 0);
	}
	printf("race own=%s queries=%lu estale=%lu eagain=%lu refused=%lu results=%lu a=%lu m=%lu foreign=%lu errors=%lu",
	       own, nq, nstale, nagain, nrefused, nres, na, nm, foreign, errs);
	if (drop)
		printf(" unknown=%lu unflagged_unknown=%lu", nunk, nunk_unflagged);
	printf("\n");
	return nunk ? 3 : 0;
}

static int cmd_info(const char *root)
{
	struct moob_info info;
	int fd = opendir_fd(root);

	if (ioctl(fd, MOOB_IOC_GET_INFO, &info)) {
		printf("info error %s\n", ename(errno));
		return 1;
	}
	printf("scoped %d\n", !!(info.flags & MOOB_FLAG_QUERY_SCOPED));
	return 0;
}

int main(int argc, char **argv)
{
	setvbuf(stdout, NULL, _IOLBF, 0);
	if (argc >= 2 && !strcmp(argv[1], "q"))
		return cmd_q(argc - 1, argv + 1);
	if (argc == 11 && !strcmp(argv[1], "errors"))
		return cmd_errors(argv + 2);
	if (argc == 6 && !strcmp(argv[1], "hold"))
		return cmd_hold(argv + 2);
	if (argc == 6 && !strcmp(argv[1], "race"))
		return cmd_race(argv + 2, 0);
	if (argc == 7 && !strcmp(argv[1], "race") && !strcmp(argv[6], "drop"))
		return cmd_race(argv + 2, 1);
	if (argc == 3 && !strcmp(argv[1], "info"))
		return cmd_info(argv[2]);
	fprintf(stderr, "usage: scoped q [-n] [-l LIMIT] [-L READDIR] <dir> <attr> <value> <proj> |\n"
		"       errors <root> <above|-> <domain> <scope> <scope2> <file> <newdir> <attr> <value> |\n"
		"       hold <dir> <path> <mode> <uid> | race <domain> <secs> <attr> <proj> [drop] |\n"
		"       info <root>\n");
	return 64;
}
