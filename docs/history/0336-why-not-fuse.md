# 0336 — Technical grounds for not using FUSE (ADR-0052)

Started 2026-12-12 13:35, ended 13:55 (Brasília time); effort about 20 minutes, against an estimate
of S (hours).

## Goal

ADR-0001 records that FUSE "was explicitly discarded by the user" and gives no reason. The kernel's
`adding-new-filesystems.rst` asks a new filesystem why FUSE is not sufficient, and the project's
checklist marked that row *partly*. Record the technical grounds, and what would make them wrong.

## Decision

[ADR-0052](../decisions/0052-why-not-fuse.md), accepted by the maintainer on 2026-12-12. ADR-0001
stands; it gets a dated note pointing to ADR-0052. The grounds:

1. permission decisions need the caller's full credentials (groups, capabilities, user namespace,
   ACLs, LSM), which a FUSE request does not carry (`struct fuse_in_header`: uid, gid, pid);
2. a FUSE daemon serving several users acts for them with its own privilege (passthrough setup
   requires `CAP_SYS_ADMIN`), the confused-deputy pattern of stacked-filesystem CVEs;
3. the workload is metadata (lookups, attributes, index queries), which FUSE passthrough (6.9) does
   not cover and io_uring (6.14) makes cheaper but not free;
4. LSM labelling, memcg charging and idmapped mounts apply to the module by themselves.

The advantages of FUSE are kept in the ADR and in `docs/when-not-to-use.md`: crash isolation, no
root or module signing, unprivileged containers.

## Alternatives

- Leave ADR-0001 as it was: rejected, since the checklist row has no reason a reviewer can weigh.
- Claim a performance advantage: rejected; nothing has been measured. Roadmap item E10 (P2 / M, no
  `layer/`, after the stage-3 campaign) builds a minimal FUSE passthrough layer and runs the
  benchmark workloads on both; ADR-0052 is revisited if FUSE comes close and the permission model can
  be met without a privileged daemon.

## Changes

- `docs/decisions/0052-why-not-fuse.md` (new); a note in ADR-0001.
- `docs/adding-new-filesystems-checklist.md`: the FUSE row cites ADR-0052 and E10, still *partly*.
- `scripts/site-journey.py` and the regenerated `site/status.html`, `site/pt/status.html`: the status
  answer gives the grounds, in both languages.
- `ROADMAP.md` E10; `docs/references.md` §81; `CHANGELOG.md`.

## Evidence

The FUSE versions were checked against the pull requests of 6.9 and 6.14 and the kernel's
documentation (references §81). The journals cited by the ADR (0094, 0180, 0181, 0330) were read
for what they state.

## Limitations

No measurement. The FUSE argument rests on the design and the interfaces, not on numbers.

## Next

E10 after the stage-3 campaign.
