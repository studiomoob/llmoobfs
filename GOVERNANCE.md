# Governance

MoobFS is maintainer-led by Studio Moob (`@studiomoob`). The current project contact
is Claudio at claudio@studiomoob.com. Contributors propose changes through issues
and pull requests; maintainers make and record final technical and release decisions.

Architecture decisions are recorded in `docs/decisions/`, implementation evidence
in `docs/history/`, and user-facing changes in `CHANGELOG.md`. Proposals do not
become compatibility commitments merely because they appear in a design document.

There are no stable releases yet. A future release must identify a Git commit,
supported kernel, disk-format compatibility and reproducible validation. Changes
to project governance or license policy require explicit maintainer decisions and
must respect existing contributor rights.

For behavior concerns use the conduct policy; for vulnerabilities use the security
policy. Ordinary questions can use issues. Public discussions should remain public
unless privacy or security calls for the documented private contact.

## Repository controls

The main branch requires pull requests, the tool/sanitizer, native-VM and
KASAN/lockdep checks, an up-to-date branch and resolved review conversations.
Force pushes and deletion are disabled. No numeric approval quota
is enforced while the project has a single maintainer; maintainers still review
contributions. A repository ruleset repeats these rules with no bypass actor,
administrators included, and allows only merge commits (journals 0217 and 0364).
GitHub Pages deploys the versioned static site from main through Actions.
Who has access to what, and the incident procedure, are in
`docs/security-operations.md`.

## Roles and responsibilities

Written on 2026-12-25 (journal 0374). The roles below are the ones that exist today, named by
role; one person holds several of them. Nothing here promises a role that nobody holds.

| Role | Who holds it today | Responsibilities |
| --- | --- | --- |
| Maintainer | One person, the project contact above (review requests are routed to the maintainer by `.github/CODEOWNERS`) | Decides scope, priorities and releases; accepts or rejects ADRs; reviews and merges pull requests; adds the DCO sign-off to agent-written commits after review (`AGENTS.md`); runs or delegates the tests a change needs; keeps the public surfaces in step (`docs/public-surfaces.md`) |
| Security contact | The maintainer | Receives private reports (GitHub private vulnerability reporting or the e-mail of `SECURITY.md`), acknowledges and triages them within `SECURITY.md`'s targets, coordinates fixes and advisories, credits reporters; runs the incident procedure of `docs/security-operations.md` §2 |
| Release manager | The maintainer | Follows `docs/tag-checklist.md`: decides a tag, pushes it, checks the release workflow's signed assets and publishes packages (apt, PyPI) |
| Organization owners | The owners of the Studio Moob organization on GitHub, the maintainer among them | Hold administrative access to the repository by inheritance (`docs/security-operations.md` §1); do not take part in day-to-day decisions; are the continuity path below |
| Contributors | Anyone who opens an issue, a pull request, a review or a report | Follow `CONTRIBUTING.md` (DCO sign-off by a person, tests and journal with each change) and the code of conduct; contributors' rights in their contributions are respected (above) |
| Reviewers | Anyone, by invitation in `docs/help-wanted.md` or on their own | Review code or design and report findings publicly or, for vulnerabilities, privately; no review count is required to merge (above). There has been no independent human review of the kernel code yet |
| AI assistants | Tools the maintainer runs (named in each journal, for example Claude Code or Codex) | Prepare code, tests, documents and reviews under `AGENTS.md`, always under the maintainer's review: they commit without a sign-off and never sign with any identity; the maintainer's sign-off certifies the DCO for what they wrote (`AGENTS.md`, `docs/ai-workflow.md`) |

## Continuity of access

What happens if the maintainer cannot act for a week or more (OpenSSF Best Practices
`access_continuity`). Facts as read on 2026-12-25 (journal 0374); the access table of
`docs/security-operations.md` §1 is the record and is re-read before each tag.

| Access | Who holds it | Continues without the maintainer? |
| --- | --- | --- |
| The GitHub repository: issues, pull requests, merges, settings | The three owners of the hosting organization, as repository administrators by inheritance (no direct collaborator) | **Yes.** Any owner can triage and close issues, merge a pull request that passes the required checks (no approval quota), and change settings |
| Tags and releases | Anyone with push access (the three administrators) | **Yes.** `.github/workflows/release.yml` runs on a pushed `v*-experimental` tag and signs with the workflow's identity (keyless Sigstore); no private key is needed |
| The site and the apt repository (GitHub Pages, `https://studiomoob.github.io/llmoobfs/`; no custom domain) | Deployed from `main` by `.github/workflows/pages.yml`; the apt signing key exists only as the environment secret `APT_SIGNING_KEY` (ADR-0055) | **Yes** for deploys: a merge to `main` signs the index with the stored key. If the key is lost or must be rotated, any administrator can make a new one and replace the secret (`docs/apt-repository.md`) |
| The Python library on PyPI (`moobfs`) | One PyPI account, the maintainer's; publishing is by Trusted Publishing from the `pypi` environment on a `py-v*` tag | **Partly.** An administrator can publish a new version by pushing a `py-v*` tag, with no PyPI login. Adding an owner, yanking a version or changing the publisher needs the one PyPI account: **not yet covered** |
| The OpenSSF Best Practices entry (project 15408) | The maintainer's account on bestpractices.dev | **Not yet covered**: no second account has edit rights (to be confirmed by the maintainer) |
| The maintainer's kernel.org account and the dedicated benchmark host | The maintainer | **No.** Neither is needed to maintain, release or publish the project; the benchmark host is needed only for benchmark campaigns |

Pending, recorded in journal 0374: (1) the maintainer confirms with another organization owner
that they would act on the repository in the maintainer's absence; (2) a second owner is added to
the PyPI project; (3) a second account is given edit rights on the Best Practices entry. Until
then the project has a bus factor of one for knowledge of the kernel code, and the rows marked
"not yet covered" are true. No credential is written here or anywhere in the repository.
