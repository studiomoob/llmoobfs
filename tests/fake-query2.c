/* SPDX-License-Identifier: GPL-2.0-only */
/*
 * fake-query2.so: an LD_PRELOAD stand-in for the layer, for finding 0213-3 (journal 0213; test
 * added in journal 0283). The module never answers QUERY2 with more results than the request's
 * limit, nor with a path_len that does not fit path or lacks its NUL, but the UAPI header
 * promises only the length; the moobfs CLI must not trust more than that. This library makes
 * any directory look like a layer (statfs f_type, /proc/self/mountinfo unreadable, as in a
 * sandbox, issue #167) and answers MOOB_IOC_QUERY2 as MOOB_FAKE says:
 *   count   count = limit + 1            (the CLI must fail with EPROTO, print nothing)
 *   pathlen one result, path_len = MOOB_QUERY_PATH_MAX, path without NUL  (unknown path)
 *   nonul   one result, path_len = 3, path "abcabc..." without NUL at 3   (unknown path)
 *   good    one result, path_len = 3, path "abc"                          (the control)
 * and, for moobfs query --scoped (roadmap E14, journal 0362; tests/tools-scoped.sh), as a module
 * would answer MOOB_QUERY2_F_SCOPED, with GET_INFO answered on any descriptor:
 *   scoped     GET_INFO with MOOB_FLAG_QUERY_SCOPED; QUERY2 without the flag ENOTTY (a directory
 *              below the domain), with it one result: path MOOB_FAKE_PATH (default "abc"), ino
 *              MOOB_FAKE_INO (default 7)
 *   off        GET_INFO domains off; QUERY2 EOPNOTSUPP; the mount-wide QUERY one result "WIDE"
 *   old-info   GET_INFO of a module older than E14 (domains on, no MOOB_FLAG_QUERY_SCOPED);
 *              QUERY2 with the flag ENOTTY, as such a module on a directory below the domain
 *   old-probe  GET_INFO refused (ENOTTY: not the mount root); QUERY2 with the flag EINVAL, as
 *              such a module on the domain directory
 *   invalid    GET_INFO refused; QUERY2 with the flag EINVAL but for the CLI's probe, which
 *              answers nothing: an EINVAL the terms caused
 *   removed    QUERY2 ENOENT (a scope removed)
 *   eagainN    QUERY2 EAGAIN N times in this process, then as scoped
 * In those modes QUERY3 gets ENOTTY, so the CLI asks QUERY2, and the mount-wide QUERY answers
 * "WIDE", which no scoped answer may print. Every other call goes to the C library. Linux and
 * glibc only (RTLD_NEXT).
 */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/statfs.h>
#include "moobfs_ioctl.h"

#define LAYER_FS_TYPE 0x4d4f4f42	/* tools/moobfs-cli.h */

static void *next(const char *name)
{
	void *p = dlsym(RTLD_NEXT, name);

	if (!p)
		abort();
	return p;
}

FILE *fopen(const char *path, const char *mode)
{
	FILE *(*real)(const char *, const char *) = next("fopen");

	if (!strcmp(path, "/proc/self/mountinfo")) {
		errno = EACCES;
		return NULL;
	}
	return real(path, mode);
}

FILE *fopen64(const char *path, const char *mode)
{
	FILE *(*real)(const char *, const char *) = next("fopen64");

	if (!strcmp(path, "/proc/self/mountinfo")) {
		errno = EACCES;
		return NULL;
	}
	return real(path, mode);
}

int statfs(const char *path, struct statfs *buf)
{
	int (*real)(const char *, struct statfs *) = next("statfs");
	int r = real(path, buf);

	if (!r)
		buf->f_type = LAYER_FS_TYPE;
	return r;
}

int fstatfs(int fd, struct statfs *buf)
{
	int (*real)(int, struct statfs *) = next("fstatfs");
	int r = real(fd, buf);

	if (!r)
		buf->f_type = LAYER_FS_TYPE;
	return r;
}

int statfs64(const char *path, struct statfs64 *buf)
{
	int (*real)(const char *, struct statfs64 *) = next("statfs64");
	int r = real(path, buf);

	if (!r)
		buf->f_type = LAYER_FS_TYPE;
	return r;
}

int fstatfs64(int fd, struct statfs64 *buf)
{
	int (*real)(int, struct statfs64 *) = next("fstatfs64");
	int r = real(fd, buf);

	if (!r)
		buf->f_type = LAYER_FS_TYPE;
	return r;
}

