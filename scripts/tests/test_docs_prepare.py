"""Regression coverage for documentation projection, not prose assertions."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from scripts.docs_prepare import STAGING, prepare, rewrite_markdown, rewrite_url, source_map


class DocumentationProjectionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.write("docs/index.md", "# Start\n\n[World](RULES.md#world)\n")
        self.write("docs/RULES.md", "# Rules\n\n## World\n")
        self.write("packages/client/README.md", "# Client\n")
        self.write("civilization-starter/README.md", "# Starter\n")

    def write(self, path: str, content: str) -> None:
        destination = self.root / path
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(content)

    def test_allowlist_and_relocation_preserve_canonical_sources(self) -> None:
        self.write("docs/assets/diagram.svg", "<svg/>")
        self.write("docs/assets/site.css", "body {}")
        self.write("docs/assets/secret.token", "DO NOT PUBLISH")
        self.write("docs/.private/note.md", "DO NOT PUBLISH")
        self.write(".local/world/management.token", "DO NOT PUBLISH")
        self.write(".docket/review.md", "DO NOT PUBLISH")
        self.write(".worktrees/other/docs/README.md", "DO NOT PUBLISH")
        original = (self.root / "docs/index.md").read_bytes()
        sources = prepare(self.root)
        self.assertEqual(len(sources), 6)
        self.assertEqual((self.root / "docs/index.md").read_bytes(), original)
        projected = (self.root / STAGING / "index.md").read_text()
        self.assertIn("[World](docs/RULES.md#world)", projected)
        self.assertIn("https://github.com/vhata/axium/edit/main/docs/index.md", projected)
        self.assertFalse((self.root / STAGING / "docs/index.md").exists())
        all_output = b"".join(
            path.read_bytes() for path in (self.root / STAGING).rglob("*") if path.is_file()
        )
        self.assertNotIn(b"DO NOT PUBLISH", all_output)

    def test_published_links_keep_fragments_and_queries(self) -> None:
        sources = source_map(self.root)
        self.assertEqual(
            rewrite_url(
                "../packages/client/README.md?view=1#api", "docs/RULES.md", sources, self.root
            ),
            "../packages/client/README.md?view=1#api",
        )
        self.assertEqual(
            rewrite_url("index.md#start", "docs/RULES.md", sources, self.root), "../index.md#start"
        )
        self.assertEqual(
            rewrite_url("../docs/RULES.md", "civilization-starter/README.md", sources, self.root),
            "../docs/RULES.md",
        )

    def test_excluded_source_files_and_directories_use_repository_urls(self) -> None:
        self.write("examples/controller.py", "pass")
        self.write("TODO.md", "# Needs triage")
        sources = source_map(self.root)
        self.assertEqual(
            rewrite_url("../examples/controller.py", "docs/RULES.md", sources, self.root),
            "https://github.com/vhata/axium/blob/main/examples/controller.py",
        )
        self.assertEqual(
            rewrite_url("../examples/", "docs/RULES.md", sources, self.root),
            "https://github.com/vhata/axium/tree/main/examples",
        )
        self.assertEqual(
            rewrite_url("../TODO.md#needs-triage", "docs/RULES.md", sources, self.root),
            "https://github.com/vhata/axium/blob/main/TODO.md#needs-triage",
        )

    def test_reference_images_html_and_parenthesized_destinations(self) -> None:
        self.write("docs/assets/a (b).svg", "<svg/>")
        sources = source_map(self.root)
        text = """[Reference][r]
[r]: RULES.md#world "Title"
![Diagram](<assets/a (b).svg>)
[More](assets/a%20(b).svg)
<a href="RULES.md?x=1&amp;y=2#world">World</a>
"""
        result = rewrite_markdown(text, "docs/index.md", sources, self.root)
        self.assertIn('[r]: docs/RULES.md#world "Title"', result)
        self.assertIn("![Diagram](<docs/assets/a%20%28b%29.svg>)", result)
        self.assertIn("[More](docs/assets/a%20%28b%29.svg)", result)
        self.assertIn('href="docs/RULES.md?x=1&amp;y=2#world"', result)

    def test_literal_code_comments_and_external_urls_are_unchanged(self) -> None:
        text = """`[inline](missing.md)`
