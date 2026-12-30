# Assurance case

Status: **statement of the current state**, 2026-12-25 ([journal 0374](history/0374-silver-badge-documents.md)),
against `main` after `v0.8.0-experimental`. It decides nothing new: it gathers, as one argument,
the threat model, the security requirements, the evidence that they are met and the risks that
remain, from documents that already say each part. Where this page and its sources disagree, the
sources win and this page is corrected with a dated note. It answers the OpenSSF Best Practices
criterion `assurance_case` (references §110).

The form is a claim, the argument for it, the evidence, and the limits of the evidence. Each piece
of evidence is marked as in [security-property.md](security-property.md): **tested** (a suite step,
with a negative round where one exists), **model-checked** (a bounded TLA+ model), or **argued,
not tested**. Nothing here is a proof, and there has been **no independent human review of the
kernel code**.

## 1. What is protected, and from whom

From [ADR-0011](decisions/0011-threat-and-credential-model.md) ("Assets", "Adversaries").

- **Assets.** The contents, names and `user.moob.*` attributes of each user's memories; the
  integrity and availability of the running kernel; the data on the lower filesystem. Outside
  the module: the integrity of the source, the release archives and the signed packages.
- **A1, the main adversary:** an unprivileged local user with ordinary access to the mount point,
  an agent running under some user's uid included.
- **A2:** a process writing to the lower tree directly while the layer is mounted.
- **A3:** the lower tree's content on disk at mount time, prepared by whoever could write to it.
- **Supply chain** (not in ADR-0011; [security-operations.md](security-operations.md)): a
  compromised account, token, dependency, action or tag.
- **Trusted** (hypothesis H1 of [security-property.md](security-property.md)): the kernel, the
  lower filesystem's code, the hardware, root and holders of `CAP_SYS_ADMIN`,
  `CAP_DAC_OVERRIDE` or `CAP_DAC_READ_SEARCH` in the initial user namespace, and the mounter.

## 2. Trust boundaries

| Boundary | What crosses it | Who decides |
| --- | --- | --- |
| Unprivileged caller → layer, through the VFS | Every file and directory operation, `getxattr`/`setxattr`/`removexattr`/`listxattr` on `user.moob.*`, the query ioctls on a domain directory or a scope, `GET_INFO`, the delegated `FICLONE`/`FIDEDUPERANGE`/`FIEMAP`/`copy_file_range` (ADR-0011, "Unprivileged surfaces") | The lower inode's `permission()` with the caller's credentials; the layer's own checks for queries (spec-query-v2 §4.2, §4.7) |
| Layer → lower filesystem | Name operations with the caller's credentials; data operations on an open file with the mounter's, after the caller's open was authorized (ADR-0011, "Credentials"; [ADR-0037](decisions/0037-open-lower-files-as-the-mounter.md)) | The lower and its LSM hooks |
| Lower tree on disk → layer (A2, A3) | Attribute values read at index build; changes made behind the layer | The layer treats them as untrusted (ADR-0011 promise 5) |
| Mounter → layer | Mount options (`lower=`, `domain_depth=`, `index_budget=`, `index_build_work=`) | Mounting needs `CAP_SYS_ADMIN` in the initial user namespace |
| User-space tools and adapters → layer | The C tools, the Python library, the MCP server ([ADR-0024](decisions/0024-mcp-agent-adapter.md)), the SQLite extension; they run as their caller and hold no identity of their own | The kernel, on each call |
| M1 image → M1 module (frozen experiment) | A read-only image parsed at mount | The parser's checks ([format-m1.md](format-m1.md)); mounting needs privilege |
| Contributors, CI and releases → users | Pull requests, actions, tags, release assets, apt and PyPI packages | Branch rules, required checks, pinned actions, signed releases ([security-operations.md](security-operations.md) §1, §4) |

## 3. Claims, argument and evidence

### C1. The layer never lets a caller do on the lower what the lower would refuse that caller directly

*Argument.* Name operations and `permission()` are the lower inode's own checks with the caller's
credentials; `stat` asks the lower's security hook as the caller
([ADR-0040](decisions/0040-getattr-asks-the-lower-as-the-caller.md)); data operations use the
mounter's credentials only after the VFS authorized the caller's open (ADR-0011, "Credentials").
Mounts in a user namespace and idmapped mounts are refused, which removes the class of overlayfs
CVEs that needed unprivileged mounts (ADR-0011).

