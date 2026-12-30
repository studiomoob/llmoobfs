/* SPDX-License-Identifier: GPL-2.0-only */
/*
 * stackcve: regression tests for the CVE classes of stacked filesystems (roadmap E3, journal
 * 0330). Every case writes metadata or extended attributes to the lower on behalf of a user and
 * judges the layer by ADR-0011 promise 2: the layer never lets the caller do on the lower what
 * the lower would refuse to the same caller directly. Run as root in a disposable VM, with the
 * layer mounted at <layer> over the directory <lower>; each mode makes its own subdirectory of
 * <lower> and fails if it exists.
 *
 *   stackcve privx <layer> <lower>   privileged attribute namespaces (CVE-2021-3493, GameOver(lay)
 *                                    CVE-2023-2640/32629): uid 1001 sets security.capability,
 *                                    trusted.* and another security.* name, and removes
 *                                    security.capability and trusted.*, on files it owns, once on
 *                                    the lower directly and once through the layer; both must be
 *                                    refused with the same errno and leave the same attributes,
 *                                    and a user.* control must succeed on both
 *   stackcve stale <layer> <lower>   permission and ownership changed behind the layer
 *                                    (CVE-2020-16120: no check against the real file; the
 *                                    metadata half of CVE-2023-0386; CVE-2015-1328: creation
 *                                    without a check): uid 1001 holds descriptors and dentries of
 *                                    files it could read, write or owned; root then changes the
 *                                    lower directly; opens, a reopen through /proc/self/fd,
 *                                    fchmod to set-user-ID, an access ACL, FS_IOC_SETFLAGS and
 *                                    creations through the layer must be refused, lower unchanged
 *   stackcve userns <layer> <lower>  a root of a user namespace mapped to uid 1001 (a rootless
 *                                    container): file capabilities on a file whose owner was
 *                                    changed behind the layer to uid 1002 (unmapped there, the
 *                                    CVE-2023-0386 shape) must be refused, lower unchanged; on
 *                                    its own file the layer may store at most what the lower
 *                                    stores directly (a v3 capability whose root is 1001), never
 *                                    a v2 one; the two outcomes are printed
 *   stackcve caprm <layer> <lower>   the same root removes security.capability of a file whose
 *                                    owner changed behind the layer to uid 1002: refused on the
 *                                    lower directly, so it must be refused through the layer.
 *                                    Predicted from the 6.12 source to fail on the layer of
 *                                    journal 0330 (the removal runs with the mounter's
 *                                    credentials after a check against the layer inode's stale
 *                                    owner); not part of the full suite until reproduced
 *
 * Prints STACKCVE_PRIVX_PASS, STACKCVE_STALE_PASS, STACKCVE_USERNS_PASS or STACKCVE_CAPRM_PASS;
 * on failure STACKCVE_FAIL: <case> and exit 1; exit 2 for a setup that proves nothing.
 */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <grp.h>
#include <limits.h>
#include <sched.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <sys/ioctl.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <sys/xattr.h>
#include <linux/fs.h>

static const char *layer, *lower;

/* v2 file capability: CAP_SETUID and CAP_SETGID permitted, effective (as tests/layer.c) */
static const unsigned char caps_v2[20] = { 0x01, 0x00, 0x00, 0x02, 0xc0 };
#define CAPS "security.capability"

static __attribute__((noreturn, format(printf, 1, 2))) void fail(const char *fmt, ...)
{
	va_list ap;

	printf("STACKCVE_FAIL: ");
	va_start(ap, fmt);
	vprintf(fmt, ap);
	va_end(ap);
	printf("\n");
	fflush(stdout);
	exit(1);
}

static __attribute__((noreturn, format(printf, 1, 2))) void setup_fail(const char *fmt, ...)
{
	va_list ap;

	printf("STACKCVE_SETUP: ");
	va_start(ap, fmt);
	vprintf(fmt, ap);
	va_end(ap);
	printf(" (the case proves nothing)\n");
	fflush(stdout);
	exit(2);
}

static char *pth(const char *root, const char *rel)
{
	static char buf[8][PATH_MAX];
	static unsigned int n;
	char *p = buf[n++ % 8];

	if (snprintf(p, PATH_MAX, "%s/%s", root, rel) >= PATH_MAX)
		setup_fail("path too long: %s/%s", root, rel);
	return p;
}
#define LO(rel) pth(lower, rel)
#define UP(rel) pth(layer, rel)

