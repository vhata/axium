# Review backlog

Only findings promoted from codebase or documentation review snapshots
belong here. Entries are ready for separate work and carry a `Findings:`
line identifying the raw findings. Follow the [queue guide](../docket/TODO_GUIDE.md) and
[review guide](../docket/CODE_REVIEW_GUIDE.md). Ordinary follow-ups belong in
[TODO.md](../TODO.md).

## P0 Critical

## P1 High

## P2 Normal

- [TOOLING] `agree-pause-behaviour-after-a-failed-open` — **Make the operator pages and the server agree on whether a world that failed to open comes back paused.** After an implementation-identity or schema failure a running world resumes ticking once the code is restored, while the pages promise a pause; the owner chooses which side changes.
  - Source: review/2026-12-11-0651-full.md, 2026-12-11
  - Starting point: packages/server/src/axium_server/coordinator.py (`Coordinator._fail`); docs/SERVER.md; docs/SERVER_REFERENCE.md.
  - Findings: `failed-open-not-always-paused`

## P3 Low

## Unprioritized
