// SPDX-License-Identifier: GPL-2.0-only
/*
 * e5-private: helper for the private E5 candidates P1 and P2 (journal 0332 counts them; their
 * description is kept outside the repository). PRIVATE BRANCH ONLY: never push this file.
 *
 *   e5-private hold <ready file>     creates <ready file>, then sleeps until killed; run from a
 *                                    copy of this binary on the lower, so that the lower inode
 *                                    is denied writes while it runs (exec)
 *   e5-private truncate <path>       truncate(2) to 0; prints "truncate <errno>"
 *   e5-private otrunc <path>         open(O_RDONLY | O_TRUNC); prints "otrunc <errno>"
 *   e5-private setappend <path> 0|1  clears or sets FS_APPEND_FL with FS_IOC_SETFLAGS
 *   e5-private appendcheck <path>    open(O_WRONLY) without O_APPEND, then open(O_RDWR |
 *                                    O_APPEND) and mmap(PROT_WRITE, MAP_SHARED) of one page;
 *                                    prints "appendcheck wronly=<errno> mmap=<errno>"
 *
 * Errnos are 0 on success. Exit 0 when the operation ran (whatever its errno), 2 on a usage or
 * setup error (setappend failing, appendcheck unable to open with O_APPEND).
 */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <linux/fs.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <unistd.h>

static int hold(const char *ready)
{
	int fd = open(ready, O_CREAT | O_WRONLY | O_TRUNC, 0644);

	if (fd < 0)
		return perror(ready), 2;
	close(fd);
	for (;;)
		pause();
}

static int setappend(const char *path, int on)
{
	int fd = open(path, O_RDONLY | O_NONBLOCK), flags;

	if (fd < 0)
		return perror(path), 2;
	if (ioctl(fd, FS_IOC_GETFLAGS, &flags))
		return perror("FS_IOC_GETFLAGS"), 2;
	flags = on ? (flags | FS_APPEND_FL) : (flags & ~FS_APPEND_FL);
	if (ioctl(fd, FS_IOC_SETFLAGS, &flags))
		return perror("FS_IOC_SETFLAGS"), 2;
	close(fd);
	return 0;
}

static int appendcheck(const char *path)
{
	int fd, wronly = 0, map = 0;
	void *p;

	fd = open(path, O_WRONLY);
	if (fd < 0)
		wronly = errno;
	else
		close(fd);
	fd = open(path, O_RDWR | O_APPEND);
	if (fd < 0)
		return perror("open O_RDWR|O_APPEND"), 2;
	p = mmap(NULL, 4096, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
	if (p == MAP_FAILED)
		map = errno;
	else
		munmap(p, 4096);	/* nothing is written through the mapping */
	close(fd);
	printf("appendcheck wronly=%d mmap=%d\n", wronly, map);
	return 0;
}

int main(int argc, char **argv)
{
	int fd;

	if (argc == 3 && !strcmp(argv[1], "hold"))
		return hold(argv[2]);
	if (argc == 3 && !strcmp(argv[1], "truncate")) {
		printf("truncate %d\n", truncate(argv[2], 0) ? errno : 0);
		return 0;
	}
	if (argc == 3 && !strcmp(argv[1], "otrunc")) {
		fd = open(argv[2], O_RDONLY | O_TRUNC);
		printf("otrunc %d\n", fd < 0 ? errno : 0);
		if (fd >= 0)
			close(fd);
		return 0;
	}
	if (argc == 4 && !strcmp(argv[1], "setappend"))
		return setappend(argv[2], atoi(argv[3]));
	if (argc == 3 && !strcmp(argv[1], "appendcheck"))
		return appendcheck(argv[2]);
	fputs("usage: e5-private hold <file> | truncate <path> | otrunc <path> | "
	      "setappend <path> 0|1 | appendcheck <path>\n", stderr);
	return 2;
}
