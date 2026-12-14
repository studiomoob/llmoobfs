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
 *
 * The one-trip channel (e10-query --channel xattr): one fgetxattr(2) on the same open control
 * file. FUSE_GETXATTR carries a name in and a value out, nothing else of the caller's, so the
 * request travels in the name, E10_XATTR_PREFIX followed by e10_req_encode()'s text, and the
 * answer is the value, the same bytes a pread would return. Two limits of the kernel apply: a
 * name of at most XATTR_NAME_MAX (255) bytes and a value of at most XATTR_SIZE_MAX (65 536)
 * bytes. A request whose name would not fit is sent on the two-trip channel; an answer larger
 * than the client's 64 KiB buffer comes back as ERANGE from the daemon, which the VFS reports as
 * E2BIG at that size (fs/xattr.c), and the client sends the same request on the two-trip
 * channel, both inside the timed call: three round trips for such an answer. Not chosen: a setxattr of the request then a
 * getxattr of the answer (two trips again), or a request kept per opener and named by a short
 * key (FUSE_GETXATTR has no file handle, so the key would hang on the pid, and a repeated query
 * would cost less than the layer's, which copies its request on every call).
 */
#ifndef MOOBFS_E10_H
#define MOOBFS_E10_H
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "moobfs_ioctl.h"

#define E10_CTL_NAME ".e10q"
#define E10_REQ_MAGIC 0x45313051U	/* "E10Q" */
#define E10_REP_MAGIC 0x45313052U	/* "E10R" */
#define E10_REQ_QUERY 1U
#define E10_REQ_NULL 2U
#define E10_DOMAIN_MAX 255U
#define E10_XATTR_PREFIX "user.e10q."
#define E10_XATTR_NAME_MAX 255U	/* XATTR_NAME_MAX of include/uapi/linux/limits.h */
#define E10_XATTR_VALUE_MAX 65536U	/* XATTR_SIZE_MAX */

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

/*
 * The request as an attribute name, text only: "n" for E10_REQ_NULL, or
 *   q/LIMIT/ORDER_BY/ORDER/ORDER_TYPE/DOMAIN/NTERMS then, per term, /NAME/OP/TYPE/FLAGS/VALUE
 * numbers in decimal, VALUE in lower-case hexadecimal, ORDER_BY empty without an order. '/'
 * cannot occur in a domain (a directory name) and is refused in a name. Returns the length
 * written after E10_XATTR_PREFIX, or 0 when it would not fit in E10_XATTR_NAME_MAX.
 */
static inline size_t e10_req_encode(const struct e10_req *r, char *out, size_t n)
{
	static const char hex[] = "0123456789abcdef";
	size_t pre = sizeof(E10_XATTR_PREFIX) - 1, o, k;
	const struct moob_query2 *q = &r->q;
	uint32_t i;
	int w;

	if (n > E10_XATTR_NAME_MAX + 1)
		n = E10_XATTR_NAME_MAX + 1;
	if (n <= pre)
		return 0;
	memcpy(out, E10_XATTR_PREFIX, pre);
	o = pre;
	if (r->kind == E10_REQ_NULL) {
		if (o + 2 > n)
			return 0;
		out[o++] = 'n';
		out[o] = 0;
		return o - pre;
	}
	if (strchr(q->order_by, '/') || q->nterms > MOOB_QUERY_MAX_TERMS)
		return 0;
	w = snprintf(out + o, n - o, "q/%u/%s/%u/%u/%s/%u", q->limit, q->order_by, q->order, q->order_type,
		     r->domain, q->nterms);
	if (w < 0 || (size_t)w >= n - o)
		return 0;
	o += (size_t)w;
	for (i = 0; i < q->nterms; i++) {
		const struct moob_query_term *t = &q->terms[i];

		if (strchr(t->name, '/') || t->len > MOOB_QUERY_VALUE_MAX)
			return 0;
		w = snprintf(out + o, n - o, "/%s/%u/%u/%u/", t->name, t->op, t->type, t->flags);
		if (w < 0 || (size_t)w >= n - o)
			return 0;
		o += (size_t)w;
		if (o + 2U * t->len >= n)
			return 0;
		for (k = 0; k < t->len; k++) {
			out[o++] = hex[t->value[k] >> 4];
			out[o++] = hex[t->value[k] & 15];
		}
		out[o] = 0;
	}
	return o - pre;
}

static inline int e10_field(const char **p, char *dst, size_t n)
{
	const char *e = strchr(*p, '/');
	size_t len = e ? (size_t)(e - *p) : strlen(*p);

	if (len >= n)
		return -1;
	memcpy(dst, *p, len);
	dst[len] = 0;
	*p += len + (e ? 1 : 0);
	return 0;
}

static inline int e10_num(const char **p, uint32_t max, uint32_t *v)
{
	char f[12], *end;
	unsigned long x;

	if (e10_field(p, f, sizeof f) || !f[0])
		return -1;
	x = strtoul(f, &end, 10);
	if (*end || x > max)
		return -1;
	*v = (uint32_t)x;
	return 0;
}

/* The inverse of e10_req_encode(), from the text after E10_XATTR_PREFIX; 0 or -1. */
static inline int e10_req_decode(const char *s, struct e10_req *r)
{
	struct moob_query2 *q = &r->q;
	uint32_t i, v;
	size_t k, hl;

	memset(r, 0, sizeof *r);
	r->magic = E10_REQ_MAGIC;
	q->version = MOOB_QUERY2_VERSION;
	if (!strcmp(s, "n")) {
		r->kind = E10_REQ_NULL;
		return 0;
	}
	if (s[0] != 'q' || s[1] != '/')
		return -1;
	r->kind = E10_REQ_QUERY;
	s += 2;
	if (e10_num(&s, MOOB_QUERY_MAX_LIMIT, &q->limit) || e10_field(&s, q->order_by, sizeof q->order_by) ||
	    e10_num(&s, 255, &v))
		return -1;
	q->order = (uint8_t)v;
	if (e10_num(&s, 255, &v))
		return -1;
	q->order_type = (uint8_t)v;
	if (e10_field(&s, r->domain, sizeof r->domain) || e10_num(&s, MOOB_QUERY_MAX_TERMS, &q->nterms))
		return -1;
	for (i = 0; i < q->nterms; i++) {
		struct moob_query_term *t = &q->terms[i];
		char hx[2 * MOOB_QUERY_VALUE_MAX + 1];

		if (e10_field(&s, t->name, sizeof t->name) || e10_num(&s, 255, &v))
			return -1;
		t->op = (uint8_t)v;
		if (e10_num(&s, 255, &v))
			return -1;
		t->type = (uint8_t)v;
		if (e10_num(&s, 255, &v))
			return -1;
		t->flags = (uint8_t)v;
		if (e10_field(&s, hx, sizeof hx))
			return -1;
		hl = strlen(hx);
		if (hl % 2)
			return -1;
		for (k = 0; k < hl; k++) {
			char c = hx[k];
			int d = c >= '0' && c <= '9' ? c - '0' : c >= 'a' && c <= 'f' ? c - 'a' + 10 : -1;

			if (d < 0)
				return -1;
			t->value[k / 2] = (uint8_t)(k % 2 ? t->value[k / 2] | d : d << 4);
		}
		t->len = (uint16_t)(hl / 2);
	}
	return *s ? -1 : 0;
}

#endif