*Evidence.* Step `stackcve`: regression tests for the CVE classes of stacked filesystems
(credentials, user namespaces, nosuid, idmapped lowers), each guard that `layer/` holds with a
negative round; the privileged-namespace case has none because the VFS refuses it first (roadmap
E3, [journal 0330](history/0330-stacked-fs-cve-class-tests.md),
[journal 0402](history/0402-e3-e5-close.md)) — tested. `IDMAP_REFUSED_EINVAL`,
`USERNS_MOUNT_REFUSED_EPERM` — tested. Step `multimode`: the same operations on the plain lower,
through the layer and over a read-only lower, every difference listed with its source (E4,
[journal 0331](history/0331-multi-mode-harness.md)) — tested.

### C2. A query names only files the caller could read, and returns only values the caller could read

*Argument.* The property and its hypotheses H1 to H7 are stated in
[security-property.md](security-property.md) §2–§3: homogeneous partitions (P1), per-result checks
in fallback and under labelling LSMs (P2), projection under the same authorization (P3), and the
proof by lookup of scoped calls ([ADR-0054](decisions/0054-query-scoped-to-an-opened-directory.md)).

*Evidence* (detail in [security-property.md](security-property.md) §5): `permmatrix` over random
trees and identities on ext4, btrfs and XFS, with negative rounds — tested; `permchurn`, 1,741,824
checks under change with KASAN, UBSAN and lockdep, no mismatch ([journal 0270](history/0270-s15-done-s16-exception.md))
— tested; 23 mutants of the homogeneity rule, all killed, weekly in CI
([journal 0247](history/0247-s14-s17-ci-mutation-and-coverage.md)) — tested; the TLA+ model
`formal/IndexLoad.tla`, invariant `NoStaleHomogeneity`, with negative controls
([journal 0266](history/0266-s21-tla-model-and-loader-hook-corrections.md)) — model-checked,
bounded; SELinux and Smack runs; `SCOPEDQUERY_PASS` ([journal 0354](history/0354-e14-scoped-query.md))
— tested.

### C3. No crash, hang, memory corruption or kernel warning from an unprivileged caller or from the lower's content

*Argument.* Inputs are validated in the kernel (C4); every build is bounded (C5); the code is run
under the kernel's sanitizers and fuzzed on every unprivileged surface.

*Evidence.* KASAN, UBSAN and lockdep on every pull request that touches the module and weekly
([journal 0016](history/0016-kasan-lockdep-harness.md)); KCSAN (`kcsan.yml`); KMSAN with no report
in the module ([journal 0304](history/0304-kmsan.md)); KFENCE and the hardening options of
`vm/kasan.config` (FORTIFY_SOURCE, HARDENED_USERCOPY, freelist hardening;
[journal 0237](history/0237-s7-fuzzing-and-s8-hardening.md)) — tested. syzkaller reaching 88.1 %
of the handlers' KCOV call sites ([journal 0245](history/0245-s3-threshold-call-sites.md)), and the
72-hour stage-3 campaign on `main` with the scoped calls: 2,896,341 executions, no crash, its
replay of 1,164 programs finished with none failed
([journal 0363](history/0363-stage3-campaign-on-main.md)) — tested, not a proof of absence.
libFuzzer targets for the attribute parser, twice a week in `fuzz.yml`
([journal 0237](history/0237-s7-fuzzing-and-s8-hardening.md)); fstests
([journal 0248](history/0248-nightly-fuzzing-replay-tool-fstests-auto.md)); 15 malformed M1 images
([journal 0002](history/0002-native-read-milestone.md)) — tested. Line coverage of `layer/` by the
suite: 94.6 % (branches 72.1 %, [journal 0247](history/0247-s14-s17-ci-mutation-and-coverage.md)).

### C4. Typed attributes are validated in the kernel on every write

*Argument.* One validator, `common/attr.c`, is compiled into the module and the tools, so the
kernel and the tools accept the same values (ADR-0011 promise 4); values read from the lower are
untrusted, skipped when invalid, and never fail the mount (promise 5).

*Evidence.* Host unit tests and the libFuzzer target of the validator
([journal 0013](history/0013-phase-2c-typed-attributes.md),
[journal 0237](history/0237-s7-fuzzing-and-s8-hardening.md)); malformed-input suite steps — tested.

