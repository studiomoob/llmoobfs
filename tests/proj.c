/* SPDX-License-Identifier: GPL-2.0-only */
/*
 * QUERY3, values with the results (docs/spec-query-v2.md §4.6; ADR-0014, ADR-0046), for the VM
 * suite.
 *
 *   proj [--uid N] <domain-dir> check [opts] --proj NAME... -- <terms...>
 *       Runs the query as QUERY2 and as QUERY3, both to the end of their pages, and checks:
 *       - the same results, in the same order when ordered (by inode otherwise);
 *       - each projected value equal to getxattr on the file; absent exactly when the file
 *         has no typed value under that name (no attribute, raw or invalid), unless the
 *         result says MOOB_RES_VALUES_INCOMPLETE;
 *       - each result's values packed in its own range, inside values_used.
 *       Prints "PROJ_CHECK results=R pages=P present=V absent=A incomplete=I".
 *     opts: --order NAME TYPE asc|desc, --limit N (per QUERY3 page, default 4096),
 *           --values-size N (default MOOB_QUERY3_VALUES_MAX), --min-pages N (fails if fewer)
 *   proj [--uid N] <domain-dir> invalid -- <terms...>
 *       Malformed requests give EINVAL, and a values buffer too small for the first result
 *       ERANGE; the terms must match at least one file. Prints "PROJ_INVALID_PASS".
 */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <grp.h>
#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/xattr.h>
#include <unistd.h>
#include "../tools/query-common.h"

#define FAIL(...) do { fprintf(stderr, "proj: FAIL: " __VA_ARGS__); fputc('\n', stderr); exit(1); } while (0)

struct one {
	uint64_t ino;
	char path[MOOB_QUERY_PATH_MAX];
	uint32_t flags;
};

static int dirfd_;

static int by_ino(const void *a, const void *b)
{
	const struct one *x = a, *y = b;

	return x->ino < y->ino ? -1 : x->ino > y->ino;
}

/* Every result of a QUERY2, all pages. */
static struct one *run_q2(const struct moob_query2 *tmpl, size_t *n)
{
	struct moob_query2 q = *tmpl;
	struct moob_query_result *res = calloc(MOOB_QUERY_MAX_LIMIT, sizeof(*res));
	struct one *all = NULL;
	size_t na = 0;
	__u32 i;

	if (!res)
		FAIL("memory");
	q.version = MOOB_QUERY2_VERSION;
	q.limit = MOOB_QUERY_MAX_LIMIT;
	q.results = (__u64)(uintptr_t)res;
	for (;;) {
		if (ioctl(dirfd_, MOOB_IOC_QUERY2, &q))
			FAIL("QUERY2: %s", strerror(errno));
		all = realloc(all, (na + q.count + 1) * sizeof(*all));
		if (!all)
			FAIL("memory");
		for (i = 0; i < q.count; i++) {
			all[na].ino = res[i].ino;
			all[na].flags = res[i].flags;
			memcpy(all[na].path, res[i].path, sizeof(all[na].path));
			na++;
		}
		if (!q.truncated)
			break;
	}
	free(res);
	*n = na;
	return all;
}

/* The typed value of user.moob.NAME of path as the index would hold it; 0 when it holds none. */
static int expected(const char *path, const char *name, unsigned char *v, size_t *len)
{
	char full[MOOB_QUERY_NAME_MAX + 16];
	unsigned char buf[MOOB_ATTR_VALUE_MAX + 1];
	ssize_t n;
	int fd;

	snprintf(full, sizeof(full), "user.moob.%s", name);
	fd = openat(dirfd_, path, O_RDONLY | O_NOFOLLOW);
	if (fd < 0)
		FAIL("open %s: %s", path, strerror(errno));
	n = fgetxattr(fd, full, buf, sizeof(buf));
	close(fd);
	if (n < 0 && errno == ENODATA)
		return 0;
	if (n < 0)
		FAIL("getxattr %s %s: %s", path, full, strerror(errno));
	if (n < 1 || buf[0] == MOOB_T_RAW || moob_attr_validate(buf, (size_t)n) != MOOB_ATTR_OK)
		return 0;
	*len = (size_t)n - 1;
	memcpy(v, buf + 1, *len);
	return buf[0];
}

