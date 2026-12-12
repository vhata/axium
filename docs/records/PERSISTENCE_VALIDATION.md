# Persistence validation record

This page records what was run to check restart recovery and the
old-world upgrade procedure, and what those runs do and do not establish.
It is for maintainers and reviewers. How the storage works is in
[Persistence internals](../PERSISTENCE.md); the operator's procedure is
[Upgrade from an older world](../UPGRADING.md). Earlier acceptance
evidence for both is in the
[development history](../DEVELOPMENT_HISTORY.md).

## Restart demonstration

`examples/persistence_grid.py` is a fixed local trial of crash recovery.
It is run from the repository root with
`uv run --no-sync python -m examples.persistence_grid`.

### Set-up

| Setting | Value | Where it comes from |
| --- | --- | --- |
| Scenario | `guarded-deposit-v1` | The combat encounter also used by `examples/combat_grid.py`. |
| Ruleset and protocol | `combat-v1`, protocol 5 | The current built-in registry and controller request format. |
| Seed | 11 | The example's fixed seed. |
| Length | 32 ticks | The length of the encounter. |
| Combat policy | `destroy` | The encounter's policy in which the guard is destroyed, so that a retired controller is part of the recovered state. |
| Controllers | `combat-base`, `combat-expedition`, `combat-guard`, each version 2 with memory schema 1 | The encounter's three controllers. Each instance keeps its own memory. |
| Checkpoint interval | 2 ticks | Set by the example so that a checkpoint exists at tick 2. The store's default is 5. |

The databases are created in a temporary directory that the example
removes when it finishes.

### Sequence

1. An uninterrupted run in one process produces the expected final
   session.
2. A fresh child process creates a store and commits through tick 2.
   The tick 2 checkpoint includes a radio message still in transit and
   damaged hardware.
3. A new child attempts tick 3 and exits before the commit. Reopening
   must find tick 2, with no memory or gameplay effect from the attempt.
4. Another child exits after tick 3 commits but before the new session
   is published. That child still reports tick 2. A new process
   recovers tick 3, including the guard's wreckage, its retired
   controller and further damage to the expedition.
5. A final child continues to tick 32. The complete session, private
   memories, previous events and hashes are compared with the
   uninterrupted run. Replay from accepted inputs is checked with
   subprocess launch forbidden.

### Output of one run

Run on 11 December 2026 on macOS arm64 with CPython 3.12.12. The
process IDs differ on every run. Exit codes 71 and 72 are the two
deliberately terminated children. The complete session hash includes
absolute paths to the interpreter and controller, so it can differ
between checkouts.

```text
guarded-deposit-v1; combat-v1; protocol=5; seed=11; ticks=32; policy=destroy
combat-base/expedition/guard=2; memory_schema=1; checkpoint interval=2.
DEVELOPER recovery evidence; no authoritative data enters controller requests.
  initialize: pid=56425, published_tick=2, exit=0
  crash-before: pid=56530, published_tick=2, exit=71
  crash-after: pid=56593, published_tick=2, exit=72
  continue: pid=56674, published_tick=32, exit=0
Tick 2 checkpoint retained pending radio, damaged hardware and private memories.
Pre-commit process loss recovered tick 2; committed unpublished loss recovered tick 3.
Retired guard stayed retired; survivors continued to tick 32 and repaired damage.
Full session equals uninterrupted play; accepted-input replay ran no controllers.
Authoritative snapshot SHA-256: 21d24d1a320f5c6919cf1c3a0527bcfdffe8389ccaa78b1435eb0fba18720954
Complete session SHA-256:       68c7fbdca65a10c4b467e071ce55d8c448a2ae0872aa6de0e6db9d471e06037b
Matter and energy balance under the existing encounter's accounting checks.
Trusted subprocess host effects are outside database rollback guarantees.
```

### Related tests

The persistence and example test suites also cover:

- a manufacturing allocation, its matter cost, and the previous outcome
  that stops a second manufacture after a commit that was never
  published;
- rollback, a lost commit acknowledgement, and real child-process
  termination before and after a management commit.

### What this does not establish

These are fixed local trials with processes and SQLite on one machine.
They show recovery behaviour. They say nothing about game balance,
whether arbitrary controllers are deterministic, or how every filesystem
behaves when power is lost.

