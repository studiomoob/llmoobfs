// SPDX-License-Identifier: GPL-2.0-only
/*
 * e5-private: helper for the E5 candidates P1 and P2 (journal 0332 counts them; journal 0334
 * describes them and their fixes). Kept off the public branches until the coordinated
 * disclosure of journal 0334, and published with it; the name is kept from that time.
 *
 *   e5-private hold <ready file>     creates <ready file>, then sleeps until killed; run from a
 *                                    copy of this binary on the lower, so that the lower inode
 *                                    is denied writes while it runs (exec)
 *   e5-private truncate <path>       truncate(2) to 0; prints "truncate=<errno>"
 *   e5-private otrunc <path>         open(O_RDONLY | O_TRUNC); prints "otrunc=<errno>"
 *   e5-private setappend <path> 0|1  clears or sets FS_APPEND_FL with FS_IOC_SETFLAGS
 *   e5-private setimmutable <path> 0|1
 *                                    clears or sets FS_IMMUTABLE_FL with FS_IOC_SETFLAGS
 *   e5-private wopen <path>          open(O_WRONLY); prints "wopen=<errno>"
 *   e5-private appendcheck <path>    open(O_WRONLY) without O_APPEND, then open(O_RDWR |
 *                                    O_APPEND) and mmap(PROT_WRITE, MAP_SHARED) of one page;
 *                                    prints "appendcheck wronly=<errno> mmap=<errno>"
 *   e5-private appendio <path>       on one open(O_RDWR | O_APPEND) of a file of 4096 zero
 *                                    bytes: a Linux AIO write of one byte at offset 0 with
 *                                    aio_rw_flags = RWF_NOAPPEND (raw io_submit), then
 *                                    pwritev2(RWF_NOAPPEND) of one byte at offset 0, then
 *                                    ftruncate to 0; prints "appendio aio=<errno> sync=<errno>
 *                                    ftruncate=<errno> intact=<1 if the file still holds
 *                                    exactly 4096 zero bytes, else 0>"
 *
 * Errnos are 0 on success. Exit 0 when the operation ran (whatever its errno), 2 on a usage or
 * setup error (setappend or setimmutable failing, appendcheck or appendio unable to open with
 * O_APPEND, the AIO context or its completion failing). appendio reads the file back through
 * the same descriptor and never stats it: a stat through the layer would refresh the layer
 * inode's flags and hide what the test looks for.
 */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <linux/aio_abi.h>
#include <linux/fs.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/syscall.h>
#include <sys/uio.h>
#include <unistd.h>

/* Linux 6.9's uapi; older headers (the CI's Ubuntu 24.04 has 6.8) lack it */
#ifndef RWF_NOAPPEND
#define RWF_NOAPPEND ((__kernel_rwf_t)0x00000020)
#endif

static int hold(const char *ready)
{
	int fd = open(ready, O_CREAT | O_WRONLY | O_TRUNC, 0644);

	if (fd < 0)
		return perror(ready), 2;
	close(fd);
	for (;;)
		pause();
}

static int setflag(const char *path, int flag, int on)
{
	int fd = open(path, O_RDONLY | O_NONBLOCK), flags;

	if (fd < 0)
		return perror(path), 2;
	if (ioctl(fd, FS_IOC_GETFLAGS, &flags))
		return perror("FS_IOC_GETFLAGS"), 2;
	flags = on ? (flags | flag) : (flags & ~flag);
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

/* errno of a one-byte Linux AIO write at offset 0 with RWF_NOAPPEND; -1 on a setup error */
static int aio_noappend(int fd)
{
	aio_context_t ctx = 0;
	struct iocb cb, *cbs[1] = { &cb };
	struct io_event ev;
	char c = 'Y';
	int err = 0;

	if (syscall(SYS_io_setup, 1, &ctx))
		return perror("io_setup"), -1;
	memset(&cb, 0, sizeof(cb));
	cb.aio_fildes = fd;
	cb.aio_lio_opcode = IOCB_CMD_PWRITE;
	cb.aio_buf = (unsigned long)&c;
	cb.aio_nbytes = 1;
	cb.aio_offset = 0;
	cb.aio_rw_flags = RWF_NOAPPEND;
	/* refused at submission (kiocb_set_rw_flags()) or at completion (the event's res) */
	if (syscall(SYS_io_submit, ctx, 1, cbs) != 1) {
		err = errno;
	} else if (syscall(SYS_io_getevents, ctx, 1, 1, &ev, NULL) != 1) {
		perror("io_getevents");
		err = -1;
	} else if (ev.res < 0) {
		err = -ev.res;
	}
	syscall(SYS_io_destroy, ctx);
	return err;
}

static int appendio(const char *path)
{
	char c = 'X', buf[4097];
	struct iovec iov = { .iov_base = &c, .iov_len = 1 };
	int fd, aio, sync, trunc, intact = 1;
	ssize_t n, i;

	fd = open(path, O_RDWR | O_APPEND);
	if (fd < 0)
		return perror("open O_RDWR|O_APPEND"), 2;
	aio = aio_noappend(fd);
	if (aio < 0)
		return 2;
	sync = pwritev2(fd, &iov, 1, 0, RWF_NOAPPEND) < 0 ? errno : 0;
	trunc = ftruncate(fd, 0) ? errno : 0;
	n = pread(fd, buf, sizeof(buf), 0);
	if (n != 4096)
		intact = 0;
	for (i = 0; intact && i < n; i++)
		if (buf[i])
			intact = 0;
	close(fd);
	printf("appendio aio=%d sync=%d ftruncate=%d intact=%d\n", aio, sync, trunc, intact);
	return 0;
}

int main(int argc, char **argv)
{
	int fd;

	if (argc == 3 && !strcmp(argv[1], "hold"))
		return hold(argv[2]);
	if (argc == 3 && !strcmp(argv[1], "truncate")) {
		printf("truncate=%d\n", truncate(argv[2], 0) ? errno : 0);
		return 0;
	}
	if (argc == 3 && !strcmp(argv[1], "otrunc")) {
		fd = open(argv[2], O_RDONLY | O_TRUNC);
		printf("otrunc=%d\n", fd < 0 ? errno : 0);
		if (fd >= 0)
			close(fd);
		return 0;
	}
	if (argc == 3 && !strcmp(argv[1], "wopen")) {
		fd = open(argv[2], O_WRONLY);
		printf("wopen=%d\n", fd < 0 ? errno : 0);
		if (fd >= 0)
			close(fd);
		return 0;
	}
	if (argc == 4 && !strcmp(argv[1], "setappend"))
		return setflag(argv[2], FS_APPEND_FL, atoi(argv[3]));
	if (argc == 4 && !strcmp(argv[1], "setimmutable"))
		return setflag(argv[2], FS_IMMUTABLE_FL, atoi(argv[3]));
	if (argc == 3 && !strcmp(argv[1], "appendcheck"))
		return appendcheck(argv[2]);
	if (argc == 3 && !strcmp(argv[1], "appendio"))
		return appendio(argv[2]);
	fputs("usage: e5-private hold <file> | truncate <path> | otrunc <path> | wopen <path> | "
	      "setappend <path> 0|1 | setimmutable <path> 0|1 | appendcheck <path> | "
	      "appendio <path>\n", stderr);
	return 2;
}
