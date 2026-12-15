/* SPDX-License-Identifier: GPL-2.0-only */
/*
 * Helpers for the suite step sandboxquery (ADR-0053 option A, journal 0346): what a sandboxed
 * process can learn from a domain through queries, and how a sandbox can refuse them.
 *   sandbox_run seccomp-noquery <command> [args...]
 *       Install a seccomp filter that fails ioctl(2) with EPERM when its command is
 *       MOOB_IOC_QUERY2, MOOB_IOC_QUERY2_BATCH, MOOB_IOC_QUERY3 or MOOB_IOC_QUERY, then exec
 *       the command. The command is compared on its low 32 bits only, because the kernel
 *       truncates it to unsigned int (SYSCALL_DEFINE3(ioctl, ...) in fs/ioctl.c). A system call
 *       from another architecture (x32, a 32-bit personality) kills the process, as a filter
 *       that compares system call numbers must. Sets no_new_privs, so it needs no privilege.
 *   sandbox_run ioctls <dir>
 *       Issue the three query ioctls on an O_RDONLY descriptor of <dir> with a NULL argument,
 *       each also with bit 32 of the command set on a 64-bit build, and print "<name> <errno>"
 *       per call (EFAULT when the layer is reached, EPERM when a filter refuses).
 *   sandbox_run open <file>...
 *       Open each file O_RDONLY, read one byte, print "<file> ok" or "<file> <errno>".
 */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <stddef.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>
#include <sys/ioctl.h>
#include <sys/prctl.h>
#include <sys/syscall.h>
#include <linux/audit.h>
#include <linux/filter.h>
#include <linux/seccomp.h>
#include "../include/moobfs_ioctl.h"

#if defined(__x86_64__)
#define NATIVE_ARCH AUDIT_ARCH_X86_64
#elif defined(__aarch64__)
#define NATIVE_ARCH AUDIT_ARCH_AARCH64
#elif defined(__s390x__)
#define NATIVE_ARCH AUDIT_ARCH_S390X
#elif defined(__riscv) && __riscv_xlen == 64
#define NATIVE_ARCH AUDIT_ARCH_RISCV64
#endif

/* the low 32 bits of args[1] (the ioctl command) */
#if __BYTE_ORDER__ == __ORDER_BIG_ENDIAN__
#define CMD_LOW (offsetof(struct seccomp_data, args[1]) + 4)
#else
#define CMD_LOW offsetof(struct seccomp_data, args[1])
#endif

static const char *ename(int e)
{
	switch (e) {
	case 0: return "0";
	case EPERM: return "EPERM";
	case EACCES: return "EACCES";
	case EFAULT: return "EFAULT";
	case EINVAL: return "EINVAL";
	case ENOTTY: return "ENOTTY";
	case ENOENT: return "ENOENT";
	case EXDEV: return "EXDEV";
	case EISDIR: return "EISDIR";
	default: return "other";
	}
}

static int seccomp_noquery(char **cmd)
{
#ifdef NATIVE_ARCH
	struct sock_filter f[] = {
		BPF_STMT(BPF_LD | BPF_W | BPF_ABS, offsetof(struct seccomp_data, arch)),
		BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, NATIVE_ARCH, 1, 0),
		BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_KILL_PROCESS),
		BPF_STMT(BPF_LD | BPF_W | BPF_ABS, offsetof(struct seccomp_data, nr)),
#ifdef __x86_64__
		BPF_JUMP(BPF_JMP | BPF_JGE | BPF_K, 0x40000000, 0, 1),	/* __X32_SYSCALL_BIT */
		BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_KILL_PROCESS),
#endif
		BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, __NR_ioctl, 0, 6),
		BPF_STMT(BPF_LD | BPF_W | BPF_ABS, CMD_LOW),
		BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, (__u32)MOOB_IOC_QUERY2, 3, 0),
		BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, (__u32)MOOB_IOC_QUERY2_BATCH, 2, 0),
		BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, (__u32)MOOB_IOC_QUERY3, 1, 0),
		BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, (__u32)MOOB_IOC_QUERY, 0, 1),
		BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_ERRNO | (EPERM & SECCOMP_RET_DATA)),
		BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_ALLOW),
	};
	struct sock_fprog prog = { .len = sizeof(f) / sizeof(f[0]), .filter = f };

	if (prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0) || prctl(PR_SET_SECCOMP, SECCOMP_MODE_FILTER, &prog)) {
		perror("seccomp unavailable");
		return 2;
	}
	execvp(cmd[0], cmd);
	perror("exec");
	return 127;
#else
	(void)cmd;
	fprintf(stderr, "seccomp unavailable: no architecture check for this build\n");
	return 2;
#endif
}

static int ioctls(const char *dir)
{
	static const struct { const char *name; unsigned long cmd; } q[] = {
		{ "QUERY2", MOOB_IOC_QUERY2 },
		{ "QUERY2_BATCH", MOOB_IOC_QUERY2_BATCH },
		{ "QUERY3", MOOB_IOC_QUERY3 },
	};
	int fd = open(dir, O_RDONLY | O_DIRECTORY | O_CLOEXEC);
	unsigned int i;

	if (fd < 0) {
		printf("open %s\n", ename(errno));
		return 1;
	}
	for (i = 0; i < sizeof(q) / sizeof(q[0]); i++) {
		long r = syscall(SYS_ioctl, fd, q[i].cmd, NULL);

		printf("%s %s\n", q[i].name, r ? ename(errno) : "0");
		if (sizeof(long) == 8) {
			r = syscall(SYS_ioctl, fd, q[i].cmd | (1UL << 16 << 16), NULL);
			printf("%s+bit32 %s\n", q[i].name, r ? ename(errno) : "0");
		}
	}
	close(fd);
	return 0;
}

static int opens(int n, char **files)
{
	int i;

	for (i = 0; i < n; i++) {
		char c;
		int fd = open(files[i], O_RDONLY | O_CLOEXEC);

		if (fd < 0 || read(fd, &c, 1) < 0)
			printf("%s %s\n", files[i], ename(errno));
		else
			printf("%s ok\n", files[i]);
		if (fd >= 0)
			close(fd);
	}
	return 0;
}

int main(int argc, char **argv)
{
	if (argc >= 3 && !strcmp(argv[1], "seccomp-noquery"))
		return seccomp_noquery(argv + 2);
	if (argc == 3 && !strcmp(argv[1], "ioctls"))
		return ioctls(argv[2]);
	if (argc >= 3 && !strcmp(argv[1], "open"))
		return opens(argc - 2, argv + 2);
	fprintf(stderr, "usage: sandbox_run seccomp-noquery <command> [args...] | ioctls <dir> | open <file>...\n");
	return 64;
}
