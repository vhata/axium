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
- **Operator:** [Server](SERVER.md), [Upgrading](UPGRADING.md),
  [Persistence](PERSISTENCE.md), then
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

# Preview on this machine at http://127.0.0.1:8001/:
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

### Link previews

Zensical's native social renderer generates 1200×630 PNG cards and Open Graph
and Twitter card metadata for each published page. URLs use the canonical
HTTPS site address. The homepage has an explicit title in its Markdown
frontmatter; page titles and descriptions remain content inputs, not copies
in a separate preview template. The site description supplies the fallback.

The renderer uses the Roboto Regular/Bold files and Apache 2.0 license pinned
by upstream commit, byte length and SHA-256 in `scripts/docs-assets.json`.
Preparation verifies those files and populates `.cache/docs-social/fonts/Roboto/`
before rendering, avoiding Zensical's default Google Fonts download. Extra or
changed cached fonts fail the build. Browser text still uses system fonts.
The build accepts the native default layout and pinned Roboto family only.
Page-level `social` overrides and custom layouts are rejected before rendering;
use ordinary title/description frontmatter for page-specific copy. Changing
the font or layout requires updating the validated input contract.

The dedicated font cache survives a generator clean build. Card caching is
disabled because the native cache key does not include font bytes; render
errors are fatal. Generated PNGs remain in ignored `.cache/site/` output.
The documentation gate checks every page's social metadata, public image URL
and image dimensions. Inspect the generated homepage and a nested page's
card when changing titles, descriptions, fonts or layout. After publication,
check the live HTML and image responses; a locally rendered card is not proof
of a particular chat application's unfurl. Chat services can cache earlier
previews and may need a refresh after the new build is published.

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

### Validation

The `Documentation` workflow runs `bash scripts/docs-check.sh` on pull
requests and pushes to `main`. Run the same command locally before review.
The product gate and local hooks remain separate. A successful build
establishes renderability, not correct instructions or a usable website. For changes
to content, diagrams, navigation or styling, also inspect the preview:

- Follow the player, operator and contributor paths and a source-code link.
- Search for a real term such as `immutable` or `pause`, then follow a result.
- Check diagrams, SVG alternatives, tables and code in both themes.
- Use keyboard navigation, the skip link, search and mobile navigation.
- Check a narrow viewport and zoom: content should remain readable without
  forcing the entire page to scroll sideways.
- Exercise the getting-started commands against a disposable world when
  their behavior changes. Keep privileged diagnostics out of player steps.

### Publication and operation