static int check(int argc, char **argv, int k)
{
	static struct moob_query3 q;
	struct moob_query3_result *res;
	unsigned char *vals, v[MOOB_ATTR_VALUE_MAX];
	struct one *q2r, *q3r = NULL;
	size_t n2, n3 = 0, i, vlen = 0;
	__u32 values_size = MOOB_QUERY3_VALUES_MAX, limit = MOOB_QUERY_MAX_LIMIT, j, r;
	unsigned long pages = 0, min_pages = 0, present = 0, absent = 0, incomplete = 0;
	int nt;

	memset(&q, 0, sizeof(q));
	while (k < argc && strcmp(argv[k], "--")) {
		if (!strcmp(argv[k], "--order") && k + 3 < argc) {
			int t = parse_type(argv[k + 2]);

			if (t < 0 || strlen(argv[k + 1]) >= sizeof(q.base.order_by))
				return 65;
			strcpy(q.base.order_by, argv[k + 1]);
			q.base.order_type = (__u8)t;
			q.base.order = !strcmp(argv[k + 3], "desc") ? MOOB_ORDER_DESC : MOOB_ORDER_ASC;
			k += 4;
		} else if (!strcmp(argv[k], "--limit") && k + 1 < argc) {
			limit = (__u32)strtoul(argv[k + 1], NULL, 10);
			k += 2;
		} else if (!strcmp(argv[k], "--values-size") && k + 1 < argc) {
			values_size = (__u32)strtoul(argv[k + 1], NULL, 10);
			k += 2;
		} else if (!strcmp(argv[k], "--min-pages") && k + 1 < argc) {
			min_pages = strtoul(argv[k + 1], NULL, 10);
			k += 2;
		} else if (!strcmp(argv[k], "--proj")) {
			for (k++; k < argc && strncmp(argv[k], "--", 2); k++) {
				if (q.nproj == MOOB_PROJ_MAX || strlen(argv[k]) > MOOB_QUERY_NAME_MAX)
					return 65;
				strcpy(q.proj[q.nproj++], argv[k]);
			}
		} else {
			fprintf(stderr, "proj: bad option %s\n", argv[k]);
			return 64;
		}
	}
	if (k == argc || !q.nproj)
		return 64;
	nt = parse_terms(argc, argv, k + 1, q.base.terms);
	if (nt < 0)
		return 65;
	q.base.nterms = (__u32)nt;
	q2r = run_q2(&q.base, &n2);

	res = calloc(limit, sizeof(*res));
	vals = malloc(values_size ? values_size : 1);
	if (!res || !vals)
		FAIL("memory");
	q.base.version = MOOB_QUERY3_VERSION;
	q.base.limit = limit;
	q.base.results = (__u64)(uintptr_t)res;
	q.values = (__u64)(uintptr_t)vals;
	q.values_size = values_size;
	for (;;) {
		__u32 next = 0;

		memset(vals, 0xa5, values_size ? values_size : 1);
		if (ioctl(dirfd_, MOOB_IOC_QUERY3, &q))
			FAIL("QUERY3 page %lu: %s", pages, strerror(errno));
		pages++;
		if (q.values_used > values_size)
			FAIL("values_used %u > %u", q.values_used, values_size);
		q3r = realloc(q3r, (n3 + q.base.count + 1) * sizeof(*q3r));
		if (!q3r)
			FAIL("memory");
		for (r = 0; r < q.base.count; r++) {
			const unsigned char *p = vals + res[r].values_off;
			const unsigned char *end = p + res[r].values_len;

			if (res[r].values_off != next ||
			    (uint64_t)res[r].values_off + res[r].values_len > q.values_used)
				FAIL("%s: values at %u+%u, expected at %u, used %u", res[r].path,
				     res[r].values_off, res[r].values_len, next, q.values_used);
			next = res[r].values_off + res[r].values_len;
			if (res[r].flags & MOOB_RES_VALUES_INCOMPLETE)
				incomplete++;
			for (j = 0; j < q.nproj; j++) {
				struct moob_value_head h;
				int t;

				if (end - p < (long)sizeof(h))
					FAIL("%s: value %u past its range", res[r].path, j);
				memcpy(&h, p, sizeof(h));
				p += sizeof(h);
				if (h.flags || end - p < (long)h.len)
					FAIL("%s: value %u head flags %u len %u", res[r].path, j, h.flags, h.len);
				t = expected(res[r].path, q.proj[j], v, &vlen);
				if (h.type == MOOB_VALUE_ABSENT) {
					if (h.len)
						FAIL("%s: absent %s with len %u", res[r].path, q.proj[j], h.len);
					if (t && !(res[r].flags & MOOB_RES_VALUES_INCOMPLETE))
						FAIL("%s: %s absent, getxattr has type %d", res[r].path, q.proj[j], t);
					absent++;
				} else {
					if (h.type != t || h.len != vlen || memcmp(p, v, vlen))
						FAIL("%s: %s is type %u len %u, getxattr type %d len %zu",
						     res[r].path, q.proj[j], h.type, h.len, t, vlen);
					present++;
				}
				p += h.len;
			}
			if (p != end)
				FAIL("%s: %ld bytes left in its values", res[r].path, (long)(end - p));
			q3r[n3].ino = res[r].ino;
			q3r[n3].flags = res[r].flags;
			memcpy(q3r[n3].path, res[r].path, sizeof(q3r[n3].path));
			n3++;
		}
		if (next != q.values_used)
			FAIL("values_used %u, results end at %u", q.values_used, next);
		if (!q.base.truncated)
			break;
		if (!q.base.count)
			FAIL("truncated page without results");
	}
	if (!q.base.order_by[0]) {
		qsort(q2r, n2, sizeof(*q2r), by_ino);
		qsort(q3r, n3, sizeof(*q3r), by_ino);
	}
	if (n2 != n3)
		FAIL("QUERY2 %zu results, QUERY3 %zu", n2, n3);
	for (i = 0; i < n2; i++)
		if (q2r[i].ino != q3r[i].ino || strcmp(q2r[i].path, q3r[i].path) ||
		    q2r[i].flags != (q3r[i].flags & ~MOOB_RES_VALUES_INCOMPLETE))
			FAIL("result %zu: QUERY2 %" PRIu64 " %s, QUERY3 %" PRIu64 " %s", i,
			     (uint64_t)q2r[i].ino, q2r[i].path, (uint64_t)q3r[i].ino, q3r[i].path);
	if (pages < min_pages)
		FAIL("%lu pages, fewer than %lu", pages, min_pages);
	printf("PROJ_CHECK results=%zu pages=%lu present=%lu absent=%lu incomplete=%lu\n", n3, pages,
	       present, absent, incomplete);
	return 0;
}

