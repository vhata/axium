# Review backlog

Only findings promoted from whole-codebase reviews belong here. Entries are
ready for separate work and carry a `Findings:` line identifying the raw
findings. Follow the [queue guide](../docket/TODO_GUIDE.md) and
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

- [TOOLING] `derive-gate-package-lists-from-the-workspace` — **Make pytest, mypy and Ruff pick up every workspace package without a hand-edited list.** A new package would pass the gate without being collected or type-checked.
  - Source: review/2026-12-11-0651-full.md, 2026-12-11
  - Starting point: pyproject.toml (`testpaths`, mypy `files`, `known-first-party`); scripts/tests/test_workflow.py.
  - Findings: `pytest-mypy-package-lists-hand-maintained`

- [TOOLING] `make-client-failures-match-their-documented-codes` — **Bring the client CLI and transport failures in line with the documented exit codes and error codes, with tests.** Three reproduced cases report the wrong thing and the server-error and write paths are untested.
  - Source: review/2026-12-11-0651-full.md, 2026-12-11
  - Starting point: packages/client/src/axium_client/cli.py (`main`); packages/client/src/axium_client/transport.py (`Transport.request`); packages/client/tests/test_client_cli.py.
  - Findings: `cli-traceback-on-unencodable-stdout`, `client-timeout-bounds-each-read-not-the-request`, `client-reports-interrupted-body-as-invalid-response`, `client-cli-server-error-and-write-paths-untested`

- [RULES] `make-combat-and-adapter-tests-fail-on-regression` — **Rewrite the combat and adapter assertions that cannot fail and cover the documented rejection paths.** Mutants that drop the distance and hardware checks on recovery pass the current tests.
  - Source: review/2026-12-11-0651-full.md, 2026-12-11
  - Starting point: packages/rules/tests/test_combat.py; packages/rules/tests/test_integrity.py; packages/rules/tests/test_controller.py; packages/rules/tests/test_combat_controller.py.
  - Findings: `rules-tests-assertions-blind-to-regression`, `combat-rejection-paths-untested`

- [TOOLING] `fix-combat-example-controller-memory` — **Make the combat example controller forget stale blockers and idle on null memory.** It can strand a unit in a corridor and crashes on a reset deployment.
  - Source: review/2026-12-11-0651-full.md, 2026-12-11
  - Starting point: examples/controllers/combat_controller.py (`remember`, `decide`).
  - Findings: `combat-controller-remembers-blockers-forever`, `combat-controller-asserts-on-null-memory`

- [TOOLING] `test-package-import-boundaries` — **Assert each package's allowed imports, including the absence of clock imports in the kernel and rules.** Only the protocol package has such a test, and one shared environment hides a stray import.
  - Source: review/2026-12-11-0651-full.md, 2026-12-11
  - Starting point: packages/protocol/tests/test_protocol.py (`test_protocol_has_no_authoritative_imports`).
  - Findings: `import-boundaries-tested-for-protocol-only`, `kernel-wall-clock-test-is-weak`

## Unprioritized
