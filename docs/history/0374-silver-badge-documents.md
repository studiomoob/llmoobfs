# 0374 — The four documents the OpenSSF Best Practices silver level was missing

Started: 2026-12-25, 12:16 Brasília time. Ended: 2026-12-25, 12:22 Brasília time (read from
`date`). Status: **done locally, not pushed**: the documents are committed on branch
`claudiofp/silver-and-pinning`, from `origin/main` at `ca430f88`; the badge form is not changed
(the maintainer's step). Written by Claude Code (an AI assistant, a subagent of the coordinating
session) for the maintainer; no human reviewed it yet. Estimated effort: M (the gap reading
estimated S for each of three documents and M for the assurance case). Effort recorded: calendar
time of one session, from 12:16 to 12:22.

## Goal and decision

The project's Best Practices entry (<https://www.bestpractices.dev/projects/15408>) is at the
passing level. A reading of the silver criteria against `main` on 2026-12-25, made outside the
repository, found every silver criterion met or honestly answerable in the form except four,
each needing a document: `roles_responsibilities`, `access_continuity`, `documentation_roadmap`
and `assurance_case` (criteria: references §110). **Decision of the maintainer, 2026-12-25:**
prepare, as local batches, (1) those four documents and (2) the two Scorecard Pinned-Dependencies
fixes (journal 0375). Applying for silver in the form stays the maintainer's.

## Changes

1. `GOVERNANCE.md` "Roles and responsibilities": maintainer, security contact, release manager,
   organization owners, contributors, reviewers and AI assistants, each with who holds it today
   and what it does. One person holds the first three. The maintainer's GitHub login appears
   only as it already does in `.github/CODEOWNERS`.
2. `GOVERNANCE.md` "Continuity of access": for the repository, tags and releases, the site and
   apt key, PyPI, the Best Practices entry and the maintainer's own accounts, whether each
   continues without the maintainer. Read on 2026-12-25 at 12:16:
   `gh api repos/studiomoob/llmoobfs/collaborators --jq '.[].role_name'` gave three `admin`, and
   `gh api 'orgs/studiomoob/members?role=admin' --jq length` gave 3, as the access table of
   `docs/security-operations.md` §1 records; no member login is written. PyPI and the badge entry
   are single-account today and are stated as not yet covered.
3. `ROADMAP.md` "Horizon to 2027-12, and what we will not do": what is already decided or
   proposed, with S/M/L, and eight things the project will not do, each with its ADR or rule.
   The use-driven comparison is described without its item number, because its ADR (0061) and
   roadmap row (E15) are on an unmerged branch; the Debian 6.12.122 row likewise (journal 0369
   on its branch).
4. `docs/assurance-case.md`: assets and adversaries (ADR-0011), trust boundaries, six claims
   with argument and evidence, Saltzer and Schroeder's principles mapped to choices, CWE classes
   mapped to countermeasures and evidence, and eight residual risks. It restates; it decides
   nothing. Linked from `SECURITY.md` (new section "Assurance case"), both READMEs' document table
   and `docs/public-surfaces.md` (new row, with `GOVERNANCE.md`).
5. `docs/references.md` §110: the criteria page and source, Saltzer and Schroeder 1975, the CWE
   entries used. §105 to §109 are taken on unmerged branches (journals 0367, 0371, 0368, 0372,
   0373); this batch takes §110 and journal 0375's ADR takes §111. Journal numbers 0367 to 0373
   are taken or reserved on other branches; this batch takes 0374 and 0375.

## Alternatives

- A separate `MAINTAINERS` or `docs/roles.md` file: rejected; `GOVERNANCE.md` is where the badge
  form already points and where the rules of decision are.
- Writing the continuity section as if a second owner had confirmed it: rejected; the
  confirmation is the maintainer's to obtain, recorded below as pending.
- Putting the assurance case inside `docs/security-property.md`: rejected; that page states one
  property of the query interface, while the criterion asks for the whole project's case
  (supply chain and resource exhaustion included).

## Checks

`make lint`, `sh scripts/check-retired-claims.sh`, `python3 scripts/check-site.py .` and
`git diff --check`: results in the section "Checks run" below. No test of the module is
affected: no code changed.

## Checks run

On this branch, 2026-12-25, on the maintainer's macOS workstation (no VM, no test host):
`make lint` rc 0 (its existing warning that 99 printed markers are claimed by no requirement is
unchanged); `sh scripts/check-retired-claims.sh` printed `RETIRED_CLAIMS_OK`;
`python3 scripts/check-site.py .` printed "Site links valid: 14 HTML pages"; `git diff --check`
clean. Every journal and ADR link of `docs/assurance-case.md` was checked to resolve; the link to
ADR-0062 resolves once journal 0375's commit is on the branch.

## Limitations

- The documents restate other documents; a claim's strength is that of its source. No
  independent human review of the kernel code exists, and the assurance case says so.
- Continuity is not complete: the PyPI project and the badge entry depend on one account.

## Pending (maintainer)

1. Confirm with another organization owner that they would act on the repository if the
   maintainer could not.
2. Add a second owner to the PyPI project `moobfs` (then update `docs/security-operations.md` §1
   and `GOVERNANCE.md`).
3. Optionally give a second account edit rights on the Best Practices entry.
4. Fill the silver form after merge (draft answers kept outside the repository).

## Next step

Review, sign-off and one pull request with journal 0375's batch, when the maintainer decides.
