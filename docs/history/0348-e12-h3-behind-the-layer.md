# 0348 — E12, first test: a change behind the layer pinned (H3)

Started: 2026-12-15, 13:26 Brasília time. Ended: 2026-12-15, about 13:45 Brasília time. Status:
**done** on branch `claudiofp/e12-h3-test`, not pushed. Written by Claude Code (an AI assistant),
working as a subagent for the coordinating session of the maintainer. Effort: estimated M (one
to three days, ROADMAP E12 as a whole); recorded for this first test, calendar time about
20 minutes, of which about 8 minutes were VM runs.

*Note, 2026-12-18:* merged in PR #235 (`3c30c66d`, 2026-12-18 at 11:19 Brasília time, journal 0351).
Status, which read "done on branch `claudiofp/e12-h3-test`, not pushed": **done and merged**. The
step passed on x86-64 in the batch's full KASAN run (journal 0345, `BEHINDCHANGE_PASS`).

## Goal

The security property's hypothesis H3, "no change behind the layer", had no test: its evidence
read "Argued; no test pins the stale answer". H3 restates ADR-0011 non-promise 2 and spec §4.6
and §9: since domain D was last built, a change made on the lower directly (not through the
layer) reaches the index only at D's next build (a release by the budget or the shrinker, a
directory rename, or a remount). Until then a `QUERY2` answer may name a file made private
behind the layer to other traversers of D, and `QUERY3` may return a value `getxattr` no longer
returns. It also says that `moobfs-check` detects the divergence.

The test pins that behavior as it is today, so that a change to it, in either direction, is
noticed. No change to `layer/` or the UAPI.

## The step `behindchange`

`vm/suite.sh`, part of the full suite and selectable with `MOOB_ONLY=behindchange`. On ext4,
btrfs and XFS in turn, a lower directory `bc` with one domain `dom` (`domain_depth=1`, mode 755,
owned by root) holding files `a` and `b` (mode 644, `kind=note`, `title=old`) and an empty
directory `d1`. All queries are made by uid 1001 with the `moobfs` CLI.

