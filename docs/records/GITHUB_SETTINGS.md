# GitHub settings record

This page records what the repository's settings on GitHub were when
they were inspected. It is for maintainers and reviewers who need to
know which rules GitHub enforces and which are only followed by
convention. Nothing in the repository sets these values; they are
changed by the owner on GitHub. The checks and the review process are
described in [Quality and review](../QUALITY.md).

## Read on December 10, 2026

Read with `gh api repos/vhata/axium`,
`gh api repos/vhata/axium/branches/main/protection` and
`gh api repos/vhata/axium/rulesets`.

| Setting | Value |
| --- | --- |
| Visibility | Public |
| Branch protection on `main` | None (`Branch not protected`) |
| Repository rulesets | None |
| Merge methods allowed | Squash only. Merge commits and rebase merges are off. |
| Squash commit title | `PR_TITLE` |
| Squash commit message | `PR_BODY` |
| Delete head branch after merge | On |

With these values, a merged pull request becomes one commit on `main`
whose subject is the pull request's title and whose body is its
description. Because `main` has no protection and no rulesets, GitHub
itself does not require passing checks or a review before a merge or a
push. That the owner merges, and only after review and green checks, is
a rule of the [workflow contract](../../docket/CONTRACT.md), not
something GitHub enforces.

## Earlier snapshot, December 5, 2026

This is the description that stood in [Quality and review](../QUALITY.md)
from the change that set up the workflow, committed on December 5,
2026. It has since changed, as the table above shows.

- `main` had no branch protection and no rulesets.
- All three merge methods were enabled.
- Automatic deletion of head branches was off.
- The squash defaults were `COMMIT_OR_PR_TITLE` for the title and
  `COMMIT_MESSAGES` for the message.

The same text said that local setup does not change hosting settings,
and that a separate reviewed proposal would record the exact API
payloads for the owner to approve. This record does not include that
proposal.

## Keeping this page current

Add a dated section when the settings are read again, and leave the
older sections in place.
