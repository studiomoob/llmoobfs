/* SPDX-License-Identifier: GPL-2.0-only */
/*
 * Helpers for the suite step queryreport (ADR-0063 feature 1, docs/spec-query-v2.md §4.8):
 * MOOB_QUERY2_F_REPORT and the reply bits MOOB_QUERY2_OUT_UNEVALUATED and _UNREPORTED.
 *   report q [-n] [-s] <dir> <attr> <value>
 *       Open <dir> O_RDONLY and issue on it, with MOOB_QUERY2_F_REPORT (without it under -n;
 *       with MOOB_QUERY2_F_SCOPED too under -s): QUERY2 (<attr> eq string <value>); a
 *       QUERY2_BATCH of that request and of <attr> exists without the report flag; QUERY3 of
 *       the first request projecting <attr>. One page of 256 each. Prints one line per reply:
 *       "<q2|batch0|batch1|q3> out=<out_flags> count=<n> truncated=<0|1> [<path>[=<value>]...]",
 *       the paths sorted, or "<ioctl> error <errno>"; "open error <errno>" if <dir> cannot be
 *       opened.
 *   report errors <root> <domain> <attr>
 *       Invalid inputs and the cursor across the flag, one "<case> <errno>" line each (0 for
 *       success). <domain> must hold at least two files with <attr> that the caller may see.
 *   report pages <dir> <attr>
 *       Pages through <attr> exists on <dir>, flagged, one result per page, reusing the reply
 *       of each page as the next request (only the cursor the kernel wrote changes): prints
 *       "pages <errno> results=<n> out=<or of out_flags>".
 *   report link <old> <new> | report rename <old> <new>
 *       link(2) or rename(2): prints "<link|rename> <errno>" (0 for success).
 *   report info <root>
 *       GET_INFO on the mount root: "report 1" when MOOB_FLAG_QUERY_REPORT is set, else
 *       "report 0".
 */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <sys/ioctl.h>
#include "../include/moobfs_attr.h"
#include "../include/moobfs_ioctl.h"

#define LIMIT 256U

static const char *ename(int e)
{
	static char buf[32];

	switch (e) {
	case 0: return "0";
	case EPERM: return "EPERM";
	case ENOENT: return "ENOENT";
	case EACCES: return "EACCES";
	case EFAULT: return "EFAULT";
	case EINVAL: return "EINVAL";
	case ENOTTY: return "ENOTTY";
	case ESTALE: return "ESTALE";
	case EAGAIN: return "EAGAIN";
	case EOPNOTSUPP: return "EOPNOTSUPP";
	case ENOMEM: return "ENOMEM";
	case EXDEV: return "EXDEV";
	default:
		snprintf(buf, sizeof(buf), "errno-%d", e);
		return buf;
	}
}

static void term(struct moob_query_term *t, const char *name, const char *value)
{
	memset(t, 0, sizeof(*t));
	if (strlen(name) > MOOB_QUERY_NAME_MAX || (value && strlen(value) > MOOB_QUERY_VALUE_MAX))
		exit(64);
	strcpy(t->name, name);
	if (value) {
		t->op = MOOB_OP_EQ;
		t->type = MOOB_T_STRING;
		t->len = (__u16)strlen(value);
		memcpy(t->value, value, t->len);
	} else {
		t->op = MOOB_OP_EXISTS;
	}
}

static struct moob_query_result res[2][LIMIT];
static struct moob_query3_result res3[LIMIT];
static unsigned char vals[LIMIT * 1100];

static void base(struct moob_query2 *q, __u32 flags, __u32 limit, const char *attr,
		 const char *value, void *results)
{
	memset(q, 0, sizeof(*q));
	q->version = MOOB_QUERY2_VERSION;
	q->nterms = 1;
	q->limit = limit;
	q->flags = flags;
	q->results = (__u64)(uintptr_t)results;
	term(&q->terms[0], attr, value);
}

static int cmp(const void *a, const void *b)
{
	return strcmp(*(char *const *)a, *(char *const *)b);
}

