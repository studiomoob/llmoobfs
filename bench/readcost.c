/* SPDX-License-Identifier: GPL-2.0-only */
/*
 * bench/readcost: what a client pays after a query, for the decision of docs/spec-m3.md §4
 * (READ_BATCH). Asks QUERY2 for N files of a domain and times, per round of N files:
 *   query      the QUERY2 call that returned them
 *   read       openat + read to the end + close of each, through the layer
 *   lower      the same files under the lower directory (--lower), without the layer
 *   pread      pread to the end on descriptors opened beforehand: the data copy alone
 *   attrs      flistxattr + fgetxattr of every user.moob.* attribute, on open descriptors
 *   pattrs     listxattr + getxattr of every user.moob.* attribute by path, without opening the
 *              file: what a client without projection does to read the results' attributes
 *   attr1      one fgetxattr of the attribute NAME per file, on open descriptors
 *   lattrs     as attrs, on descriptors of the lower files (--lower)
 *   nullsys    3 * N system calls that do nothing, the entry cost a batch call would avoid
 *   qproj      with --proj: the same query as QUERY3, with the values of the named attributes
 *              (docs/spec-query-v2.md §4.6, ADR-0046)
 *   pnames     with --proj: getxattr by path of each named attribute of each file, what a
 *              client without projection pays for the same values
 * The most a batch read could save is read - pread: everything in `read` that is not the copy.
 *
 *   readcost --dir DOMAIN_DIR --attr NAME [--lower LOWER_DOMAIN_DIR] [--n 20] [--repeat 500]
 *            [--term NAME=VALUE ...] [--proj NAME[,NAME...]]
 *
 * Files come from the term "NAME exists" in the index's scan order, or, with --term (up to
 * MOOB_QUERY_MAX_TERMS, each "NAME eq string VALUE"), from those terms; --n must then be the
 * answer's exact count (ADR-0045, series M4-Q: the projection rule on "namespace AND agent"). Warm cache: the first round
 * is not counted. Prints the median per round and per file.
 */
#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>
#include <errno.h>
#include <time.h>
#include <fcntl.h>
#include <unistd.h>
#include <sys/ioctl.h>
#include <sys/syscall.h>
#include <sys/xattr.h>
#include "moobfs_attr.h"
#include "moobfs_ioctl.h"

enum { QUERY, READ, LOWER, PREAD, ATTRS, PATTRS, ATTR1, LATTRS, NULLSYS, QPROJ, PNAMES, NKINDS };
static const char *const kind_name[NKINDS] = { "query", "read", "lower", "pread", "attrs", "pattrs",
						  "attr1", "lattrs", "nullsys", "qproj", "pnames" };

static uint64_t now_ns(void)
{
	struct timespec ts;

	clock_gettime(CLOCK_MONOTONIC, &ts);
	return (uint64_t)ts.tv_sec * 1000000000ULL + (uint64_t)ts.tv_nsec;
}

static void die(const char *what)
{
	fprintf(stderr, "readcost: %s: %s\n", what, strerror(errno));
	exit(1);
}

static int by_u64(const void *a, const void *b)
{
	uint64_t x = *(const uint64_t *)a, y = *(const uint64_t *)b;

	return x < y ? -1 : x > y;
}

/* Lists and reads every typed attribute of each open file; returns how many were read. */
static uint64_t read_attrs(const int *fds, __u32 n)
{
	static char names[1 << 16], value[MOOB_ATTR_VALUE_MAX];
	uint64_t count = 0;
	__u32 i;

	for (i = 0; i < n; i++) {
		ssize_t len = flistxattr(fds[i], names, sizeof names), off;

		if (len < 0) die("flistxattr");
		for (off = 0; off < len; off += (ssize_t)strlen(names + off) + 1) {
			if (strncmp(names + off, MOOB_ATTR_PREFIX, sizeof MOOB_ATTR_PREFIX - 1))
				continue;
			if (fgetxattr(fds[i], names + off, value, sizeof value) < 0) die("fgetxattr");
			count++;
		}
	}
	return count;
}

