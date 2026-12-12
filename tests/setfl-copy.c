// SPDX-License-Identifier: GPL-2.0-only
/*
 * setfl-copy: copy_file_range(2) and FICLONE into a file whose O_APPEND was cleared with F_SETFL.
 * A variant of finding R1 (journal 0149), found by the E5 pilot of journal 0332 and fixed in
 * journal 0334; the regression test of step setflcopy of vm/suite.sh.
 *
 *   setfl-copy <dir>
 *
 * Makes <dir>/setfl-src with 8 bytes, opens <dir>/setfl-dst with O_WRONLY | O_APPEND, clears
 * O_APPEND with F_SETFL and then, with no read or write in between (a read or a write would
 * bring the backing file's flags up to date, moobl_sync_flags()), copies 4 bytes to offset 0
 * with copy_file_range(2) and clones the source with FICLONE. Both calls check the output file
 * for O_APPEND (generic_file_rw_checks(), fs/read_write.c), on the layer's file and again, in
 * the layer's copy_file_range and remap_file_range, on the backing file, whose flags were not
 * synchronized until journal 0334. Run on the lower directory and on the same directory
 * through the layer: on the lower, copy_file_range succeeds and FICLONE succeeds or fails with
 * EOPNOTSUPP (ext4) or EINVAL; through the layer, without the fix, both failed with EBADF.
 *
 * Prints one SETFL_COPY line (errno values, 0 for success). Exits 1 if either call failed with
 * EBADF, 0 otherwise, 2 on a setup error.
 */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <sys/ioctl.h>
#include <linux/fs.h>
#include <unistd.h>

int main(int argc, char **argv)
{
	char src[4096], dst[4096];
	off_t off_in = 0, off_out = 0;
	int in, out, flags, cr_err = 0, cl_err = 0;
	ssize_t n = -1;

	if (argc != 2)
		return 2;
	snprintf(src, sizeof(src), "%s/setfl-src", argv[1]);
	snprintf(dst, sizeof(dst), "%s/setfl-dst", argv[1]);
	in = open(src, O_CREAT | O_EXCL | O_RDWR, 0600);
	if (in < 0 || write(in, "ABCDEFGH", 8) != 8) {
		perror(src);
		return 2;
	}
	out = open(dst, O_CREAT | O_EXCL | O_WRONLY | O_APPEND, 0600);
	if (out < 0) {
		perror(dst);
		return 2;
	}
	flags = fcntl(out, F_GETFL);
	if (flags < 0 || fcntl(out, F_SETFL, flags & ~O_APPEND)) {
		perror("fcntl");
		return 2;
	}
	n = copy_file_range(in, &off_in, out, &off_out, 4, 0);
	if (n < 0)
		cr_err = errno;
	if (ioctl(out, FICLONE, in))
		cl_err = errno;
	printf("SETFL_COPY dir=%s copy_file_range=%d copied=%zd clone=%d\n", argv[1], cr_err, n,
	       cl_err);
	close(out);
	close(in);
	unlink(dst);
	unlink(src);
	return (cr_err == EBADF || cl_err == EBADF) ? 1 : 0;
}
