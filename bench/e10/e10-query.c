/* SPDX-License-Identifier: GPL-2.0-only */
/*
 * e10-query: the W3 client of E10 for the FUSE opponent (bench/e10/e10fs), the counterpart of
 * "bench-load --workload W3 --query2 1" for the layer. Same query file syntax (one query per
 * line, "<name> <op> <type> <value>" up to four times, tools/query-common.h), same --order,
 * --limit, --repeat and --uid, and the same 32-byte records (bench/common.h), so
 * bench/report.py and bench/compare.py read both. A record covers the whole query: the pwrite of
 * the request and the pread of the answer (bench/e10/e10.h).
 *
 *   e10-query --mnt MOUNT --domain NAME (--queries FILE | --null | TERMS...)
 *             [--order NAME:TYPE:asc|desc] [--limit N] [--repeat N] [--uid N]
 *             [--out PREFIX] [--print]
 *
 * --null sends the empty request: the floor of the channel, no index and no check.
 * --print writes "<ino>\t<path>" for every result of every query (equivalence and the property
 * test); without --out nothing is recorded. Exit 0, or 1 when any query failed.
 */
#define _GNU_SOURCE
#include <sys/types.h>
#include <errno.h>
#include <fcntl.h>
#include <grp.h>
#include <inttypes.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#include "common.h"
#include "query-common.h"
#include "e10.h"

#define MAXQ 64
static struct moob_query_term qterms[MAXQ][MOOB_QUERY_MAX_TERMS];
static uint32_t qnterms[MAXQ];
static int nq;

static uint64_t now_ns(void)
{
	struct timespec ts;

	clock_gettime(CLOCK_MONOTONIC, &ts);
	return (uint64_t)ts.tv_sec * 1000000000ULL + (uint64_t)ts.tv_nsec;
}

static int add_query(int argc, char **argv)
{
	int n;

	if (nq == MAXQ)
		return -1;
	n = parse_terms(argc, argv, 0, qterms[nq]);
	if (n < 0)
		return -1;
	qnterms[nq++] = (uint32_t)n;
	return 0;
}

static int load_queries(const char *file)
{
	char line[4096];
	FILE *f = fopen(file, "r");

	if (!f) {
		perror(file);
		return -1;
	}
	while (fgets(line, sizeof line, f)) {
		char *argv[4 * MOOB_QUERY_MAX_TERMS + 1], *save = NULL, *tok;
		int argc = 0;

		for (tok = strtok_r(line, " \t\n", &save); tok; tok = strtok_r(NULL, " \t\n", &save)) {
			if (argc == (int)(sizeof argv / sizeof argv[0]))
				break;
			argv[argc++] = tok;
		}
		if (!argc || argv[0][0] == '#')
			continue;
		if (add_query(argc, argv)) {
			fprintf(stderr, "e10-query: bad query line in %s\n", file);
			fclose(f);
			return -1;
		}
	}
	fclose(f);
	return 0;
}

static int set_order(struct moob_query2 *q, const char *spec)
{
	char buf[256], *t, *d;
	int type;

	snprintf(buf, sizeof buf, "%s", spec);
	t = strchr(buf, ':');
	if (!t)
		return -1;
	*t++ = 0;
	d = strchr(t, ':');
	if (!d)
		return -1;
	*d++ = 0;
	type = parse_type(t);
	if (type < 0 || strlen(buf) > MOOB_QUERY_NAME_MAX)
		return -1;
	memcpy(q->order_by, buf, strlen(buf) + 1);
	q->order_type = (uint8_t)type;
	q->order = !strcmp(d, "desc") ? MOOB_ORDER_DESC : MOOB_ORDER_ASC;
	return 0;
}