/* "<tag> out=.. count=.. truncated=.. <items sorted>" */
static void line(const char *tag, const struct moob_query2 *q, char **items, __u32 n)
{
	__u32 i;

	qsort(items, n, sizeof(*items), cmp);
	printf("%s out=%llu count=%u truncated=%u", tag, (unsigned long long)q->out_flags, q->count,
	       q->truncated);
	for (i = 0; i < n; i++) {
		printf(" %s", items[i]);
		free(items[i]);
	}
	printf("\n");
}

static char *path_of(__u32 flags, __u32 len, const char *path)
{
	char *s;

	if (flags & MOOB_RES_PATH_UNKNOWN || !len)
		return strdup("?");
	s = malloc(len + 1);
	if (!s)
		exit(70);
	memcpy(s, path, len);
	s[len] = '\0';
	return s;
}

static void print2(const char *tag, const struct moob_query2 *q, const struct moob_query_result *r)
{
	char *items[LIMIT];
	__u32 i, n = q->count > LIMIT ? LIMIT : q->count;

	for (i = 0; i < n; i++)
		items[i] = path_of(r[i].flags, r[i].path_len, r[i].path);
	line(tag, q, items, n);
}

static int cmd_q(int argc, char **argv)
{
	__u32 flags = MOOB_QUERY2_F_REPORT;
	struct moob_query2 q, bq[2];
	struct moob_query2_batch b;
	struct moob_query3 q3;
	char *items[LIMIT];
	int fd, opt;
	__u32 i, n;

	while ((opt = getopt(argc, argv, "ns")) != -1) {
		if (opt == 'n')
			flags &= ~MOOB_QUERY2_F_REPORT;
		else if (opt == 's')
			flags |= MOOB_QUERY2_F_SCOPED;
		else
			return 64;
	}
	if (argc - optind != 3)
		return 64;
	fd = open(argv[optind], O_RDONLY | O_DIRECTORY);
	if (fd < 0) {
		printf("open error %s\n", ename(errno));
		return 0;
	}
	base(&q, flags, LIMIT, argv[optind + 1], argv[optind + 2], res[0]);
	if (ioctl(fd, MOOB_IOC_QUERY2, &q))
		printf("q2 error %s\n", ename(errno));
	else
		print2("q2", &q, res[0]);

	base(&bq[0], flags, LIMIT, argv[optind + 1], argv[optind + 2], res[0]);
	base(&bq[1], flags & ~MOOB_QUERY2_F_REPORT, LIMIT, argv[optind + 1], NULL, res[1]);
	memset(&b, 0, sizeof(b));
	b.version = MOOB_QUERY2_VERSION;
	b.nqueries = 2;
	b.queries = (__u64)(uintptr_t)bq;
	if (ioctl(fd, MOOB_IOC_QUERY2_BATCH, &b)) {
		printf("batch error %s\n", ename(errno));
	} else {
		print2("batch0", &bq[0], res[0]);
		print2("batch1", &bq[1], res[1]);
	}

	memset(&q3, 0, sizeof(q3));
	base(&q3.base, flags, LIMIT, argv[optind + 1], argv[optind + 2], res3);
	q3.base.version = MOOB_QUERY3_VERSION;
	q3.values = (__u64)(uintptr_t)vals;
	q3.values_size = sizeof(vals);
	q3.nproj = 1;
	strcpy(q3.proj[0], argv[optind + 1]);
	if (ioctl(fd, MOOB_IOC_QUERY3, &q3)) {
		printf("q3 error %s\n", ename(errno));
	} else {
		n = q3.base.count > LIMIT ? LIMIT : q3.base.count;
		for (i = 0; i < n; i++) {
			const struct moob_value_head *h = (const void *)(vals + res3[i].values_off);
			char *p = path_of(res3[i].flags, res3[i].path_len, res3[i].path);
			char *s;

			if (asprintf(&s, "%s=%.*s", p, h->type == MOOB_T_STRING ? h->len : 1,
				     h->type == MOOB_T_STRING ? (const char *)(h + 1) : "-") < 0)
				exit(70);
			free(p);
			items[i] = s;
		}
		line("q3", &q3.base, items, n);
	}
	close(fd);
	return 0;
}

static const char *q2e(int fd, struct moob_query2 *q)
{
	return ename(ioctl(fd, MOOB_IOC_QUERY2, q) ? errno : 0);
}