1. First query: `a b`; the `--ino` answer equals `moobfs-index --domain` on the lower.
2. Behind the layer, on the lower: `chmod 600 a`, and `title` of `b` set to `new`.
3. Pinned stale state:
   - `QUERY2` still names `a b`;
   - `QUERY3` (`--values title`) gives `b` with `old`; the term `title eq string old` answers
     `b`, `title eq string new` answers nothing;
   - `getxattr` through the layer (`moobfs-attr get`) gives `new`;
   - uid 1001 cannot open `a` through the layer (so H3's "may name, not open" holds);
   - the kernel's answer differs from `moobfs-index --domain`, which gives `b` only.
4. `moobfs-check --domain-depth 1` on the lower: exit 0, `"problem_count": 0`, and
   `"left_out_count": 1` with `dom/a`, "more private than the domain directory".
5. Remount: the answer is `b`, equal to the oracle, and `QUERY3` gives `new`.
6. Behind the layer again: `chmod 644 a`. The answer stays `b` (a missing result, the other
   direction of the same staleness).
7. Through the layer: `mv dom/d1 dom/d2`. The next answer is `a b`, equal to the oracle: a
   directory rename in the domain builds it again (spec §9).

It prints:

```
BEHINDCHANGE_PASS: on ext4, btrfs and XFS a chmod 600 and a value set behind the layer stayed in a built domain's QUERY2 and QUERY3 answers (the file not openable by uid 1001; moobfs-check: only left_out) until a remount; a chmod 644 behind it stayed out until a directory rename in the domain
```

Each failure names what changed, for example `bc-stale-name-gone-<fs> (a chmod behind the layer
reached the built index: revise H3)`.

### On `moobfs-check` and "detects the divergence"

`moobfs-check` walks the lower; it does not read the layer's index, so it cannot see that the
index is stale. What it gives is the lower's view: with `--domain-depth`, the file made private
behind the layer is listed in `left_out` (not a problem; exit 0), and a valid value changed
behind the layer gives no signal at all. The divergence is visible only by comparing the
kernel's answer with an oracle on the lower: `moobfs-index --domain` (as the step does) or
`moobfs-check`'s `left_out` list. H3's wording "`moobfs-check` detects the divergence" is
stronger than what the tool does; the step pins what it does. Rewording H3 and ADR-0011
non-promise 2 is left to the coordinator.

## Alternatives considered

- A release by the budget or the shrinker as the trigger instead of the rename: the step
  `release` already covers releases; a remount and a rename are deterministic and cheap.
- A new C test program: not needed; the CLI, `moobfs-index`, `moobfs-attr` and `asuid` already
  give every observation.

## Runs

IBM LinuxONE s390x VM (host kernel 6.8.0), the KASAN/UBSAN/lockdep harness `vm/kasan-local.sh`
with the guest kernel 7.3.4 already built for E11 (`KCACHE` reused, not rebuilt). The tree was
shipped with `git archive` of `f3b5a57` to `~/e12/src`; `~/e12/run.sh` copies it to a throwaway
tree per tag, applies the tag's patch to the copy only, and runs:

```
MOOB_KASAN_KERNEL=7.3.4 KCACHE=$HOME/e11/kcache-734 MOOB_ONLY=behindchange sh vm/kasan-local.sh
```

| Tag | Tree | Result (UTC) |
| --- | --- | --- |
| `pos` | as committed | 16:30:24–16:33:29, exit 0: `BEHINDCHANGE_PASS` (ext4, btrfs, XFS), `MOOBFS_KASAN_ONLY_PASS: steps behindchange under KASAN, UBSAN and lockdep with no kernel diagnostics` |
| `neg-fresh` | `query2_pin()` marks the domain stale at its first try, so every query builds it again | 16:33:29–16:36:09, exit 1: `MOOBFS_VM_FAIL: bc-stale-name-gone-ext4 (a chmod behind the layer reached the built index: revise H3)` |
| `neg-rename` | the directory-rename hook no longer sets the domain's `paths_stale` (`dom->paths_stale = true;` replaced by `(void)dom;`) | 16:36:09–16:38:32, exit 1: `MOOBFS_VM_FAIL: bc-rename-answer-ext4 (a directory rename no longer builds the domain again)` |

Each negative failed at the check that pins the behavior it changed, on the first lower. The
patches were applied to throwaway copies of the tree and are not committed.

`make lint` (shellcheck 0.9.0, SPDX, steps filter) passed on the same VM, on a clone of a
bundle of `f3b5a57`. No C changed, so `make checkpatch` does not apply.

## Limitations

- Run only under the KASAN harness on s390x, not under the initramfs harness (`make vm-test`)
  nor on x86_64; the full `make vm-test` and the full KASAN suite of the batch are still to run.
- Pinned changes behind the layer: `chmod` and a typed value. Not pinned: `chown`, ACLs,
  renames and links behind the layer, a change made through another mount of the same lower,
  and the release by the budget or the shrinker as a trigger.
- One uid, one domain, `domain_depth=1`.

## Next steps

- The coordinator updates H3's evidence row in `docs/security-property.md` and ROADMAP E12
  when they are integrated (both not on `main`), and decides whether H3 and ADR-0011
  non-promise 2 should say that `moobfs-check` shows the lower's view, not the index's.
- The remaining E12 tests.

## Addendum, 2026-12-15: integration

On the integration branch the step's result is linked where it is stated: `docs/security-property.md`
(H3's status now says nothing detects the divergence, and its evidence row names the step),
ROADMAP E12 (H3 done). ADR-0011 non-promise 2 gets a dated note: a change behind the layer reaches
the index at the domain's next build, not only at the next mount, and `moobfs-check` does not
detect the divergence. `docs/operations.md` is reworded to match, and both old wordings join
`docs/retired-claims.txt`. The merge first left `behindchange` out of the `MOOB_ONLY` list; fixed in
a separate commit.
