# Documentation strategy

Axium's repository is the source of project intent and implemented contracts.
A fresh contributor or coding agent should be able to recover consequential
design rationale, current behavior, experimental evidence, rejected
alternatives and open questions without reading private conversations.

## Reading paths

- **Player:** [Vision](VISION.md), [Gameplay scenarios](GAMEPLAY_SCENARIOS.md),
  [Player workflow](PLAYER.md), [Controllers](CONTROLLERS.md), then the
  relevant mechanic contracts.
- **Operator:** [Server](SERVER.md), [Persistence](PERSISTENCE.md), then
  [Quality](QUALITY.md) and [Development](DEVELOPMENT.md).
- **Contributor:** [Design](DESIGN.md), [Architecture](ARCHITECTURE.md),
  [Decisions](DECISIONS.md), [Roadmap](ROADMAP.md),
  [Open questions](OPEN_QUESTIONS.md) and
  [Development history](DEVELOPMENT_HISTORY.md).

The mechanic documents cover [kernel](KERNEL.md), [rules](RULES.md),
[spatial](SPATIAL.md), [sensors](SENSORS.md), [resources](RESOURCES.md),
[communications](COMMUNICATIONS.md) and [combat](COMBAT.md).
The roadmap and scenarios are directions, not promises of implemented
features. The decision log distinguishes agreed and proposed policy.

## Design rationale to retain

The world defines capabilities and consequences; players define success.
The interesting failures are engineering problems: a stranded unit can
be powered but waiting for impossible contact, a blind expedition can
return using remembered terrain, and an intact hostile can be immobilized
without being destroyed. Do not impose arbitrary code-size restrictions,
mandatory kill conditions or omniscient player UI.

Software development belongs in an independent civilization repository.
The game owns authoritative state; player knowledge is an observation,
report, remembered fact or explicit management receipt, not world truth.
Host execution limits are not gameplay limits or security isolation.

The initial policies are deliberately small. Conservative contention,
fixed recipes, fixed radio payloads and binary damage thresholds are
revisable ruleset choices, not laws of the generic kernel. Keep evidence
of trade-offs rather than optimizing or generalizing prematurely.

## Visual and experimental evidence

Place diagrams next to the authoritative contract they explain. Prefer
versioned Mermaid for flows and timelines, SVG for physical/visual
illustrations, and accessible captions/text alternatives. Distinguish
conceptual diagrams from exact traces. Preserve experiment data, units,
scenario and software versions, seed sets, sample counts and limitations;
generate charts from those records where practical. The small fixed
experiments in the mechanic contracts and development history establish
behavior, not general balance.

For example, the 0.8 encounter reports delivered matter 0/4/4,
expedition energy spent 1/21/17 and repair matter 0/1/2 for
avoidance/incapacitation/destruction.
Subtracting repairs gives 0/3/2 net delivered matter, a derived metric
rather than an engine score. See [Combat](COMBAT.md).

The 0.9b sample grew from 28,672 to 9,863,168 bytes over 611 committed
ticks. The derived average is about 16,096 bytes/tick. At a nominal
five-second cadence that is about 278 MB/day or 8.34 GB per 30 days,
assuming unchanged workload and linear growth. This is an extrapolation,
not a storage bound. Startup currently verifies retained history from
origin. See [Development history](DEVELOPMENT_HISTORY.md) for evidence
and [Persistence](PERSISTENCE.md) for the contract.

## Documentation website (proposed)

Build a static searchable site now, alongside the remaining First Contact
work. Organize navigation around getting started, world mechanics, player
engineering, reference (protocol, actions, HTTP, CLI, SDK), operations and
contributor/design material. Provide an actual first-controller tutorial
and clearly label future mechanics. Reuse canonical Markdown; avoid
duplicating reference contracts in a separate content tree.

Evaluate a current Markdown-first generator (Zensical is a candidate;
the choice is not ratified). Verify representative Mermaid diagrams,
cross-links, search, code blocks, tables, navigation, accessibility and
local preview before choosing. Use a reproducible pinned build, keep
generated output out of source control, and propose a documentation build
gate and static hosting such as GitHub Pages. Publishing and CI policy
changes require explicit authorization under Docket.

For future changes, update the authoritative contract, relevant tutorial,
diagram and reproducible evidence in the same reviewed change. Do not
copy every review chat verbatim or treat a successful build as evidence
that the content is accurate.

## Consolidation

See [Roadmap](ROADMAP.md) for proposed consolidation before the next
major gameplay slice. Triage existing Docket entries against real player
experience and reliability needs, not just their age. A full codebase
review is a separate task. Do not conflate the game's player backlog with
the implementation's deferred work.