/* Lists and reads every typed attribute of each result by its path below dir; returns how many. */
static uint64_t read_attrs_path(const char *dir, const struct moob_query_result *res, __u32 n)
{
	static char names[1 << 16], value[MOOB_ATTR_VALUE_MAX], path[8192];
	uint64_t count = 0;
	__u32 i;

	for (i = 0; i < n; i++) {
		ssize_t len, off;

		snprintf(path, sizeof path, "%s/%s", dir, res[i].path);
		len = listxattr(path, names, sizeof names);
		if (len < 0) die("listxattr");
		for (off = 0; off < len; off += (ssize_t)strlen(names + off) + 1) {
			if (strncmp(names + off, MOOB_ATTR_PREFIX, sizeof MOOB_ATTR_PREFIX - 1))
				continue;
			if (getxattr(path, names + off, value, sizeof value) < 0) die("getxattr");
			count++;
		}
	}
	return count;
}

/* Opens, reads to the end and closes each path below dirfd; returns the bytes read. */
/*
 * getxattr by path of each projected name of each result; checks each value against what
 * QUERY3 returned for it (vals, the packed values of res3), once, in the first round.
 */
static void read_names_path(const char *dir, const struct moob_query3_result *res3, __u32 n,
			    const struct moob_query3 *q3, const unsigned char *vals, int verify)
{
	char path[4096], full[MOOB_ATTR_PREFIX_LEN + MOOB_QUERY_NAME_MAX + 1];
	unsigned char v[MOOB_ATTR_VALUE_MAX];
	__u32 i, j;

	for (i = 0; i < n; i++) {
		const unsigned char *p = vals + res3[i].values_off;

		snprintf(path, sizeof path, "%s/%s", dir, res3[i].path);
		for (j = 0; j < q3->nproj; j++) {
			struct moob_value_head h;
			ssize_t got;

			snprintf(full, sizeof full, "%s%s", MOOB_ATTR_PREFIX, q3->proj[j]);
			got = getxattr(path, full, v, sizeof v);
			if (got < 0 && errno != ENODATA)
				die(path);
			if (!verify)
				continue;
			memcpy(&h, p, sizeof h);
			p += sizeof h;
			if (h.type == MOOB_VALUE_ABSENT ? got >= 0 && v[0] != MOOB_T_RAW :
			    got != (ssize_t)h.len + 1 || v[0] != h.type || memcmp(v + 1, p, h.len)) {
				errno = EIO;
				die("a projected value differs from getxattr");
			}
			p += h.len;
		}
	}
}

static uint64_t read_all(int dirfd, const struct moob_query_result *res, __u32 n, char *buf, size_t cap)
{
	uint64_t bytes = 0;
	__u32 i;

	for (i = 0; i < n; i++) {
		int fd = openat(dirfd, res[i].path, O_RDONLY | O_CLOEXEC);
		ssize_t r;

		if (fd < 0) die(res[i].path);
		while ((r = read(fd, buf, cap)) > 0)
			bytes += (uint64_t)r;
		if (r < 0) die("read");
		close(fd);
	}
	return bytes;
}

