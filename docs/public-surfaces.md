# Public surfaces: where the project's state is stated

The same facts about MoobFS (what works, what was tested, what was found, who maintains it, what
help is wanted) are stated in many places. `AGENTS.md` asks that a change of state updates every
place that states it, in the same unit of work, so that no surface contradicts another. This file
is the inventory; walk it when closing a batch, a merge, a finding or a publication. Three checks
in CI enforce part of it: `scripts/check-retired-claims.sh` (no claim listed in
`docs/retired-claims.txt` may appear in a current-state document; of `docs/security-roadmap.md`
and `docs/adoption-risks.md`, whose dated history keeps old claims, only the section between
`<!-- current-state -->` and `<!-- /current-state -->` is read, journal 0234), `scripts/site-faq.py --check`
(the FAQ page is generated from `docs/faq.md`) and `scripts/check-matrix-page.sh` (the releases of
`docs/matrix-and-limits.md` equal `scripts/supported-kernels` and the KASAN pins, its links
resolve and it fits on one printed page, journal 0282). Walking it also means closing what is done or
obsolete: issues whose acceptance is met or whose premise no longer holds, finished calls.

Surfaces outside the repository are listed by kind only; their content (posts, drafts, accounts)
stays outside, as `AGENTS.md` asks for outreach. A surface left stale on purpose (for instance
until a coordinated disclosure) is named in the journal of the change, with the reason.

## In the repository

