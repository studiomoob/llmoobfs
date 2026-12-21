#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# moobfs query --scoped (roadmap E14, ADR-0054, spec-query-v2 section 4.7; journal 0362) against
# tests/fake-query2.c, which stands in for the kernel through LD_PRELOAD (Linux, glibc): every
# request carries MOOB_QUERY2_F_SCOPED; a refusal is never answered by an unscoped query (the
# mount-wide QUERY of a mount without domains); a module older than E14 is named as such, told
# by GET_INFO or by the probe, and an EINVAL the terms caused is not; a removed scope; EAGAIN
# retried five times; a value read from the file only beneath the scope, from the result's
# inode. The kernel side is the VM step scopedquery. Usage: sh tests/tools-scoped.sh <build dir>
set -eu
build=$1
fail() { echo "TOOLS_SCOPED_FAIL: $*"; exit 1; }
ASAN_OPTIONS=${ASAN_OPTIONS:-detect_leaks=0}:verify_asan_link_order=0; export ASAN_OPTIONS
shim=$(cd "$build" && pwd)/fake-query2.so
[ -f "$shim" ] || fail "missing $shim (make $build/fake-query2.so)"
tmp=$(mktemp -d "${TMPDIR:-/tmp}/moob-scoped.XXXXXX")
trap 'rm -rf "$tmp"' EXIT
mkdir "$tmp/dom" "$tmp/real"
# q <mode> <moobfs query arguments...>: exit status in rc, output in out, errors in err
q() { m=$1; shift; rc=0; MOOB_FAKE=$m LD_PRELOAD=$shim "$build/moobfs" query "$@" > "$tmp/out" 2> "$tmp/err" || rc=$?; }
show() { echo "exit $rc, output '$(head -c 300 "$tmp/out")', errors '$(head -c 400 "$tmp/err")'"; }
t="kind exists - -"
# shellcheck disable=SC2086
{
q scoped --scoped --ino "$tmp/dom" $t
[ "$rc" -eq 0 ] && [ "$(cat "$tmp/out")" = "$(printf '7\tabc')" ] || fail "scoped answer: $(show)"
q scoped --scoped --json "$tmp/dom" $t
[ "$rc" -eq 0 ] && grep -q '"ioctl": "QUERY2", "complete": true, "count": 1, "scoped": true,' "$tmp/out" || fail "scoped json: $(show)"
# without --scoped the stand-in refuses (ENOTTY, a directory below the domain) and GET_INFO
# says the module serves scoped queries: the hint
q scoped "$tmp/dom" $t
[ "$rc" -eq 69 ] && [ ! -s "$tmp/out" ] && grep -q 'queried with moobfs query --scoped' "$tmp/err" || fail "unscoped hint: $(show)"
# domains off: the unscoped query falls back to the mount-wide QUERY (the control), the scoped
# one must not
q off "$tmp/dom" $t
[ "$rc" -eq 0 ] && [ "$(cat "$tmp/out")" = WIDE ] || fail "off control: $(show)"
q off --scoped "$tmp/dom" $t
[ "$rc" -eq 69 ] && ! grep -q WIDE "$tmp/out" && grep -q 'index or domains are off' "$tmp/err" || fail "off scoped widened: $(show)"
q old-info --scoped "$tmp/dom" $t
[ "$rc" -eq 69 ] && [ ! -s "$tmp/out" ] && grep -q 'older than roadmap E14: GET_INFO has no MOOB_FLAG_QUERY_SCOPED' "$tmp/err" || fail "old module by GET_INFO: $(show)"
q old-probe --scoped "$tmp/dom" $t
[ "$rc" -eq 69 ] && [ ! -s "$tmp/out" ] && grep -q 'older than roadmap E14: it refused MOOB_QUERY2_F_SCOPED as unknown' "$tmp/err" || fail "old module by the probe: $(show)"
q invalid --scoped "$tmp/dom" $t
[ "$rc" -eq 65 ] && grep -q 'refused the query as invalid' "$tmp/err" && ! grep -q older "$tmp/err" || fail "invalid terms: $(show)"
q removed --scoped "$tmp/dom" $t
[ "$rc" -eq 69 ] && grep -q 'was removed' "$tmp/err" || fail "removed: $(show)"
q eagain4 --scoped "$tmp/dom" $t
[ "$rc" -eq 0 ] && [ "$(cat "$tmp/out")" = abc ] || fail "EAGAIN four times: $(show)"
q eagain5 --scoped "$tmp/dom" $t
[ "$rc" -eq 75 ] || fail "EAGAIN five times: $(show)"
q eagain3 "$tmp/dom" $t
[ "$rc" -eq 75 ] || fail "EAGAIN three times, unscoped (three tries): $(show)"
}
# values read from the file (QUERY3 refused by the stand-in): beneath the scope, the result's
# inode only, never through a symbolic link or out of the scope
echo x > "$tmp/dom/abc" && echo y > "$tmp/real/f" && ln -s ../real "$tmp/dom/lnk" || fail setup
"$build/moobfs-attr" set "$tmp/dom/abc" kind string note > /dev/null &&
    "$build/moobfs-attr" set "$tmp/real/f" kind string far > /dev/null || fail "moobfs-attr set (user xattrs on ${TMPDIR:-/tmp}?)"
abc=$(stat -c %i "$tmp/dom/abc"); far=$(stat -c %i "$tmp/real/f")
vq() { p=$1; i=$2; rc=0; MOOB_FAKE=scoped MOOB_FAKE_PATH=$p MOOB_FAKE_INO=$i LD_PRELOAD=$shim "$build/moobfs" query --scoped --values kind "$tmp/dom" kind exists - - > "$tmp/out" 2> "$tmp/err" || rc=$?; }
vq abc "$abc"
[ "$rc" -eq 0 ] && [ "$(cat "$tmp/out")" = "$(printf 'abc\tnote')" ] || fail "value control: $(show)"
vq abc 7
[ "$rc" -eq 0 ] && [ "$(cat "$tmp/out")" = "$(printf 'abc\t')" ] || fail "value of another inode read: $(show)"
vq lnk/f "$far"
[ "$rc" -eq 0 ] && [ "$(cat "$tmp/out")" = "$(printf 'lnk/f\t')" ] || fail "value read through a symbolic link: $(show)"
vq ../real/f "$far"
[ "$rc" -eq 0 ] && [ "$(cat "$tmp/out")" = "$(printf '../real/f\t')" ] || fail "value read out of the scope: $(show)"
echo "TOOLS_SCOPED_PASS: --scoped sets the flag and prints the scoped answer (\"scoped\": true in --json); unscoped below a domain names --scoped; domains off: no mount-wide fallback; an older module told by GET_INFO and by the probe, an invalid query not taken for one; a removed scope; EAGAIN retried four times; a value read only beneath the scope and from the result's inode"
