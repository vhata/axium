# Writing documentation

How Axium's documentation is organized, the rules for writing it, and how
to build and preview the site. Hosting, DNS and tooling history are in the
[hosting record](records/DOCS_HOSTING.md).

## Who reads what

Each page has one audience. Decide which before writing, and put the page
in that audience's part of the navigation.

| Reader | They want to | Their pages |
| --- | --- | --- |
| Newcomer | Find out what Axium is and whether to try it | [Home](index.md), [How Axium works](CONCEPTS.md), [What exists today](STATUS.md) |
| Player | Write controllers and play | [Your first controller](GETTING_STARTED.md), [Write your own controller](WRITING_CONTROLLERS.md), [Your starter world](STARTER_WORLD.md), [Controller protocol](CONTROLLERS.md), [Player commands and API](PLAYER.md), [CLI and Python SDK](../packages/client/README.md), [Starter civilization](../civilization-starter/README.md), the world rules ([movement](SPATIAL.md), [cameras](SENSORS.md), [resources](RESOURCES.md), [radio](COMMUNICATIONS.md), [damage](COMBAT.md)) |
| Operator | Install a server and keep a world safe | [Install and run a world](SERVER.md), [Look after a world](OPERATING.md), [Server reference](SERVER_REFERENCE.md), [Upgrade from an older world](UPGRADING.md) |
| Contributor | Change Axium itself | [Development setup](DEVELOPMENT.md), [Architecture](ARCHITECTURE.md), [Simulation kernel](KERNEL.md), [Trusted rules](RULES.md), [Ruleset internals](RULESETS.md), [Runtime internals](RUNTIME.md), [Persistence internals](PERSISTENCE.md), [Quality and review](QUALITY.md), this page |
| Anyone curious about direction | See where the game is going | [Vision](VISION.md), [Game design](DESIGN.md), [Gameplay scenarios](GAMEPLAY_SCENARIOS.md), [Roadmap](ROADMAP.md), [Open questions](OPEN_QUESTIONS.md) |

**Project records** are a separate kind of page: the
[decision log](DECISIONS.md), [development history](DEVELOPMENT_HISTORY.md),
dated specs under `docs/specs/` and evidence under `docs/records/`. They
preserve why things are the way they are and what was measured. They are
written for maintainers and reviewers, they are published, and reader
pages link to them instead of quoting them.

## Rules for reader pages

These apply to every page that is not a project record. The repository's
root `README.md` follows them too.

1. **Open with what the page is for.** Do not open with an
   increment number, a milestone, a decision ID, a package name or what
   changed recently. Project status lives on [What exists today](STATUS.md)
   and history lives in the records.
2. **Define a term where it first appears**, in a clause, or link it to
   [How Axium works](CONCEPTS.md). If a page needs a term that page does
   not define, add it there.
3. **Every command comes with three things:** the directory it is run
   from, what it does, and what the reader should see. Show real output,
   trimmed, wherever the output matters to the next step. Invoke each
   tool the same way on every page. If a command changes or deletes
   something, say so before the command.
4. **Explain numbers and names.** If an example uses entity `4`, seed
   `11` or a limit of six, say where it comes from.
5. **Write rule pages from the player's side.** Say what a controller
   observes and what it can send, with a JSON example of each, what an
   action costs and which results can come back. Module names, class
   names, registries and internal result codes belong on contributor
   pages.
6. **Keep evidence out of explanations.** Experiment set-ups, seeds,
   sample sizes, measurements and acceptance checks go in a page under
   `docs/records/`. The reader page states the rule and links to the
   evidence in one line.
