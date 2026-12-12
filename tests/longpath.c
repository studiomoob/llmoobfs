// SPDX-License-Identifier: GPL-2.0-only
/*
 * longpath: a file with a typed attribute whose mount-relative path is longer than a page.
 * Proposed by the E5 pilot of journal 0332; the longpath step of vm/suite.sh (journal 0335).
 *
 *   longpath <dir> <levels> <name length> [<value>]
 *
 * Makes <levels> nested directories under <dir>, each named with <name length> letters 'a',
 * through openat(2) and mkdirat(2) so that no path given to a system call is longer than one
 * name, then the file f at the bottom, and sets on f the typed string attribute
 * user.moob.kind = <value> (default "v"); run again on a tree that exists, it walks the same
 * names and replaces the value. Prints one LONGPATH line with the length of the path below <dir>.
 *
 * The scan of a domain build names a record with kasprintf() and no length bound (scan_child()
 * in layer/index.c), so a build records the whole name. A write through the layer named it with
 * dentry_path_raw() into one page (record_dentry_path()), which failed for a name longer than a
 * page and then dropped the recorded name. Fixed in journal 0335 (ix_dentry_path()); result_path()
 * still gets no such name from the dentry cache (one page), and answers from the record when the
 * domain's names are fresh. Use, <dir> a domain directory through the layer with levels 20 and
 * name length 250 (a path of about 5,000 bytes):
 *   1. run it on the lower directory, mount, build with a privileged QUERY2: the file is answered
 *      with a name (cut to MOOB_QUERY_PATH_MAX - 1 bytes in the reply);
 *   2. longpath <dir> 20 250 w through the layer (setfattr(1) cannot name a path over PATH_MAX),
 *      then the same QUERY2 for kind=w: before journal 0335 the result came with no name ("?"),
 *      where a remount and a new build gave the name again; now it is the same line as in 1.
 * The two sources of the same record then disagreed; a name over PATH_MAX cannot be checked by a
 * per-result lookup in either case, so an unprivileged caller is refused it both ways.
 * Exit 0 on success, 2 on an error.
 */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/xattr.h>
#include <unistd.h>

int main(int argc, char **argv)
{
	char name[256], value[64] = "\001v";	/* type byte 1 (string), then the value */
	long levels, len, i;
	int dfd, nfd, fd;

	if (argc != 4 && argc != 5)
		return 2;
	if (argc == 5 && snprintf(value, sizeof(value), "\001%s", argv[4]) >= (int)sizeof(value))
		return 2;
	levels = atol(argv[2]);
	len = atol(argv[3]);
	if (levels < 1 || levels > 60 || len < 1 || len > 255)
		return 2;
	memset(name, 'a', (size_t)len);
	name[len] = '\0';
	dfd = open(argv[1], O_RDONLY | O_DIRECTORY);
	if (dfd < 0)
		return perror(argv[1]), 2;
	for (i = 0; i < levels; i++) {
		if (mkdirat(dfd, name, 0755) && errno != EEXIST)
			return perror("mkdirat"), 2;
		nfd = openat(dfd, name, O_RDONLY | O_DIRECTORY);
		if (nfd < 0)
			return perror("openat"), 2;
		close(dfd);
		dfd = nfd;
	}
	fd = openat(dfd, "f", O_CREAT | O_WRONLY, 0644);
	if (fd < 0)
		return perror("openat f"), 2;
	if (fsetxattr(fd, "user.moob.kind", value, strlen(value), 0))
		return perror("fsetxattr"), 2;
	close(fd);
	close(dfd);
	printf("LONGPATH levels=%ld name_len=%ld path_len=%ld\n", levels, len,
	       levels * (len + 1) + 1);
	return 0;
}