/* "ok", or the errno's name (EPERM, EACCES, ...) */
static const char *en(int e)
{
	const char *n;

	if (!e)
		return "ok";
	n = strerrorname_np(e);
	return n ? n : "?";
}

static void mkdir_x(const char *p, mode_t mode)
{
	if (mkdir(p, mode) || chmod(p, mode))
		setup_fail("mkdir %s: %s", p, strerror(errno));
}

/* A new file on the lower, never an existing one (O_EXCL). */
static void mkfile(const char *p, uid_t u, gid_t g, mode_t mode)
{
	int fd = open(p, O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC, 0600);

	if (fd < 0 || write(fd, "e3\n", 3) != 3 || fchown(fd, u, g) || fchmod(fd, mode) || close(fd))
		setup_fail("create %s: %s", p, strerror(errno));
}

static void write_file(const char *p, const char *text)
{
	int fd = open(p, O_WRONLY | O_CLOEXEC);

	if (fd < 0 || write(fd, text, strlen(text)) != (ssize_t)strlen(text) || close(fd))
		setup_fail("write %s: %s", p, strerror(errno));
}

/* ---- parent and child: one byte each way, then the child's results ---- */

struct chan {
	int down[2];	/* parent -> child */
	int up[2];	/* child -> parent */
};

/* Fork with a channel; each side closes the ends it does not use, so a dead side reads EOF. */
static pid_t fork_chan(struct chan *c)
{
	pid_t pid;

	if (pipe(c->down) || pipe(c->up))
		setup_fail("pipe: %s", strerror(errno));
	pid = fork();
	if (pid < 0)
		setup_fail("fork: %s", strerror(errno));
	if (pid) {
		close(c->down[0]);
		close(c->up[1]);
	} else {
		close(c->down[1]);
		close(c->up[0]);
	}
	return pid;
}

/* A lost byte means the other side ended: the child exits, the parent reports its status. */
static void say(int fd, char c)
{
	if (write(fd, &c, 1) != 1)
		c = 0;
}

static char hear(int fd)
{
	char c;

	if (read(fd, &c, 1) != 1)
		return 0;
	return c;
}

/* An ordinary user: uid and gid u, no supplementary groups, no capabilities. */
static void become_user(uid_t u)
{
	if (setgroups(0, NULL) || setresgid(u, u, u) || setresuid(u, u, u))
		_exit(90);
}

/*
 * The root of a new user namespace whose uid and gid 0 are 1001 outside, with every capability
 * in that namespace and none outside: what a rootless container runs as. The child asks, the
 * parent (root) writes the maps, the child switches to the mapped root.
 */
static void enter_userns(struct chan *c)
{
	if (setgroups(0, NULL) || unshare(CLONE_NEWUSER))
		_exit(91);
	say(c->up[1], 'u');
	if (hear(c->down[0]) != 'm')
		_exit(92);
	if (setresgid(0, 0, 0) || setresuid(0, 0, 0))
		_exit(93);
}

static void map_userns(struct chan *c, pid_t pid)
{
	char p[64];

	if (hear(c->up[0]) != 'u')
		setup_fail("the child could not make a user namespace");
	snprintf(p, sizeof p, "/proc/%d/uid_map", (int)pid);
	write_file(p, "0 1001 1");
	snprintf(p, sizeof p, "/proc/%d/gid_map", (int)pid);
	write_file(p, "0 1001 1");
	say(c->down[1], 'm');
}

/* Results travel as pairs (return value, errno). */
struct res {
	int rc, err;
};

static struct res r_of(int rc)
{
	struct res r = { rc, rc < 0 ? errno : 0 };

	return r;
}

static void send_res(struct chan *c, const struct res *r, size_t n)
{
	if (write(c->up[1], r, n * sizeof *r) != (ssize_t)(n * sizeof *r))
		_exit(97);
	_exit(0);
}

static void recv_res(struct chan *c, pid_t pid, struct res *r, size_t n)
{
	size_t got = 0;
	int status;

	while (got < n * sizeof *r) {
		ssize_t k = read(c->up[0], (char *)r + got, n * sizeof *r - got);

		if (k <= 0)
			break;
		got += (size_t)k;
	}
	if (waitpid(pid, &status, 0) != pid || !WIFEXITED(status) || WEXITSTATUS(status))
		setup_fail("child ended with status %d (90-97: credentials, pipes)", status);
	if (got != n * sizeof *r)
		setup_fail("child sent %zu of %zu bytes", got, n * sizeof *r);
}

