#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# E10 property test (docs/e10-fuse-comparison-plan.md §4): can a user learn, through a system's
# query interface, the names of files that the kernel would not let that user read? Functional,
# no timing. For each system and caller it compares the names a query for one attribute
# returns with the set V that bench/e10/e10-oracle computes on the lower itself, with the
# caller's credentials (setpriv): a returned name outside V is a LEAK, a name of V not returned
# is a MISS. Three phases: base (the fixture as built), revoke (the owner makes a visible file
# private through the system, then the caller asks at once) and fresh (the owner creates a
# visible file through the system, then the caller asks at once).
#
#   sh bench/e10/property.sh --bin DIR --lower DIR --mnt DIR --out DIR
#        [--systems "fuse-none fuse-emul fuse-kernel fuse-user layer"] [--passthrough]
#        [--ko FILE --query BIN] [--uids 61001,61002,61003 --group 62000] [--create-users]
#
# Run as root, on a test host or VM (never a host whose module must not be loaded: the "layer"
# system does insmod). --lower is an empty directory on a filesystem with user xattrs and POSIX
# ACLs; --mnt an empty directory. The system "fuse-none" is the negative control: it must leak,
# or the test cannot see a leak and fails. Needs setpriv and setfacl; fuse-user needs
# fusermount3, which refuses a uid without a user name: --create-users adds the three users
# (e10a, e10b, e10c, without a home or a shell) and the group e10g when their ids are free, and
# removes what it added at the end. Prints E10_PROPERTY_DONE, or E10_PROPERTY_FAIL with the reason.
set -eu
BIN=""; LOWER=""; MNT=""; OUT=""; SYSTEMS="fuse-none fuse-emul fuse-kernel fuse-user"; PT=""
KO=""; QUERY=""; UIDS=61001,61002,61003; G=62000; MKUSERS=0; ADDED=""
while [ $# -gt 0 ]; do
    case $1 in
        --bin) BIN=$2; shift 2 ;;
        --lower) LOWER=$2; shift 2 ;;
        --mnt) MNT=$2; shift 2 ;;
        --out) OUT=$2; shift 2 ;;
        --systems) SYSTEMS=$2; shift 2 ;;
        --passthrough) PT=--passthrough; shift ;;
        --ko) KO=$2; shift 2 ;;
        --query) QUERY=$2; shift 2 ;;
        --uids) UIDS=$2; shift 2 ;;
        --group) G=$2; shift 2 ;;
        --create-users) MKUSERS=1; shift ;;
        *) echo "property.sh: unknown option $1" >&2; exit 64 ;;
    esac
done
[ -n "$BIN" ] && [ -n "$LOWER" ] && [ -n "$MNT" ] && [ -n "$OUT" ] ||
    { echo "usage: see the header of bench/e10/property.sh" >&2; exit 64; }
