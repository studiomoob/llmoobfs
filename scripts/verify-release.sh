#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Verifies the four assets of a v*-experimental pre-release made by .github/workflows/release.yml
# (docs/security-operations.md §4; ADR-0062, journal 0384), then checks that each verifier
# refuses a modified copy of the archive.
#
#   sh scripts/verify-release.sh [--repo OWNER/REPO] [--dir DIR] TAG
#
# --repo   the repository that made the release (default studiomoob/llmoobfs; a fork for a
#          rehearsal); --dir: a directory that already holds the assets, otherwise they are
#          downloaded (with gh if present, else curl) into a new temporary directory.
# Checks: sha256sum -c; the Sigstore bundle of the archive (python -m sigstore verify github,
# this workflow's identity and the tag); the provenance llmoobfs-TAG.intoto.jsonl, a Sigstore
# bundle in both forms, chosen by its predicate type:
#   - SLSA provenance v1, a GitHub artifact attestation (releases after v0.8.0-experimental):
#     gh attestation verify, offline with --bundle and online from the attestations API, pinned
#     to release.yml as signer and to refs/tags/TAG as source;
#   - SLSA provenance v0.2 from slsa-github-generator v2.1.0 (v0.8.0-experimental and older):
#     gh attestation verify --bundle with the generator's exact certificate identity, and
#     slsa-verifier verify-artifact as before (SLSA_VERIFIER= names the binary);
# and GitHub's own release attestation (gh release verify, gh release verify-asset).
# Negative round: a copy of the archive with one byte appended must fail every check above that
# reads the archive, and the attestation form must also fail with another tag as source ref.
# MOOB_VERIFY_SKIP="sigstore provenance gh slsa-verifier release" skips those checks on purpose
# (reported as SKIPPED; gh is the provenance checks made with gh attestation verify). A check whose tool is missing is MISSING and fails the run; nothing is installed.
set -eu
repo=studiomoob/llmoobfs
dir=
while [ $# -gt 1 ]; do
	case "$1" in
	--repo) repo=$2; shift 2 ;;
	--dir) dir=$2; shift 2 ;;
	*) break ;;
	esac
done
[ $# -eq 1 ] || { echo "usage: $0 [--repo OWNER/REPO] [--dir DIR] TAG" >&2; exit 2; }
tag=$1
printf '%s\n' "$tag" | grep -Eq '^[A-Za-z0-9._-]+$' || { echo "bad tag: $tag" >&2; exit 2; }
printf '%s\n' "$repo" | grep -Eq '^[A-Za-z0-9._-]+/[A-Za-z0-9._-]+$' || { echo "bad repository: $repo" >&2; exit 2; }
py=${PYTHON:-python3}
slsa=${SLSA_VERIFIER:-slsa-verifier}
skip=" ${MOOB_VERIFY_SKIP:-} "
n="llmoobfs-$tag"
assets="$n.tar.gz $n.tar.gz.sha256 $n.tar.gz.sigstore.json $n.intoto.jsonl"
fails=0
pass() { echo "PASS: $*"; }
fail() { echo "FAIL: $*"; fails=$((fails + 1)); }
missing() { echo "MISSING: $* (not installed; nothing is installed by this script)"; fails=$((fails + 1)); }
skipped() { case "$skip" in *" $1 "*) echo "SKIPPED: $1 (MOOB_VERIFY_SKIP)"; return 0 ;; esac; return 1; }
have() { command -v "$1" >/dev/null 2>&1; }

if [ -z "$dir" ]; then
	dir=$(mktemp -d)
	for a in $assets; do
		if have gh; then
			gh release download "$tag" --repo "$repo" --dir "$dir" --pattern "$a" >/dev/null
		else
			curl -fsSL -o "$dir/$a" "https://github.com/$repo/releases/download/$tag/$a"
		fi
	done
fi
cd "$dir"
dir=$(pwd)
for a in $assets; do
	[ -s "$a" ] || { echo "FAIL: $a missing or empty in $dir"; exit 1; }
done
echo "assets of $repo $tag in $dir"
bad=$(mktemp -d)
trap 'rm -rf "$bad"' EXIT
cp "$n.tar.gz" "$bad/$n.tar.gz"
printf 'x' >> "$bad/$n.tar.gz"

# 1. SHA-256
if have sha256sum; then sumc() { sha256sum -c "$@"; }; else sumc() { shasum -a 256 -c "$@"; }; fi
if sumc "$n.tar.gz.sha256" >/dev/null 2>&1; then pass "sha256 $(cut -c1-16 "$n.tar.gz.sha256")..."; else fail "sha256 of $n.tar.gz"; fi
if (cp "$dir/$n.tar.gz.sha256" "$bad/" && cd "$bad" && sumc "$n.tar.gz.sha256") >/dev/null 2>&1; then
	fail "negative: sha256 accepted a modified archive"
else
	pass "negative: sha256 refuses a modified archive"
fi