/* the modes of moobfs query --scoped; 1 when the call was answered here */
static int scoped_mode(const char *mode, unsigned long req, void *arg, int *ret)
{
	static int eagain_seen;
	struct moob_query2 *q = arg;
	struct moob_query_result *r;
	const char *path = getenv("MOOB_FAKE_PATH");
	const char *ino = getenv("MOOB_FAKE_INO");

	if (strcmp(mode, "scoped") && strcmp(mode, "off") && strcmp(mode, "old-info") &&
	    strcmp(mode, "old-probe") && strcmp(mode, "invalid") && strcmp(mode, "removed") &&
	    strncmp(mode, "eagain", 6))
		return 0;
	*ret = -1;
	if (req == MOOB_IOC_GET_INFO) {
		struct moob_info *i = arg;

		if (!strcmp(mode, "old-probe") || !strcmp(mode, "invalid")) {
			errno = ENOTTY;
			return 1;
		}
		memset(i, 0, sizeof *i);
		i->uapi_version = MOOB_UAPI_VERSION;
		i->domain_depth = strcmp(mode, "off") ? 1 : 0;
		i->flags = i->domain_depth ? MOOB_FLAG_DOMAINS : 0;
		if (strcmp(mode, "old-info") && i->domain_depth)
			i->flags |= MOOB_FLAG_QUERY_SCOPED;
		*ret = 0;
		return 1;
	}
	if (req == MOOB_IOC_QUERY) {
		struct moob_query *v1 = arg;

		r = (struct moob_query_result *)(unsigned long)v1->results;
		memset(r, 0, sizeof *r);
		r->ino = 9;
		memcpy(r->path, "WIDE", 5);
		r->path_len = 4;
		v1->count = 1;
		v1->truncated = 0;
		*ret = 0;
		return 1;
	}
	if (req == MOOB_IOC_QUERY3) {
		errno = ENOTTY;
		return 1;
	}
	if (req != MOOB_IOC_QUERY2)
		return 0;
	if (!strcmp(mode, "off")) {
		errno = EOPNOTSUPP;
		return 1;
	}
	if (!strcmp(mode, "removed")) {
		errno = ENOENT;
		return 1;
	}
	if (!strcmp(mode, "old-info")) {
		errno = ENOTTY;
		return 1;
	}
	if (!strcmp(mode, "old-probe")) {
		errno = (q->flags & MOOB_QUERY2_F_SCOPED) ? EINVAL : ENOTTY;
		return 1;
	}
	if (!strcmp(mode, "invalid")) {
		if (strcmp(q->terms[0].name, "moobfs_scope_probe")) {
			errno = EINVAL;
			return 1;
		}
		q->count = q->truncated = 0;
		*ret = 0;
		return 1;
	}
	if (!strncmp(mode, "eagain", 6) && eagain_seen < atoi(mode + 6)) {
		eagain_seen++;
		errno = EAGAIN;
		return 1;
	}
	if (!(q->flags & MOOB_QUERY2_F_SCOPED)) {
		errno = ENOTTY;
		return 1;
	}
	r = (struct moob_query_result *)(unsigned long)q->results;
	memset(r, 0, sizeof *r);
	r->ino = ino ? strtoull(ino, NULL, 10) : 7;
	snprintf(r->path, sizeof r->path, "%s", path ? path : "abc");
	r->path_len = (__u32)strlen(r->path);
	q->count = 1;
	q->truncated = 0;
	*ret = 0;
	return 1;
}

int ioctl(int fd, unsigned long req, ...)
{
	int (*real)(int, unsigned long, void *) = next("ioctl");
	const char *mode = getenv("MOOB_FAKE");
	struct moob_query2 *q;
	struct moob_query_result *r;
	va_list ap;
	void *arg;
	int ret;

	va_start(ap, req);
	arg = va_arg(ap, void *);
	va_end(ap);
	if (mode && scoped_mode(mode, req, arg, &ret))
		return ret;
	if (req != MOOB_IOC_QUERY2 || !mode)
		return real(fd, req, arg);
	q = arg;
	r = (struct moob_query_result *)(unsigned long)q->results;
	q->truncated = 0;
	if (!strcmp(mode, "count")) {
		q->count = q->limit + 1;	/* the buffer holds limit records: none is written */
		return 0;
	}
	if (!q->limit) {
		errno = EINVAL;
		return -1;
	}
	memset(r, 0, sizeof *r);
	r->ino = 7;
	q->count = 1;
	if (!strcmp(mode, "pathlen")) {
		memset(r->path, 'a', sizeof r->path);
		r->path_len = MOOB_QUERY_PATH_MAX;
	} else if (!strcmp(mode, "nonul")) {
		memset(r->path, 'b', sizeof r->path);
		r->path_len = 3;
	} else {
		memcpy(r->path, "abc", 4);
		r->path_len = 3;
	}
	return 0;
}
