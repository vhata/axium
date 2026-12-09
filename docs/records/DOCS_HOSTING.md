# Documentation hosting

This page records how the documentation site is built and published, and
why, as of December 2026. It is for whoever maintains the site and its
domain. To write or
preview documentation, read [Writing documentation](../DOCUMENTATION.md)
instead.

## Publication and operation

The public documentation address is **[https://axium.vhata.net/](https://axium.vhata.net/)**.
The canonical URL in `zensical.toml` uses the domain root, with no `/axium/`
prefix. Local preview also serves from `/`.

Merging a reviewed change to `main` starts the
[Documentation workflow](../../.github/workflows/documentation.yml). Its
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

Repository configuration is managed under **Settings > Pages**:

- Source: **GitHub Actions**.
- Custom domain: **axium.vhata.net**.
- **Enforce HTTPS** once GitHub has issued the domain's certificate.
- Under **Settings > Environments > github-pages**, allow deployment from
  the **main branch only**, with no tag rule. The workflow's deployment
  environment links to the URL returned by the Pages deployment action.

Custom Actions publication does not require a source `CNAME` file. The
custom domain is stored in GitHub's Pages settings. See GitHub's
[custom workflow](https://docs.github.com/en/pages/getting-started-with-github-pages/using-custom-workflows-with-github-pages)
and [custom-domain instructions](https://docs.github.com/en/pages/configuring-a-custom-domain-for-your-github-pages-site/managing-a-custom-domain-for-your-github-pages-site).

### Cloudflare DNS and domain verification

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

### Inspect, retry and roll back

The **Actions > Documentation** run records validation, artifact upload and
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

## Link previews

Zensical's native social renderer generates 1200x630 PNG cards and Open Graph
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

## Generator choice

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

## Build internals

`scripts/docs-build.sh` derives `.cache/zensical.yml` from `zensical.toml` so Zensical's
clean operation cannot delete the prepared sources. It selects polling
file watching to avoid empty builds observed with the native watcher on
macOS. The build also verifies every expected page, asset, canonical edit
link and search index; a successful generator exit alone is insufficient.

Edit-page links lead back to the canonical files. Small theme overrides
preserve those links,
avoid live repository-statistics requests and load the pinned diagram
renderer. Wide diagrams keep natural-size labels in keyboard-focusable
scroll regions; the theme still supplies their light/dark colors.

Search indexes the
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
