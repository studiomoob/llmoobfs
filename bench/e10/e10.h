/* SPDX-License-Identifier: GPL-2.0-only */
/*
 * E10 (docs/e10-fuse-comparison-plan.md): the query channel between bench/e10/e10-query and the
 * FUSE opponent bench/e10/e10fs. The opponent has no ioctl of its own: a restricted FUSE ioctl
 * carries at most the size encoded in its number and follows no pointer (fs/fuse/ioctl.c), and
 * an answer of 3 030 results does not fit. The query goes instead through a control file at the
 * root of the mount, E10_CTL_NAME, opened once per client with direct I/O:
 *
 *   pwrite(fd, struct e10_req, 0)   the daemon runs the query with the identity of this request
 *                                   (fuse_req_ctx(): uid, gid, pid) and keeps the answer in the
 *                                   open file's handle
 *   pread(fd, buf, n, off)          struct e10_rep_hdr, then count packed records
 *                                   { u64 ino; u16 len; char path[len] }, path relative to the
 *                                   mount root as QUERY2 gives it
 *
 * Two FUSE round trips per query, against one ioctl for the layer; the record of a query covers
 * both. E10_REQ_NULL answers at once with no index and no check: the floor of the channel.
 * The request reuses struct moob_query2 (terms, order, limit; results and cursor are ignored),
 * so both systems are given byte-identical queries.
 */
#ifndef MOOBFS_E10_H
#define MOOBFS_E10_H
#include <stdint.h>
#include "moobfs_ioctl.h"

#define E10_CTL_NAME ".e10q"
#define E10_REQ_MAGIC 0x45313051U	/* "E10Q" */
#define E10_REP_MAGIC 0x45313052U	/* "E10R" */
#define E10_REQ_QUERY 1U
#define E10_REQ_NULL 2U
#define E10_DOMAIN_MAX 255U

struct e10_req {
	uint32_t magic;			/* E10_REQ_MAGIC */
	uint32_t kind;			/* E10_REQ_QUERY or E10_REQ_NULL */
	char domain[E10_DOMAIN_MAX + 1];	/* top-level directory, NUL-terminated */
	struct moob_query2 q;
};

struct e10_rep_hdr {
	uint32_t magic;			/* E10_REP_MAGIC */
	int32_t err;			/* 0 or -errno */
	uint32_t count;
	uint32_t truncated;
	uint64_t bytes;			/* whole answer, this header included */
};

#endif
