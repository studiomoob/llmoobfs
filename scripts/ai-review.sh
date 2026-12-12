#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Builds the bundle of an AI review pass (docs/ai-review.md, roadmap item E2): the diff of a
# branch against its base, the commit log, the touched files as they are at the head, the ADRs
# and specifications the change names or its paths imply, and the prompt set of tools/ai-review/.
# A local agent (Claude Code, Codex or another) then reads build/ai-review/<name>/START.md and
# follows it. This script calls no network service and no model; it only runs git and copies
# files. It refuses to overwrite an existing bundle unless -f is given.
#
# Usage: scripts/ai-review.sh [-f] [base [head]]     (defaults: main and HEAD)
# Run from the repository root.
set -eu

force=0
if [ "${1:-}" = "-f" ]; then
	force=1
	shift
fi
base=${1:-main}
head=${2:-HEAD}

[ -d .git ] || [ -f .git ] || { echo "ai-review: run from the repository root" >&2; exit 2; }
git rev-parse --verify -q "$base^{commit}" >/dev/null || { echo "ai-review: no commit $base" >&2; exit 2; }
git rev-parse --verify -q "$head^{commit}" >/dev/null || { echo "ai-review: no commit $head" >&2; exit 2; }
mb=$(git merge-base "$base" "$head") || { echo "ai-review: $base and $head share no history" >&2; exit 2; }
hsha=$(git rev-parse --short=12 "$head")
bsha=$(git rev-parse --short=12 "$mb")
[ "$hsha" != "$bsha" ] || { echo "ai-review: $head adds nothing to $base" >&2; exit 2; }

out=build/ai-review/$bsha-$hsha
if [ -e "$out" ]; then
	[ "$force" -eq 1 ] || { echo "ai-review: $out exists; -f to replace it" >&2; exit 1; }
	rm -rf "$out"
fi
mkdir -p "$out/files" "$out/context" "$out/prompts"

# The change: what the reviewer judges.
git diff --stat "$mb" "$head" >"$out/diffstat.txt"
git diff -U8 "$mb" "$head" >"$out/diff.patch"
git log --format='%h %s%n%n%b' "$mb..$head" >"$out/log.txt"
git diff --name-status "$mb" "$head" >"$out/files.txt"

# The touched files whole, at the head: a hunk alone hides the lock taken ten lines above it.
# Tracked paths contain no spaces (scripts/check-spdx.sh relies on the same).
for f in $(git diff --name-only --diff-filter=d "$mb" "$head"); do
	mkdir -p "$out/files/$(dirname "$f")"
	git show "$head:$f" >"$out/files/$f"
done

# Context: the ADRs and specifications named by the commit messages and by the lines the change
# adds outside the documents (journals and status pages name too many to be a useful selection;
# the agent reads further on its own), then the ones its paths imply.
ctx=$out/context.list
: >"$ctx"
named() {
	cat "$out/log.txt"
	git diff "$mb" "$head" -- . ':!docs/' ':!*.md' ':!site/' | grep '^+' || true
}
named | grep -o 'ADR-0[0-9][0-9][0-9]' | sort -u | while read -r adr; do
	n=${adr#ADR-}
	git ls-tree --name-only "$head" docs/decisions/ | grep "/$n-" >>"$ctx" || true
done
named | grep -o 'spec-[a-z0-9-]*\.md' | sort -u | while read -r s; do
	git cat-file -e "$head:docs/$s" 2>/dev/null && echo "docs/$s" >>"$ctx"
done
paths=$(git diff --name-only "$mb" "$head")
if echo "$paths" | grep -q '^layer/\|^include/\|^kernel/'; then
	{
		echo docs/research-stacked-fs-kernel-rules.md
		echo docs/spec-query-v2.md
		git ls-tree --name-only "$head" docs/decisions/ | grep -e '/0012-' -e '/0025-' -e '/0048-' || true
	} >>"$ctx"
fi
if echo "$paths" | grep -q '^packaging/\|^vm/package-test/\|^vm/apt-test/'; then
	git ls-tree --name-only "$head" docs/decisions/ | grep -e '/0028-' -e '/0041-' >>"$ctx" || true
fi
sort -u "$ctx" -o "$ctx"
while read -r c; do
	[ -n "$c" ] || continue
	mkdir -p "$out/context/$(dirname "$c")"
	git show "$head:$c" >"$out/context/$c"
done <"$ctx"

# The prompts, as they are in the working tree that runs the review.
cp tools/ai-review/*.md "$out/prompts/"

cat >"$out/START.md" <<EOF
# AI review bundle

Change: \`$bsha..$hsha\` (base \`$base\`, head \`$head\`), built $(date -u '+%Y-%m-%d %H:%M UTC').

1. Read \`prompts/notes.md\`, then follow \`prompts/review.md\` on \`diff.patch\`, with \`log.txt\`,
   the whole files under \`files/\` and the documents under \`context/\` (\`context.list\`). You
   may read the rest of the repository at the head commit to follow a caller or a lock.
   Write \`findings.md\` in this directory.
2. In a new session, follow \`prompts/verify.md\` on \`findings.md\`; write \`verdicts.md\`.
3. A person reads both, applies docs/ai-review.md, "Triage", and records the result in the
   batch journal. Nothing here is posted or sent by the agent.
EOF

echo "ai-review: bundle in $out ($(wc -l <"$out/files.txt" | tr -d ' ') files, $(wc -l <"$ctx" | tr -d ' ') context documents)"
echo "ai-review: next, open an agent at the repository root and give it $out/START.md"
