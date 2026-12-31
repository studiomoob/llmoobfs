#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Compiles every test program that runs inside the VMs into the given directory (issue #72).
# The one list of test programs: vm/in-container.sh (make vm-test), vm/kasan-local.sh and the
# KASAN, KCSAN and arm64 workflows all call this script. A new program is added here only.
# Run from the repository root: sh vm/build-tests.sh <output dir>
set -eu
[ $# -eq 1 ] || { echo "usage: vm/build-tests.sh <output dir>" >&2; exit 64; }
out=$1
mkdir -p "$out"
cc=${CC:-gcc}
strict="-static -O2 -Wall -Wextra -Werror"
# shellcheck disable=SC2086   # $strict holds several compiler flags
t() { name=$1; shift; $cc $strict "$@" -o "$out/$name"; }

t layer      tests/layer.c
t fcntl-flags tests/fcntl-flags.c
t setfl-copy tests/setfl-copy.c
t longpath   tests/longpath.c
t passthrough tests/passthrough.c
t mounted    tests/mounted.c
t failnth    -Iinclude tests/failnth.c
t renamepath-fault -Iinclude tests/renamepath-fault.c
t fallbackfault -Iinclude tests/fallbackfault.c
t deadscan   -Iinclude tests/deadscan.c
t rootpath-race -Iinclude tests/rootpath-race.c
t overbudget-race -Iinclude tests/overbudget-race.c
t memcg-query -Iinclude tests/memcg-query.c
t mount-scale -Iinclude tests/mount-scale.c
t query-build-cost -Iinclude tests/query-build-cost.c
t query-build-denial -Iinclude tests/query-build-denial.c
t query-build-limit -Iinclude tests/query-build-limit.c
t walklatency tests/walklatency.c -pthread
t query-build-moved -Iinclude tests/query-build-moved.c
t hostile    tests/hostile.c
t buildrace  -Iinclude tests/buildrace.c -lpthread
t chmodrace  -Iinclude tests/chmodrace.c
t ixlock     tests/ixlock.c
t query      -Iinclude tests/query.c common/attr.c
t proj       -Iinclude tests/proj.c common/attr.c
t asuid      tests/asuid.c
t batch-errors -Iinclude tests/batch-errors.c
t ipc        tests/ipc.c
t reconf     tests/reconf.c
t permmatrix -Iinclude tests/permmatrix.c
t permission-gaps -Iinclude tests/permission-gaps.c
t coldmove   -Iinclude tests/coldmove.c
t hookrace   -Iinclude tests/hookrace.c
t review-deep-tree -Iinclude tests/review-deep-tree.c
t review-samedir-rename -Iinclude tests/review-samedir-rename.c
t fusestall  tests/fusestall.c
t fuseflush  tests/fuseflush.c
t dirstall   tests/dirstall.c -lpthread
t sqlq       -Iinclude -DSQLITE_CORE tests/sqlq.c sqlite/moobfs_vtab.c common/attr.c -lsqlite3 -lm -ldl -lpthread
t idmap      tests/idmap.c
t stackcve   tests/stackcve.c
cp vm/suite-stackcve.sh "$out/suite-stackcve.sh"   # sourced by vm/suite.sh from $BIN (journal 0330)
t landlock_run tests/landlock_run.c
t sandbox_run -Iinclude tests/sandbox_run.c
t scoped     -Iinclude tests/scoped.c
t report     -Iinclude tests/report.c
t multimode -Iinclude tests/multimode.c
t e5-private tests/e5-private.c
cp vm/suite-e5fix.sh "$out/suite-e5fix.sh"   # sourced by vm/suite.sh from $BIN (journal 0334)
# third-party programs keep their own warnings, so they are built without -Wall -Werror
$cc -static -O2 -Itests/third_party/fsx tests/third_party/fsx/fsx.c -o "$out/fsx"
$cc -static -O2 tests/third_party/log-writes/replay-log.c tests/third_party/log-writes/log-writes.c -o "$out/replay-log"