## Upgrade procedure walk-through, December 2026

The commands on [Upgrade from an older world](../UPGRADING.md) were run
as written on 9 December 2026, on macOS arm64 with uv 0.12.17 and
CPython 3.12.12. The old build was a separate clone at commit `6505202`.
The new build was a separate clone of `main` at commit `60dc2dd`.

### Checkout path

The old world was created with seed 11 and the `starter-v1` scenario,
the old install guide's values. Before the upgrade it was stepped to
tick 9, one controller was published and deployed with operation ID
`op-factory-1`, and one backlog note was added, so that the world had a
deployment receipt, a catalog entry and a note to carry across.

| Step | Result |
| --- | --- |
| `PRAGMA user_version` on the old and new databases | `2` and `3`. |
| New code's `validate`, `inspect` and `serve` on the old world | `unsupported SQLite schema version; explicit migration required`. |
| Export run by the new installation's Python | `unsupported source implementation; use the preserved 6505202 runtime`. |
| Export run by the old installation's Python | `{"format": "axium-upgrade-v1", "revision": 10, "tick": 9}`. The old data directory was byte-identical to its backup afterwards. |
| `upgrade`, then `validate` | Identical output: `committed_tick` 9, `revision` 11, `paused` true, and the same `snapshot_hash` as the old world reported. |
| `serve`, then the client | `ops status` showed tick 9, paused. `deployments list` showed the two initial installations and `op-factory-1` at revision 8. `backlog list` showed the note. Repeating the `op-factory-1` deployment returned the original receipt. After `ops resume` the world reached tick 10. |
| `management.token` in the old and new worlds | Identical bytes. |
| Restoring the backup to the original path | The old build's `inspect` reported tick 9 and the original session hash. |
| `upgrade` from an installation on CPython 3.12.8 | `upgrade Python runtime (interpreter upgrades unsupported) mismatch`; no destination created. |
| `upgrade` after appending a comment to a rules source file | `upgrade target gameplay, protocol and runtime sources mismatch`; no destination created. |
| `validate` with the handoff directory moved away | Passed. The new world uses its own copy under `history/schema2/`. |

Two fingerprint refusals were also reproduced on a new-format world, by
appending a comment to one source file and running `validate`: a server
file gave `incompatible player initialization`, and a persistence file
gave `implementation identity changed; migration or original
installation required`.

### Docker path

Run with Docker client 29.10.1 and engine 29.5.2 under Colima and Compose 5.8.1. The old
world was created with the old checkout's Compose file and stepped to
tick 6. Two things differed from the page so that the test could not
collide with other Docker objects on the machine: every image, volume,
container and project name carried a test prefix, and the old Compose
project used an override file for its image tag and host port.

| Step | Result |
| --- | --- |
| Pause through `docker compose exec`, then `docker compose stop` | Status showed tick 6, paused. The container was listed as `Exited (143)`. |
| Format check through a read-only mount | `2`. |
| Backup | `source-image.tar` of 70,550,528 bytes and `source-volume.tar` of 133,120 bytes. Unpacking the volume archive into a new volume and running the old image's `inspect` reported tick 6 and the same hashes as the original volume. |
| New volume mounted at `/transfer` before the ownership step | Owned by `0:0`. After one mount at `/data` it was owned by `10001:10001`. |
| Export on standard input | `{"format": "axium-upgrade-v1", "revision": 6, "tick": 6}`. |
| `upgrade`, then `validate` | `committed_tick` 6, `revision` 7, `paused` true. |
| Named container, then `docker exec` client | Tick 6, paused; running after `ops resume`; the same world after `docker stop` and `docker start`. |
| Compose file with the external volume | `ops status` showed the same world. |

A first attempt passed the checkout to the export container as a bind
mount. Colima does not share every host directory with its virtual
machine, and the mount failed, which is why the page sends the script on
standard input. A first attempt at the backup used the bare 64-character
image ID printed by `docker compose images -q`; `docker image save`
rejects that form, which is why the page takes the `sha256:` form from
`docker inspect`.

All Docker objects created for the run were removed afterwards.

### What this does not establish

One small synthetic world on one machine was upgraded on each path. The
run did not cover a large or long-lived world, Linux hosts outside
Colima, Docker Desktop, or a base image that had changed between the two
image builds.
