# Documentation strategy

Axium's repository is the source of project intent and implemented contracts.
A fresh contributor or coding agent should be able to recover consequential
design rationale, current behavior, experimental evidence, rejected
alternatives and open questions without reading private conversations.

## Reading paths

- **Player:** [Introduction](index.md), [Your first controller](GETTING_STARTED.md),
  [Player workflow](PLAYER.md), [Controllers](CONTROLLERS.md), then the
  relevant mechanic contracts. [Vision](VISION.md) and
  [Gameplay scenarios](GAMEPLAY_SCENARIOS.md) explain the longer-term direction.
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

## Build and preview the documentation

The static site uses **Zensical 0.1.5**, pinned in the optional `docs`
dependency group and `uv.lock`. It adds navigation and search around the
repository's Markdown; the source contracts remain readable on GitHub.
The [introduction](index.md) and [first-controller tutorial](GETTING_STARTED.md)
are entry points, while the detailed references remain authoritative.

Install Python 3.12 and uv 0.12.17 as described in
[Development](DEVELOPMENT.md#setup-and-checks). From the checkout root:

```bash
# Prepare canonical sources and build a strict static site:
bash scripts/docs-build.sh

# Preview on this machine at http://127.0.0.1:8001/axium/:
bash scripts/docs-serve.sh

# Run the standalone documentation validation:
bash scripts/docs-check.sh
```

The wrappers use the locked optional documentation environment. The first
installation needs network access. Generated inputs live in
`.cache/docs-source/` and the static output in `.cache/site/`; both are
ignored. Edit repository files, never the generated copies. Preview refreshes
canonical Markdown and assets as they change. Theme or configuration edits
automatically restart the local preview worker on the same port. Stop it
with Ctrl-C. To choose another loopback port, use
`bash scripts/docs-serve.sh --dev-addr 127.0.0.1:8002`. Axium's game server
is separate and normally uses port 8000.

The wrapper derives `.cache/zensical.yml` from `zensical.toml` so Zensical's
clean operation cannot delete the prepared sources. It selects polling
file watching to avoid empty builds observed with the native watcher on
macOS. The build also verifies every expected page, asset, canonical edit
link and search index; a successful generator exit alone is insufficient.

### Canonical sources and links

The build selects documentation Markdown and assets under `docs/`, plus
`packages/client/README.md` and `civilization-starter/README.md`.
`docs/index.md` becomes the site's home page. Other selected files retain
their repository-relative paths. Preparation rewrites links according to
that mapping; a link to an implementation file or Docket document outside
the site points to its repository source instead. Edit-page links lead
back to the canonical files. Small theme overrides preserve those links,
avoid live repository-statistics requests and load the pinned diagram
renderer. Wide diagrams keep natural-size labels in keyboard-focusable
scroll regions; the theme still supplies their light/dark colors.

Local worlds, credentials, `.docket`, worktrees, environments and generated
output are not content sources. Adding a page or asset requires an explicit
published location and a navigation decision in `zensical.toml`. Keep
mechanical contracts in their existing documents; tutorials explain a task
and link to those contracts rather than copying them into another tree.

Use fenced `mermaid` blocks for diagrams, ordinary Markdown tables and
language-labelled code fences. Store SVG illustrations in `docs/assets/`,
with a descriptive alternative and explanatory text. Wide tables, code and
diagrams may scroll within the page on small screens. Search indexes the
published English documentation locally in the browser; it needs no
external search service. Light/dark selection follows system preference
initially and can be changed in the header. Fonts use the system stack.
Search and interactive diagram rendering need JavaScript; the prose, code
and ordinary navigation are static HTML. Repository links do not fetch live
GitHub statistics.

Mermaid 12.4.1 and its MIT license are pinned by URL, byte length and SHA-256
in `scripts/docs-assets.json`. An uncached build downloads and verifies them
into `.cache/docs-vendor/`, then includes those unchanged assets in the site.
Later builds reverify the cache. A mismatch fails with a diagnostic rather
than accepting changed bytes. Diagram pages load the local renderer; the home page avoids that large
script. A missing local asset cannot silently fall
back to Zensical's floating CDN version. Fonts, search and diagram rendering
need no external requests when browsing the built site over HTTP.

### Generator choice

| Candidate | Fit for this repository |
| --- | --- |
| [Zensical](https://zensical.org/docs/get-started/) | Selected for Markdown, built-in search, Mermaid/theme integration and a Python toolchain compatible with the existing workspace. |
| [Material for MkDocs](https://squidfunk.github.io/mkdocs-material/changelog/) | Not selected for a new site: upstream has announced maintenance ending May 5, 2027. |
| [Sphinx with MyST](https://www.sphinx-doc.org/en/master/usage/markdown.html) | A credible alternative if generated API references, cross-project references or PDF publishing become central; those needs do not justify its additional authoring configuration here. |

Zensical is still developing. Its search interface currently uses English;
searching multilingual content is supported. Arbitrary MkDocs plugins are
not supported, and include processing does not rewrite relative links.
The generated source projection explicitly selects published content and
maps repository paths to site paths without maintaining duplicate documents. See upstream
[search](https://zensical.org/docs/setup/search/),
[configuration](https://zensical.org/docs/setup/basics/#docs_dir) and
[plugin compatibility](https://zensical.org/docs/compatibility/mkdocs/plugins/).

### Validation and publication proposal

The documentation check is an **opt-in local command**. Existing product
checks, hooks and CI policy are unchanged. A successful build establishes
renderability, not correct instructions or a usable website. For changes
to content, diagrams, navigation or styling, also inspect the preview:

- Follow the player, operator and contributor paths and a source-code link.
- Search for a real term such as `immutable` or `pause`, then follow a result.
- Check diagrams, SVG alternatives, tables and code in both themes.
- Use keyboard navigation, the skip link, search and mobile navigation.
- Check a narrow viewport and zoom: content should remain readable without
  forcing the entire page to scroll sideways.
- Exercise the getting-started commands against a disposable world when
  their behavior changes. Keep privileged diagnostics out of player steps.

A proposed automation gate would run `bash scripts/docs-check.sh` on pull
requests and main, with pinned dependencies and build logs retained on
failure. A separate, approval-dependent GitHub Pages workflow could upload
`.cache/site/` with the standard Pages artifact action and deploy that
artifact from main using a protected environment. It would need only
repository read access for builds and narrowly scoped Pages/OIDC permissions
for deployment. Confirm those permissions, triggers and environment rules
before adding any active workflow.

`https://vhata.github.io/axium/` is the configured **proposed** canonical
address and base path, not a claim that a site is published. Enabling Pages,
changing CI policy or publishing publicly requires the user's explicit
approval. Local builds and previews do not perform those actions. Keep
publication on the same reviewed commit as its documentation and preserve
the built artifact if a deployment needs to be reproduced.

For future changes, update the authoritative contract, relevant tutorial,
diagram and reproducible evidence together. Preserve decisions and useful
experimental evidence; do not copy review conversations into reference prose.

## Consolidation

See [Roadmap](ROADMAP.md) for proposed consolidation before the next
major gameplay slice. Triage existing Docket entries against real player
experience and reliability needs, not just their age. A full codebase
review is a separate task. Do not conflate the game's player backlog with
the implementation's deferred work.