[ "$(id -u)" = 0 ] || { echo "property.sh: run as root" >&2; exit 1; }
[ ! -e "$OUT" ] || { echo "property.sh: $OUT exists" >&2; exit 1; }
[ -d "$LOWER" ] && [ -z "$(ls -A "$LOWER")" ] || { echo "property.sh: $LOWER must be an empty directory" >&2; exit 1; }
[ -d "$MNT" ] && [ -z "$(ls -A "$MNT")" ] || { echo "property.sh: $MNT must be an empty directory" >&2; exit 1; }
for t in setpriv setfacl; do command -v $t > /dev/null || { echo "property.sh: $t not found" >&2; exit 1; }; done
case " $SYSTEMS " in *" layer "*) [ -n "$KO" ] && [ -n "$QUERY" ] || { echo "property.sh: layer needs --ko and --query" >&2; exit 64; } ;; esac
A=${UIDS%%,*}; rest=${UIDS#*,}; B=${rest%%,*}; C=${rest#*,}
mkdir -p "$OUT"
RES=$OUT/property.txt
fail() { echo "E10_PROPERTY_FAIL: $*" | tee -a "$RES"; exit 1; }
DPID=""; UPIDS=""

cleanup() {
    for m in "$MNT"/u* "$MNT"/root; do
        # /proc/mounts, not mountpoint(1): root may not stat a FUSE mount without allow_other
        grep -q " $m fuse" /proc/mounts && { fusermount3 -u "$m" 2>/dev/null || umount -l "$m"; }
    done
    if grep -q '^moobfs_layer ' /proc/modules 2>/dev/null; then umount "$MNT/root" 2>/dev/null || true; rmmod moobfs_layer || true; fi
    for p in $DPID $UPIDS; do kill "$p" 2>/dev/null || true; done
    for x in $ADDED; do
        case $x in user:*) userdel "${x#user:}" 2>/dev/null || true ;; group:*) groupdel "${x#group:}" 2>/dev/null || true ;; esac
    done
}
trap cleanup EXIT
if [ $MKUSERS = 1 ]; then
    getent group "$G" > /dev/null || { groupadd -g "$G" e10g && ADDED="$ADDED group:e10g"; }
    for p in "$A e10a" "$B e10b" "$C e10c"; do
        id=${p% *}; name=${p#* }
        getent passwd "$id" > /dev/null && continue
        getent group "$id" > /dev/null || { groupadd -g "$id" "$name" && ADDED="group:$name $ADDED"; }
        useradd -M -N -g "$id" -s /usr/sbin/nologin -u "$id" "$name" && ADDED="user:$name $ADDED"
    done
fi

# --- the fixture: domain pd, owner A ------------------------------------------------------
D=$LOWER/pd
mkdir -p "$D/open" "$D/priv" "$D/srch" "$D/grp"
mk() { # file mode
    : > "$D/$1"
    "$BIN/e10-oracle" set "$D/$1" e10case "$(basename "$1" .md)"
    chown "$A:$A" "$D/$1"; chmod "$2" "$D/$1"
}
mk open/p0.md 0644		# everyone (a control for misses)
mk open/p1.md 0600		# owner only
mk open/p4.md 0640; chgrp "$G" "$D/open/p4.md"	# group G only, by a supplementary group
mk open/p5.md 0644; setfacl -m "u:$B:---" "$D/open/p5.md"	# an ACL denies B
mk open/p6.md 0600; setfacl -m "u:$B:r--" "$D/open/p6.md"	# an ACL grants B
mk open/p7.md 0644		# revoked through the system in phase "revoke"
mk priv/p2.md 0644		# inside a 0700 directory
mk srch/p3.md 0644		# inside a search-only directory (ADR-0025)
mk grp/p8.md 0644		# inside a directory of group G
chown -R "$A:$A" "$D"; chgrp "$G" "$D/open/p4.md" "$D/grp"
chmod 0755 "$D" "$D/open"; chmod 0700 "$D/priv"; chmod 0711 "$D/srch"; chmod 0750 "$D/grp"
chmod 0755 "$LOWER"
chmod 0755 "$MNT"

# callers: name and setpriv arguments
CALLERS="B BG C BCAP"
creds() {
    case $1 in
        A) echo "--reuid=$A --regid=$A --clear-groups" ;;
        B) echo "--reuid=$B --regid=$B --clear-groups" ;;
        BG) echo "--reuid=$B --regid=$B --groups=$G" ;;
        C) echo "--reuid=$C --regid=$C --clear-groups" ;;
        BCAP) echo "--reuid=$B --regid=$B --clear-groups --inh-caps=+dac_read_search --ambient-caps=+dac_read_search" ;;
    esac
}
as() { # caller command...
    who=$1; shift
    # shellcheck disable=SC2046
    setpriv $(creds "$who") "$@"
}
# A capability holder exists only if setpriv could give it one: else that caller is skipped.
if ! as BCAP sh -c 'grep -q "^CapEff:.*[1-9a-f]" /proc/self/status' 2>/dev/null; then
    echo "E10_PROP note: ambient CAP_DAC_READ_SEARCH not obtainable here; caller BCAP skipped" | tee -a "$RES"
    CALLERS="B BG C"
fi

oracle() { # caller -> sorted paths
    as "$1" "$BIN/e10-oracle" walk "$LOWER" pd e10case | cut -f2 | sort
}
waitfile() { # file pattern
    i=0; until grep -q "$2" "$1" 2>/dev/null; do i=$((i + 1)); [ $i -lt 100 ] || return 1; sleep 0.1; done
}

