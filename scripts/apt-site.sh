#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# ADR-0041, with the key custody of ADR-0055: run by .github/workflows/pages.yml before the site
# is deployed. Builds every published version again from its tag (scripts/apt-debs.sh, with the
# snapshot site/apt/builds gives) and checks that the packages built, the committed expected
# hashes (site/apt/expected, from two independent builds) and the committed index (Packages,
# hashed by Release) name the same files with the same SHA-256. Only then it signs Release as
# InRelease with the key in the environment variable APT_SIGNING_KEY (the secret of the
# github-pages environment), in a temporary GnuPG home that is deleted afterwards, and verifies
# the signature with the committed public key. Fails closed: no key, a difference or a failed
# verification stops the deploy. Needs Docker, git with the tags, GNU date, gpg, and sqv (what
# apt 3 verifies with) or gpgv (apt 2, the CI runner).
#
#   APT_SIGNING_KEY=<armored secret key> sh scripts/apt-site.sh
#
# site/apt/builds has one line per published version: "<version> <tag> <snapshot>". Without it
# (nothing published) the script does nothing. site/apt/expected has one "<sha256> <file>" line
# per package. InRelease and pool/ are made here and never committed. Prints
# MOOBFS_APT_SITE_PASS or MOOBFS_APT_FAIL.
set -eu
cd "$(dirname "$0")/.."
die() { echo "MOOBFS_APT_FAIL: $*" >&2; exit 1; }
A=site/apt
[ -f "$A/builds" ] || { echo "apt-site: no $A/builds, nothing published"; exit 0; }
D=$A/dists/experimental
K=$A/moobfs-archive-keyring.pgp
E=$A/expected
P=$D/main/binary-amd64/Packages
for f in "$K" "$E" "$D/Release" "$P"; do
	[ -f "$f" ] || die "$f is missing"
done
[ ! -e "$A/pool" ] || die "$A/pool exists: packages are not committed (ADR-0041)"
[ ! -e "$D/InRelease" ] || die "$D/InRelease exists: it is made at deploy, not committed (ADR-0055)"
[ -n "${APT_SIGNING_KEY:-}" ] || die "APT_SIGNING_KEY is empty (the github-pages environment's secret, ADR-0055)"
command -v gpg >/dev/null 2>&1 || die "gpg not found"
if command -v sqv >/dev/null 2>&1; then
	verify() { sqv --keyring "$K" --cleartext --output "$work/Signed" "$1"; }
elif command -v gpgv >/dev/null 2>&1; then
	verify() { gpgv --keyring "$K" --output "$work/Signed" "$1"; }
else
	die "neither sqv nor gpgv found"
fi
work=$(mktemp -d)
GNUPGHOME=$(mktemp -d)
export GNUPGHOME
chmod 700 "$GNUPGHOME"
cleanup() {
	gpgconf --kill all >/dev/null 2>&1 || true
	rm -rf "$work" "$GNUPGHOME"
}
trap cleanup EXIT
trap 'exit 1' HUP INT TERM
sha() { sha256sum "$1" | cut -d' ' -f1; }