``[with ` ticks](missing.md)``
```python
[fenced](missing.md)
```
~~~~text
~~~
[nested fence](missing.md)
~~~~
    [indented](missing.md)
<!-- [comment](missing.md) -->
[External](https://example.test/a?x=1#heading)
[Mail](mailto:person@example.test)
[Local](#heading)
"""
        result = rewrite_markdown(text, "docs/index.md", source_map(self.root), self.root)
        self.assertTrue(result.endswith(text))

    def test_existing_frontmatter_keeps_metadata_and_adds_canonical_edit(self) -> None:
        text = "---\ntitle: Home\n---\n# Home\n"
        result = rewrite_markdown(text, "docs/index.md", source_map(self.root), self.root)
        self.assertIn("title: Home\n---\n# Home", result)
        self.assertEqual(result.count("---\n"), 2)

    def test_invalid_source_leaves_previous_output_unchanged(self) -> None:
        prepare(self.root)
        original = (self.root / STAGING / "index.md").read_bytes()
        self.write("docs/index.md", "[Broken](missing.md)")
        with self.assertRaisesRegex(ValueError, "target does not exist"):
            prepare(self.root)
        self.assertEqual((self.root / STAGING / "index.md").read_bytes(), original)

    def test_stale_generated_pages_are_removed(self) -> None:
        self.write("docs/OLD.md", "# Old")
        prepare(self.root)
        (self.root / "docs/OLD.md").unlink()
        prepare(self.root)
        self.assertFalse((self.root / STAGING / "docs/OLD.md").exists())

    def test_unowned_output_and_unexpected_files_are_not_deleted(self) -> None:
        self.write(f"{STAGING}/keep.txt", "important")
        with self.assertRaisesRegex(ValueError, "unowned"):
            prepare(self.root)
        self.assertEqual((self.root / STAGING / "keep.txt").read_text(), "important")

    def test_unexpected_file_in_owned_output_is_not_published_or_removed(self) -> None:
        prepare(self.root)
        self.write(f"{STAGING}/private.txt", "important")
        with self.assertRaisesRegex(ValueError, "unexpected file"):
            prepare(self.root)
        self.assertEqual((self.root / STAGING / "private.txt").read_text(), "important")

    def test_source_and_output_symlinks_are_rejected(self) -> None:
        self.write("secret.md", "secret")
        (self.root / "docs/linked.md").symlink_to(self.root / "secret.md")
        with self.assertRaisesRegex(ValueError, "symlinks"):
            prepare(self.root)
        (self.root / "docs/linked.md").unlink()
        (self.root / ".cache").symlink_to(self.root / "docs", target_is_directory=True)
        with self.assertRaisesRegex(ValueError, "symlinks"):
            prepare(self.root)
        self.assertEqual((self.root / "secret.md").read_text(), "secret")

    def test_site_output_symlinks_are_rejected(self) -> None:
        self.write(".cache/site/index.html", "existing")
        (self.root / ".cache/site/docs").symlink_to(self.root / "docs", target_is_directory=True)
        with self.assertRaisesRegex(ValueError, "symlinks"):
            prepare(self.root)

    def test_traversal_and_missing_required_source_fail(self) -> None:
        with self.assertRaisesRegex(ValueError, "escapes"):
            rewrite_url("../../secret.md", "docs/index.md", source_map(self.root), self.root)
        (self.root / "civilization-starter/README.md").unlink()
        with self.assertRaisesRegex(ValueError, "missing canonical"):
            prepare(self.root)


if __name__ == "__main__":
    unittest.main()
