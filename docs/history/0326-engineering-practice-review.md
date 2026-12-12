# 0326 — Engineering practice of kernel modules: research, and the first gaps closed

Started: 2026-12-12, about 08:40 Brasília time. Status: **in progress** on branch
`claudiofp/b55-engineering`. Written by Claude Code (an AI assistant) for the maintainer. Effort
recorded: calendar time.

## Goal

The maintainer asked for a broad survey of how robust kernel modules are engineered (testing,
detectors, fuzzing, static analysis, formal methods, Rust, continuous integration, review and
stable process), what is new in 2024–2026, and how AI is used on kernel code, compared with what
MoobFS does; then to implement what is missing, and to research further the engineering process
itself (requirements, use cases, specifications) and what MoobFS can borrow from modules like
it. Nothing in this batch touches `layer/` or the UAPI, so the syzkaller count of ADR-0049 item 1
is not restarted.

## Research, first round

Four research passes by AI subagents (Claude Code), one per area, then one report, written
outside the repository with the session's notes. Its conclusions that bear on the project:

- The robust subsystems share a set of cheap practices that all end in execution: fstests with
  a baseline and per-kernel known failures, a debug kernel (KASAN, lockdep, UBSAN, KFENCE,
  kmemleak) in every test VM, fault injection, crash-consistency replay, syzkaller, layered
  static analysis.
- Formal verification upstream stays in three places: the memory model (LKMM, herd7), runtime
  verification monitors and the eBPF verifier. Rust is no longer experimental (Maintainers Summit
  2025), but no VFS abstractions are in mainline.
- AI made finding bugs cheap and moved the cost to triage and review: syzbot runs an agent
  framework (`pkg/aflow`) whose patches reach the lists only through a human; vendor campaigns
  report dozens of CVEs and hundreds of exploits; an AI reviewer (Sashiko) posts on more than 47
  lists. On the Live-kBench benchmark about 74% of AI fixes stop the reproducer but about 20%
  resemble the developer's fix, which is why a negative round matters.

Checked against the repository, several "gaps" the report assumed were already closed:
systematic allocation-failure injection (`tests/failnth.c`, failslab, journal 0096),
dm-log-writes replay and dm-flakey in the acceptance, `coccicheck` in the static workflow,
KFENCE in `vm/kasan.config`, and an AI section in `CONTRIBUTING.md`. Not present: kmemleak,
KUnit, LKMM litmus tests, a known-failures list for fstests, an AI review pass per pull request.

## Changes

- **kmemleak in the KASAN kernel** (`vm/kasan.config`, `vm/kasan-guest.sh`). The guest clears
  what boot left, and after the suite scans twice and fails on any unreferenced object whose
  backtrace names the module or holds an unresolved address in module space; other reports are
  counted and kept in `build/vng/kmemleak.txt`. The automatic scan thread is off. Marker
  `KMEMLEAK_PASS`. The filter was checked on a sample report (three objects: one from a process
  named `moobfs-index` with a kernel-only backtrace, not counted; one with a bare module address
  and one naming `moobfs_layer`, counted).
- **AI rules in `CONTRIBUTING.md`**, aligned with the kernel's `coding-assistants.rst` and
  `generated-content.rst` as read on 2026-12-12 (7.4-rc6): only a person signs, an agent never
  submits, disclosure in the pull request description, credit for tools that find bugs, a
  reproducer for bug reports, short commit messages. No `Assisted-by:` trailer: the kernel's
  documentation no longer has it.
- **A mainline build canary** (`.github/workflows/mainline-canary.yml`, `vm/mainline-canary.sh`):
  weekly, the layer is built against the newest mainline tag (release or -rc) of torvalds/linux,
  from a shallow clone with `x86_64_defconfig` and `modules_prepare`. `layer/moobl_compat.h`
  takes any release from 7.3 on through its 7.3 branch, so 7.4 (rc6 at the time) builds or
  fails there; a failure is a warning that the next release needs a port, not a statement of
  support. Prior art: bcachefs, removed from the tree in 6.18 and shipped through DKMS, broke
  for users when distribution kernels moved ahead of it (research notes of this journal).
  `docs/compatibility.md` and `docs/testing.md` say so.
- `docs/references.md` §73.

## Tests

- `shellcheck` on `vm/*.sh`: clean.
- To run on the dedicated host after batch b54's validation: the full KASAN suite with the new
  config, and a negative round (a deliberate leak in a clone of `layer/`, never committed) that
  must fail with the kmemleak message.

## Next

- The second research round (requirements and specification practice, peer modules, AI
  workflows) and the items it leads to.