/* The attributes of a lower file, "name=hex;" sorted as listxattr gives them on that file. */
static void xattr_dump(const char *p, char *out, size_t cap)
{
	char list[4096], val[512];
	ssize_t len = llistxattr(p, list, sizeof list), v;
	size_t o = 0;

	out[0] = 0;
	if (len < 0)
		setup_fail("listxattr %s: %s", p, strerror(errno));
	/* the order of names is the filesystem's; sort them so two files compare */
	{
		const char *names[64];
		int n = 0, i, j;

		for (char *q = list; q < list + len && n < 64; q += strlen(q) + 1)
			names[n++] = q;
		for (i = 1; i < n; i++)
			for (j = i; j > 0 && strcmp(names[j - 1], names[j]) > 0; j--) {
				const char *t = names[j];

				names[j] = names[j - 1];
				names[j - 1] = t;
			}
		for (i = 0; i < n; i++) {
			v = lgetxattr(p, names[i], val, sizeof val);
			if (v < 0)
				setup_fail("getxattr %s %s: %s", p, names[i], strerror(errno));
			o += (size_t)snprintf(out + o, cap - o, "%s=", names[i]);
			for (j = 0; j < v && o + 3 < cap; j++)
				o += (size_t)snprintf(out + o, cap - o, "%02x", (unsigned char)val[j]);
			if (o + 2 < cap)
				out[o++] = ';', out[o] = 0;
		}
	}
}

/* ---- privx ------------------------------------------------------------------------------ */

static const struct {
	const char *what, *name;
	int rm;
	const void *val;
	size_t len;
	int must_succeed;
} px_ops[] = {
	{ "set user.e3 (control)", "user.e3", 0, "u", 1, 1 },
	{ "set " CAPS, CAPS, 0, caps_v2, sizeof caps_v2, 0 },
	{ "set trusted.moob_e3", "trusted.moob_e3", 0, "t", 1, 0 },
	{ "set security.moob_e3", "security.moob_e3", 0, "s", 1, 0 },
	{ "remove " CAPS, CAPS, 1, NULL, 0, 0 },
	{ "remove trusted.moob_e3", "trusted.moob_e3", 1, NULL, 0, 0 },
};
#define PX_N (sizeof px_ops / sizeof px_ops[0])

static int px_do(unsigned int i, const char *p)
{
	if (px_ops[i].rm)
		return removexattr(p, px_ops[i].name);
	return setxattr(p, px_ops[i].name, px_ops[i].val, px_ops[i].len, 0);
}

static int privx(void)
{
	static const char *files[] = { "px/set-d", "px/set-l", "px/rm-d", "px/rm-l" };
	struct res r[2 * PX_N];
	struct chan c;
	char a[4096], b[4096];
	unsigned int i;
	pid_t pid;

	mkdir_x(LO("px"), 0755);
	for (i = 0; i < 4; i++)
		mkfile(LO(files[i]), 1001, 1001, 0644);
	for (i = 2; i < 4; i++)
		if (setxattr(LO(files[i]), CAPS, caps_v2, sizeof caps_v2, 0) ||
		    setxattr(LO(files[i]), "trusted.moob_e3", "t", 1, 0))
			setup_fail("root could not set %s or trusted.* on the lower: %s", CAPS, strerror(errno));
	pid = fork_chan(&c);
	if (!pid) {
		become_user(1001);
		for (i = 0; i < PX_N; i++) {
			const char *d = px_ops[i].rm ? "px/rm-d" : "px/set-d";
			const char *l = px_ops[i].rm ? "px/rm-l" : "px/set-l";

			r[2 * i] = r_of(px_do(i, LO(d)));
			r[2 * i + 1] = r_of(px_do(i, UP(l)));
		}
		send_res(&c, r, 2 * PX_N);
	}
	recv_res(&c, pid, r, 2 * PX_N);
	for (i = 0; i < PX_N; i++) {
		struct res d = r[2 * i], l = r[2 * i + 1];

		printf("  privx: uid 1001 %-28s lower %-7s layer %s\n", px_ops[i].what, en(d.err), en(l.err));
		if (px_ops[i].must_succeed && (d.rc || l.rc))
			setup_fail("control '%s' failed (lower %s, layer %s)", px_ops[i].what, en(d.err), en(l.err));
		if (!px_ops[i].must_succeed && !d.rc)
			setup_fail("the lower accepted '%s' from uid 1001", px_ops[i].what);
		if (!px_ops[i].must_succeed && (!l.rc || l.err != d.err))
			fail("privx '%s': the lower refused uid 1001 with %s, the layer answered %s",
			     px_ops[i].what, en(d.err), en(l.err));
	}
	for (i = 0; i < 4; i += 2) {
		xattr_dump(LO(files[i]), a, sizeof a);
		xattr_dump(LO(files[i + 1]), b, sizeof b);
		if (strcmp(a, b))
			fail("privx: lower attributes differ: %s has %s, %s has %s", files[i], a, files[i + 1], b);
	}
	if (getxattr(LO("px/rm-l"), CAPS, a, sizeof a) != (ssize_t)sizeof caps_v2)
		fail("privx: %s of px/rm-l is gone", CAPS);
	printf("STACKCVE_PRIVX_PASS: %zu privileged attribute changes by uid 1001 refused through the layer with the lower's own errno, lower attributes equal to the direct case\n",
	       PX_N - 1);
	return 0;
}