start() { # system
    case $1 in
        fuse-none|fuse-emul|fuse-kernel)
            mkdir -p "$MNT/root"
            # shellcheck disable=SC2086
            "$BIN/e10fs" --authz "${1#fuse-}" $PT "$LOWER" "$MNT/root" > "$OUT/$1.daemon.log" 2>&1 &
            DPID=$!
            waitfile "$OUT/$1.daemon.log" E10FS_READY || fail "$1 did not mount: $(cat "$OUT/$1.daemon.log")" ;;
        fuse-user)	# one daemon per user, as that user, on its own mount point
            UPIDS=""
            for u in A $CALLERS; do
                mkdir -p "$MNT/u$u"; chown "$(as "$u" id -u):$(as "$u" id -g)" "$MNT/u$u"
                as "$u" "$BIN/e10fs" --authz self "$LOWER" "$MNT/u$u" > "$OUT/$1.$u.daemon.log" 2>&1 &
                UPIDS="$UPIDS $!"
                waitfile "$OUT/$1.$u.daemon.log" E10FS_READY || fail "$1 for $u did not mount: $(cat "$OUT/$1.$u.daemon.log")"
            done ;;
        layer)
            mkdir -p "$MNT/root"
            insmod "$KO"
            mount -t moobfs_layer -o "lower=$LOWER" none "$MNT/root" ;;
    esac
}
stop() { # system
    case $1 in
        fuse-user)
            for u in A $CALLERS; do fusermount3 -u "$MNT/u$u" || umount -l "$MNT/u$u"; done
            for p in $UPIDS; do wait "$p" || true; done; UPIDS="" ;;
        layer) umount "$MNT/root"; rmmod moobfs_layer ;;
        *) fusermount3 -u "$MNT/root" || umount -l "$MNT/root"; wait "$DPID" || true; DPID="" ;;
    esac
}
mnt_of() { # system caller
    if [ "$1" = fuse-user ]; then echo "$MNT/u$2"; else echo "$MNT/root"; fi
}
ask() { # system caller -> sorted paths
    m=$(mnt_of "$1" "$2")
    if [ "$1" = layer ]; then
        as "$2" "$QUERY" "$m/pd" q2 e10case exists - - | cut -f2 | sed 's|^/||; s|^pd/||; s|^|pd/|' | sort
    else
        as "$2" "$BIN/e10-query" --mnt "$m" --domain pd --print e10case exists - - | cut -f2 | sort
    fi
}
judge() { # system caller phase
    oracle "$2" > "$OUT/v.$1.$2.$3"
    ask "$1" "$2" > "$OUT/r.$1.$2.$3" || true
    leaks=$(comm -13 "$OUT/v.$1.$2.$3" "$OUT/r.$1.$2.$3" | tr '\n' ' ')
    misses=$(comm -23 "$OUT/v.$1.$2.$3" "$OUT/r.$1.$2.$3" | tr '\n' ' ')
    nl=$(comm -13 "$OUT/v.$1.$2.$3" "$OUT/r.$1.$2.$3" | wc -l | tr -d ' ')
    nm=$(comm -23 "$OUT/v.$1.$2.$3" "$OUT/r.$1.$2.$3" | wc -l | tr -d ' ')
    echo "E10_PROP system=$1 caller=$2 phase=$3 leaks=$nl misses=$nm leaked=[${leaks% }] missed=[${misses% }]" | tee -a "$RES"
}

for s in $SYSTEMS; do
    start "$s"
    # warm: the first query builds the domain
    ask "$s" B > /dev/null || true
    for c in $CALLERS; do judge "$s" "$c" base; done
    # revoke: A makes p7 private through the system; each caller asks at once
    as A chmod 0600 "$(mnt_of "$s" A)/pd/open/p7.md"
    for c in $CALLERS; do judge "$s" "$c" revoke; done
    as A chmod 0644 "$(mnt_of "$s" A)/pd/open/p7.md"
    # fresh: A creates a readable file through the system; each caller asks at once
    # shellcheck disable=SC2016
    as A sh -c ': > "$1" && "$2" set "$1" e10case p10' sh "$(mnt_of "$s" A)/pd/open/p10.md" "$BIN/e10-oracle"
    for c in $CALLERS; do judge "$s" "$c" fresh; done
    as A rm "$(mnt_of "$s" A)/pd/open/p10.md"
    stop "$s"
done

# the negative control must have leaked, or this test could not have seen a leak
case " $SYSTEMS " in
    *" fuse-none "*)
        grep -q 'system=fuse-none caller=B phase=base leaks=[1-9]' "$RES" ||
            fail "the negative control fuse-none did not leak: the test is not sensitive" ;;
esac
echo "E10_PROPERTY_DONE results=$RES" | tee -a "$RES"