| Surface | States | Update when |
| --- | --- | --- |
| `README.md` and `README.pt-BR.md` (mirror, same facts), with `docs/status.md` and `docs/status.pt-BR.md` (the status detail moved out of the README opening, journal 0197) | status box, numbers, review status, maintainers, how to help, quick start, who it is for and ways to try it | any change of status, tests run, review, numbers, maintainers |
| `site/` (`index.html`, `guide.html`, `plan.html`, `faq.html`) | landing page, test guide, plan, FAQ | same as the README; new markers or steps for the guide |
| `scripts/site-journey.py` → `site/journey.html`, `status.html`, `research.html`, `how.html`, `agent-trials.html`, `comparisons.html` and `site/pt/` (ADR-0015) | milestones, status against `adding-new-filesystems.rst`, research topics, how the project is made, the agent trials, the comparisons | a milestone, a status answer, a research topic or a comparison changes; both languages |
| `docs/comparisons.md` (with `site/comparisons.html` and `site/pt/comparisons.html`) | every measured comparison with alternatives, its conditions, what is not compared yet, the coming comparison harness (journal 0373) | a comparison is measured, rerun or superseded, a competitor is added, the harness's ADR changes status; the site page at once, in both languages |
| `CHANGELOG.md` | changes since the last tag | every relevant change |
| `ROADMAP.md`, `docs/security-roadmap.md` | plan, S-items and their progress | an item starts, progresses or closes |
| `docs/decisions/` (ADR status lines, ADR-0011 findings) | decisions and findings | a decision is taken or replaced; a finding is found or fixed |
| `docs/history/README.md` | journal index | every journal |
| `docs/help-wanted.md`, `CONTRIBUTING.md` | what help is wanted | a call opens or closes |
| `docs/testing.md`, `docs/faq.md`, `docs/when-not-to-use.md`, `docs/compatibility.md`, `docs/operations.md`, `docs/container-integration.md` | what tests prove, answers, limits, compatibility | a test step, a limit or a compatibility decision changes |
| `docs/matrix-and-limits.md` | the one-page kernel matrix and known limitations (stage 2) | a kernel, architecture or lower is added or removed, a suite runs on a new kernel, a limitation appears or closes |
| `docs/assurance-case.md` (journal 0374) and `GOVERNANCE.md` (roles, continuity of access) | threat model, claims and evidence, residual risks; who holds which role and access | a claim, a piece of evidence, a non-promise or a hypothesis of `docs/security-property.md` changes; a role, an owner or an access changes (with `docs/security-operations.md` §1) |
| `SECURITY.md`, `docs/security-operations.md`, `site/.well-known/security.txt` | reporting channel, supported versions, safe harbor, access, incident steps, third-party components | the channel, the supported versions, an owner, a secret, a key, a protection rule or a dependency changes; `security.txt` before its `Expires` date |
| `site/apt/` (public key, `Release` and `Packages`, `expected`, `builds`; `InRelease` is made at deploy), `docs/apt-repository.md`, the key fingerprint in `SECURITY.md`, `docs/security-operations.md` §1, `docs/operations.md` and `vm/apt-test/live.sh` | the published packages and the key that signs them (ADR-0041, ADR-0055) | a version is published or dropped, the key is extended, rotated or revoked; every place that gives the fingerprint at once |
| `docs/references.md` | works used | something new is used (same commit) |
| `python/README.md` (also the PyPI page's text, since `py-v0.1.0` on 2026-12-22, ADR-0059) and the metadata of `python/pyproject.toml` (version, classifiers, URLs) | what the library does, its status, the module version it was tested with, the Python versions its tests pass on | the library's API, status or version changes, it is tested with a new module or Python version; a version already on PyPI keeps its text, so a correction needs a new release |
| `integrations/` (Nautilus/Nemo extension, Dolphin service menus, Thunar actions, `moobfs-fm`), `make fm-install`, the packages `python3-moobfs`, `moobfs-file-manager`, `nautilus-moobfs`, `nemo-moobfs`, `dolphin-moobfs` (`packaging/debian/control`), `docs/tools.md` "moobfs-fm" (ADR-0058) | what a file manager shows of a file and how it searches | the core's display or search rules, a file manager's API, or an install path changes; the store pages below at once |

## On GitHub, outside the tree

| Surface | States | Update when |
| --- | --- | --- |
| Repository description and topics | one-line pitch | the pitch changes |
| Issues with review requests and calls (`help wanted`, `good first issue`) | reading lists, limits, findings, what is asked | a finding, a test or a limit they cite changes |
| Discussions ("Call for reviewers", "Welcome") | calls and status for newcomers | a call is answered, closed or changed |
| Releases and tags | source snapshots and known defects | a tag is made ([tag-checklist.md](tag-checklist.md)) |
| How a release is signed and verified: the header of `.github/workflows/release.yml` and its release notes, `docs/security-operations.md` §4, `scripts/verify-release.sh`, `docs/tag-checklist.md` steps 10 and 11, `SECURITY.md`, `docs/assurance-case.md` C6 | the assets, the signing identity, the provenance form (ADR-0062) and the verification commands | the release workflow, its actions or the verifiers change |
| Security advisories | private reports and their fixes | a fix is merged (then published) |
| The `github-pages` environment: its deployment branches and the secret `APT_SIGNING_KEY` (ADR-0055) | who can sign the apt repository's index | the key is rotated or lost (with the public key and fingerprint in the tree), or the environment's rules change |
| The `pypi` environment (since 2026-12-22, ADR-0059): deployments from `py-v*` tags only, no secret, no administrator bypass; and the tag ruleset "py-v tags" that forbids moving or deleting `py-v*` tags | who can publish the Python library | its tag rule or reviewers change, or the Trusted Publisher on PyPI changes |

## Outside GitHub (content not kept in the repository)

| Surface | Update when |
| --- | --- |
| Project page and posts on professional networks (LinkedIn), fediverse account | a milestone worth announcing; the page's description when the pitch or status changes |
| PyPI project `moobfs` (since 2026-12-22, 0.1.0; ADR-0059): its page (the README of each version), owners, Trusted Publisher and yanked versions | a library version is published or yanked, an owner or the publisher changes; the access table of `docs/security-operations.md` §1 at the same time |
| Mailing-list threads and e-mails awaiting answers | a promise made there is kept or changes (for example a test promised on a list) |
| Working pages for the maintainer (plan maps, studies) and drafts of posts and talks | before publishing a draft, check it against the current state |
| KDE Store page of the Dolphin service menus, and distribution packages of the integrations, once published (ADR-0058; none is published yet) | the service menus, the helper's requirements or the project's status change |
