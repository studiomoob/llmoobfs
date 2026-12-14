/* SPDX-License-Identifier: GPL-2.0-only */
/*
 * e10-oracle: what a caller may see, decided by the kernel on the lower itself, for the property
 * test of E10 (bench/e10/property.sh). Run it with the caller's credentials (setpriv(1)).
 *
 *   e10-oracle walk LOWER DOMAIN ATTR
 *       walks LOWER/DOMAIN as the caller: a directory is entered only if the caller can list it
 *       (opendir) and so read and search it; an entry is printed, "<ino>\t<DOMAIN/path>", when
 *       the caller can open it for reading and read its user.moob.ATTR through that descriptor.
 *       That is the set V of the plan: a name outside V in an answer is a leak, a name of V
 *       missing from an answer that asked for ATTR is a miss. Symbolic links are not followed.
 *   e10-oracle set FILE ATTR STRING
 *       sets user.moob.ATTR to the typed string STRING (type byte 1, then the bytes).
 */
#define _GNU_SOURCE
#include <sys/stat.h>
#include <sys/xattr.h>
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <inttypes.h>
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

static char xname[300];

static void walk(int dfd, const char *rel)
{
	DIR *dp = fdopendir(dfd);
	struct dirent *de;

	if (!dp) {
		close(dfd);
		return;
	}
	while ((de = readdir(dp))) {
		char path[PATH_MAX];
		unsigned char v[8];
		struct stat st;
		int fd;

		if (!strcmp(de->d_name, ".") || !strcmp(de->d_name, ".."))
			continue;
		if (fstatat(dirfd(dp), de->d_name, &st, AT_SYMLINK_NOFOLLOW) ||
		    !(S_ISREG(st.st_mode) || S_ISDIR(st.st_mode)))
			continue;
		snprintf(path, sizeof path, "%s/%s", rel, de->d_name);
		fd = openat(dirfd(dp), de->d_name, O_RDONLY | O_NOFOLLOW | O_CLOEXEC |
			    (S_ISDIR(st.st_mode) ? O_DIRECTORY : 0));
		if (fd < 0)
			continue;
		ssize_t x = fgetxattr(fd, xname, v, sizeof v);

		if (x > 0 || (x < 0 && errno == ERANGE))
			printf("%" PRIu64 "\t%s\n", (uint64_t)st.st_ino, path);
		if (S_ISDIR(st.st_mode))
			walk(fd, path);	/* fdopendir() fails, and the walk stops, if it cannot be listed */
		else
			close(fd);
	}
	closedir(dp);
}

int main(int argc, char **argv)
{
	if (argc == 5 && !strcmp(argv[1], "walk")) {
		char dpath[PATH_MAX];
		int fd;

		snprintf(xname, sizeof xname, "user.moob.%s", argv[4]);
		snprintf(dpath, sizeof dpath, "%s/%s", argv[2], argv[3]);
		fd = open(dpath, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
		if (fd < 0) {
			/* the caller cannot open the domain: it may see nothing */
			return 0;
		}
		walk(fd, argv[3]);
		return 0;
	}
	if (argc == 5 && !strcmp(argv[1], "set")) {
		size_t n = strlen(argv[4]);
		unsigned char *v = malloc(n + 1);

		if (!v)
			return 1;
		v[0] = 1;
		memcpy(v + 1, argv[4], n);
		snprintf(xname, sizeof xname, "user.moob.%s", argv[3]);
		if (setxattr(argv[2], xname, v, n + 1, 0)) {
			perror(argv[2]);
			return 1;
		}
		free(v);
		return 0;
	}
	fprintf(stderr, "usage: e10-oracle walk LOWER DOMAIN ATTR | e10-oracle set FILE ATTR STRING\n");
	return 64;
}