7. **Say a limit once, where the reader needs it.** Do not repeat the
   full trust warning, or lists of features that do not exist, on every
   page. One sentence with a link is enough: link to [Trust and safety](CONCEPTS.md#trust-and-safety) and
   [What exists today](STATUS.md).
8. **A picture has to carry information.** Use a diagram when it shows
   something the text cannot show as clearly. Do not add decorative
   images, captions that only disclaim, or links to view an image at full
   size. Give every diagram a sentence that says what to notice, and
   every image a text alternative. If a diagram is a simplification,
   say so once in that sentence.
9. **One home for each instruction.** There is one tutorial and one
   install procedure. Other pages link to them.
10. **Newcomer, player and operator pages do not link to agent workflow
    files** such as `TODO.md`, `AGENTS.md` or anything under `docket/`.
    Describe the limit in plain words instead. Contributor pages may
    link to them.
11. **Give the page's H1 the same wording as its navigation label.** The
    home page is the exception.
12. **End with where to go next** when the page is a step on a path.

Project records follow only rules 2, 4, 8 and 11, and say when something
they describe has since changed. Do not confuse the player's in-game
notes (`axium backlog`) with this repository's deferred-work queue when
writing about either.

## When behavior changes

Update the page that states the rule, any tutorial step that depends on
it and any diagram that shows it, in the same change. If you measured
something, add or update the record. Keep decisions in the
[decision log](DECISIONS.md) and unresolved choices in
[Open questions](OPEN_QUESTIONS.md).

When a tutorial or operator command changes, run the page's commands
again from a clean shell against a disposable world before review. Player
steps use only what a player can legitimately see; do not reach into the
server's database to make a tutorial work.

## Build and preview the site

The site is built with Zensical 0.1.5 from the Markdown in this
repository. You need Python 3.12 and uv 0.12.17 or later, as for
[development](DEVELOPMENT.md#setup-and-checks). Run these from the
repository root:

```bash
# Build the site into .cache/site/ and fail on broken links or pages:
bash scripts/docs-build.sh

# Serve a live preview at http://127.0.0.1:8001/ (Ctrl-C to stop):
bash scripts/docs-serve.sh

# Run everything the Documentation CI job runs:
bash scripts/docs-check.sh
```

The scripts use a separate Python environment at `.cache/docs-venv/` in
this checkout. They install the locked `docs` group there. Product
checks can sync `.venv/` without removing the renderer. The first docs
build needs network access to download the diagram renderer and fonts.

The preview picks up edits to Markdown as you save, and restarts itself
when the theme or configuration changes. To use another port,
run `bash scripts/docs-serve.sh --dev-addr 127.0.0.1:8002`. The game
server normally uses port 8000.

### What gets published

- Every Markdown file under `docs/`. `docs/index.md` becomes the home
  page; the others keep their repository path, so `docs/SERVER.md` is
  served at `/docs/SERVER/`.
- `packages/client/README.md` and `civilization-starter/README.md`.
- Images and stylesheets under `docs/assets/`.

A new page is published as soon as it exists, but it also needs a place
in the `nav` list in `zensical.toml`.

Write links as ordinary relative paths between repository files. The
build rewrites them for the site and fails if a target is missing. A link
to a file that is not published, such as a source file, becomes a link to
that file on GitHub. The pre-commit hook also checks `#anchor` links
against headings, so renaming a heading can break links from other pages.

Edit the files in the repository. `.cache/docs-source/` and `.cache/site/`
are generated and ignored.

### Formatting

- Fenced `mermaid` blocks for diagrams. They render in the browser and
  follow the light or dark theme.
- Ordinary Markdown tables, and code fences with a language label.
- Do not set `social:` or `edit_url:` in page front matter; the build
  rejects them. A `title:` is allowed.

### Checking your work

A passing build only shows that the site renders. For any change to
content, navigation or styling, open the preview and:

- Read the page from the top as its intended reader would, following its
  links.
- Check diagrams, tables and code blocks in both light and dark themes.
- Narrow the window to phone width. Text should stay readable, and wide
  tables or diagrams should scroll on their own.
- Search for a term the page uses and follow a result.
- At 375 pixels wide, open [How Axium works](CONCEPTS.md) and press Tab
  from the skip link through the header to the article. Focus should
  stay visible and skip links in closed panels. Open the mobile menu
  with Enter, expand Play with Space and Tab to the first tutorial.
  Escape should return focus to the menu button. Repeat with search and
  the page contents button, then check that the sidebars are reachable
  at desktop width.
- Follow one link that leads to a source file on GitHub.

The `Documentation` workflow runs `bash scripts/docs-check.sh` on every
pull request and on `main`, and publishes the site from `main`. See the
[hosting record](records/DOCS_HOSTING.md) for how publication, the custom
domain and rollback work.
