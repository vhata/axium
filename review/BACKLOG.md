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

- [DOCS] `protect-world-recovery-instructions` — **Make backup, restore and format checks safe to repeat.** Exercise missing, populated and unrecognized databases, same-day copies, failed writes and restoration with a disposable volume.
  - Source: review/2026-12-12-0210-full.md, 2026-12-12
  - Starting point: docs/UPGRADING.md:64–84.
  - Findings: `upgrade-zero-version-deletion`, `volume-restore-destroys-fallback`, `same-day-world-backup-nests`

- [DOCS] `guard-world-removal-commands` — **Make reset and uninstall safe from a fresh terminal.** Check unset, stale and correct paths without deleting real data.
  - Source: review/2026-12-12-0210-full.md, 2026-12-12
  - Starting point: docs/GETTING_STARTED.md:46–47,54,503–520 and docs/SERVER.md:609–616.
  - Findings: `uninitialized-world-removal-paths`

- [DOCS] `protect-operator-token-examples` — **Keep management credentials private in HTTP, export and rotation examples.** Verify with dummy data, a loopback proxy, existing output files and a failed producer.
  - Source: review/2026-12-12-0210-full.md, 2026-12-12
  - Starting point: docs/PLAYER.md:404–409 and docs/SERVER_REFERENCE.md:218–241.
  - Findings: `http-examples-bypass-token-protection`, `token-output-reuses-permissions`

- [DOCS] `clarify-world-validation-evidence` — **Explain what validate can prove before restart.** Compare worlds with different player notes and check restart with an interrupted tick.
  - Source: review/2026-12-12-0210-full.md, 2026-12-12
  - Starting point: docs/SERVER.md:517–520, docs/SERVER_REFERENCE.md:140–146 and docs/records/SERVER_VALIDATION.md:78–82.
  - Findings: `session-hash-overstates-world-equality`, `validate-paused-predicts-restart`

- [DOCS] `complete-operator-client-handoff` — **Show how a player connects to a world installed by an operator.** Verify the standalone client from a clean direct install and explain the loopback boundary.
  - Source: review/2026-12-12-0210-full.md, 2026-12-12
  - Starting point: docs/SERVER.md:98–109,226–230 and docs/GETTING_STARTED.md:54–59,108–133.
  - Findings: `operator-handoff-missing-wheel`, `remote-http-handoff-rejected`

- [DOCS] `clarify-player-retries-and-note-writes` — **Explain the risks of repeating a step or closing a stale note.** Check a queued step and an edit between the read and write of a note.
  - Source: review/2026-12-12-0210-full.md, 2026-12-12
  - Starting point: docs/PLAYER.md:308–320 and docs/SERVER_REFERENCE.md:302–306.
  - Findings: `status-cannot-rule-out-pending-step`, `backlog-close-can-undo-edits`

- [DOCS] `make-mobile-navigation-keyboard-accessible` — **Keep keyboard focus visible and the mobile menu and search reachable.** Test Tab, activation, Escape and focus return in a narrow browser with the drawer closed and open.
  - Source: review/2026-12-12-0210-full.md, 2026-12-12
  - Starting point: zensical.toml:72–86, docs/theme/main.html:1–2 and docs/assets/site.css:17–25.
  - Findings: `mobile-focus-enters-hidden-drawer`

- [DOCS] `align-controller-guide-with-runtime` — **Make the controller tutorial and reference agree with protocol 5 and process behavior.** Decode the sample request and check reset, temporary files and varying request sizes.
  - Source: review/2026-12-12-0210-full.md, 2026-12-12
  - Starting point: docs/WRITING_CONTROLLERS.md:169–198.
  - Findings: `pacer-request-invalid-on-wire`, `controller-files-promised-disposable`, `outcomes-cross-controller-replacement`, `request-limit-may-clear`

- [DOCS] `repair-rendered-document-structure` — **Preserve heading levels and numbered steps in generated HTML.** Check one article heading and the complete ordered procedures in the built site.
  - Source: review/2026-12-12-0210-full.md, 2026-12-12
  - Starting point: docs/DEVELOPMENT_HISTORY.md:693–702, docs/DEVELOPMENT.md:274–325 and docs/GETTING_STARTED.md:508–520.
  - Findings: `markdown-changes-rendered-outline`

- [DOCS] `clarify-rule-timing-and-observations` — **Align player and contributor descriptions with rule resolution and observations.** Check contention, delayed messages, starter targets and the fields in real requests.
  - Source: review/2026-12-12-0210-full.md, 2026-12-12
  - Starting point: docs/SPATIAL.md:59–63 and docs/RESOURCES.md:296–313.
  - Findings: `invalid-actions-counted-as-contenders`, `radio-repair-before-delivery`, `heartbeat-age-starts-at-send`, `starter-ownership-and-service-range`, `observation-field-descriptions-drift`

- [DOCS] `align-contributor-evidence-and-examples` — **Match contributor guidance to the actual examples, tests and recorded evidence.** Trace the entry points and check claims against the source and dated records.
  - Source: review/2026-12-12-0210-full.md, 2026-12-12
  - Starting point: docs/DEVELOPMENT.md:329–345 and docs/ARCHITECTURE.md:177–179.
  - Findings: `example-program-scope-overstated`, `camera-area-bound-overstated`, `adapter-test-location-mismatch`, `history-coverage-overstated`, `seed-alone-promises-identical-play`