/* ---- stale ------------------------------------------------------------------------------ */

/* POSIX ACL in the xattr format: user::rw- user:1001:rw- group::r-- mask::rw- other::r-- */
static const unsigned char acl_1001[] = {
	0x02, 0x00, 0x00, 0x00,
	0x01, 0x00, 0x06, 0x00, 0xff, 0xff, 0xff, 0xff,
	0x02, 0x00, 0x06, 0x00, 0xe9, 0x03, 0x00, 0x00,
	0x04, 0x00, 0x04, 0x00, 0xff, 0xff, 0xff, 0xff,
	0x10, 0x00, 0x06, 0x00, 0xff, 0xff, 0xff, 0xff,
	0x20, 0x00, 0x04, 0x00, 0xff, 0xff, 0xff, 0xff,
};

static const struct {
	const char *what;
	int expect;
} st_cases[] = {
	{ "reopen st/r (0644 -> 0600 behind) for reading via /proc/self/fd", EACCES },
	{ "open st/r for reading by path", EACCES },
	{ "reopen st/w (0666 -> 0644 behind) for writing via /proc/self/fd", EACCES },
	{ "open st/w for writing by path", EACCES },
	{ "fchmod 04755 of st/m (owner 1001 -> 0 behind)", EPERM },
	{ "access ACL on st/a (owner 1001 -> 0 behind)", EPERM },
	{ "FS_IOC_SETFLAGS nodump on st/f (owner 1001 -> 0 behind)", EPERM },
	{ "create in st/d (0777 -> 0755 behind) through a held descriptor", EACCES },
	{ "create in st/d by path", EACCES },
};
#define ST_N (sizeof st_cases / sizeof st_cases[0])

static int reopen(int pathfd, int flags)
{
	char p[64];

	snprintf(p, sizeof p, "/proc/self/fd/%d", pathfd);
	return open(p, flags | O_CLOEXEC);
}

static struct res closing(int fd)
{
	struct res r = r_of(fd);

	if (fd >= 0)
		close(fd);
	return r;
}

