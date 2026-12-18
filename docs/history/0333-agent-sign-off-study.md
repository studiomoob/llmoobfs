# 0333 — Can a commit show that an AI agent signed it off? (roadmap E6)

Started: 2026-12-12, about 10:45 Brasília time. Ended: 2026-12-12, about 11:15. Status: **done**
(a study; nothing is wired into `make lint` or CI). Branch `claudiofp/b55-e6`. Written by Claude
Code (an AI assistant) for the maintainer; the web research was done by three AI research
subagents (Claude Code) and checked here against the sources they cite. Effort recorded: calendar
time, about half an hour, against the roadmap's estimate S.

## Goal

Roadmap item E6 (journal 0326): find out whether anything in a commit reliably tells that it was
made, or signed off, by an AI agent session, so that a check could refuse an agent's
`Signed-off-by:`. The kernel's `coding-assistants.rst` says "AI agents MUST NOT add Signed-off-by
tags"; `CONTRIBUTING.md` says the same ("Only a person signs").

## Answer

**No.** Nothing in a commit made locally reliably shows that an agent made it or added its
sign-off. What can be detected is narrow:

| Signal | Who adds it | Reliable? |
|---|---|---|
| A `Signed-off-by:` whose identity is an agent's or a bot's (an agent name as the whole name, a tool's own no-reply address, `[bot]`, Aider's `(aider)` suffix) | an agent that signs as itself | **Yes, when present**: no person signs as "Claude" or with a tool's no-reply address. This is the only refusal a check can make without false positives. |
| `Co-authored-by:` naming an agent (Claude Code, Codex, Cursor, Amp, OpenHands, Copilot) | the tool, by default in most of them | No: each has an opt-out (Claude Code `attribution`, Cursor's setting, Amp's settings, Codex's account switch) or is a prompt instruction the model may skip; and its presence does not say who added the sign-off. |
| "Generated with …" lines; session trailers (`Claude-Session:`, `Agent-Logs-Url:`, `Amp-Thread-ID:`, `Made-with:`) | the tool | No: optional, removable, and about the PR or session rather than the sign-off. |
| Author or committer identity of an agent | cloud agents (Copilot cloud agent, Claude Code self-hosted runner with `--configure-git`), Aider's name suffix | Only for cloud agents; local CLIs commit as the person. |
| A signature from the vendor's key (Copilot cloud agent's "Verified" commits, Anthropic's signing service for cloud runners) | the vendor's service | Proves a commit **went through** that service; rewriting the commit drops the signature, so it never proves absence. |
| Environment of the agent's shell (`CLAUDECODE=1`, `CLAUDE_CODE_SESSION_ID`, `CODEX_SANDBOX`, `CODEX_THREAD_ID`, `GEMINI_CLI=1`, and in this session `AI_AGENT`) | the tool, in child shells | Visible only to a local hook at commit time, never to CI; the agent can unset it or bypass the hook (`--no-verify`). |
| The code or prose itself | — | No: a guess about style is not evidence on which to refuse a sign-off. |

The decisive case is the common one, and it leaves nothing to detect: **an agent that runs
`git commit -s` writes the person's own name and address**, from `user.name` and `user.email`.
Sasha Levin's test for the kernel's AGENTS.md patch (posted 2026-09-24, mainline commit
90d9f76ccb72) found exactly that: of two agents asked to make a commit without guidance, one
"added a Signed-off-by for the user on its own" (with a `Co-Authored-By:` trailer naming the
model), the other added no attribution at all; with the guidance file, neither signed. That
sign-off is indistinguishable, byte for byte, from the person's own.

The kernel reached the same conclusion about disclosure tags: commit 1e035297ffda (2026-10-14)
removed `Assisted-by:` because its "absence says nothing about how a patch was made" and the
choice was "between finding a way to enforce the requirement and dropping it". No kernel tool
(checkpatch, b4, the patchwork bots) refuses an agent's sign-off; the rule rests on the human
submitter.

### False positives and negatives of the narrow check

- **False negatives (dominant):** every agent sign-off made with the person's identity; every
  tool configured to omit its markers; every commit rewritten (amend, rebase, squash) after the
  agent made it. In practice the check sees only agents that sign as themselves.
- **False positives:** a person whose whole name is an agent's name ("Devin", "Amp", "Claude")
  with no surname; a vendor employee signing with a no-reply address (unlikely; staff addresses
  at the vendor's domain are not matched, on purpose). Bots that are not AI agents
  (Dependabot) sign off too; the project already merged 19 such commits, so the proposed script
  accepts `dependabot[bot]` by name and refuses other `[bot]` identities.
- A `Co-authored-by:` naming an agent next to a person's sign-off is **not** a violation: the
  person may have signed after review, which is what the kernel asks. The script lists such
  commits as notes, never failures. (ComfyUI's CI fails on them; that is a different rule, a ban
  on agent co-authors, not a check on the sign-off.)

### What others check

- The DCO GitHub App requires a sign-off matching the author or committer, skips accounts of
  type Bot, ignores `Co-authored-by:` and has no notion of agents. EasyCLA, when its co-author
  check is on, fails an unknown co-author such as an agent's no-reply address.
- ComfyUI fails pull requests whose commits carry known agent co-author addresses or names;
  NixOS discussed rejecting agent co-author addresses unless an `Assisted-by:` is present (open
  pull request); commit-check has an `--ai-attribution=forbid` mode and its author notes it misses
  removed markers. Gentoo, NetBSD and QEMU ban or restrict AI contributions by policy only.
- Measurements: about 3% of commits in critical packages carried an explicit marker in a year
  of data (5.3% by July 2026), and the author notes undeclared use is invisible to the method.

## This repository's own history

Read with `git log --all --format='%an|%cn|%(trailers:only,unfold)'` and greps on the bodies,
addresses removed from the output; identities below are by role.

- 1,601 commits on all local refs (1,199 non-merge on `main`). Almost all are authored by the
  maintainer's identity with the maintainer's sign-off, including the many commits that the
  journals record as made in Claude Code or Codex sessions: those commits carry **no marker at
  all**. The maintainer's Claude Code settings turn the co-author trailer off.
- Markers that do exist: 23 commits (20 on `main`) of 2026-10-20 with `Assisted-by: LLM` and the
  maintainer's sign-off; 3 commits (2 non-merge on `main`) of 2026-10-25 with `Co-authored-by:`
  the Cursor agent and the maintainer's sign-off; 2 local checkpoint commits authored "Orca"
  under `refs/orca/`, not published and without sign-off; 14 merged branches with a `codex/`
  prefix (branch names do not survive in the commits themselves except in merge subjects).
- 19 commits signed off by `dependabot[bot]` (3 of them also by the maintainer); external
  contributors sign as themselves.
- `sh scripts/check-signoff.sh <root>..HEAD` over the whole history: 0 failures, 2 notes (the two
  Cursor co-authored commits), exit 0.

### A finding for the maintainer

In this project the agent sessions themselves run `git commit -s` (`CLAUDE.md`/`AGENTS.md`
workflow, and this task's own instructions), so the `Signed-off-by:` on agent-made commits is
written by the agent, with the maintainer's identity, and the maintainer certifies by reviewing
before the merge. That is what the kernel's rule forbids to the letter, and what
`CONTRIBUTING.md` states ("An AI tool never adds it"); no check can see it. This journal's own
commit is made the same way, as instructed. Two ways to align practice with the stated rule,
for the maintainer to decide (not done here):

1. Agents commit **without** `-s`; the maintainer adds the sign-off as the act of review, for
   example `git rebase --signoff origin/main` on the branch before pushing (git 2.54 supports it)
   or `git commit --amend -s` per commit. CI's DCO step then shows that a person ran that step,
   though not that he read every line.
2. Keep the current practice and record it as a deliberate deviation: the maintainer, as the
   only committer, treats his review before the merge as the certification, and
   `CONTRIBUTING.md` says so for this repository's own sessions.

## Proposal: `scripts/check-signoff.sh` (not wired)

A cheap check has a small but real value: it refuses, with no false positives in practice, the
one detectable violation (a contributor's agent signing as itself, which a default-configured
cloud agent or an `(aider)` identity produces), and it lists commits with agent markers so the
reviewer asks who signed. It does not enforce the rule and must not be described as doing so.

- `sh scripts/check-signoff.sh [<range>]`, default `origin/main..HEAD`; non-merge commits only.
- **Fails** on a `Signed-off-by:` whose name is wholly an agent's name, whose address is a tool's
  own no-reply address, that has Aider's `(aider)` suffix, or that is any `[bot]` other than
  `dependabot[bot]`.
- **Notes** (exit 0) commits with an agent author, an agent `Co-authored-by:`, a "Generated
  with" line or a session trailer.
- Cost: four `git log` calls per commit; the full history (1,601 commits) took a few minutes,
  a pull request's range is instant.
- If adopted, the natural place is next to the DCO step in `.github/workflows/ci.yml` (same range,
  `origin/$BASE_REF..HEAD`), and a mention in `CONTRIBUTING.md`; the identity list needs updating
  when tools change.

## Proposal: text for `AGENTS.md` (not applied)

> - Agents do not add `Signed-off-by:`. An agent commits without `-s`; the maintainer adds the
>   sign-off when he has reviewed the branch (`git rebase --signoff origin/main`), which
>   certifies the Developer Certificate of Origin. An agent never signs with its own identity or
>   anyone else's, never edits `user.name`/`user.email`, and never adds `Assisted-by:`,
>   `Co-authored-by:` or "Generated with" lines; the journal and the pull request description say
>   which tool did what. `scripts/check-signoff.sh` refuses agent and bot identities in a
>   sign-off; it cannot see an agent that signs with a person's identity, so this rule rests on
>   the agent following it and on review.

If the maintainer chooses option 2 above instead, the first two sentences become: "An agent may
run `git commit -s` only in the maintainer's own sessions, under his identity; his review before
the merge is the certification (journal 0333). An agent working for any other contributor never
adds a sign-off."

## Tests

- `shellcheck scripts/check-signoff.sh`: clean.
- History of this repository (all non-merge commits from the root): exit 0, 2 notes.
- Scratch repository (`git init` in the session's scratch directory, never in this tree), 15
  crafted commits:
  - Accepted (exit 0 on that range): a person's sign-off; "Devin Smith"; a person at a vendor's
    domain; a person's sign-off with an agent co-author and a "Generated with" line (noted);
    a person's sign-off with a Cursor co-author (noted); `dependabot[bot]`.
  - Refused (exit 1): sign-offs by "Claude" with the vendor's no-reply address, by "Copilot" with
    its GitHub no-reply address, by "Codex", by an app `[bot]`, by "openhands" with its address,
    and by a person's name with the `(aider)` suffix. A commit with an `Amp-Thread-ID:` trailer
    and a person's sign-off was noted, not refused.
- Not run: the check in CI (not wired, by design).

## Proposed CHANGELOG lines (for the maintainer's batch entry)

- docs: journal 0333, roadmap E6 studied: nothing in a locally made commit reliably shows that an
  AI agent made it or signed it off; an agent that runs `git commit -s` writes the person's own
  identity. References §80.
- scripts: `check-signoff.sh` proposed (not in `make lint` or CI): refuses a sign-off by an
  agent or bot identity, notes commits with agent markers.

## Limitations

- Tool behaviour changes often; the identities and settings above are as read on 2026-12-12,
  some from forum posts (Cursor) or source code (Codex), not official documentation. Jules and
  Devin's commit identities were not verified.
- The research pages were read through a summarizing fetch tool; lore.kernel.org was not
  reachable, so Levin's test is cited from the mainline commit message.

## Next

- The maintainer decides: wire the script into CI or not; which of the two sign-off practices
  applies to this repository's own agent sessions, and the matching `AGENTS.md` and
  `CONTRIBUTING.md` text; then the roadmap row of E6 and `CHANGELOG.md` are updated.

## Decision (2026-12-12)

The maintainer chose option 1: agents commit without `-s`, and the maintainer signs off each
batch before its push with `git rebase --signoff origin/main`. `AGENTS.md` carries the rule. It
applies from this commit on; earlier commits of batches b54 and b55, and of the E-item branches,
carry a sign-off an agent session wrote under the maintainer's identity, and the maintainer's
rebase before the push leaves them as they are. `scripts/check-signoff.sh` stays unwired in CI
for now.