# 2. Sigstore bundle of the archive (release.yml's keyless identity, the tag's ref)
sig() {
	"$py" -m sigstore verify github "$1" --bundle "$n.tar.gz.sigstore.json" \
		--repository "$repo" --ref "refs/tags/$tag"
}
if ! skipped sigstore; then
	if ! "$py" -c 'import sigstore' >/dev/null 2>&1; then
		missing "sigstore (python -m sigstore)"
	else
		if sig "$n.tar.gz" >/dev/null 2>&1; then pass "sigstore verify github"; else fail "sigstore verify github"; fi
		if sig "$bad/$n.tar.gz" >/dev/null 2>&1; then
			fail "negative: sigstore accepted a modified archive"
		else
			pass "negative: sigstore refuses a modified archive"
		fi
	fi
fi

# 3. Provenance, by the predicate of the asset (both forms are Sigstore bundles of a DSSE
# in-toto statement; the generator's carries an SLSA v0.2 predicate, actions/attest's v1)
gen_id=https://github.com/slsa-framework/slsa-github-generator/.github/workflows/generator_generic_slsa3.yml@refs/tags/v2.1.0
att() {
	# $1 archive, $2 tag of the source ref, $3 bundle (empty: the attestations API)
	gh attestation verify "$1" --repo "$repo" \
		--signer-workflow "$repo/.github/workflows/release.yml" \
		--source-ref "refs/tags/$2" --deny-self-hosted-runners ${3:+--bundle "$3"}
}
genatt() {
	# $1 archive, $2 tag of the source ref; offline, the generator's exact identity
	gh attestation verify "$1" --repo "$repo" --bundle "$n.intoto.jsonl" \
		--predicate-type https://slsa.dev/provenance/v0.2 --cert-identity "$gen_id" \
		--source-ref "refs/tags/$2" --deny-self-hosted-runners
}
slv() {
	"$slsa" verify-artifact "$1" --provenance-path "$n.intoto.jsonl" \
		--source-uri "github.com/$repo" --source-tag "$tag"
}
# negcheck NAME COMMAND...: the command must fail
negcheck() {
	what=$1
	shift
	if "$@" >/dev/null 2>&1; then fail "negative: $what"; else pass "negative: refused, $what"; fi
}
poscheck() {
	what=$1
	shift
	if "$@" >/dev/null 2>&1; then pass "$what"; else fail "$what"; fi
}
if ! skipped provenance; then
	ptype=$("$py" -c 'import base64, json, sys
b = json.load(open(sys.argv[1]))
print(json.loads(base64.b64decode(b["dsseEnvelope"]["payload"]))["predicateType"])' "$n.intoto.jsonl" 2>/dev/null || echo unreadable)
	echo "provenance predicate: $ptype"
	case "$ptype" in
	https://slsa.dev/provenance/v1)
		echo "provenance form: GitHub artifact attestation by release.yml (after v0.8.0-experimental)"
		if skipped gh; then
			:
		elif ! have gh; then
			missing "gh (gh attestation verify)"
		else
			poscheck "gh attestation verify --bundle (offline)" att "$n.tar.gz" "$tag" "$n.intoto.jsonl"
			poscheck "gh attestation verify (attestations API)" att "$n.tar.gz" "$tag" ""
			negcheck "gh attestation verify, a modified archive" att "$bad/$n.tar.gz" "$tag" "$n.intoto.jsonl"
			negcheck "gh attestation verify, another source ref" att "$n.tar.gz" "$tag-not-this-tag" "$n.intoto.jsonl"
		fi
		;;
	https://slsa.dev/provenance/v0.2)
		echo "provenance form: slsa-github-generator v2.1.0 (v0.8.0-experimental and older)"
		if skipped gh; then
			:
		elif ! have gh; then
			missing "gh (gh attestation verify)"
		else
			poscheck "gh attestation verify --bundle, generator identity (offline)" genatt "$n.tar.gz" "$tag"
			negcheck "gh attestation verify, a modified archive" genatt "$bad/$n.tar.gz" "$tag"
			negcheck "gh attestation verify, another source ref" genatt "$n.tar.gz" "$tag-not-this-tag"
		fi
		if ! skipped slsa-verifier; then
			if ! have "$slsa"; then
				missing "slsa-verifier"
			else
				poscheck "slsa-verifier verify-artifact" slv "$n.tar.gz"
				negcheck "slsa-verifier, a modified archive" slv "$bad/$n.tar.gz"
			fi
		fi
		;;
	*) fail "provenance: unknown predicate in $n.intoto.jsonl ($ptype)" ;;
	esac
fi

# 4. GitHub's release attestation (immutable releases, since 2026-10-30)
if ! skipped release; then
	if ! have gh; then
		missing "gh (gh release verify)"
	else
		if gh release verify "$tag" --repo "$repo" >/dev/null 2>&1; then pass "gh release verify"; else fail "gh release verify"; fi
		if gh release verify-asset "$tag" "$n.tar.gz" --repo "$repo" >/dev/null 2>&1; then pass "gh release verify-asset"; else fail "gh release verify-asset"; fi
		if gh release verify-asset "$tag" "$bad/$n.tar.gz" --repo "$repo" >/dev/null 2>&1; then
			fail "negative: gh release verify-asset accepted a modified archive"
		else
			pass "negative: gh release verify-asset refuses a modified archive"
		fi
	fi
fi

if [ "$fails" -eq 0 ]; then
	echo "VERIFY_RELEASE_OK $repo $tag"
else
	echo "VERIFY_RELEASE_FAILED $repo $tag ($fails)"
	exit 1
fi