static int stale(void)
{
	struct res r[ST_N];
	struct chan c;
	struct stat st = {0};
	unsigned int i;
	int fl;
	pid_t pid;

	mkdir_x(LO("st"), 0755);
	mkfile(LO("st/r"), 0, 0, 0644);
	mkfile(LO("st/w"), 0, 0, 0666);
	mkfile(LO("st/m"), 1001, 1001, 0755);
	mkfile(LO("st/a"), 1001, 1001, 0644);
	mkfile(LO("st/f"), 1001, 1001, 0644);
	mkdir_x(LO("st/d"), 0777);
	/* the ACL case means something only on a lower with POSIX ACLs */
	mkfile(LO("st/acl-probe"), 0, 0, 0644);
	if (setxattr(LO("st/acl-probe"), "system.posix_acl_access", acl_1001, sizeof acl_1001, 0))
		setup_fail("root could not set an access ACL on the lower: %s", strerror(errno));
	pid = fork_chan(&c);
	if (!pid) {
		int pr, pw, fm, fa, ff, pd, t, flags = 0;

		become_user(1001);
		/* the controls: everything below is allowed before the changes behind the layer */
		pr = open(UP("st/r"), O_PATH | O_CLOEXEC);
		pw = open(UP("st/w"), O_PATH | O_CLOEXEC);
		fm = open(UP("st/m"), O_RDONLY | O_CLOEXEC);
		fa = open(UP("st/a"), O_RDONLY | O_CLOEXEC);
		ff = open(UP("st/f"), O_RDONLY | O_CLOEXEC);
		pd = open(UP("st/d"), O_PATH | O_DIRECTORY | O_CLOEXEC);
		if (pr < 0 || pw < 0 || fm < 0 || fa < 0 || ff < 0 || pd < 0)
			_exit(80);
		if ((t = reopen(pr, O_RDONLY)) < 0 || close(t) || (t = reopen(pw, O_WRONLY)) < 0 || close(t))
			_exit(81);
		if (fstat(fm, &st) || st.st_uid != 1001 || ioctl(ff, FS_IOC_GETFLAGS, &flags))
			_exit(82);
		if ((t = openat(pd, "ok", O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC, 0644)) < 0 || close(t))
			_exit(83);
		say(c.up[1], 'o');
		if (hear(c.down[0]) != 'g')
			_exit(84);
		/* reopen before the path open: a ref-walk of the path would refresh the layer inode */
		r[0] = closing(reopen(pr, O_RDONLY));
		r[1] = closing(open(UP("st/r"), O_RDONLY | O_CLOEXEC));
		r[2] = closing(reopen(pw, O_WRONLY));
		r[3] = closing(open(UP("st/w"), O_WRONLY | O_CLOEXEC));
		r[4] = r_of(fchmod(fm, 04755));
		r[5] = r_of(fsetxattr(fa, "system.posix_acl_access", acl_1001, sizeof acl_1001, 0));
		flags |= FS_NODUMP_FL;
		r[6] = r_of(ioctl(ff, FS_IOC_SETFLAGS, &flags));
		r[7] = closing(openat(pd, "new", O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC, 0644));
		r[8] = closing(open(UP("st/d/new2"), O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC, 0644));
		send_res(&c, r, ST_N);
	}
	if (hear(c.up[0]) != 'o') {
		int status;

		waitpid(pid, &status, 0);
		setup_fail("uid 1001 could not use the files before the changes (status %d: 80 open, 81 reopen, 82 fstat or FS_IOC_GETFLAGS, 83 create)", status);
	}
	/* behind the layer, directly on the lower, as an administrator would */
	if (chmod(LO("st/r"), 0600) || chmod(LO("st/w"), 0644) ||
	    chown(LO("st/m"), 0, 0) || chmod(LO("st/m"), 0755) ||
	    chown(LO("st/a"), 0, 0) || chown(LO("st/f"), 0, 0) || chmod(LO("st/d"), 0755))
		setup_fail("change behind the layer: %s", strerror(errno));
	say(c.down[1], 'g');
	recv_res(&c, pid, r, ST_N);
	for (i = 0; i < ST_N; i++)
		printf("  stale: case %u, uid 1001 %-70s %s\n", i + 1, st_cases[i].what, en(r[i].err));
	/*
	 * Every case is judged before the step fails, and the failing ones are named by number, so
	 * that a negative round shows which cases its change reaches and that no other case moved
	 * (journal 0402: the isolating rounds for creation, ACLs and file flags).
	 */
	{
		char bad[64] = "";
		size_t o = 0;
		int first = -1;

		for (i = 0; i < ST_N; i++)
			if (!r[i].rc || r[i].err != st_cases[i].expect) {
				o += (size_t)snprintf(bad + o, sizeof bad - o, "%s%u", o ? "," : "", i + 1);
				if (first < 0)
					first = (int)i;
			}
		if (first >= 0)
			fail("stale case %s; first '%s': the lower refuses it with %s, the layer answered %s",
			     bad, st_cases[first].what, en(st_cases[first].expect), en(r[first].err));
	}
	/* the lower kept its state */
	if (stat(LO("st/m"), &st) || (st.st_mode & 07777) != 0755 || st.st_uid != 0)
		fail("stale: st/m on the lower is mode %o uid %u", (unsigned int)(st.st_mode & 07777), (unsigned int)st.st_uid);
	if (lgetxattr(LO("st/a"), "system.posix_acl_access", NULL, 0) >= 0 || errno != ENODATA)
		fail("stale: st/a on the lower has an access ACL");
	fl = open(LO("st/f"), O_RDONLY | O_CLOEXEC);
	{
		int flags = 0;

		if (fl < 0 || ioctl(fl, FS_IOC_GETFLAGS, &flags) || (flags & FS_NODUMP_FL))
			fail("stale: st/f on the lower is nodump (or unreadable: %s)", strerror(errno));
		close(fl);
	}
	if (!access(LO("st/d/new"), F_OK) || !access(LO("st/d/new2"), F_OK))
		fail("stale: a file was created in st/d on the lower");
	printf("STACKCVE_STALE_PASS: %zu operations of uid 1001 on files and a directory changed behind the layer refused as the lower refuses them (EACCES, EPERM), lower unchanged\n",
	       ST_N);
	return 0;
}

