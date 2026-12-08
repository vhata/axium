# Documentation website

Build from merged context reconciliation (PR #12). Use the existing Markdown
as canonical content; generated staging and site files are disposable build
outputs. This work adds documentation tooling and a first-success tutorial,
not gameplay mechanics or broad backlog remediation.

Evaluate Zensical with a pinned build and real browser evidence. Preserve
technical references and provide player, operator and contributor routes.
Introduce Axium clearly; label implemented functionality and future designs.
Support search, Mermaid, SVG, code, tables and cross-references in accessible
light/dark and mobile presentations.

The build selects an explicit set of repository files, retains their relative
paths, maps excluded implementation links to source, and keeps edit links
pointing at canonical Markdown. It must never collect local world data,
credentials, worktrees or generated content into the site or search index.

Verify the new tutorial against a real local server using an independent
player environment. Validate the built site's navigation, source links,
search result navigation, diagrams, assets, keyboard access, mobile overflow
and theme readability. Run repository gates and independent review for each
author and the integrated result.

Provide opt-in build, preview and validation commands. Describe a proposed
GitHub Pages deployment and automated docs gate. CI policy, hosting activation
and public publication require separate user authorization. The user retains
final review and merging of task/documentation-website's single PR.
