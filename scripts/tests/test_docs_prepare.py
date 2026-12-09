"""Regression coverage for documentation projection, not prose assertions."""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import struct
import subprocess
import tempfile
import unittest
import zlib
from pathlib import Path
from unittest.mock import MagicMock, patch

from scripts.docs_prepare import (
    SOCIAL_CACHE,
    SOCIAL_FONTS,
    SOCIAL_LAYOUTS,
    STAGING,
    check_output,
    prepare,
    prepare_configuration,
    prepare_social_fonts,
    preview_address,
    rewrite_markdown,
    rewrite_url,
    serve,
    snapshot,
    source_map,
    vendor_content,
    vendor_manifest,
)


class DocumentationProjectionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.write("docs/index.md", "# Start\n\n[World](RULES.md#world)\n")
        self.write("docs/RULES.md", "# Rules\n\n## World\n")
        self.write("packages/client/README.md", "# Client\n")
        self.write("civilization-starter/README.md", "# Starter\n")
        self.write(
            "zensical.toml",
            '[project]\nsite_name="Test"\nsite_url="https://example.test/"\n'
            'docs_dir=".cache/docs-source"\nsite_dir=".cache/site"\n',
        )
        self.write("scripts/docs-assets.json", '{"assets": []}')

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
<a href="https://example.test/?x=1&amp;y=2">External</a>
"""
        result = rewrite_markdown(text, "docs/index.md", sources, self.root)
        self.assertIn('[r]: docs/RULES.md#world "Title"', result)
        self.assertIn("![Diagram](<docs/assets/a%20%28b%29.svg>)", result)
        self.assertIn("[More](docs/assets/a%20%28b%29.svg)", result)
        self.assertIn('href="docs/RULES.md?x=1&amp;y=2#world"', result)
        self.assertIn('href="https://example.test/?x=1&amp;y=2"', result)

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

    def test_generated_configuration_isolates_clean_from_sources_and_other_cache(self) -> None:
        original = (self.root / "zensical.toml").read_bytes()
        self.write(".cache/unrelated/data.txt", "keep")
        prepare(self.root)
        configuration = prepare_configuration(self.root)
        settings = json.loads(configuration.read_text())
        self.assertEqual(
            (configuration.parent / settings["docs_dir"]).resolve(), (self.root / STAGING).resolve()
        )
        self.assertEqual(
            (configuration.parent / settings["site_dir"]).resolve(),
            (self.root / ".cache/site").resolve(),
        )
        generator_cache = configuration.parent / ".cache"
        self.assertFalse((self.root / STAGING).is_relative_to(generator_cache))
        self.assertFalse((self.root / ".cache/unrelated").is_relative_to(generator_cache))
        self.assertEqual((self.root / "zensical.toml").read_bytes(), original)
        self.assertEqual((self.root / ".cache/unrelated/data.txt").read_text(), "keep")

    def test_generated_configuration_rebases_only_known_theme(self) -> None:
        self.write("docs/theme/partials/actions.html", "custom")
        with (self.root / "zensical.toml").open("a") as stream:
            stream.write('[project.theme]\ncustom_dir="docs/theme"\n')
        configuration = prepare_configuration(self.root)
        settings = json.loads(configuration.read_text())
        self.assertEqual(settings["theme"]["custom_dir"], "../docs/theme")
        self.assertNotIn("docs/theme/partials/actions.html", source_map(self.root))

    def test_generated_configuration_rejects_source_output_and_cache_redirects(self) -> None:
        self.write("zensical.toml", '[project]\ndocs_dir="docs"\nsite_dir=".."\n')
        with self.assertRaisesRegex(ValueError, "paths must match"):
            prepare_configuration(self.root)
        self.write(
            "zensical.toml", '[project]\ndocs_dir=".cache/docs-source"\nsite_dir=".cache/site"\n'
        )
        (self.root / ".cache").mkdir()
        (self.root / ".cache/.cache").symlink_to(self.root / "docs", target_is_directory=True)
        with self.assertRaisesRegex(ValueError, "symlinks"):
            prepare_configuration(self.root)

    def test_empty_build_success_and_wrong_edit_target_fail_output_check(self) -> None:
        with self.assertRaisesRegex(ValueError, "omitted expected output"):
            check_output(self.root)
        self.write(
            ".cache/site/index.html",
            '<a rel="edit" href="https://github.com/vhata/axium/edit/main/index.md">Edit</a>',
        )
        with self.assertRaisesRegex(ValueError, "canonical source"):
            check_output(self.root)

    def complete_output(self) -> None:
        outputs = {
            "index.html": "docs/index.md",
            "docs/RULES/index.html": "docs/RULES.md",
            "packages/client/index.html": "packages/client/README.md",
            "civilization-starter/index.html": "civilization-starter/README.md",
        }
        for output, source in outputs.items():
            metadata = {
                "og:type": "website",
                "og:title": "Title",
                "og:description": "Description",
                "og:url": "https://example.test/" + output.removesuffix("index.html"),
                "og:image": "https://example.test/assets/card.png",
                "og:image:type": "image/png",
                "og:image:width": "1200",
                "og:image:height": "630",
                "twitter:card": "summary_large_image",
                "twitter:title": "Title",
                "twitter:description": "Description",
                "twitter:image": "https://example.test/assets/card.png",
            }
            self.write(
                f".cache/site/{output}",
                f'<a rel="edit" href="https://github.com/vhata/axium/edit/main/{source}">Edit</a>'
                + "".join(
                    f'<meta property="{key}" content="{value}">' for key, value in metadata.items()
                ),
            )

        # A real, minimal RGB PNG; no image-library dependency in workflow tests.
        def chunk(kind: bytes, data: bytes) -> bytes:
            return (
                struct.pack(">I", len(data))
                + kind
                + data
                + struct.pack(">I", zlib.crc32(kind + data))
            )

        png = b"\x89PNG\r\n\x1a\n" + chunk(
            b"IHDR", struct.pack(">IIBBBBB", 1200, 630, 8, 2, 0, 0, 0)
        )
        png += chunk(b"IDAT", zlib.compress(bytes(3601) * 630)) + chunk(b"IEND", b"")
        self.write(".cache/site/assets/card.png", "")
        (self.root / ".cache/site/assets/card.png").write_bytes(png)

    def test_complete_pages_require_canonical_edits_and_search_index(self) -> None:
        self.complete_output()
        with self.assertRaisesRegex(ValueError, "search index"):
            check_output(self.root)
        self.write(".cache/site/search.json", "{}")
        check_output(self.root)
        data = b"verified test artifact"
        destination = self.asset_manifest(data)
        self.write(f".cache/site/{destination}", data.decode())
        check_output(self.root)
        self.write(f".cache/site/{destination}", "changed published artifact")
        with self.assertRaisesRegex(ValueError, "asset mismatch"):
            check_output(self.root)

    def test_social_output_rejects_missing_tags_wrong_urls_and_bad_images(self) -> None:
        self.complete_output()
        self.write(".cache/site/search.json", "{}")
        page = self.root / ".cache/site/index.html"
        original = page.read_text()
        for before, after, error in (
            ('property="og:image"', 'property="unused"', "missing or duplicate"),
            (
                'content="https://example.test/"',
                'content="https://example.test/axium/"',
                "invalid social",
            ),
            ("https://example.test/assets/card.png", "https://other.test/card.png", "public HTTPS"),
            ("assets/card.png", "assets/missing.png", "missing social preview"),
            ('content="1200"', 'content="1"', "1200 by 630"),
        ):
            with self.subTest(error=error):
                page.write_text(original.replace(before, after))
                with self.assertRaisesRegex(ValueError, error):
                    check_output(self.root)
        page.write_text(original)
        image = self.root / ".cache/site/assets/card.png"
        png = image.read_bytes()
        for invalid in (b"not a PNG", png[:24], png[:-12], png[:45] + b"bad" + png[48:]):
            with self.subTest(length=len(invalid)):
                image.write_bytes(invalid)
                with self.assertRaisesRegex(ValueError, "not a complete"):
                    check_output(self.root)

    def test_page_social_overrides_cannot_escape_pinned_inputs(self) -> None:
        for front in (
            "social: {cards_layout_options: {font_family: Inter}}",
            '"social": {cards_layout: other}',
            "defaults: &settings {social: {cards_layout: other}}\n<<: *settings",
        ):
            with self.subTest(front=front):
                self.write("docs/index.md", "---\n" + front + "\n---\n# Home\n")
                with self.assertRaisesRegex(ValueError, "social overrides"):
                    prepare(self.root)

    def test_social_configuration_rejects_custom_layouts_and_unpinned_options(self) -> None:
        config = self.root / "zensical.toml"
        original = config.read_text()
        social = (
            "[project.plugins.social]\ncache=false\nlog=false\n"
            'cache_dir=".cache/docs-social"\ncards_layout="default"\n'
            'cards_layout_dir=".cache/docs-social-layouts"\n'
            '[project.plugins.social.cards_layout_options]\nfont_family="Roboto"\n'
        )
        for invalid in (
            social.replace('cards_layout="default"', 'cards_layout="other"'),
            social.replace('font_family="Roboto"', 'font_family="Inter"'),
            social + 'background_image="https://example.test/floating.png"\n',
        ):
            config.write_text(original + invalid)
            with self.assertRaisesRegex(ValueError, "pinned Roboto"):
                prepare_configuration(self.root)
        config.write_text(original + social)
        self.write(str(SOCIAL_LAYOUTS / "default.yml"), "custom layout")
        with patch("scripts.docs_prepare.prepare_social_fonts"):
            with self.assertRaisesRegex(ValueError, "custom social layouts"):
                prepare_configuration(self.root)

    def test_named_social_instances_cannot_bypass_pinned_renderer(self) -> None:
        with (self.root / "zensical.toml").open("a") as stream:
            stream.write(
                "[project.plugins.social]\nenabled=false\n"
                '[project.plugins."social/unpinned".cards_layout_options]\nfont_family="Inter"\n'
            )
        with self.assertRaisesRegex(ValueError, "additional social renderer"):
            prepare_configuration(self.root)

    def test_social_font_cache_requires_exact_pinned_files(self) -> None:
        assets = []
        for name in sorted(SOCIAL_FONTS):
            data = name.encode()
            destination = f"docs/assets/vendor/{name}"
            self.write(str(STAGING / destination), name)
            assets.append(
                {
                    "url": f"https://example.test/{name}",
                    "destination": destination,
                    "size": len(data),
                    "sha256": hashlib.sha256(data).hexdigest(),
                }
            )
        self.write("scripts/docs-assets.json", json.dumps({"assets": assets}))
        prepare_social_fonts(self.root)
        family = self.root / SOCIAL_CACHE / "fonts/Roboto"
        self.assertEqual({path.name for path in family.iterdir()}, SOCIAL_FONTS)
        # The font cache is outside Zensical's independently cleaned directory.
        self.assertNotIn(self.root / ".cache/.cache", family.parents)
        extra = family / "unreviewed.ttf"
        extra.write_bytes(b"extra")
        with self.assertRaisesRegex(ValueError, "unexpected social font"):
            prepare_social_fonts(self.root)
        extra.unlink()
        (family / "Roboto-Bold.ttf").write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "asset mismatch"):
            prepare_social_fonts(self.root)

    def test_preview_only_accepts_loopback_with_a_valid_port(self) -> None:
        for address in ("127.0.0.1:8001", "localhost:8010", "[::1]:8001"):
            self.assertEqual(preview_address(address), address)
        for address in (
            "0.0.0.0:8001",
            "example.com:8001",
            "localhost",
            "localhost:0",
            "localhost:99999",
            "localhost:8001/path",
        ):
            with self.subTest(address=address), self.assertRaises(argparse.ArgumentTypeError):
                preview_address(address)

    def asset_manifest(self, data: bytes = b"verified test artifact") -> str:
        destination = "docs/assets/vendor/example.js"
        self.write(
            "scripts/docs-assets.json",
            json.dumps(
                {
                    "assets": [
                        {
                            "url": "https://example.test/pinned.js",
                            "destination": destination,
                            "sha256": hashlib.sha256(data).hexdigest(),
                            "size": len(data),
                        }
                    ]
                }
            ),
        )
        return destination

    def test_pinned_download_is_verified_and_reused_without_network(self) -> None:
        data = b"verified test artifact"
        destination = self.asset_manifest(data)
        with patch("scripts.docs_prepare.urlopen", return_value=io.BytesIO(data)) as download:
            self.assertEqual(vendor_content(self.root), {destination: data})
            download.assert_called_once_with("https://example.test/pinned.js", timeout=30)
        with patch("scripts.docs_prepare.urlopen", side_effect=AssertionError("network forbidden")):
            self.assertEqual(vendor_content(self.root), {destination: data})

    def test_changed_cached_asset_fails_without_download_or_overwrite(self) -> None:
        self.asset_manifest()
        self.write(".cache/docs-vendor/example.js", "changed cache")
        with patch("scripts.docs_prepare.urlopen", side_effect=AssertionError("network forbidden")):
            with self.assertRaisesRegex(ValueError, "asset mismatch"):
                vendor_content(self.root)
        self.assertEqual((self.root / ".cache/docs-vendor/example.js").read_text(), "changed cache")

    def test_bad_download_and_timeout_do_not_publish_partial_assets(self) -> None:
        prepare(self.root)
        original = (self.root / STAGING / "index.md").read_bytes()
        self.asset_manifest()
        with patch("scripts.docs_prepare.urlopen", return_value=io.BytesIO(b"truncated")):
            with self.assertRaisesRegex(ValueError, "asset mismatch"):
                prepare(self.root)
        with patch("scripts.docs_prepare.urlopen", side_effect=TimeoutError("download timed out")):
            with self.assertRaises(TimeoutError):
                vendor_content(self.root)
        self.assertFalse((self.root / ".cache/docs-vendor/example.js").exists())
        self.assertEqual((self.root / STAGING / "index.md").read_bytes(), original)

    def test_pinned_asset_paths_cannot_escape_or_follow_symlinks(self) -> None:
        self.asset_manifest()
        manifest = json.loads((self.root / "scripts/docs-assets.json").read_text())
        manifest["assets"][0]["destination"] = "docs/assets/vendor/../../escape.js"
        self.write("scripts/docs-assets.json", json.dumps(manifest))
        with self.assertRaisesRegex(ValueError, "escapes"):
            vendor_manifest(self.root)
        self.asset_manifest()
        (self.root / ".cache").mkdir()
        (self.root / ".cache/docs-vendor").symlink_to(self.root / "docs", target_is_directory=True)
        with self.assertRaisesRegex(ValueError, "symlinks"):
            vendor_content(self.root)

    def test_pinned_assets_reach_staging_byte_exactly_and_join_output_manifest(self) -> None:
        data = b"verified test artifact"
        destination = self.asset_manifest(data)
        with patch("scripts.docs_prepare.urlopen", return_value=io.BytesIO(data)):
            prepare(self.root)
        self.assertEqual((self.root / STAGING / destination).read_bytes(), data)
        self.assertIn(destination, (self.root / STAGING / ".axium-docs-generated.json").read_text())

    def test_snapshot_includes_template_and_pinned_manifest_changes(self) -> None:
        self.write("docs/theme/main.html", "first template")
        original = snapshot(self.root)
        self.write("docs/theme/main.html", "second template")
        self.assertNotEqual(snapshot(self.root), original)
        original = snapshot(self.root)
        self.asset_manifest()
        self.assertNotEqual(snapshot(self.root), original)

    def test_preview_restarts_and_reaps_child_after_theme_or_config_changes(self) -> None:
        for changed_path in ("docs/theme/main.html", "zensical.toml"):
            with self.subTest(changed_path=changed_path):
                first = MagicMock(spec=subprocess.Popen)
                first.wait.side_effect = [subprocess.TimeoutExpired("zensical", 1), 0]
                first.poll.return_value = None
                second = MagicMock(spec=subprocess.Popen)
                second.wait.return_value = 0
                second.poll.return_value = 0
                before = ((changed_path, b"before"),)
                after = ((changed_path, b"after"),)
                with (
                    patch("scripts.docs_prepare.snapshot", side_effect=[before, after]),
                    patch(
                        "scripts.docs_prepare.start_preview", side_effect=[first, second]
                    ) as start,
                ):
                    self.assertEqual(serve(self.root, "127.0.0.1:8001"), 0)
                self.assertEqual(start.call_count, 2)
                first.terminate.assert_called_once_with()
                second.terminate.assert_not_called()

    def test_preview_keeps_child_for_ordinary_markdown_refresh(self) -> None:
        process = MagicMock(spec=subprocess.Popen)
        process.wait.side_effect = [subprocess.TimeoutExpired("zensical", 1), 0, 0]
        process.poll.return_value = 0
        with (
            patch(
                "scripts.docs_prepare.snapshot",
                side_effect=[(("docs/RULES.md", b"old"),), (("docs/RULES.md", b"new"),)],
            ),
            patch("scripts.docs_prepare.start_preview", return_value=process) as start,
        ):
            self.assertEqual(serve(self.root, "127.0.0.1:8001"), 0)
        start.assert_called_once()
        process.terminate.assert_not_called()


if __name__ == "__main__":
    unittest.main()