### C5. One user cannot exhaust the kernel's memory or CPU through queries

*Argument.* The index is built per domain on demand, released under memory pressure
([ADR-0012](decisions/0012-index-on-demand-and-reclaimable.md)) and charged to the caller's memory
cgroup ([ADR-0018](decisions/0018-account-user-triggered-index-and-query-memory.md)); a build is
admitted against a per-uid and a per-mount budget, has a cumulative work allowance and a CPU-time
deadline, and fails closed with `E2BIG` or `ETIMEDOUT` without a partial answer
([ADR-0019](decisions/0019-bound-query-build-work-and-frequency.md),
[ADR-0020](decisions/0020-configurable-query-build-work-per-mount.md),
[ADR-0031](decisions/0031-build-deadline-counts-cpu-time.md)); a uid over its share of the index
budget lends its room back ([ADR-0027](decisions/0027-fair-shares-of-the-index-budget.md)).

*Evidence.* The suite steps of those ADRs' journals, under KASAN — tested; the S9 review that the
existing bounds meet the limits ([ADR-0029](decisions/0029-s9-limits-met-by-existing-bounds.md)).
Limits: R5 below.

### C6. What users download is what CI built from a tag

*Argument and evidence.* Actions are pinned by full commit SHA and checked by
`scripts/check-pins.sh` in CI, with no exception since the archived SLSA generator was replaced by
GitHub artifact attestations ([ADR-0062](decisions/0062-release-provenance-after-slsa-generator.md),
accepted 2026-12-28, journal 0384); releases carry a Sigstore bundle and SLSA provenance made by
`release.yml` with no private key (the generator's up to `v0.8.0-experimental`, an attestation by
`actions/attest` from the next tag, verified before publishing), and are immutable
once published; the apt index is signed at deploy by a key held only as an environment secret
([ADR-0055](decisions/0055-apt-index-signed-at-deploy.md)); PyPI files carry PEP 740 attestations
([ADR-0059](decisions/0059-python-library-on-pypi.md)); the module builds byte-identically in two
different environments ([journal 0236](history/0236-reproducible-module-build.md)). Verification
commands: [security-operations.md](security-operations.md) §4.

## 4. Secure design principles applied

Saltzer and Schroeder's principles (references §110), mapped to concrete choices.

| Principle | Where it is applied |
| --- | --- |
| Least privilege | Mounting needs `CAP_SYS_ADMIN`; the mounter's credentials are used only for data operations after the caller's open was authorized (ADR-0011, ADR-0037); the MCP server runs as the agent's uid, refuses root and setuid, offers no network transport (ADR-0024); v1 `QUERY` is limited to `CAP_SYS_ADMIN` with domains on (H7); CI's default token is read-only and the apt key reaches one step of one workflow ([security-operations.md](security-operations.md) §1) |
| Complete mediation | Every query is authorized at each call with the caller's credentials, never from a cached grant (spec-query-v2 §4.2); per-result checks in fallback; each scoped result proven by a lookup (ADR-0054); `stat` asks the lower as the caller (ADR-0040) |
| Fail-safe defaults | User-namespace and idmapped mounts refused (ADR-0011); domains on by default (`domain_depth=1`); an `ENOMEM` during per-result checks refuses the call instead of leaving a check out ([journal 0178](history/0178-unprivileged-allocation-fault-queries.md)); any other error of those checks leaves the candidate out unless the caller is entitled to the file, where it refuses the call ([journal 0392](history/0392-query-check-errors-correction.md), ADR-0065); a full uid table fails closed (ADR-0019); an exhausted build returns no partial answer; invalid attribute values are not indexed |
| Economy of mechanism | The layer reuses the lower's own `permission()` and LSM hooks instead of a copy of the permissions (ADR-0052 §1); a stacked layer over mature filesystems instead of a new on-disk format ([ADR-0007](decisions/0007-stacked-memory-layer.md)); one attribute validator shared by the kernel and the tools (`common/attr.c`); a small query language (four ANDed terms, one order) with the rest in user space |
| Separation of domains (least common mechanism) | Each domain has its own partition of the index; a query does not walk other domains and its time does not depend on them ([journal 0043](history/0043-timing-channel-query2.md)) |
| Open design | Source, threat model, property, hypotheses, findings and non-promises are public (ADR-0011, [security-property.md](security-property.md)) |
| Psychological acceptability | Answers follow the ordinary Linux permissions users already set with `chmod`, `chown` and `setfacl`; no separate permission system to configure |