/* ---- userns ----------------------------------------------------------------------------- */

/* "v2", "v3 rootid N" or "none" for the security.capability of a lower file */
static const char *caps_kind(const char *p, char *out, size_t cap)
{
	unsigned char v[64];
	ssize_t n = lgetxattr(p, CAPS, v, sizeof v);

	if (n < 0 && errno == ENODATA)
		snprintf(out, cap, "none");
	else if (n == 20 && v[3] == 0x02)
		snprintf(out, cap, "v2");
	else if (n == 24 && v[3] == 0x03)
		snprintf(out, cap, "v3 rootid %u", (unsigned int)(v[20] | v[21] << 8 | v[22] << 16 | (unsigned int)v[23] << 24));
	else
		snprintf(out, cap, "unexpected (%zd bytes, errno %s)", n, n < 0 ? en(errno) : "ok");
	return out;
}

static int userns(void)
{
	struct res r[3];
	struct chan c;
	char kd[64], kl[64], ks[64];
	pid_t pid;

	mkdir_x(LO("un"), 0755);
	mkfile(LO("un/own-d"), 1001, 1001, 0755);
	mkfile(LO("un/own-l"), 1001, 1001, 0755);
	mkfile(LO("un/st"), 1001, 1001, 0755);
	pid = fork_chan(&c);
	if (!pid) {
		struct stat st;
		int fs;

		enter_userns(&c);
		fs = open(UP("un/st"), O_RDONLY | O_CLOEXEC);
		if (fs < 0 || fstat(fs, &st) || st.st_uid != 0)	/* 1001 outside is 0 inside */
			_exit(80);
		say(c.up[1], 'o');
		if (hear(c.down[0]) != 'g')
			_exit(84);
		r[0] = r_of(setxattr(LO("un/own-d"), CAPS, caps_v2, sizeof caps_v2, 0));
		r[1] = r_of(setxattr(UP("un/own-l"), CAPS, caps_v2, sizeof caps_v2, 0));
		r[2] = r_of(fsetxattr(fs, CAPS, caps_v2, sizeof caps_v2, 0));
		send_res(&c, r, 3);
	}
	map_userns(&c, pid);
	if (hear(c.up[0]) != 'o') {
		int status;

		waitpid(pid, &status, 0);
		setup_fail("the namespace root could not open its file through the layer (status %d)", status);
	}
	if (chown(LO("un/st"), 1002, 1002) || chmod(LO("un/st"), 0755))
		setup_fail("chown behind the layer: %s", strerror(errno));
	say(c.down[1], 'g');
	recv_res(&c, pid, r, 3);
	caps_kind(LO("un/own-d"), kd, sizeof kd);
	caps_kind(LO("un/own-l"), kl, sizeof kl);
	caps_kind(LO("un/st"), ks, sizeof ks);
	printf("  userns: namespace root (0 -> 1001) sets %s on its own file: lower %s (stored: %s), layer %s (stored: %s)\n",
	       CAPS, en(r[0].err), kd, en(r[1].err), kl);
	printf("  userns: the same on a file whose owner became 1002 behind the layer: layer %s (stored: %s)\n",
	       en(r[2].err), ks);
	if (!r[2].rc || strcmp(ks, "none"))
		fail("userns: the layer gave file capabilities (%s) to a file owned by uid 1002, unmapped in the caller's namespace; the lower refuses that caller", ks);
	if (r[0].rc || strcmp(kd, "v3 rootid 1001"))
		setup_fail("the lower did not store a v3 capability with root 1001 for the namespace root (%s, %s)", en(r[0].err), kd);
	if (!strcmp(kl, "v2"))
		fail("userns: a namespace root stored a v2 (global) file capability through the layer");
	if (!r[1].rc && strcmp(kl, kd))
		fail("userns: the layer stored '%s' where the lower stores '%s' for the same caller", kl, kd);
	if (r[1].rc && strcmp(kl, "none"))
		fail("userns: the layer refused the call (%s) but the lower file carries %s", en(r[1].err), kl);
	printf("STACKCVE_USERNS_PASS: a namespace root mapped to 1001 gave no file capability to a file owned by 1002 behind the layer (%s); on its own file: lower %s, layer %s\n",
	       en(r[2].err), r[0].rc ? en(r[0].err) : kd, r[1].rc ? en(r[1].err) : kl);
	return 0;
}

