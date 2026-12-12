# User-visible interfaces in the style of Documentation/ABI

Status: **draft** under [ADR-0050](../decisions/0050-requirements-and-contracts.md) (proposed
2026-12-12). One file per interface, with the fields of the kernel's `Documentation/ABI`
(`What`, `Date`, `KernelVersion`, `Contact`, `Description`, `Users`) and a `Stability` field. As
in the kernel, the directory is the stability level:

- `stable/`: no entry yet. An interface enters it only from the first release not marked
  experimental, under the rules of [compatibility.md](../compatibility.md) §3.
- `testing/`: every interface today. The ioctls and the `user.moob.*` encoding are experimental
  (`docs/compatibility.md` §3): they may change in any release, each change listed in
  `CHANGELOG.md` under its own heading.
- `obsolete/`, `removed/`: none yet. Rule 3 of §3 (one release documented as deprecated, and
  `GET_INFO` says so) applies once the interface is stable.

Fields as used here, since MoobFS is out of tree:

- `Date`: the commit date that introduced the interface (`git log -S` on `include/`).
- `KernelVersion`: the first MoobFS release that shipped it, not a Linux release; the Linux
  kernels it builds on are those of [compatibility.md](../compatibility.md) §1.
- `Users`: programs in this repository that issue it; outside users are welcome to be listed.

The behavior each entry describes is stated in the specifications it cites. The requirements
that verify it are in [`docs/requirements/requirements.yaml`](../requirements/requirements.yaml).