## 5. Countermeasures for common weakness classes

| Weakness (MITRE CWE, references §110) | Countermeasure | Evidence |
| --- | --- | --- |
| CWE-200 Exposure of sensitive information; CWE-284 Improper access control; CWE-862 Missing authorization | Per-call authorization of queries with the caller's credentials (C2); name operations as the caller (C1) | `permmatrix`, `permchurn`, mutants, TLA+, `stackcve` (C1, C2) |
| CWE-269 Improper privilege management | No user-namespace or idmapped mounts; mounter's credentials only after an authorized open | `stackcve`, `IDMAP_REFUSED_EINVAL`, `USERNS_MOUNT_REFUSED_EPERM` |
| CWE-20 Improper input validation | `common/attr.c` in the kernel; ioctl arguments checked (sizes, flags, padding: [ADR-0026](decisions/0026-ioctl-magic-term-padding-and-admin-test.md)) | libFuzzer, syzkaller, malformed-input steps (C3, C4) |
| CWE-416 Use after free; CWE-787 Out-of-bounds write; CWE-125 Out-of-bounds read; CWE-908 Use of uninitialized resource | Index keeps no pointer to layer inodes ([ADR-0038](decisions/0038-index-keeps-no-inode-pointer.md)); bounded copies to and from user space | KASAN, KMSAN, KFENCE, UBSAN, syzkaller (C3) |
| CWE-362 Race condition; CWE-367 Time-of-check time-of-use | Locks and generations on index records ([ADR-0048](decisions/0048-query-yields-the-index-lock.md); GHSA-756j-cgwq-gvwm); the TOCTOU contract H6 stated, not hidden | lockdep, KCSAN, the TLA+ model, the 5-second races of `ISOLATION_PASS` and the Q2e race, `renamewin` |
| CWE-400 Uncontrolled resource consumption; CWE-770 Allocation without limits | Budgets, work allowance, CPU deadline, memcg charging, shrinker (C5) | The suite steps of ADR-0019, ADR-0020, ADR-0027, ADR-0031 |
| CWE-829 Inclusion of functionality from an untrusted control sphere; CWE-494 Download of code without integrity check | Actions pinned by SHA, base images by digest, Python packages by hash; signed releases and packages (C6) | `scripts/check-pins.sh` in CI; Scorecard; verification commands of [security-operations.md](security-operations.md) §4 |

## 6. Residual risks

What this case does not cover, each recorded where its source says:

- **R1. The non-promises of ADR-0011:** no confidentiality against trusted parties or at rest; no
  integrity against changes made behind the layer until the domain's next build (H3); path-based
  LSMs and mount namespaces do not filter unscoped answers (H4, H5); `domain_depth=0` keeps v1's
  timing channel; error codes and counts within a domain are channels (recorded exception R2 of
  [journal 0312](history/0312-stage3-ai-reviews-credentials-and-query2.md)).
- **R2. Completeness:** answers may leave out readable files ([security-property.md](security-property.md) §4).
- **R3. Idmapped mounts are not supported**, by decision; a future change needs its own ADR.
- **R4. Lower-layer and kernel changes:** a new kernel or lower filesystem may change what the
  layer relies on; the matrix of [compatibility.md](compatibility.md) is what was tested, and the
  mainline canary and drift jobs only build.
- **R5. Fairness between users** who hold subordinate uids (journal 0312, R5).
- **R6. Evidence from one host family:** the suites run in VMs and on one dedicated host; S10 on
  other real hardware is open ([security-roadmap.md](security-roadmap.md)).
- **R7. Review:** no independent human review of the kernel code. AI-assisted reviews
  ([journal 0111](history/0111-review-5582e06.md), [journal 0114](history/0114-second-inspection-of-5582e06.md),
  [journal 0144](history/0144-independent-review.md), [journal 0312](history/0312-stage3-ai-reviews-credentials-and-query2.md))
  and an external reviewer's AI-assisted reports ([journal 0215](history/0215-search-only-directories.md),
  [journal 0216](history/0216-domain-record-generation.md)) found defects, all fixed with tests.
- **R8. One maintainer** ([GOVERNANCE.md](../GOVERNANCE.md), "Continuity of access").

A report that any claim above is false goes through [SECURITY.md](../SECURITY.md).