int main(int argc, char **argv)
{
	const char *dir = NULL, *lower = NULL, *attr = NULL;
	int a, repeat = 500, rep, k, dfd, lfd = -1, *fds, nterms = 0;
	const char *terms[MOOB_QUERY_MAX_TERMS], *proj = NULL;
	static struct moob_query3 q3;
	struct moob_query3_result *res3 = NULL;
	unsigned char *vals = NULL;
	uint64_t *t[NKINDS], bytes = 0, nattrs = 0;
	struct moob_query_result *res;
	struct moob_query2 q;
	static char buf[1 << 16], value[MOOB_ATTR_VALUE_MAX], full[MOOB_ATTR_PREFIX_LEN + MOOB_QUERY_NAME_MAX + 1];
	__u32 n = 20, i;

	for (a = 1; a + 1 < argc; a += 2) {
		if (!strcmp(argv[a], "--dir")) dir = argv[a + 1];
		else if (!strcmp(argv[a], "--lower")) lower = argv[a + 1];
		else if (!strcmp(argv[a], "--attr")) attr = argv[a + 1];
		else if (!strcmp(argv[a], "--n")) n = (__u32)strtoul(argv[a + 1], NULL, 10);
		else if (!strcmp(argv[a], "--repeat")) repeat = atoi(argv[a + 1]);
		else if (!strcmp(argv[a], "--term") && nterms < (int)MOOB_QUERY_MAX_TERMS) terms[nterms++] = argv[a + 1];
		else if (!strcmp(argv[a], "--proj")) proj = argv[a + 1];
		else { fprintf(stderr, "readcost: unknown option %s\n", argv[a]); return 64; }
	}
	if (a != argc || !dir || !attr || strlen(attr) > MOOB_QUERY_NAME_MAX || n < 1 ||
	    n > MOOB_QUERY_MAX_LIMIT || repeat < 2) {
		fprintf(stderr, "usage: readcost --dir DOMAIN_DIR --attr NAME [--lower DIR] [--n N] [--repeat R]\n");
		return 64;
	}
	dfd = open(dir, O_RDONLY | O_DIRECTORY | O_CLOEXEC);
	if (dfd < 0) die(dir);
	if (lower && (lfd = open(lower, O_RDONLY | O_DIRECTORY | O_CLOEXEC)) < 0) die(lower);
	res = calloc(n, sizeof *res);
	fds = calloc(n, sizeof *fds);
	for (k = 0; k < NKINDS; k++)
		t[k] = calloc((size_t)repeat, sizeof **t);
	if (!res || !fds || !t[NKINDS - 1]) { errno = ENOMEM; die("alloc"); }
	memset(&q, 0, sizeof q);
	q.version = MOOB_QUERY2_VERSION;
	q.nterms = 1;
	q.limit = n;
	q.results = (__u64)(uintptr_t)res;
	memcpy(q.terms[0].name, attr, strlen(attr));
	snprintf(full, sizeof full, "%s%s", MOOB_ATTR_PREFIX, attr);
	q.terms[0].op = MOOB_OP_EXISTS;
	if (nterms) {
		memset(q.terms, 0, sizeof q.terms);
		q.nterms = (__u32)nterms;
		for (k = 0; k < nterms; k++) {
			const char *eq = strchr(terms[k], '=');
			size_t nl = eq ? (size_t)(eq - terms[k]) : 0, vl = eq ? strlen(eq + 1) : 0;

			if (!eq || nl < 1 || nl > MOOB_QUERY_NAME_MAX || vl > sizeof q.terms[k].value) {
				fprintf(stderr, "readcost: bad --term %s\n", terms[k]);
				return 64;
			}
			memcpy(q.terms[k].name, terms[k], nl);
			q.terms[k].op = MOOB_OP_EQ;
			q.terms[k].type = MOOB_T_STRING;
			memcpy(q.terms[k].value, eq + 1, vl);
			q.terms[k].len = (__u16)vl;
		}
	}

	if (proj) {
		const char *s = proj;

		while (*s) {
			size_t l = strcspn(s, ",");

			if (!l || l > MOOB_QUERY_NAME_MAX || q3.nproj == MOOB_PROJ_MAX) {
				fprintf(stderr, "readcost: bad --proj %s\n", proj);
				return 64;
			}
			memcpy(q3.proj[q3.nproj++], s, l);
			s += l + (s[l] == ',');
		}
		res3 = calloc(n, sizeof *res3);
		vals = malloc(MOOB_QUERY3_VALUES_MAX);
		if (!res3 || !vals) { errno = ENOMEM; die("alloc"); }
		q3.values = (__u64)(uintptr_t)vals;
		q3.values_size = MOOB_QUERY3_VALUES_MAX;
	}

	for (rep = 0; rep < repeat; rep++) {
		uint64_t t0 = now_ns();

		memset(q.cursor, 0, sizeof q.cursor);
		if (ioctl(dfd, MOOB_IOC_QUERY2, &q)) die("MOOB_IOC_QUERY2");
		t[QUERY][rep] = now_ns() - t0;
		if (q.count != n) { fprintf(stderr, "readcost: %u results, wanted %u\n", q.count, n); return 1; }

		t0 = now_ns();
		bytes = read_all(dfd, res, n, buf, sizeof buf);
		t[READ][rep] = now_ns() - t0;

		if (lfd >= 0) {
			t0 = now_ns();
			if (read_all(lfd, res, n, buf, sizeof buf) != bytes) { errno = EIO; die("lower differs"); }
			t[LOWER][rep] = now_ns() - t0;
		}

		for (i = 0; i < n; i++)
			if ((fds[i] = openat(dfd, res[i].path, O_RDONLY | O_CLOEXEC)) < 0) die(res[i].path);
		t0 = now_ns();
		for (i = 0; i < n; i++) {
			off_t off = 0;
			ssize_t r;

			while ((r = pread(fds[i], buf, sizeof buf, off)) > 0)
				off += r;
			if (r < 0) die("pread");
		}
		t[PREAD][rep] = now_ns() - t0;

		t0 = now_ns();
		nattrs = read_attrs(fds, n);
		t[ATTRS][rep] = now_ns() - t0;

		t0 = now_ns();
		if (read_attrs_path(dir, res, n) != nattrs) { errno = EIO; die("attributes by path differ"); }
		t[PATTRS][rep] = now_ns() - t0;

		t0 = now_ns();
		for (i = 0; i < n; i++)
			if (fgetxattr(fds[i], full, value, sizeof value) < 0) die("fgetxattr");
		t[ATTR1][rep] = now_ns() - t0;
		for (i = 0; i < n; i++)
			close(fds[i]);

		if (lfd >= 0) {
			for (i = 0; i < n; i++)
				if ((fds[i] = openat(lfd, res[i].path, O_RDONLY | O_CLOEXEC)) < 0) die(res[i].path);
			t0 = now_ns();
			if (read_attrs(fds, n) != nattrs) { errno = EIO; die("lower attributes differ"); }
			t[LATTRS][rep] = now_ns() - t0;
			for (i = 0; i < n; i++)
				close(fds[i]);
		}

		t0 = now_ns();
		for (i = 0; i < 3 * n; i++)
			syscall(SYS_getppid);
		t[NULLSYS][rep] = now_ns() - t0;

		if (proj) {
			q3.base = q;
			q3.base.version = MOOB_QUERY3_VERSION;
			q3.base.results = (__u64)(uintptr_t)res3;
			memset(q3.base.cursor, 0, sizeof q3.base.cursor);
			t0 = now_ns();
			if (ioctl(dfd, MOOB_IOC_QUERY3, &q3)) die("MOOB_IOC_QUERY3");
			t[QPROJ][rep] = now_ns() - t0;
			if (q3.base.count != n) { fprintf(stderr, "readcost: QUERY3 %u results, wanted %u\n", q3.base.count, n); return 1; }
			t0 = now_ns();
			read_names_path(dir, res3, n, &q3, vals, 0);
			t[PNAMES][rep] = now_ns() - t0;
			if (!rep)
				read_names_path(dir, res3, n, &q3, vals, 1);
		}
	}

	printf("files=%u bytes_per_file=%llu attrs_per_file=%.1f rounds=%d\n", n,
	       (unsigned long long)(bytes / n), (double)nattrs / n, repeat - 1);
	puts("what\tround_p50_us\tper_file_us");
	for (k = 0; k < NKINDS; k++) {
		double us;

		if (((k == LOWER || k == LATTRS) && lfd < 0) || ((k == QPROJ || k == PNAMES) && !proj))
			continue;
		qsort(t[k] + 1, (size_t)repeat - 1, sizeof **t, by_u64);
		us = (double)t[k][1 + (repeat - 1) / 2] / 1e3;
		t[k][0] = t[k][1 + (repeat - 1) / 2];
		printf("%s\t%.1f\t%.2f\n", kind_name[k], us, us / n);
	}
	printf("ceiling of a batch read (read - pread)\t%.1f\t%.2f\n",
	       ((double)t[READ][0] - (double)t[PREAD][0]) / 1e3,
	       ((double)t[READ][0] - (double)t[PREAD][0]) / 1e3 / n);
	return 0;
}
