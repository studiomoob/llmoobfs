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
 *   sandbox_run landlock-query <domain> <read-dir> <attr> <value> <proj> <path>...
 *       Step pathlsm (hypothesis H5, journal 0349). Open <domain> first, then confine this
 *       process with Landlock (READ_FILE and READ_DIR handled, both allowed beneath <read-dir>
 *       only; "-" leaves it unconfined). Then print, per <path>, "open <path> ok|<errno>" (a
 *       directory is also listed), and issue on the descriptor opened before the confinement
 *       QUERY2 (<attr> eq string <value>), QUERY2_BATCH (that request and <proj> exists) and
 *       QUERY3 (QUERY2's request projecting <proj>), printing "q2 <path>", "batch<i> <path>"
 *       and "q3 <path> <value>" per result, or "<ioctl> error <errno>".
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
#include <linux/landlock.h>
#include <linux/seccomp.h>
#include "../include/moobfs_attr.h"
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

#define LQ_LIMIT 64U

static struct moob_query2 lq2;
static struct moob_query2 lqb[2];
static struct moob_query3 lq3;
static struct moob_query_result lres[3][LQ_LIMIT];
static struct moob_query3_result lres3[LQ_LIMIT];
static unsigned char lvals[LQ_LIMIT * MOOB_PROJ_RESULT_MAX / 16];

static int lq_term(struct moob_query_term *t, const char *name, const char *value)
{
	memset(t, 0, sizeof(*t));
	if (strlen(name) > MOOB_QUERY_NAME_MAX || (value && strlen(value) > MOOB_QUERY_VALUE_MAX))
		return -1;
	strcpy(t->name, name);
	if (value) {
		t->op = MOOB_OP_EQ;
		t->type = MOOB_T_STRING;
		t->len = (__u16)strlen(value);
		memcpy(t->value, value, t->len);
	} else {
		t->op = MOOB_OP_EXISTS;
	}
	return 0;
}

static void lq_print(const char *tag, const struct moob_query_result *r, __u32 n, __u32 trunc)
{
	__u32 i;

	for (i = 0; i < n; i++)
		printf("%s %.*s\n", tag, (int)r[i].path_len, r[i].path);
	if (trunc)
		printf("%s truncated\n", tag);
}

static int landlock_query(char **argv, int npaths, char **paths)
{
	struct landlock_ruleset_attr ra = {
		.handled_access_fs = LANDLOCK_ACCESS_FS_READ_FILE | LANDLOCK_ACCESS_FS_READ_DIR,
	};
	struct moob_query2_batch b;
	int fd = open(argv[0], O_RDONLY | O_DIRECTORY | O_CLOEXEC);
	__u32 i;
	int k;

	if (fd < 0) {
		printf("domain %s\n", ename(errno));
		return 1;
	}
	if (strcmp(argv[1], "-")) {
		struct landlock_path_beneath_attr pb = { .allowed_access = ra.handled_access_fs };
		int abi = (int)syscall(SYS_landlock_create_ruleset, NULL, 0,
				       LANDLOCK_CREATE_RULESET_VERSION);
		int rs;

		if (abi < 1) {
			perror("landlock unavailable");
			return 2;
		}
		rs = (int)syscall(SYS_landlock_create_ruleset, &ra, sizeof(ra), 0);
		pb.parent_fd = open(argv[1], O_PATH | O_CLOEXEC);
		if (rs < 0 || pb.parent_fd < 0 ||
		    syscall(SYS_landlock_add_rule, rs, LANDLOCK_RULE_PATH_BENEATH, &pb, 0) ||
		    prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0) || syscall(SYS_landlock_restrict_self, rs, 0)) {
			perror("landlock setup");
			return 2;
		}
		close(pb.parent_fd);
		close(rs);
		fprintf(stderr, "landlock ABI %d: read beneath %s only\n", abi, argv[1]);
	}
	for (k = 0; k < npaths; k++) {
		int pf = open(paths[k], O_RDONLY | O_CLOEXEC);
		char buf[512];
		long r = 0;

		if (pf >= 0) {
			r = syscall(SYS_getdents64, pf, buf, sizeof(buf));
			if (r < 0 && errno == ENOTDIR)
				r = read(pf, buf, 1);
			close(pf);
		}
		printf("open %s %s\n", paths[k], pf < 0 || r < 0 ? ename(errno) : "ok");
	}
	/* lq2 stays the pristine request: each ioctl gets its own copy */
	if (lq_term(&lq2.terms[0], argv[2], argv[3]))
		return 64;
	lq2.version = MOOB_QUERY2_VERSION;
	lq2.nterms = 1;
	lq2.limit = LQ_LIMIT;
	lqb[0] = lq2;
	lqb[0].results = (__u64)(uintptr_t)lres[0];
	if (ioctl(fd, MOOB_IOC_QUERY2, &lqb[0]))
		printf("q2 error %s\n", ename(errno));
	else
		lq_print("q2", lres[0], lqb[0].count, lqb[0].truncated);

	lqb[0] = lq2;
	lqb[0].results = (__u64)(uintptr_t)lres[1];
	lqb[1] = lq2;
	lqb[1].results = (__u64)(uintptr_t)lres[2];
	if (lq_term(&lqb[1].terms[0], argv[4], NULL))
		return 64;
	memset(&b, 0, sizeof(b));
	b.version = MOOB_QUERY2_VERSION;
	b.nqueries = 2;
	b.queries = (__u64)(uintptr_t)lqb;
	if (ioctl(fd, MOOB_IOC_QUERY2_BATCH, &b)) {
		printf("batch error %s\n", ename(errno));
	} else {
		lq_print("batch0", lres[1], lqb[0].count, lqb[0].truncated);
		lq_print("batch1", lres[2], lqb[1].count, lqb[1].truncated);
	}

	lq3.base = lq2;
	lq3.base.version = MOOB_QUERY3_VERSION;
	lq3.base.results = (__u64)(uintptr_t)lres3;
	lq3.values = (__u64)(uintptr_t)lvals;
	lq3.values_size = sizeof(lvals);
	lq3.nproj = 1;
	strcpy(lq3.proj[0], argv[4]);
	if (ioctl(fd, MOOB_IOC_QUERY3, &lq3)) {
		printf("q3 error %s\n", ename(errno));
	} else {
		for (i = 0; i < lq3.base.count; i++) {
			const struct moob_query3_result *r = &lres3[i];
			struct moob_value_head h;

			memcpy(&h, lvals + r->values_off, sizeof(h));
			printf("q3 %.*s ", (int)r->path_len, r->path);
			if (h.type == MOOB_T_STRING)
				printf("%.*s\n", (int)h.len, (const char *)lvals + r->values_off + sizeof(h));
			else
				printf("type=%u\n", h.type);
		}
		if (lq3.base.truncated)
			printf("q3 truncated\n");
	}
	close(fd);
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
	if (argc >= 8 && !strcmp(argv[1], "landlock-query"))
		return landlock_query(argv + 2, argc - 7, argv + 7);
	fprintf(stderr, "usage: sandbox_run seccomp-noquery <command> [args...] | ioctls <dir> | open <file>... |\n"
		"       landlock-query <domain> <read-dir> <attr> <value> <proj> <path>...\n");
	return 64;
}
