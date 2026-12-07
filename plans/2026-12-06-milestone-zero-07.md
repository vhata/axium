# Increment 0.7: communications and disconnected autonomy

## Scope and baseline

Start from merged increment 0.6, `789c782` (PR #5). Implement physical
direct radio, a deliberate protocol revision, independent player
controllers and a matched headless demonstration. Keep one parent branch,
`task/milestone-zero-07`, and one PR; merging remains with the user.

The baseline passes 599 product tests, 15 workflow tests, Ruff, strict
mypy and all four package builds. The generic engine remains unchanged.

## Implementation contract

- Add a separate `radio-v1` ruleset composing existing resource mechanics.
  Preserve `resource-v1` and its fixed manufacturing recipe.
- Radio range is a positive interoperable integer. Both endpoints need
  Position and Radio; inclusive Chebyshev distance must fit both ranges.
  Eligibility uses the send tick's starting state, before movement.
- One locally valid transmission is allowed alongside one otherwise-valid
  physical action. Multiple candidates in either allowance reject that
  allowance's candidates without consuming the other allowance.
- An applied transmission means local acceptance only. Missing, self,
  unsuitable and out-of-range recipients cause silent loss, with no
  sender-visible delivery result. This also prevents address probes from
  learning hidden existence through success or allowance differences.
- Payloads use interoperable JSON, at most 1024 canonical UTF-8 bytes and
  nesting depth eight. Sender identity comes from deployment binding.
- A proposal at observation tick n is accepted in committed tick n+1,
  retained pending, and delivered in committed tick n+2. Both immutable
  pending and received state belong to world snapshots and replay.
  Received messages expire on the next successful tick. No wall clock,
  global mailbox, topology or authoritative connectivity flag is exposed.
- Protocol version 4 deliberately rejects older versions. A radio
  observation contains own range and recipient-only messages with sender,
  sent tick and payload. Existing example software moves to version 4.
- Player software owns heartbeats, telemetry age, contact timeouts,
  remembered terrain, return-energy decisions and retained reports.
  Existing deployments continue executing while disconnected.
- Local trusted deployment remains host configuration. Remote updates,
  automatic routing, interference, probabilistic loss, combat, damage,
  persistence, server and UI remain outside this increment.

## Work and review ownership

Separate worktrees own radio mechanics, protocol/authority conversion,
and player software/demonstration. The coordinator owns integration,
documentation, queue edits, publishing and final checks. Each author has
a different reviewing agent; reviewers report findings and authors fix
them. Worker branches never open additional PRs. At most two heavy
validation runs execute concurrently.

Review the combined result for starting-state admission, hidden-state
noninterference, sender binding, isolation, expiration, replay and atomic
publication. Run the full repository gate and executable examples, plus
focused adversarial and matched-scenario checks. Keep independent review
evidence and exact reviewed commits in the PR comment.

## Architectural concerns carried from 0.6

Existing TODO entries already capture conservative contention, unlimited
external base power, explicit action adapters, capability availability,
component field validation, controller coordination/deployment provenance,
protocol evolution, public identities, growing memory and dynamic routes.
PR #5's independent review reports no unresolved correctness findings.
These concerns remain open except for concrete radio-specific portions
implemented here; increment 0.7 does not establish fleet fairness or
universal fallback safety.

Inspection of the fixed manufactured composition also identifies a
separate follow-up: player-selectable/discoverable hardware recipes when
manufactured units need communication or different operational roles.
Do not silently install radios into the existing recipe or invent a
technology tree for this increment. Record that concern in TODO.
