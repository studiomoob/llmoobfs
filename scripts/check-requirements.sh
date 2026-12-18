#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Checks docs/requirements/requirements.yaml (ADR-0050).
#
# Fails (exit 1) when an entry is malformed (ID format, duplicate ID, missing title or
# statement, unknown stability, empty source or verified_by), when a verified_by marker is
# printed by no file under vm/ or tests/, or when a source names a file that does not exist.
# Warns, without failing, about *_PASS markers printed under vm/ or tests/ that no requirement
# claims. "Printed" means a line holding the marker and echo, printf, puts or print(, or a
# call, at the start of a command, of the printing helpers mark or log that the package,
# install and apt tests define (mark "...", log "..."); a marker built from a variable is not
# seen. The check proves that a marker exists, not that it passed.
# Usage: scripts/check-requirements.sh [repository root]
set -eu

root=${1:-$(cd "$(dirname "$0")/.." && pwd)}
reg="$root/docs/requirements/requirements.yaml"
[ -f "$reg" ] || { echo "check-requirements: $reg not found" >&2; exit 2; }

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

# Lines printing a marker, from the suite and the tests.
grep -rhE '(echo|printf|puts|print\()|(^|[;&|()])[[:space:]]*(mark|log) "' "$root/vm/" "$root/tests/" \
	> "$tmp/printing" 2>/dev/null || :

# Parse the restricted YAML shape into "kind<TAB>id<TAB>value" records.
awk -v out="$tmp/records" '
function emit(kind, val) { printf "%s\t%s\t%s\n", kind, id, val > out }
/^[ \t]*#/ || /^[ \t]*$/ { next }
/^requirements:[ \t]*$/ { next }
/^  - id:[ \t]*/ {
	id = $0; sub(/^  - id:[ \t]*/, "", id); sub(/[ \t]+$/, "", id)
	list = ""; emit("id", id); next
}
/^    [a-z_]+:/ {
	key = $0; sub(/^    /, "", key); val = key
	sub(/:.*/, "", key); sub(/^[a-z_]+:[ \t]*/, "", val)
	if (val == "") { list = key; next }
	list = ""; emit(key, val); next
}
/^      - / {
	val = $0; sub(/^      - /, "", val); sub(/[ \t]+$/, "", val)
	if (list == "") { emit("orphan", val); next }
	emit(list, val); next
}
{ emit("unparsed", $0) }
' "$reg"

errors=0
err() { echo "ERROR: $*"; errors=$((errors + 1)); }

ids=$(awk -F '\t' '$1 == "id" { print $3 }' "$tmp/records")
[ -n "$ids" ] || err "no requirement found"

for dup in $(printf '%s\n' "$ids" | sort | uniq -d); do err "duplicate ID $dup"; done

awk -F '\t' '$1 == "unparsed" || $1 == "orphan" { print $2 ": cannot parse: " $3 }' \
	"$tmp/records" | while IFS= read -r line; do echo "ERROR: $line"; done
n=$(awk -F '\t' '$1 == "unparsed" || $1 == "orphan"' "$tmp/records" | wc -l)
errors=$((errors + n))

for id in $(printf "%s\n" "$ids" | sort -u); do
	printf '%s\n' "$id" | grep -qE '^REQ-[A-Z0-9]+-[0-9]{3}$' || err "$id: ID is not REQ-<AREA>-<NNN>"
	for key in title statement rationale stability; do
		c=$(awk -F '\t' -v i="$id" -v k="$key" '$2 == i && $1 == k' "$tmp/records" | wc -l)
		[ "$c" -eq 1 ] || err "$id: needs exactly one $key"
	done
	st=$(awk -F '\t' -v i="$id" '$2 == i && $1 == "stability" { print $3 }' "$tmp/records")
	case $st in stable|testing|obsolete) ;; *) err "$id: stability '$st' is not stable, testing or obsolete" ;; esac
	c=$(awk -F '\t' -v i="$id" '$2 == i && $1 == "source"' "$tmp/records" | wc -l)
	[ "$c" -ge 1 ] || err "$id: no source"
	c=$(awk -F '\t' -v i="$id" '$2 == i && $1 == "verified_by"' "$tmp/records" | wc -l)
	[ "$c" -ge 1 ] || err "$id: no verified_by"
done

# Sources: the first word is a repository path that must exist.
awk -F '\t' '$1 == "source" { split($3, w, " "); print $2 "\t" w[1] }' "$tmp/records" > "$tmp/sources"
while IFS="$(printf '\t')" read -r id path; do
	[ -e "$root/$path" ] || err "$id: source $path does not exist"
done < "$tmp/sources"

# Markers: each must be printed somewhere under vm/ or tests/.
awk -F '\t' '$1 == "verified_by" { print $2 "\t" $3 }' "$tmp/records" > "$tmp/claims"
while IFS="$(printf '\t')" read -r id marker; do
	grep -qw -- "$marker" "$tmp/printing" || err "$id: marker $marker is printed by no file in vm/ or tests/"
done < "$tmp/claims"

# Unclaimed *_PASS markers: a warning only.
grep -ohE '\b[A-Z][A-Z0-9_]*_PASS\b' "$tmp/printing" | sort -u > "$tmp/printed"
cut -f2 "$tmp/claims" | sort -u > "$tmp/claimed"
unclaimed=$(comm -23 "$tmp/printed" "$tmp/claimed" | wc -l | tr -d ' ')
total=$(wc -l < "$tmp/printed" | tr -d ' ')
nreq=$(printf '%s\n' "$ids" | grep -c . || :)
nclaimed=$(wc -l < "$tmp/claimed" | tr -d ' ')
if [ "$unclaimed" -gt 0 ]; then
	echo "WARNING: $unclaimed of $total printed *_PASS markers are claimed by no requirement:"
	comm -23 "$tmp/printed" "$tmp/claimed" | tr '\n' ' ' | fold -s -w 96 | sed 's/^/  /'
	echo
fi

if [ "$errors" -gt 0 ]; then
	echo "check-requirements: $errors error(s) in $nreq requirements"
	exit 1
fi
echo "check-requirements: $nreq requirements, $nclaimed distinct markers claimed, all printed under vm/ or tests/"