int main(int argc, char **argv)
{
	const char *mnt = NULL, *domain = NULL, *queries = NULL, *order = NULL, *out = NULL;
	int a, use_null = 0, print = 0, run_uid = -1, failed = 0, fd, r, i;
	uint32_t limit = MOOB_QUERY_MAX_LIMIT;
	long repeat = 1;
	char path[4096], recname[4200];
	struct e10_req req;
	FILE *rec = NULL;
	size_t cap = 1U << 20;
	char *buf;

	for (a = 1; a < argc; a++) {
		if (!strcmp(argv[a], "--mnt") && a + 1 < argc) mnt = argv[++a];
		else if (!strcmp(argv[a], "--domain") && a + 1 < argc) domain = argv[++a];
		else if (!strcmp(argv[a], "--queries") && a + 1 < argc) queries = argv[++a];
		else if (!strcmp(argv[a], "--order") && a + 1 < argc) order = argv[++a];
		else if (!strcmp(argv[a], "--limit") && a + 1 < argc) limit = (uint32_t)strtoul(argv[++a], NULL, 10);
		else if (!strcmp(argv[a], "--repeat") && a + 1 < argc) repeat = strtol(argv[++a], NULL, 10);
		else if (!strcmp(argv[a], "--uid") && a + 1 < argc) run_uid = atoi(argv[++a]);
		else if (!strcmp(argv[a], "--out") && a + 1 < argc) out = argv[++a];
		else if (!strcmp(argv[a], "--null")) use_null = 1;
		else if (!strcmp(argv[a], "--print")) print = 1;
		else break;
	}
	if (!mnt || !domain || strlen(domain) > E10_DOMAIN_MAX || repeat < 1 || limit < 1 ||
	    limit > MOOB_QUERY_MAX_LIMIT || (!use_null && !queries && a == argc) || ((queries || use_null) && a != argc)) {
		fprintf(stderr, "usage: e10-query --mnt MOUNT --domain NAME (--queries FILE | --null | TERMS...)\n"
				"       [--order NAME:TYPE:asc|desc] [--limit N] [--repeat N] [--uid N] [--out PREFIX] [--print]\n");
		return 64;
	}
	if (queries ? load_queries(queries) : use_null ? (nq = 1, 0) : add_query(argc - a, argv + a)) {
		fprintf(stderr, "e10-query: bad query\n");
		return 64;
	}
	if (out) {
		snprintf(recname, sizeof recname, "%s.0.rec", out);
		rec = bench_create_out(recname);
		if (!rec) {
			perror(recname);
			return 1;
		}
	}
	if (run_uid >= 0 && (setgroups(0, NULL) || setgid((gid_t)run_uid) || setuid((uid_t)run_uid))) {
		perror("setuid");
		return 1;
	}
	snprintf(path, sizeof path, "%s/%s", mnt, E10_CTL_NAME);
	fd = open(path, O_RDWR | O_CLOEXEC);
	buf = malloc(cap);
	if (fd < 0 || !buf) {
		perror(path);
		return 1;
	}
	for (r = 0; r < repeat; r++)
		for (i = 0; i < nq; i++) {
			struct e10_rep_hdr hdr = { 0 };
			uint64_t t0, t1;
			ssize_t n;
			size_t got = 0;
			int32_t result;

			memset(&req, 0, sizeof req);
			req.magic = E10_REQ_MAGIC;
			req.kind = use_null ? E10_REQ_NULL : E10_REQ_QUERY;
			memcpy(req.domain, domain, strlen(domain) + 1);
			req.q.version = MOOB_QUERY2_VERSION;
			req.q.nterms = qnterms[i];
			req.q.limit = limit;
			memcpy(req.q.terms, qterms[i], sizeof req.q.terms);
			if (order && set_order(&req.q, order)) {
				fprintf(stderr, "e10-query: bad --order\n");
				return 64;
			}
			t0 = now_ns();
			n = pwrite(fd, &req, sizeof req, 0);
			if (n == (ssize_t)sizeof req) {
				for (;;) {
					n = pread(fd, buf + got, cap - got, (off_t)got);
					if (n <= 0)
						break;
					got += (size_t)n;
					memcpy(&hdr, buf, got >= sizeof hdr ? sizeof hdr : 0);
					if (got >= sizeof hdr && got >= hdr.bytes)
						break;
					if (got == cap) {
						char *nb = realloc(buf, cap * 2);

						if (!nb)
							break;
						buf = nb;
						cap *= 2;
					}
				}
			}
			t1 = now_ns();
			if (n < 0) {
				result = -errno;
			} else if (got < sizeof hdr || hdr.magic != E10_REP_MAGIC || got < hdr.bytes) {
				result = -EPROTO;
			} else if (hdr.err) {
				result = hdr.err;
			} else if (hdr.truncated && !order && limit == MOOB_QUERY_MAX_LIMIT) {
				result = -EOVERFLOW;	/* as bench/load.c: only a full-limit unordered answer */
			} else {
				result = (int32_t)hdr.count;
			}
			if (result < 0) {
				failed = 1;
				if (r == 0)
					fprintf(stderr, "e10-query: query %d: %s\n", i + 1, strerror(-result));
			}
			if (rec) {
				struct bench_rec br = {
					.workload = 3, .op = BENCH_QUERY_OP(i + 1), .start_ns = t0,
					.dur_ns = t1 - t0, .proc = 0, .result = result,
				};

				fwrite(&br, sizeof br, 1, rec);
			}
			if (print && result >= 0 && r == 0) {
				size_t off = sizeof hdr;
				uint32_t k;

				for (k = 0; k < hdr.count && off + 10 <= got; k++) {
					uint64_t ino;
					uint16_t len;

					memcpy(&ino, buf + off, 8);
					memcpy(&len, buf + off + 8, 2);
					off += 10;
					if (off + len > got)
						break;
					printf("%" PRIu64 "\t%.*s\n", ino, (int)len, buf + off);
					off += len;
				}
			}
		}
	if (rec && fclose(rec)) {
		perror(recname);
		failed = 1;
	}
	free(buf);
	close(fd);
	return failed;
}
