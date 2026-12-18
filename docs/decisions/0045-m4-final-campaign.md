# ADR-0045 — The final M4 campaign: what is measured, how, and what each result decides

Date: 2026-11-24. Status: **accepted** on 2026-11-30 by the maintainer, decision rules as written (journal 0315). Estimated effort: L (a week or more):
about two to three days of harness work, three to four days of the dedicated host, and one to two
days for the report and the surfaces. Estimate, not labor time.

Amends: [`docs/benchmark-plan.md`](../benchmark-plan.md) (adds the scope and the decision rules of
the final campaign; its method, including the revision of 2026-10-19, stands). Does not replace any
decision.

## Context

Stage 3 (public release, [`docs/distribution-strategy.md`](../distribution-strategy.md) §8) needs
"M4 completed and published (W3 with per-candidate authorization, mount and rebuild time, index
memory, p50/p95/p99, write amplification) and decisions on `QUERY_BATCH`, `READ_BATCH` and
persistence recorded". Since [ADR-0042](0042-no-human-review-gate-and-kernel-features-one-at-a-time.md)
(2026-11-18) the reviews are done (journal 0312), and M4 is the main precondition left.

What exists is the pilot report, [journal 0088](../history/0088-m4-report.md) (2026-10-13): the four
questions of the plan answered at pilot grade (one data-set seed, three repetitions at most, one
host). Its last section left the maintainer two ways: accept it as the M4 result with that label, or
run the missing series first; it named the budget-saturation series and the concurrency runs as the
two that could still change a conclusion. Since then:

- the module changed in ways that touch every number of 0088: on-demand per-domain index
  (ADR-0012), fair shares of the budget (ADR-0027), CPU-time build deadline (ADR-0031), no inode
  pointer in the index (ADR-0038), memory-cgroup accounting and the issue #68 fixes (journal 0313);
- the method was raised to 30 repetitions, bootstrap intervals, Mann-Whitney tests and a held CPU
  frequency (benchmark plan, revision of 2026-10-19, journal 0134);
- a second physical machine ran issue #68's steps (journal 0313), the first outside number;
- G6 is measuring a real client end to end in a gate of three runs (journals 0314 and later).

0088's numbers are therefore historical. Accepting it as the M4 result would publish numbers of a
module that no longer exists.

## Decision

1. **M4 is completed by a new campaign on the current module, not by relabelling 0088.** The
   result is a report journal that answers the plan's four questions with the plan's method,
   including where the layer loses, and supersedes 0088 for stage 3 (0088 stays as the pilot).
   The campaign runs at one commit of `main`, recorded in each evidence file.

2. **Series.** Each series names the question it answers. All on the reference host (the Mac mini,
   Debian 6.12.111, KVM guest, CPU frequency held by `bench/cpu-freq.sh`), at 30 repetitions for
   any reported comparison, with `bench/compare.py`'s intervals and ECDFs.

   *Correction, 2026-12-01 (journal 0316):* "KVM guest" above is wrong. The reference
   measurements this campaign is compared with (journals 0139 and 0313) loaded the module on the
   test host's own kernel, Debian 6.12.111 on bare metal, with a fresh `insmod` per repetition;
   the series run the same way. Guests are used only for the 7.3.4 and Ubuntu 7.0 ordering check
   of decision 4.

   | Series | Workloads | What it measures | Question |
   | --- | --- | --- | --- |
   | M4-Q | W3 on ext4, btrfs, XFS; profiles 3, 8, 16; scale S6 | `QUERY2` against SQLite (three cache settings) and the user-space per-domain index of `bench/userspace`; `QUERY2_BATCH` against the same requests sent one by one | 1 |
   | M4-A | W3 as an ordinary uid on a domain where results need their own permission check, beside a homogeneous one | the cost of per-candidate authorization, the item §8 names | 1 |
   | M4-B | W6 and W7, scales S1 to S6, three lowers | mount time and first-query build time per domain, cold and warm | 2 |
   | M4-S | index saturation at `index_used / index_budget` of 50, 70, 85, 95 and 100 % | inodes, attributes, kernel memory, build time, W3 p99, and the behaviour when the budget refuses | 2 |
   | M4-P | W1, W2, W4 through the layer and on the bare lower | per-operation cost, p50/p95/p99 | 2 |
   | M4-W | W1 and W4 | write amplification from `/proc/diskstats`, layer against bare lower | 2 |
   | M4-C | W8 with 1, 10 and 100 processes | contention: W3 and W1 latency under concurrency | 1, 2 |

   Question 3 (reflink and dedupe) is not measured again: 0088 found them no reason to adopt the
   layer for this kind of load, and nothing since changed the lower's role. Question 4 (a real
   client) is answered by G6's gate runs, which are newer and more complete than 0088's client
   campaign; the report quotes them.

