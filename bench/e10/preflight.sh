#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# E10 preflight (docs/e10-fuse-comparison-plan.md §6): which FUSE contenders this host can run,
# and why not. Reads only; changes nothing. One "E10_PREFLIGHT key=value" line per fact, then one
# "E10_CONTENDER name=yes|no reason=..." line per contender.
#
#   sh bench/e10/preflight.sh [BUILD_DIR]      (BUILD_DIR of bench/e10/build.sh, default build/e10)
set -u
here=$(cd "$(dirname "$0")/../.." && pwd)
bin=${1:-$here/build/e10}
say() { echo "E10_PREFLIGHT $1=$2"; }
kcfg() { # option -> y|m|n
    v=""
    if [ -r "/boot/config-$(uname -r)" ]; then
        v=$(grep "^$1=" "/boot/config-$(uname -r)" | cut -d= -f2)
    elif [ -r /proc/config.gz ]; then
        v=$(zcat /proc/config.gz | grep "^$1=" | cut -d= -f2)
    fi
    echo "${v:-n}"
}
kver=$(uname -r)
kmaj=$(echo "$kver" | cut -d. -f1); kmin=$(echo "$kver" | cut -d. -f2 | tr -cd 0-9)
say kernel "$kver"
say arch "$(uname -m)"
say cpus "$(getconf _NPROCESSORS_ONLN)"
for o in CONFIG_FUSE_FS CONFIG_FUSE_PASSTHROUGH CONFIG_FUSE_IO_URING CONFIG_IO_URING CONFIG_FS_POSIX_ACL; do
    say "$o" "$(kcfg "$o")"
done
uring_param=$(cat /sys/module/fuse/parameters/enable_uring 2>/dev/null || echo absent)
say fuse.enable_uring "$uring_param"
say kernel.io_uring_disabled "$(cat /proc/sys/kernel/io_uring_disabled 2>/dev/null || echo absent)"
say dev_fuse "$( [ -c /dev/fuse ] && stat -c %a /dev/fuse || echo absent)"
fm=$(command -v fusermount3 || true)
say fusermount3 "${fm:-absent}$( [ -n "$fm" ] && [ -u "$fm" ] && echo ' setuid')"
say user_allow_other "$(grep -qs '^user_allow_other' /etc/fuse.conf && echo yes || echo no)"
for t in setpriv setfacl taskset perf meson ninja; do say "tool.$t" "$(command -v $t > /dev/null && echo yes || echo no)"; done
lf=$(pkg-config --modversion fuse3 2>/dev/null || echo absent)
say libfuse.system "$lf"
if [ -x "$bin/e10fs" ]; then
    say e10fs.libfuse "$(ldd "$bin/e10fs" 2>/dev/null | awk '/libfuse3/ { print $3 }')"
else
    say e10fs absent
fi
# SMT siblings, for the pinning rule of the plan
for c in /sys/devices/system/cpu/cpu[0-9]*; do
    [ -r "$c/topology/thread_siblings_list" ] && echo "E10_PREFLIGHT siblings.${c##*/}=$(cat "$c/topology/thread_siblings_list")"
done

at_least() { [ "$kmaj" -gt "$1" ] || { [ "$kmaj" -eq "$1" ] && [ "$kmin" -ge "$2" ]; }; }
lmaj=$(echo "$lf" | cut -d. -f1); lmin=$(echo "$lf" | cut -d. -f2)
lib_at_least() { [ "$lf" != absent ] && { [ "$lmaj" -gt "$1" ] || { [ "$lmaj" -eq "$1" ] && [ "$lmin" -ge "$2" ]; }; }; }

if [ "$(kcfg CONFIG_FUSE_FS)" = n ]; then
    echo "E10_CONTENDER name=fuse-dev ok=no reason=no_CONFIG_FUSE_FS"
else
    echo "E10_CONTENDER name=fuse-dev ok=yes reason=-"
fi
if ! at_least 6 9; then r=kernel_before_6.9
elif [ "$(kcfg CONFIG_FUSE_PASSTHROUGH)" = n ]; then r=no_CONFIG_FUSE_PASSTHROUGH
elif ! lib_at_least 3 17 && [ -z "${LIBFUSE_PREFIX:-}" ]; then r=libfuse_before_3.17
else r=-; fi
echo "E10_CONTENDER name=passthrough ok=$( [ "$r" = - ] && echo yes || echo no) reason=$r"
if ! at_least 6 14; then r=kernel_before_6.14
elif [ "$(kcfg CONFIG_FUSE_IO_URING)" = n ]; then r=no_CONFIG_FUSE_IO_URING
elif [ "$uring_param" != Y ]; then r=fuse.enable_uring_not_Y
elif [ "$(cat /proc/sys/kernel/io_uring_disabled 2>/dev/null || echo 0)" != 0 ]; then r=io_uring_disabled_sysctl
elif ! lib_at_least 3 18 && [ -z "${LIBFUSE_PREFIX:-}" ]; then r=libfuse_before_3.18_use_libfuse-build.sh
else r=-; fi
echo "E10_CONTENDER name=io_uring ok=$( [ "$r" = - ] && echo yes || echo no) reason=$r"
if [ -z "$fm" ] || [ ! -u "$fm" ]; then r=no_setuid_fusermount3; else r=-; fi
echo "E10_CONTENDER name=fuse-user ok=$( [ "$r" = - ] && echo yes || echo no) reason=$r"