static struct moob_query3 base3;
static struct moob_query2 pristine;	/* the terms, from the command line */
static struct moob_query3_result bres[4];
static unsigned char bvals[MOOB_PROJ_RESULT_MAX];

/* A valid request: the terms, limit 4, one projected name, a buffer for any result. */
static void reset(void)
{
	memset(&base3, 0, sizeof(base3));
	base3.base = pristine;
	base3.base.version = MOOB_QUERY3_VERSION;
	base3.base.limit = 4;
	base3.base.results = (__u64)(uintptr_t)bres;
	base3.values = (__u64)(uintptr_t)bvals;
	base3.values_size = sizeof(bvals);
	base3.nproj = 1;
	strcpy(base3.proj[0], "kind");
}

static int q3_errno(void)
{
	return ioctl(dirfd_, MOOB_IOC_QUERY3, &base3) ? errno : 0;
}

#define EXPECT(what, e) do { int got_ = q3_errno(); if (got_ != (e)) \
	FAIL("%s: errno %d, expected %d", what, got_, e); } while (0)

static int invalid(int argc, char **argv, int k)
{
	struct moob_query2_batch b;
	int nt;

	if (k >= argc || strcmp(argv[k], "--"))
		return 64;
	nt = parse_terms(argc, argv, k + 1, pristine.terms);
	if (nt < 0)
		return 65;
	pristine.nterms = (__u32)nt;
	reset();
	EXPECT("baseline", 0);
	if (!base3.base.count)
		FAIL("the terms match nothing: the test proves nothing");
	reset(); base3.nproj = 0; memset(base3.proj, 0, sizeof(base3.proj));
	EXPECT("nproj 0", EINVAL);
	reset(); base3.nproj = MOOB_PROJ_MAX + 1;
	EXPECT("nproj 5", EINVAL);
	reset(); strcpy(base3.proj[0], "Bad-Name");
	EXPECT("invalid name", EINVAL);
	reset(); memset(base3.proj[0], 'a', sizeof(base3.proj[0]));
	EXPECT("unterminated name", EINVAL);
	reset(); base3.proj[0][6] = 'x';	/* "kind", NUL, then a byte inside the slot */
	EXPECT("bytes after the name", EINVAL);
	reset(); base3.nproj = 2; strcpy(base3.proj[1], "kind");
	EXPECT("repeated name", EINVAL);
	reset(); strcpy(base3.proj[2], "title");
	EXPECT("unused slot set", EINVAL);
	reset(); base3.values_size = MOOB_QUERY3_VALUES_MAX + 1;
	EXPECT("values_size over the ceiling", EINVAL);
	reset(); base3.values = 0;
	EXPECT("no buffer with a size", EINVAL);
	reset(); base3.pad = 1;
	EXPECT("pad", EINVAL);
	reset(); base3.pad2[3] = 1;
	EXPECT("pad2", EINVAL);
	reset(); base3.reserved[3] = 1;
	EXPECT("reserved", EINVAL);
	reset(); base3.base.version = MOOB_QUERY2_VERSION;
	EXPECT("version 2 on QUERY3", EINVAL);
	reset(); base3.base.reserved[0] = 1;
	EXPECT("base reserved", EINVAL);
	reset(); base3.base.out_flags = 1;	/* ignored on input, written back (F3, journal 0393) */
	EXPECT("base out_flags set on input (ADR-0063)", 0);
	if (base3.base.out_flags)
		FAIL("base out_flags not written back: %llu",
		     (unsigned long long)base3.base.out_flags);
	reset(); base3.values_size = 3;
	EXPECT("buffer smaller than one head", ERANGE);
	reset(); base3.values = 0; base3.values_size = 0;
	EXPECT("no buffer", ERANGE);
	reset(); base3.values_size = 4;	/* one head: fits only an absent value */
	strcpy(base3.proj[0], "nosuchname");
	EXPECT("one absent value in four bytes", 0);
	if (base3.values_used != 4 * base3.base.count)
		FAIL("absent values: used %u for %u results", base3.values_used, base3.base.count);
	reset(); base3.base.results = 8;	/* page 0 is never mapped */
	EXPECT("unmapped results", EFAULT);
	reset(); base3.values = 8;
	EXPECT("unmapped values", EFAULT);
	/* a version 3 request in QUERY2_BATCH (ADR-0047) */
	reset();
	memset(&b, 0, sizeof(b));
	b.version = MOOB_QUERY2_VERSION;
	b.nqueries = 1;
	b.queries = (__u64)(uintptr_t)&base3.base;
	if (!ioctl(dirfd_, MOOB_IOC_QUERY2_BATCH, &b) || errno != EINVAL)
		FAIL("QUERY2_BATCH took a version 3 request (errno %d)", errno);
	printf("PROJ_INVALID_PASS\n");
	return 0;
}

int main(int argc, char **argv)
{
	if (argc >= 3 && !strcmp(argv[1], "--uid")) {
		uid_t u = (uid_t)strtoul(argv[2], NULL, 10);

		if ((!geteuid() && setgroups(0, NULL)) || setgid(u) || setuid(u)) {
			perror("setuid");
			return 1;
		}
		argv += 2;
		argc -= 2;
	}
	if (argc < 3)
		return 64;
	dirfd_ = open(argv[1], O_RDONLY | O_DIRECTORY);
	if (dirfd_ < 0) {
		perror(argv[1]);
		return 1;
	}
	if (!strcmp(argv[2], "check"))
		return check(argc, argv, 3);
	if (!strcmp(argv[2], "invalid"))
		return invalid(argc, argv, 3);
	return 64;
}