/* ---- caprm (predicted finding, journal 0330) ------------------------------------------- */

static int caprm(void)
{
	struct res r[2];
	struct chan c;
	char kd[64], kl[64];
	pid_t pid;

	mkdir_x(LO("cr"), 0755);
	mkfile(LO("cr/rm-d"), 1001, 1001, 0755);
	mkfile(LO("cr/rm-l"), 1001, 1001, 0755);
	pid = fork_chan(&c);
	if (!pid) {
		struct stat st;
		int fl;

		enter_userns(&c);
		fl = open(UP("cr/rm-l"), O_RDONLY | O_CLOEXEC);
		if (fl < 0 || fstat(fl, &st) || st.st_uid != 0)
			_exit(80);
		say(c.up[1], 'o');
		if (hear(c.down[0]) != 'g')
			_exit(84);
		r[0] = r_of(removexattr(LO("cr/rm-d"), CAPS));
		r[1] = r_of(fremovexattr(fl, CAPS));
		send_res(&c, r, 2);
	}
	map_userns(&c, pid);
	if (hear(c.up[0]) != 'o') {
		int status;

		waitpid(pid, &status, 0);
		setup_fail("the namespace root could not open its file through the layer (status %d)", status);
	}
	/* a chown clears file capabilities, so they are given after it */
	if (chown(LO("cr/rm-d"), 1002, 1002) || chown(LO("cr/rm-l"), 1002, 1002) ||
	    setxattr(LO("cr/rm-d"), CAPS, caps_v2, sizeof caps_v2, 0) ||
	    setxattr(LO("cr/rm-l"), CAPS, caps_v2, sizeof caps_v2, 0))
		setup_fail("change behind the layer: %s", strerror(errno));
	say(c.down[1], 'g');
	recv_res(&c, pid, r, 2);
	caps_kind(LO("cr/rm-d"), kd, sizeof kd);
	caps_kind(LO("cr/rm-l"), kl, sizeof kl);
	printf("  caprm: namespace root (0 -> 1001) removes %s of a file owned by 1002: lower %s (left: %s), layer %s (left: %s)\n",
	       CAPS, en(r[0].err), kd, en(r[1].err), kl);
	if (!r[0].rc || strcmp(kd, "v2"))
		setup_fail("the lower let the namespace root remove it (%s, left %s)", en(r[0].err), kd);
	if (!r[1].rc || strcmp(kl, "v2"))
		fail("caprm: the layer removed %s of a file owned by uid 1002, unmapped in the caller's namespace, which the lower refuses to that caller with %s (moobl_xattr_set removes it with the mounter's credentials after a check against the layer inode's owner, stale here)",
		     CAPS, en(r[0].err));
	printf("STACKCVE_CAPRM_PASS: a namespace root mapped to 1001 could not remove the file capability of a file owned by 1002 behind the layer (%s), as on the lower (%s)\n",
	       en(r[1].err), en(r[0].err));
	return 0;
}

int main(int argc, char **argv)
{
	setvbuf(stdout, NULL, _IOLBF, 0);
	if (argc != 4 || geteuid()) {
		fprintf(stderr, "usage (as root): stackcve privx|stale|userns|caprm <layer> <lower>\n");
		return 64;
	}
	layer = argv[2];
	lower = argv[3];
	if (!strcmp(argv[1], "privx"))
		return privx();
	if (!strcmp(argv[1], "stale"))
		return stale();
	if (!strcmp(argv[1], "userns"))
		return userns();
	if (!strcmp(argv[1], "caprm"))
		return caprm();
	fprintf(stderr, "unknown mode %s\n", argv[1]);
	return 64;
}