# 1. The committed public key: exactly one primary key, whose fingerprint signs.
gpg --batch --show-keys --with-colons "$K" >"$work/key" 2>/dev/null || die "$K is not an OpenPGP key"
[ "$(grep -c '^pub:' "$work/key")" -eq 1 ] || die "$K must hold exactly one key"
fpr=$(awk -F: '/^fpr:/ { print $10; exit }' "$work/key")
case $fpr in *[!0-9A-F]* | '') die "no fingerprint in $K" ;; esac
[ ${#fpr} -eq 40 ] || die "no fingerprint in $K"
echo "apt-site: the committed key is $fpr"

# 2. Release gives the SHA-256 of the committed Packages and is dated the newest tag's commit
# time (scripts/apt-index.sh with SOURCE_DATE_EPOCH, docs/apt-repository.md).
want=$(awk '/^SHA256:/ { on = 1; next } /^[^ ]/ { on = 0 } on && $3 == "main/binary-amd64/Packages" { print $1 }' "$D/Release")
[ "$want" = "$(sha "$P")" ] || die "Release does not give the SHA-256 of Packages"
grep -v '^#' "$A/builds" | awk 'NF' >"$work/builds"
[ -s "$work/builds" ] || die "$A/builds lists no version"
newest=0
while read -r version tag snap; do
	[ -n "$snap" ] || die "$A/builds: '$version $tag' has no snapshot"
	t=$(git log -1 --format=%ct "$tag^{commit}" 2>/dev/null) || die "no tag $tag"
	[ "$t" -le "$newest" ] || newest=$t
done <"$work/builds"
when=$(LC_ALL=C date -u -d "@$newest" '+%a, %d %b %Y %H:%M:%S +0000')
[ "$(sed -n 's/^Date: //p' "$D/Release")" = "$when" ] ||
	die "Release is not dated the newest tag's commit time ($when)"

# 3. Every published version again from its tag, at its snapshot.
while read -r version tag snap; do
	sh scripts/apt-debs.sh "$tag" "$snap" "$work/build-$version" </dev/null | grep '^MOOBFS_APT_DEB' ||
		die "the build of $tag failed"
done <"$work/builds"
mkdir -p "$work/pool"
cp "$work"/build-*/*.deb "$work/pool/"

# 4. Built, expected and listed agree, file by file, both ways.
for b in "$work"/pool/*.deb; do
	echo "$(sha "$b") $(basename "$b")"
done | sort >"$work/built"
grep -v '^#' "$E" | awk 'NF { print $1, $2 }' | sort >"$work/expected"
awk '/^Filename: / { f = $2; sub(/.*\//, "", f) } /^SHA256: / { h = $2 }
	/^$/ { if (f != "") print h, f; f = "" } END { if (f != "") print h, f }' "$P" | sort >"$work/listed"
[ -s "$work/listed" ] || die "Packages lists no package"
cmp -s "$work/built" "$work/expected" || {
	diff "$work/expected" "$work/built" >&2 || true
	die "the packages built from their tags are not the expected ones ($E)"
}
cmp -s "$work/listed" "$work/expected" || {
	diff "$work/expected" "$work/listed" >&2 || true
	die "Packages does not list exactly the expected packages ($E)"
}

# 5. The signature, made only now, with the environment's key in a temporary GnuPG home.
printf '%s\n' "$APT_SIGNING_KEY" | gpg --batch --quiet --import >"$work/import.log" 2>&1 ||
	die "APT_SIGNING_KEY does not import as an OpenPGP key"
unset APT_SIGNING_KEY
gpg --batch --list-secret-keys --with-colons "$fpr" 2>/dev/null | grep -q '^sec:' ||
	die "APT_SIGNING_KEY is not the secret part of the committed key $fpr"
gpg --batch --yes --pinentry-mode loopback --passphrase '' --local-user "$fpr!" \
	--digest-algo SHA512 --clearsign -o "$work/InRelease" "$D/Release" ||
	die "signing Release with $fpr failed"
gpgconf --kill all >/dev/null 2>&1 || true
rm -rf "$GNUPGHOME"

# 6. The new InRelease verifies with the committed key and signs exactly the committed Release.
verify "$work/InRelease" >"$work/verify.log" 2>&1 || { cat "$work/verify.log" >&2; die "InRelease does not verify with $K"; }
# sqv drops the final newline of a cleartext message; trailing newlines carry nothing in Release
[ "$(cat "$work/Signed")" = "$(cat "$D/Release")" ] || die "InRelease signs another Release than $D/Release"
mv "$work/InRelease" "$D/InRelease"
mkdir -p "$A/pool/main/m/moobfs"
cp "$work"/pool/*.deb "$A/pool/main/m/moobfs/"
echo "MOOBFS_APT_SITE_PASS: $(wc -l <"$work/listed" | tr -d ' ') packages built from their tags, equal to the expected hashes and the index; InRelease signed by $fpr"
