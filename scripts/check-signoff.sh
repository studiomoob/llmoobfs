#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Proposed in journal 0333 (roadmap E6); part of `make lint` and of CI's sign-off step since
# journal 0411 (the maintainer's decision of 2026-12-31). Only a person certifies the Developer Certificate of Origin (CONTRIBUTING.md, the
# kernel's coding-assistants.rst). This check refuses the one case a commit can show reliably:
# a Signed-off-by: whose name or address is an AI agent's or a bot's own identity. It cannot see
# an agent that signs off with a person's identity, nor markers a tool was configured to omit;
# those are a matter of policy and review, not of this script (journal 0333).
#
# Usage: sh scripts/check-signoff.sh [<revision range>]   (default: origin/main..HEAD)
# Exit 1 if a non-merge commit in the range has an agent or bot sign-off. Commits that carry
# an agent marker (a Co-authored-by: or author naming an agent, a "Generated with" line, a
# session trailer) are listed as notes only: they are allowed when a person added the sign-off.
set -eu

range=${1:-origin/main..HEAD}

# Agent and bot identities, matched case-insensitively against "Name <address>". A name must be
# the whole name of an agent (a person called Devin or Amp has a surname), an address must be a
# tool's own no-reply address (vendor staff sign with the vendor's domain too), and any GitHub
# App identity ("[bot]") counts. Aider appends "(aider)" to the author and committer names.
agent_names='claude( code)?|(github )?copilot|cursor( agent)?|(openai )?codex|chatgpt|gemini( cli)?|jules|devin( ai)?|openhands|amp|cline|windsurf|aider'
agent_addrs='noreply@anthropic\.com|noreply@openai\.com|cursoragent@cursor\.com|amp@ampcode\.com|openhands@all-hands\.dev|[0-9]+\+copilot@users\.noreply\.github\.com'
# Bots whose sign-off the project already accepts (journal 0333): GitHub's dependency updater.
allowed_bots='dependabot\[bot\]'

is_agent() {
	# $1: "Name <address>"
	printf '%s\n' "$1" | grep -Eiq "^[[:space:]]*($agent_names)[[:space:]]*<|<($agent_addrs)>|\(aider\)|\[bot\]" &&
		! printf '%s\n' "$1" | grep -Eiq "^[[:space:]]*($allowed_bots)[[:space:]]*<"
}

bad=0
notes=0
for c in $(git rev-list --no-merges "$range"); do
	short=$(git log -1 --format=%h "$c")
	# One trailer value per line; unfolded so a wrapped trailer is read whole.
	sobs=$(git log -1 --format='%(trailers:key=Signed-off-by,valueonly,unfold)' "$c")
	author=$(git log -1 --format='%an <%ae>' "$c")
	echo "$sobs" | while IFS= read -r who; do
		[ -n "$who" ] || continue
		# An accepted bot's sign-off counts only on the bot's own commits (journal 0411: on
		# 2026-12-30 a copied dependabot sign-off reached 65 of the maintainer's commits).
		if printf '%s\n' "$who" | grep -Eiq "^[[:space:]]*($allowed_bots)[[:space:]]*<" &&
			! printf '%s\n' "$author" | grep -Eiq "^[[:space:]]*($allowed_bots)[[:space:]]*<"; then
			echo "FAIL $short: a bot's Signed-off-by on a commit the bot did not author: ${who%%<*}"
			exit 1
		fi
		if is_agent "$who"; then
			echo "FAIL $short: Signed-off-by from an agent or bot identity: ${who%%<*}"
			exit 1
		fi
	done || bad=1

	marker=''
	author=$(git log -1 --format='%an <%ae>' "$c")
	if is_agent "$author"; then
		marker='author'
	fi
	cos=$(git log -1 --format='%(trailers:key=Co-authored-by,valueonly,unfold)' "$c")
	if [ -n "$(echo "$cos" | while IFS= read -r who; do
		[ -n "$who" ] && is_agent "$who" && echo x; done)" ]; then
		marker="${marker:+$marker, }Co-authored-by"
	fi
	if git log -1 --format=%B "$c" | grep -Eiq '^(🤖 )?generated (with|by) .*(claude|codex|copilot|cursor|gemini|aider)'; then
		marker="${marker:+$marker, }generated-with line"
	fi
	# Session trailers some tools add (Claude Code cloud, Copilot cloud agent, Amp, Cursor).
	if git log -1 --format=%B "$c" | grep -Eiq '^(claude-session|agent-logs-url|amp-thread-id|made-with): '; then
		marker="${marker:+$marker, }session trailer"
	fi
	if [ -n "$marker" ]; then
		echo "note $short: agent marker ($marker); the sign-off must be a person's own"
		notes=$((notes + 1))
	fi
done

echo "check-signoff: range $range, $notes commit(s) with an agent marker"
[ "$bad" -eq 0 ]