static int cmd_errors(char **argv)
{
	int root = open(argv[0], O_RDONLY | O_DIRECTORY);
	int fd = open(argv[1], O_RDONLY | O_DIRECTORY);
	const char *attr = argv[2];
	struct moob_query2 q, bq[2];
	struct moob_query2_batch b;
	struct moob_query3 q3;
	__u8 cur[MOOB_QUERY2_CURSOR];
	const char *e;

	if (root < 0 || fd < 0)
		return 66;
	/*
	 * out_flags is output only: ignored on input, with or without the flag, and always written
	 * (review finding F3 of 2026-12-30); <domain> holds no failing file here
	 */
	base(&q, MOOB_QUERY2_F_REPORT, LIMIT, attr, NULL, res[0]);
	q.out_flags = MOOB_QUERY2_OUT_UNEVALUATED | MOOB_QUERY2_OUT_UNREPORTED;
	e = q2e(fd, &q);
	printf("q2-out-in-report %s out=%llu\n", e, (unsigned long long)q.out_flags);
	base(&q, 0, LIMIT, attr, NULL, res[0]);
	q.out_flags = 1ULL << 40;
	e = q2e(fd, &q);
	printf("q2-out-in-plain %s out=%llu\n", e, (unsigned long long)q.out_flags);
	base(&q, MOOB_QUERY2_F_REPORT, LIMIT, attr, NULL, res[0]);
	q.reserved[2] = 1;
	printf("q2-reserved %s\n", q2e(fd, &q));
	base(&q, 0x4, LIMIT, attr, NULL, res[0]);
	printf("q2-unknown-bit %s\n", q2e(fd, &q));
	base(&q, MOOB_QUERY2_F_REPORT | 0x4, LIMIT, attr, NULL, res[0]);
	printf("q2-report-unknown-bit %s\n", q2e(fd, &q));
	base(&q, MOOB_QUERY2_F_REPORT, LIMIT, attr, NULL, res[0]);
	printf("q2-report %s\n", q2e(fd, &q));
	base(&q, MOOB_QUERY2_F_REPORT | MOOB_QUERY2_F_SCOPED, LIMIT, attr, NULL, res[0]);
	printf("q2-report-scoped %s\n", q2e(fd, &q));
	/* on the mount root QUERY2 is not served, flag or none */
	base(&q, MOOB_QUERY2_F_REPORT, LIMIT, attr, NULL, res[0]);
	printf("q2-report-root %s\n", q2e(root, &q));
	/* without the flag the reply's out_flags stays 0 */
	base(&q, 0, LIMIT, attr, NULL, res[0]);
	e = q2e(fd, &q);	/* before the fields are read: argument order is unspecified */
	printf("q2-plain %s out=%llu\n", e, (unsigned long long)q.out_flags);

	/* QUERY3: base.out_flags on input */
	memset(&q3, 0, sizeof(q3));
	base(&q3.base, MOOB_QUERY2_F_REPORT, LIMIT, attr, NULL, res3);
	q3.base.version = MOOB_QUERY3_VERSION;
	q3.values = (__u64)(uintptr_t)vals;
	q3.values_size = sizeof(vals);
	q3.nproj = 1;
	strcpy(q3.proj[0], attr);
	q3.base.out_flags = 1ULL << 40;
	e = ename(ioctl(fd, MOOB_IOC_QUERY3, &q3) ? errno : 0);
	printf("q3-out-in %s out=%llu\n", e, (unsigned long long)q3.base.out_flags);
	q3.base.flags = MOOB_QUERY2_F_REPORT | 0x4;
	printf("q3-report-unknown-bit %s\n", ename(ioctl(fd, MOOB_IOC_QUERY3, &q3) ? errno : 0));

	/* a batch: out_flags on input ignored in every request; the reply writes each one */
	base(&bq[0], MOOB_QUERY2_F_REPORT, LIMIT, attr, NULL, res[0]);
	base(&bq[1], 0, LIMIT, attr, NULL, res[1]);
	bq[0].out_flags = 1ULL << 40;
	bq[1].out_flags = MOOB_QUERY2_OUT_UNEVALUATED;
	memset(&b, 0, sizeof(b));
	b.version = MOOB_QUERY2_VERSION;
	b.nqueries = 2;
	b.queries = (__u64)(uintptr_t)bq;
	printf("batch-out-in %s\n", ename(ioctl(fd, MOOB_IOC_QUERY2_BATCH, &b) ? errno : 0));
	printf("batch-out-in-written %llu %llu\n", (unsigned long long)bq[0].out_flags,
	       (unsigned long long)bq[1].out_flags);
	/* flags per request: one with the flag and one without is a valid batch */
	bq[1].out_flags = 0;
	bq[0].count = 0;
	printf("batch-mixed %s\n", ename(ioctl(fd, MOOB_IOC_QUERY2_BATCH, &b) ? errno : 0));
	printf("batch-mixed-plain-out %llu\n", (unsigned long long)bq[1].out_flags);

	/* the cursor does not cover the flag: a page of either continues with the other */
	base(&q, MOOB_QUERY2_F_REPORT, 1, attr, NULL, res[0]);
	e = q2e(fd, &q);
	printf("cursor-report-page1 %s truncated=%u\n", e, q.truncated);
	memcpy(cur, q.cursor, sizeof(cur));
	base(&q, 0, 1, attr, NULL, res[0]);
	memcpy(q.cursor, cur, sizeof(cur));
	printf("cursor-report-to-plain %s\n", q2e(fd, &q));
	base(&q, 0, 1, attr, NULL, res[0]);
	e = q2e(fd, &q);
	printf("cursor-plain-page1 %s truncated=%u\n", e, q.truncated);
	memcpy(cur, q.cursor, sizeof(cur));
	base(&q, MOOB_QUERY2_F_REPORT, 1, attr, NULL, res[0]);
	memcpy(q.cursor, cur, sizeof(cur));
	printf("cursor-plain-to-report %s\n", q2e(fd, &q));
	close(fd);
	close(root);
	return 0;
}

