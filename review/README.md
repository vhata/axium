# Review index

Whole-codebase reviews are immutable snapshots. The newest snapshot is the
finding inventory; a later incremental review verifies fixes and records
closure. Follow the [review guide](../docket/CODE_REVIEW_GUIDE.md) and
[project review inputs](../docs/QUALITY.md#review-inputs). Promoted work lives
in [BACKLOG.md](BACKLOG.md).

Independent reviews of individual changes do not establish a codebase
baseline; only the snapshots listed here do.

| Review (UTC) | Type | Reviewed commit | Open findings at close |
| --- | --- | --- | --- |
| [2026-12-11 06:51](2026-12-11-0651-full.md) | Full | `107130f` | 56 |

## Pending reconciliation

Record independently verified fixes here when a later codebase review still
needs to reconcile their findings. Keep the newest review first in the index.

| Finding | Fix commit (and PR when present) | Reviewer | Evidence |
| --- | --- | --- | --- |
| `pytest-mypy-package-lists-hand-maintained` | `9da43d8` [#24][pr24] | Client author | The old package list failed all three workspace discovery cases. |
| `cli-traceback-on-unencodable-stdout` | `9da43d8` [#24][pr24] | Rules test author | Unicode JSON round-tripped through ASCII output. |
| `client-timeout-bounds-each-read-not-the-request` | `9da43d8` [#24][pr24] | Rules test author | A continuous stream outlasted the socket timeout, as documented. |
| `client-reports-interrupted-body-as-invalid-response` | `9da43d8` [#24][pr24] | Rules test author | Interrupted success and conflict responses returned `connection_failed`. |
| `client-cli-server-error-and-write-paths-untested` | `9da43d8` [#24][pr24] | Rules test author | Mutations to write requests and exit codes broke the client tests. |
| `rules-tests-assertions-blind-to-regression` | `9da43d8` [#24][pr24] | Example controller author | The revised rules and adapter cases caught all eleven test mutations. |
| `combat-rejection-paths-untested` | `9da43d8` [#24][pr24] | Example controller author | Focused refusal cases check accounting and public outcomes. |
| `combat-controller-remembers-blockers-forever` | `9da43d8` [#24][pr24] | Rules test author | A visible occupancy mutation failed the new controller tests. |
| `combat-controller-asserts-on-null-memory` | `9da43d8` [#24][pr24] | Rules test author | Reset memory produced an idle action list and a diagnostic. |
| `import-boundaries-tested-for-protocol-only` | `9da43d8` [#24][pr24] | Client author | Forbidden imports failed checks in all seven packages. |
| `kernel-wall-clock-test-is-weak` | `9da43d8` [#24][pr24] | Client author | Imports via `timeit`, `_datetime` and `_pydatetime` were detected. |
| `runtime-killpg-eperm-on-exited-leader` | `8b58e50` [#23][pr23] | Recovery test author | All ten immediate exits at the output limit returned the expected diagnostic on macOS. |
| `controller-nesting-stalls-tick` | `8b58e50` [#23][pr23] | Recovery test author | Depths 59 and 60 preserved memory and allowed another controller to progress through replay. |
| `runtime-tempdir-cleanup-can-raise` | `8b58e50` [#23][pr23] | Recovery test author | An injected directory removal error produced a failed invocation. |
| `publish-parser-overflow-fails-world` | `8b58e50` [#23][pr23] | Client author | Parser exhaustion returned 422 and the next publication succeeded. |
| `bom-source-rejected` | `8b58e50` [#23][pr23] | Client author | A controller with a UTF-8 byte-order mark ran and preserved its file hash. |
| `client-sends-token-through-env-proxy` | `8b58e50` [#23][pr23] | Recovery test author | The synthetic token reached only the intended listener. |
| `client-accepts-cleartext-http-to-any-host` | `8b58e50` [#23][pr23] | Recovery test author | Non-loopback HTTP addresses failed before connection. |
| `recovery-continuation-checks-untested` | `8b58e50` [#23][pr23] | Client author | Rehashed records caught mutations to continuation and replay checks. |
| `malformed-snapshot-test-accepts-bare-valueerror` | `8b58e50` [#23][pr23] | Client author | Leaking a plain `ValueError` failed the malformed snapshot tests. |
| `transport-and-credential-rules-untested` | `8b58e50` [#23][pr23] | Client author | Mutations broke the credential, body and queue tests. |

[Independent review and validation for #23][pr23]

[pr24]: https://github.com/vhata/axium/pull/24#issuecomment-7642763800
[pr23]: https://github.com/vhata/axium/pull/23#issuecomment-7641713711

## Documentation and website reviews

These reviews cover the reader paths and publishing tools. The first
table remains the baseline for whole-codebase reviews and reconciliation.

- [2026-12-12 02:10 UTC](2026-12-12-0210-full.md) at `8b58e50` covered
  all 44 published pages and the root README. It added 28 open findings.