The public documentation address is **[https://axium.vhata.net/](https://axium.vhata.net/)**.
The canonical URL in `zensical.toml` uses the domain root, with no `/axium/`
prefix. Local preview also serves from `/`.

Merging a reviewed change to `main` starts the
[Documentation workflow](../.github/workflows/documentation.yml). Its
read-only build job validates the canonical sources with locked Python
dependencies and pinned Mermaid bytes. Only a successful main build uploads
`.cache/site/` using the standard Pages artifact action. The deployment job
publishes that same artifact without checking out or executing repository
code. It has `pages: write` and `id-token: write`; its `contents: read`
permission is used only to check the current main commit. PRs receive no
publication job, Pages upload or deployment credentials.

Main workflow runs are serialized without cancelling an active publication.
Immediately before deployment, the job skips a commit that is no longer the
main head, including a manually rerun historical build. PR runs may cancel
superseded validation. Manual dispatch from a branch other than main can
validate but cannot publish. Artifact retention is seven days; the deployed
site remains available after the workflow artifact expires.

Only the generated site directory is uploaded. Fresh hosted checkouts and
the source projection exclude local worlds, credentials, `.docket`, worktrees
and environments. Generated inputs, site files and downloaded vendor assets
stay ignored; publication does not commit them to a source branch. The
workflow uses commit-pinned official actions and no personal access token.

Repository configuration is managed under **Settings → Pages**:

- Source: **GitHub Actions**.
- Custom domain: **axium.vhata.net**.
- **Enforce HTTPS** once GitHub has issued the domain's certificate.
- Under **Settings → Environments → github-pages**, allow deployment from
  the **main branch only**, with no tag rule. The workflow's deployment
  environment links to the URL returned by the Pages deployment action.

Custom Actions publication does not require a source `CNAME` file. The
custom domain is stored in GitHub's Pages settings. See GitHub's
[custom workflow](https://docs.github.com/en/pages/getting-started-with-github-pages/using-custom-workflows-with-github-pages)
and [custom-domain instructions](https://docs.github.com/en/pages/configuring-a-custom-domain-for-your-github-pages-site/managing-a-custom-domain-for-your-github-pages-site).

#### Cloudflare DNS and domain verification

For the `vhata.net` zone, configure:

| Type | Name | Value | Proxy / TTL |
| --- | --- | --- | --- |
| CNAME | `axium` | `vhata.github.io` | DNS only / Auto |
| TXT | `_github-pages-challenge-vhata` | GitHub-generated verification value | DNS only / Auto |

The CNAME target has no scheme, repository path or trailing `/axium/`.
Reserve the custom domain in repository Pages settings before pointing DNS
at GitHub. In the vhata account's [Pages settings](https://github.com/settings/pages),
verify `vhata.net`; verification of the apex also covers `axium.vhata.net`.
GitHub displays the account-specific TXT value after **Add a domain**.
Use that exact value, then click **Verify** after DNS resolves. Keep the TXT
record after verification. If the domain is already verified, retain its
existing verification record. This TXT record proves ownership; it does not
route traffic. See [GitHub's verification procedure](https://docs.github.com/en/pages/configuring-a-custom-domain-for-your-github-pages-site/verifying-your-custom-domain-for-github-pages).

The GitHub API can report certificate issuance as pending while DNS changes
propagate. Wait for certificate availability, enable HTTPS enforcement, then
verify TLS without bypassing certificate checks. Keep the Cloudflare record
DNS-only so these checks reach GitHub Pages directly.

#### Inspect, retry and roll back

The **Actions → Documentation** run records validation, artifact upload and
deployment separately. A failed build cannot replace the published site;
validation failure logs are retained for seven days. From an authenticated
operator checkout, inspect runs or request a fresh main build:

```bash
gh run list --workflow documentation.yml --branch main --limit 5
gh workflow run documentation.yml --ref main
# Substitute the run ID printed by the run list:
gh run watch RUN_ID --exit-status

gh api repos/vhata/axium/pages \
  --jq '{build_type,cname,html_url,https_enforced,https_certificate}'
dig +short CNAME axium.vhata.net
dig +short TXT _github-pages-challenge-vhata.vhata.net
curl --fail --head https://axium.vhata.net/
```

When an artifact expires, dispatch a fresh main build rather than rerunning
only the deployment job. Roll back through a reviewed revert on main so the
source, canonical links and published output agree; an old workflow rerun
is deliberately not a rollback mechanism. Disabling the `Documentation`
workflow stops future automatic publications, but leaves the existing site
online. Unpublishing the site requires a separate Pages settings action and
coordination with the domain's DNS owner.

After the first publication, domain changes or theme/tooling changes, inspect
the actual HTTPS site as well as the local build: follow navigation and
repository/edit links, search and open a result, view diagrams in both
themes, and inspect canonical URLs and asset requests. The canonical link
and sitemap must use `https://axium.vhata.net/`; no asset or navigation path
should depend on the old `/axium/` prefix.

For future changes, update the authoritative contract, relevant tutorial,
diagram and reproducible evidence together. Preserve decisions and useful
experimental evidence; do not copy review conversations into reference prose.

## Consolidation

See [Roadmap](ROADMAP.md) for proposed consolidation before the next
major gameplay slice. Triage existing Docket entries against real player
experience and reliability needs, not just their age. A full codebase
review is a separate task. Do not conflate the game's player backlog with
the implementation's deferred work.
