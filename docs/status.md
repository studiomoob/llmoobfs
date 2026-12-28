# Status

The current state of MoobFS in more detail than the README's warning. Until 2026-10-25 the text
below opened the README; it moved here with roadmap item C1 (journal 0197) so that a new reader
meets what the project is before its status history. The facts are unchanged. The README's
[Status](../README.md#status) section keeps the summary list, and
[Limitations](../README.md#limitations) the limits.

## Last tag and later corrections

**Experimental. Not for production.** Three kernel series (6.12; Ubuntu's 7.0, and the 7.3 of Debian, Arch Linux, Fedora 45 and openSUSE Tumbleweed, for the layer module only), tested in a VM only; no independent
human review of the kernel code yet, only automated tools and AI-assisted reviews ([ADR-0030](decisions/0030-stage-2-review-criterion.md)): two source reviews by AI assistants, journals 0111 and 0114; the two stage-3 reviews of the credential paths and the `QUERY2` authorization, by Claude Code and by Codex, whose findings are fixed with regression tests or recorded exceptions, journal 0312;
an external reviewer's AI-assisted private reports, triaged and reproduced by the reviewer, found three kernel defects, and the reviewer wrote the fix of one, F16, journals 0215, 0216 and 0218;
an outside contributor reviewed the scripts, tools and Python library with an AI assistant, pull requests 161 to 163. The latest
tag, `v0.8.0-experimental` (2026-12-25), the first tag of stage 3
([ADR-0049](decisions/0049-stage-3-criteria-defined.md); its 72-hour syzkaller campaign passed on 2026-12-25: no open report, a coverage plateau and a finished replay), contains the corrections made before that tag; later changes below identify their own publication state. Earlier tags are
`v0.7.0-experimental` (2026-12-18), the last of stage 2 (technical preview,
[ADR-0039](decisions/0039-stage-2-declared-reproduction-pending.md)), `v0.6.2-experimental` (2026-11-17), `v0.6.1-experimental` (2026-11-17), `v0.6.0-experimental` (2026-11-15), the first of stage 2, `v0.5.0-experimental` (2026-10-28) and `v0.4.1-experimental` (2026-10-20), a source snapshot before this review batch.
The two findings of the [independent review](history/0144-independent-review.md)
have corrections on `main`; the review batch passed the full integrated VM suite
and local KASAN/UBSAN/lockdep. The required pull-request checks passed before merge.
`v0.4.1-experimental` still contains both defects. A later review (journal 0151) found a third,
a chmod during an index build that left the file in `QUERY2` answers; fixed in journal 0152.
See [Limitations](../README.md#limitations).

The later domain-rename and concurrent index-budget corrections were merged
through [PR 126](https://github.com/studiomoob/llmoobfs/pull/126) after its
11 reported checks passed; issues 110 and 111 were closed. A subsequent native
KVM run found another concurrent-budget refusal. Trying another eligible
domain when the oldest one's build mutex is busy, and the remaining
unprivileged allocation-fault test for T9, were integrated by
[PR 127](https://github.com/studiomoob/llmoobfs/pull/127) after all eleven
checks passed, including KASAN/lockdep ([journals 0178](history/0178-unprivileged-allocation-fault-queries.md)
and [0179](history/0179-kvm-overbudget-race-followup.md)). Issue 114 is
closed. The memcg accounting correction was merged through
[PR 129](https://github.com/studiomoob/llmoobfs/pull/129) after all eleven
reported checks passed, and issue 116 was closed. The experimental resource-cost
guard for issue 118 was merged by [PR 135](https://github.com/studiomoob/llmoobfs/pull/135)
after eleven green checks; the issue and S9 fair sharing remain open
([journal 0182](history/0182-query-build-resource-cost-investigation.md),
[roadmap](../ROADMAP.md)). No controlled before/after performance comparison
has measured the memcg accounting overhead ([journal 0180](history/0180-memcg-accounting-investigation.md)).
The bounded per-mount work choice was subsequently merged by
[PR 138](https://github.com/studiomoob/llmoobfs/pull/138) after twelve green
checks ([journal 0193](history/0193-merged-per-mount-build-work-policy.md));
issue 118 remains open for broader evidence.
*Update, 2026-10-27 ([journal 0210](history/0210-security-batch-1-domain-records-and-slow-lower.md)):*
issue 118 is closed. Over an ext4 lower slowed by `dm-delay` the first build of a 5,000-file
domain took 0.3 s with no delay and 9.8 s at 200 ms per I/O; at 400 ms it stopped at the deadline
with `ETIMEDOUT` and no partial answer, and the next query answered in full. G5's domains of about
25,000 real memories built at `index_build_work=65536`. Issue 113 (domain records kept until
unmount) is fixed in the same batch.
*Update, 2026-10-29 ([journal 0241](history/0241-build-deadline-cpu-time.md)):* that deadline
counted elapsed time, so a slow lower alone could refuse a build that fits `index_build_work`
(also journal 0238). ADR-0031 (accepted 2026-10-30) counts the builder's CPU time against the ten seconds,
with a 120 s elapsed backstop; its VM step, negative round and KASAN/lockdep run passed on
2026-10-30, and the maintainer accepted the ADR on 2026-10-30.
*Update, 2026-10-28 ([journal 0219](history/0219-security-batch-checks.md)):* a second security
batch fixes three private reports from an external reviewer, each with a test and a negative
round: `QUERY2` naming files under a search-only directory (F15 of ADR-0011,
[GHSA-95h9-j7c2-gcw6](https://github.com/studiomoob/llmoobfs/security/advisories/GHSA-95h9-j7c2-gcw6), [journal 0215](history/0215-search-only-directories.md)),
domain and file records answered for a reused inode number
([GHSA-756j-cgwq-gvwm](https://github.com/studiomoob/llmoobfs/security/advisories/GHSA-756j-cgwq-gvwm), [journal 0216](history/0216-domain-record-generation.md))
and a set-user-ID bit kept through a write (F16, [GHSA-6xf4-r246-92r6](https://github.com/studiomoob/llmoobfs/security/advisories/GHSA-6xf4-r246-92r6),
[journal 0218](history/0218-write-credentials-fsetid.md)). `v0.4.1-experimental` contains all
three.
*Update, 2026-10-28 (journals 0221 to 0224):* a third batch fixes finding F17
([GHSA-82w5-ph62-47wf](https://github.com/studiomoob/llmoobfs/security/advisories/GHSA-82w5-ph62-47wf), [journal 0222](history/0222-term-padding-admin-test-extended-acl.md)) and
closes issues 119 and 115. Issue 119: a casefolded lower directory is refused with `EREMOTE`
(`ESTALE` if casefolded behind the layer) and a btrfs subvolume with `EXDEV`, the refusals are
logged once ([journal 0221](history/0221-lookup-errnos-and-m8.md)); the reserved byte of a query term
must be zero (`EINVAL`) and one privilege test gates the index
([ADR-0026](decisions/0026-ioctl-magic-term-padding-and-admin-test.md)). Issue 115:
`posix_fadvise`, `readahead`, the lower's `statx` fields, the space of a file removed behind the
layer and `O_NOATIME` set by `F_SETFL` now reach the lower; `cachestat(2)` stays a limitation
([journal 0224](history/0224-passthrough-gaps-issue-115.md)). Issue 117 is fixed: instantiation
and eviction of an inode without an index record stopped taking the mount-wide index lock in
[journal 0223](history/0223-index-lock-instantiation-eviction.md), and those of an inode with one in
[journal 0295](history/0295-index-keeps-no-inode-pointer.md) (2026-11-14, a freeze exception,
[ADR-0038](decisions/0038-index-keeps-no-inode-pointer.md)), which ends the documented limit of
[journal 0283](history/0283-stage-2-decisions.md).
`v0.4.1-experimental` contains all
of these defects.
*Update, 2026-10-28 ([journal 0227](history/0227-mcp-and-store-confinement.md)):* two private
reports from the same external reviewer, in user space, are fixed: the MCP adapter followed a
directory swapped for a symbolic link by a member of a shared domain ([GHSA-4gr9-rvgr-44qj](https://github.com/studiomoob/llmoobfs/security/advisories/GHSA-4gr9-rvgr-44qj)), and the LangGraph
store's `batch()` let `..` labels leave the root ([GHSA-3wx4-fh9w-2v66](https://github.com/studiomoob/llmoobfs/security/advisories/GHSA-3wx4-fh9w-2v66)). `v0.5.0-experimental` has both fixes; no earlier tag has the defects.
*Update, 2026-10-29 ([journal 0231](history/0231-scan-walk-by-descriptor.md)):* the Python
library's scan fallback walked the domain by path, the class of defect fixed in the MCP adapter
above, as the external reviewer pointed out: a member of a shared domain who swapped a directory
or a file for a symbolic link during the walk could make it report a file outside the domain.
It now walks through directory descriptors and never follows a link; `v0.5.0-experimental` has
the defect ([GHSA-f769-xjf5-54wc](https://github.com/studiomoob/llmoobfs/security/advisories/GHSA-f769-xjf5-54wc)).
*Update, 2026-10-28 ([journal 0226](history/0226-sixth-prerelease-tag.md)):* `v0.5.0-experimental`
is tagged on `main` after the third batch and these two fixes and carries every correction above; its source archive
is signed with Sigstore and has SLSA provenance.
*Update, 2026-10-28 ([journal 0228](history/0228-security-batch-5-fair-shares.md)):* finding F2
is fixed on `main`: a uid above its share of the index budget lends its room back to a uid below
its own, and a uid within its share keeps its domains
([ADR-0027](decisions/0027-fair-shares-of-the-index-budget.md)). G2's latency ceiling (protocol
§14) was registered and met on the dedicated host in three runs. Not in `v0.5.0-experimental`.
*Update, 2026-10-29 ([journal 0229](history/0229-dkms-and-debian-packages.md)):* roadmap item C6:
`moobfs-dkms` and `moobfs-tools` Debian packages, built with `make deb`, DKMS limited to the listed
kernels and the module signed by the host's own DKMS key. Tested in a disposable Debian 13 VM
under Secure Boot (`make package-test`); published since 2026-11-17 in a signed apt repository
(update below).
*Update, 2026-10-29 ([journal 0235](history/0235-s9-remaining-limits.md)):* the rest of S9 is
tested and measured with no new mechanism: a domain larger than `index_budget`, retained
`QUERY2` buffers and a build in a limited memory cgroup are refused with `ENOMEM` while another
uid is answered (suite step `limits`), and the mount reads nothing of the lower, 0.4 to 1.5 ms
cold from 100 to 200,100 files (`mountscale`). With
[ADR-0029](decisions/0029-s9-limits-met-by-existing-bounds.md), accepted on 2026-10-29, S9 is
done; a shared mount needs `memory.max` on its users' cgroups (`docs/operations.md` §5).
*Update, 2026-10-29 ([journal 0236](history/0236-reproducible-module-build.md)):* the unsigned
module is reproducible: `make repro-test` builds it twice per listed kernel in clean containers
and gets byte-identical files, whose hashes the journal records; the two packages are
reproducible too.
*Update, 2026-10-29 ([journal 0243](history/0243-g2-diagnostics-and-deployment-recipe.md)):* G2's
user-visible diagnostics and deployment recipe are written, in user space: `moobfs diagnose`
shows the limits that apply to a caller (index budget, the memory cgroup limit above the process
and how often it was reached, descriptors, test-only module parameters, and for root the
counters and tracepoints), `moobfs query` says whether an `ENOMEM` came from the index budget or
from a memory cgroup's `memory.max`, and `docs/operations.md` §5 sets `MemoryMax=` for every user
slice with a systemd drop-in. Unit-tested offline; the VM runs (suite step `diag`,
`make install-test`) and their negative rounds passed on 2026-10-30, and the maintainer accepted
them the same day: G2 is done.
*Update, 2026-11-11 ([journal 0283](history/0283-stage-2-decisions.md)):* stage 2 (technical
preview) is not reached. The maintainer settled four of its conditions (issue 117's remainder is a
documented limit, acceptance step 5 is restated for `QUERY2`, GHSA-756j-cgwq-gvwm is not an open
known leak, Part B of `docs/review-findings.md` is outside the review criterion), and issue
[#195](https://github.com/studiomoob/llmoobfs/issues/195) asks for the "third party reproduces
everything" line: an independent run of the stage-2 test evidence on another KVM host, pinned to
`d96b0db`. No one has reproduced it yet.
*Update, 2026-11-15 ([journal 0297](history/0297-stage-2-declared-v0-6-0.md),
[ADR-0039](decisions/0039-stage-2-declared-reproduction-pending.md)):* stage 2 (technical
preview) is declared, with the third-party reproduction still pending: the maintainer made it a
known open item of the preview instead of a condition. The tag `v0.6.0-experimental` marks it,
and issue #195's route is pinned to that tag instead of `d96b0db`. No one has reproduced it yet.
*Update, 2026-11-18 ([journal 0306](history/0306-first-independent-reproduction.md)):* the first independent reproduction: Marcelo Jorge
Vieira ran Parts A, B and C of issue #195's route at `v0.6.1-experimental` on his own KVM host
(ThinkPad X1 Carbon, Debian 13). Part A passed except `buildrace` on Debian 7.3 under KVM
(`E2BIG`; explained and fixed the same day, [journal 0310](history/0310-e2big-under-renames.md)) and two steps that failed only on root-owned build products; every
fstests failure of Part B is in the exclusion lists, with a kernel diagnostic from the host's own
6.12.117 kernel, not the layer; Part C found no crash in six hours and reached 89.0 % of the
call sites. The maintainer counts it as the reproduction ADR-0039 left pending.
*Update, 2026-11-17 ([journal 0299](history/0299-getattr-asks-the-lower-as-the-caller.md),
[ADR-0040](decisions/0040-getattr-asks-the-lower-as-the-caller.md)):* a fifth exception to the
kernel freeze fixes [GHSA-w7w8-m49c-vrvr](https://github.com/studiomoob/llmoobfs/security/advisories/GHSA-w7w8-m49c-vrvr) (severity low): through a layer mounted
by a Smack-labelled mounter without `CAP_MAC_ADMIN`, a reader allowed the mounter's label could
`stat` a lower file the lower refuses it. `stat` now asks the lower's security hook as the
caller. `v0.6.0-experimental` and earlier tags have the defect.
*Update, 2026-11-17 ([journal 0300](history/0300-v0-6-1-tagged.md)):* `v0.6.1-experimental`, a
patch version, carries this fix, and issue #195's route is pinned to it.
*Update, 2026-11-17 ([journal 0301](history/0301-signed-apt-repository.md),
[ADR-0041](decisions/0041-signed-apt-repository-on-pages.md)):* `v0.6.2-experimental`, a patch
version with the kernel code of `v0.6.1-experimental`, carries the packaging and scripts of a
signed apt repository on the project's site; its packages were the first published there (journal 0302).
Issue #195's route stays pinned to `v0.6.1-experimental`, whose `layer/` differs only by the
module version.
*Update, 2026-11-17 ([journal 0302](history/0302-apt-repository-published.md)):* the packages of
`0.6.2` are published at `https://studiomoob.github.io/llmoobfs/apt/`, signed until 2026-12-18
by a key the maintainer held offline (ADR-0041; replaced, see the update of 2026-12-18 below); the site builds them again from the tag
at each deploy and serves them only if they equal the signed hashes. apt is tested as a client on
Debian 13 amd64 only.

*Update, 2026-12-12 (journals [0317](history/0317-m4-final-report.md) to
[0325](history/0325-b53-merge-and-dkms-upgrade.md)), on `main`, after `v0.6.2-experimental`:* M4's
final report is accepted (journal 0317) and the projection `MOOB_IOC_QUERY3` is implemented
(journal 0318, ADR-0047) and used by `moobfs query --values` and the Python library (journal
0322); the fallback chunk (journal 0319) and the index lock under long queries (ADR-0048) were
corrected. Stage 3's criteria are fixed by
[ADR-0049](decisions/0049-stage-3-criteria-defined.md). Done for it: an independent AI-assisted
review of `QUERY3` and ADR-0048, whose one finding is fixed (journal 0323), the four reopened
exceptions, security roadmap item S11 (journal 0324), and the package test with the kernel upgrade by DKMS, under Secure Boot, on Debian 13, sid
(Debian 14's row) and Ubuntu 26.04 (journal 0325). Done on 2026-12-17: the continuous 72-hour syzkaller campaign (ADR-0051, which replaced four
weekly rounds on 2026-12-12), from 2026-12-14 to 2026-12-17 on the integrated tree, ended with no
crash and a coverage plateau (journal 0327); *note, 2026-12-18 (journal 0353):* it does not count
for a tag of `main`, whose `layer/` changed after it (the Linux 7.4 port's type alias and the
version string, the same code on 6.12, 7.0 and 7.3), and the stage-3 tag waits for one new 72-hour
campaign after roadmap item E14 (ADR-0054), which changes `layer/` anyway. None of this was in a tag on that date; all of it is in `v0.7.0-experimental` (update of
2026-12-18 below). *Update, 2026-12-21 (journal 0363):* the stage-3 tag will be `v0.8.0-experimental`; the campaign runs on `main` after the module version `0.8.0` and the scoped calls of the syzkaller description are merged, and its replay must finish; not started.

*Update, 2026-12-15 ([journal 0344](history/0344-agent-tool-trials.md)), after
`v0.6.2-experimental`, in `v0.7.0-experimental`:* agent-tool trials with scripted MCP clients on one slow s390x host (2 vCPUs shared with
another test, nested KVM; 20 repetitions at 100 files, 5 at 1,000): no leak and no miss between
two agents under two uids; "recent decisions" in the shared domain took 138 / 194 ms (p50, 100 /
1,000 files) through the indexed query and 4.4 / 33.0 s through the reference MCP filesystem
server; attacks were stopped by the MCP servers' checks and
ordinary Linux permissions, not by the module; under Landlock, queries still name denied files.
Two bugs of `moobfs.mcp` fixed; no change to `layer/`. Results:
[agent-trials-results.md](agent-trials-results.md).

*Update, 2026-12-18 ([journal 0351](history/0351-v0-7-0-release-preparation.md)):*
`v0.7.0-experimental`, the tag of 2026-12-18, a release of stage 2 and not the stage-3 tag,
carries every change on `main` up to journal 0350: the fixes of GHSA-59qj-q6gj-8p72 (journal
0312), GHSA-vv68-5wvq-3c3q and GHSA-hprj-f5m6-vr5j (both severity low, journal 0334), the index's
scheduling point inside one name and names longer than a page (journal 0335), `stat`'s size taken
from the lower's `getattr` (journal 0331), the build on Linux 7.4 (journal 0338) and `QUERY3`
(journal 0318). ADR-0054 is not implemented in it. Only `main` is supported (`SECURITY.md`); the
packages of this version are a separate decision (taken the same day, the next update).

*Update, 2026-12-18 ([journal 0352](history/0352-apt-key-as-environment-secret.md),
[ADR-0055](decisions/0055-apt-index-signed-at-deploy.md)):* the packages of `0.7.0`, built from
`v0.7.0-experimental`, join those of `0.6.2` (kept for a roll back) in the apt repository from
the first deploy after this journal's merge. The key of 2026-11-17 is retired, its passphrase
lost (not known to be compromised): the index is now signed at each deploy by a new key held
only as a secret of the `github-pages` environment, after every package is rebuilt from its tag
and found equal to the committed expected hashes. Hosts that installed the old key must replace
it (`docs/operations.md`); the new fingerprint is in `SECURITY.md`.

*Update, 2026-12-21 ([journal 0364](history/0364-e14-merged-surfaces-and-access-table.md)):*
roadmap item E14 ([ADR-0054](decisions/0054-query-scoped-to-an-opened-directory.md)) is on
`main`, not in a tag on that date; it is in `v0.8.0-experimental` (next update). A request flag, `MOOB_QUERY2_F_SCOPED`, lets `QUERY2`, `QUERY2_BATCH`
and `QUERY3` run on a directory below the domain directory and answer only for files below it,
each proven by a lookup from it (spec-query-v2 §4.7; PR 245, journal 0354). Its step
`scopedquery` passed in that pull request's CI on every kernel of the matrix and under
KASAN/lockdep on 6.12.116, 7.0.14, 7.3.3 and 7.3.4. The Python library's `moobfs.Scope` and the
MCP server's `--scope` (PR 246, journal 0361) and the C tool's `moobfs query --scoped` (PR 248,
journal 0362) use it, never falling back to an unscoped answer. The stage-3 tag waits for a new
72-hour campaign on a `layer/` with E14; E10's measurement against FUSE runs after that campaign,
since the benchmark host must be idle.

*Update, 2026-12-22 ([journal 0359](history/0359-python-library-pypi.md)):* the Python library
is on PyPI: `moobfs` 0.1.0 (<https://pypi.org/project/moobfs/>), installed with `pip install
moobfs`, published from the tag `py-v0.1.0` by Trusted Publishing with PEP 740 attestations
([ADR-0059](decisions/0059-python-library-on-pypi.md)). The library keeps its own version
numbers; it was tested with the modules `0.7.0` and `0.8.0`
(journal 0382) and works without the module through the walk.
It was installed from PyPI in a clean container on 2026-12-22 (hashes equal to the publishing
run's, attestations verified, journal 0359); a rebuild from the tag compared with PyPI's files
has not been done.

*Update, 2026-12-28 ([journal 0387](history/0387-moobstore-put-keeps-narrower-permissions.md)):*
`moobfs` 0.1.1 is on PyPI, from the tag `py-v0.1.1`. It fixes
[GHSA-2vqw-7crr-7mqj](https://github.com/studiomoob/llmoobfs/security/advisories/GHSA-2vqw-7crr-7mqj) (medium, no CVE): in 0.1.0, replacing a file with
`moobfs.publish.publish(replace=True)`, which `MoobStore.put` and the MCP server's write tool use,
gave the new file the space's mode and the caller's owner, so a file made narrower than its space
became readable again. 0.1.1 keeps the old file's owner, group, access ACL and a mode no wider than
the old one; `widen=True` asks for the 0.1.0 behaviour, and a replace that cannot keep the owner
fails with `PermissionError`. Users of 0.1.0 should upgrade with `pip install -U moobfs`.

*Update, 2026-12-25 ([journal 0365](history/0365-v0-8-0-release-preparation.md)):*
`v0.8.0-experimental`, the first tag of stage 3 (ADR-0049), carries every change on `main` up to
journal 0364: roadmap item E14 (`MOOB_QUERY2_F_SCOPED`, ADR-0054) in the kernel, the Python
library, the MCP server and the C tool, and Arch Linux, Fedora 45 and openSUSE Tumbleweed on 7.3
in the matrix (ADR-0060). The module version is `0.8.0`. Stage 3's syzkaller criterion
(ADR-0051, journal 0363): met. The campaign on snapshot `main-4a01a26f` (`main` at `4a01a26f`, whose `layer/` and UAPI header equal the tag's) fuzzed for 72 hours, from 2026-12-21 20:41 to 2026-12-24 20:41 Brasília time, with no interruption: 2,896,341 executions, a corpus of 1,145 programs and coverage 15,949, which last grew 7 hours before the fuzzing ended (0.0 % growth over the last 24 hours, under ADR-0051's 1 % limit). No crash directory and no open report. Its replay (ADR-0032) ran from 2026-12-24 20:41 to 2026-12-25 00:55 and finished: 1,164 of 1,164 programs replayed, none failed. Full VM suite and local KASAN/lockdep suite on the tagged commit:
both passed on the release commit `f71b543b` (full `MOOB_VM_KVM=1 make vm-test`, rc 0, 2026-12-22, 1,347 s; full `sh vm/kasan-local.sh`, rc 0, ended 2026-12-23, 13,532 s, no kernel diagnostic), which differs from the tagged commit in documents only (maintainer's decision of 2026-12-22, journal 0365). The latest stage-3 tag and `main` are supported (`SECURITY.md`); the packages of this
version are a separate decision (for apt, approved on 2026-12-28, the next update).

*Update, 2026-12-28 ([journal 0380](history/0380-apt-0-8-0.md)):* the packages of `0.8.0`,
built from `v0.8.0-experimental` at the Debian snapshot of 2026-12-25, are added to the apt
repository's index next to those of `0.7.0` and `0.6.2`; the deploy after the
merge of journal 0380's pull request built them again and signed the index on 2026-12-28, and
`make apt-live-test` installed `moobfs-dkms` and `moobfs-tools` 0.8.0 from it (published). For the
first time the repository gets `python3-moobfs`, `moobfs-file-manager`, `nautilus-moobfs`,
`nemo-moobfs` and `dolphin-moobfs` (ADR-0058, amendment of 2026-12-19), seven packages for this
version. The CI build and the test host's build gave the same seven hashes.