/*
 * A paging loop that reuses the reply as the next request: the kernel rewrote count, truncated,
 * cursor and out_flags in place, and only out_flags was refused on input until finding F3.
 */
static int cmd_pages(const char *dir, const char *attr)
{
	int fd = open(dir, O_RDONLY | O_DIRECTORY), err = 0;
	unsigned long long out = 0;
	struct moob_query2 q;
	unsigned int n = 0, pages = 0;

	if (fd < 0) {
		printf("open error %s\n", ename(errno));
		return 0;
	}
	base(&q, MOOB_QUERY2_F_REPORT, 1, attr, NULL, res[0]);
	do {
		if (ioctl(fd, MOOB_IOC_QUERY2, &q)) {
			err = errno;
			break;
		}
		out |= q.out_flags;
		n += q.count;
	} while (q.truncated && ++pages < 4096);
	printf("pages %s results=%u out=%llu\n", ename(err), n, out);
	close(fd);
	return 0;
}

static int cmd_info(const char *root)
{
	struct moob_info info;
	int fd = open(root, O_RDONLY | O_DIRECTORY);

	if (fd < 0 || ioctl(fd, MOOB_IOC_GET_INFO, &info)) {
		printf("info error %s\n", ename(errno));
		return 1;
	}
	printf("report %d\n", (info.flags & MOOB_FLAG_QUERY_REPORT) ? 1 : 0);
	close(fd);
	return 0;
}

int main(int argc, char **argv)
{
	if (argc >= 2 && !strcmp(argv[1], "q"))
		return cmd_q(argc - 1, argv + 1);
	if (argc == 5 && !strcmp(argv[1], "errors"))
		return cmd_errors(argv + 2);
	if (argc == 3 && !strcmp(argv[1], "info"))
		return cmd_info(argv[2]);
	if (argc == 4 && !strcmp(argv[1], "pages"))
		return cmd_pages(argv[2], argv[3]);
	if (argc == 4 && !strcmp(argv[1], "link")) {
		printf("link %s\n", ename(link(argv[2], argv[3]) ? errno : 0));
		return 0;
	}
	if (argc == 4 && !strcmp(argv[1], "rename")) {
		printf("rename %s\n", ename(rename(argv[2], argv[3]) ? errno : 0));
		return 0;
	}
	fprintf(stderr, "usage: report q [-n] [-s] <dir> <attr> <value> | errors <root> <domain> <attr> | pages <dir> <attr> | link|rename <old> <new> | info <root>\n");
	return 64;
}