3. **Decision rules, set before any number exists.** Each rule is the maintainer's to accept or
   change now; after the campaign they are applied as written.
   - **`QUERY_BATCH`** exists as `QUERY2_BATCH` (spec-m3 phase 3c). It is kept if M4-Q shows it
     no slower than the same requests one by one (interval of the difference including or below
     zero); otherwise the report records the cost and the item stays as it is.
   - **`READ_BATCH` / projection** (ADR-0014, accepted, paused). Its own ADR is opened if, at
     profile 8 on the `namespace AND agent` shape, reading the attributes of the results takes at
     least as long as the query (interval excluding a ratio below 1). If not, projection stays
     paused with the numbers recorded.
   - **Index persistence.** A format ADR is opened if either: the cold first `QUERY2` on a domain at
     scale S6 has a p95 above 10 s on the reference host, or M4-S shows the default budget refusing
     before scale S6 at profile 8. If neither, persistence stays under "depends on validation".
   - A rule that opens an ADR does not build anything: the feature still enters one at a time,
     each by its own accepted ADR (ADR-0042).

4. **Other machines and kernels.** Numbers are generalized only after more than one machine and
   kernel (benchmark plan). The W3 series of M4-Q is run once more, at 7 repetitions as an
   exploratory check of the ordering, on Debian 7.3.4 and Ubuntu 7.0 guests on the same host. A
   rerun of issue #68 on the second physical machine after the fixes of journal 0313, if it comes,
   is quoted; the report does not wait for it, and states which conclusions rest on one machine.
   s390x and arm64 give no numbers (exploratory, and emulated timings mean nothing).

5. **Host discipline.** The campaign runs alone on the host: each run waits until no other guest
   and no syzkaller round runs, and none crosses the weekly syzkaller round (Sundays, 23:00 local
   time). A run during which another job started is void (as ADR-0044 decision 3 does for G6).

   *Note, 2026-12-12:* since [ADR-0051](0051-continuous-syzkaller-campaign.md) the round runs every
   night at 23:00 and stage 3's 72-hour syzkaller campaign runs continuously; a campaign under
   this rule waits for a gap between them.

6. **Exit.** M4 is completed when the report journal is written, each table cites the commit, the
   command and the evidence, and the maintainer accepts it; then ROADMAP, the benchmark plan, the
   distribution strategy §8 and the public surfaces that quote 0088's numbers are updated in the
   same unit of work. A result in which the layer shows no advantage is a valid result (benchmark
   plan, exit criterion).

## Alternatives

- **Accept 0088 as the M4 result, labelled pilot.** Cheapest, and one of the two ways 0088 offered.
  Rejected: its numbers are from a module that changed in each of the areas they measure.
- **Run the whole plan again, every workload and every real client of the plan's table.** Rejected:
  question 3 is settled, question 4 is G6's, and the clients mem0, Letta and others have no file
  backend measured so far; adding them is a separate project.
- **Wait for a second physical machine before reporting.** Rejected: the only one available is a
  volunteer's; the report states which results rest on one machine instead.

## Consequences

- The dedicated host is busy for about three to four days after the G6 gate; other long runs wait.
- Harness work is needed before the runs: a driver for M4-S (filling a domain until the budget
  ratio reaches each step) and M4-A's heterogeneous domain. W1 to W8 already exist in
  `bench/load.c`, `bench/run.sh` already samples `/proc/diskstats` around W1 and W4, and
  `bench/userspace/` is the user-space baseline of journal 0094.
- If a decision rule opens an ADR, that ADR follows M4, one at a time.
