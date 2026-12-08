"""Optional actual-generator regressions; run with the locked docs group."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class ScriptOrder(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.scripts: list[str] = []
        self.diagram_classes: list[str] = []
        self.in_script = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        if tag == "script":
            self.scripts.append(attributes.get("src") or "")
            self.in_script = True
        if tag == "pre" and "mermaid" in (attributes.get("class") or "").split():
            self.diagram_classes = (attributes.get("class") or "").split()

    def handle_data(self, data: str) -> None:
        if self.in_script:
            self.scripts[-1] += data

    def handle_endtag(self, tag: str) -> None:
        if tag == "script":
            self.in_script = False


class DocumentationRenderTests(unittest.TestCase):
    def test_mermaid_extra_classes_keep_local_preload_and_unconditional_guard(self) -> None:
        with tempfile.TemporaryDirectory(prefix="axium-docs-render-") as temporary:
            root = Path(temporary)
            docs = root / "docs"
            docs.mkdir()
            (docs / "index.md").write_text(
                "# Diagram\n\n```mermaid { .extra }\ngraph LR\n  A --> B\n```\n"
            )
            (docs / "plain.md").write_text("# Plain page\n\nNo diagram here.\n")
            shutil.copytree(ROOT / "docs/theme", root / "theme")
            configuration = {
                "site_name": "Render regression",
                "site_url": "https://example.test/axium/",
                "docs_dir": "docs",
                "site_dir": "site",
                "theme": {"custom_dir": "theme", "font": False},
                "markdown_extensions": {
                    "pymdownx.superfences": {
                        "custom_fences": [
                            {
                                "name": "mermaid",
                                "class": "mermaid",
                                "format": "pymdownx.superfences.fence_code_format",
                            }
                        ]
                    }
                },
            }
            config = root / "mkdocs.yml"
            config.write_text(json.dumps(configuration))
            subprocess.run(
                [sys.executable, "-m", "zensical", "build", "-f", str(config), "--strict"],
                check=True,
                capture_output=True,
                text=True,
                timeout=30,
                env={**os.environ, "ZENSICAL_POLL_WATCHER": "true"},
                cwd=root,
            )
            diagram = ScriptOrder()
            diagram.feed((root / "site/index.html").read_text())
            self.assertIn("extra", diagram.diagram_classes)
            preload = next(
                i for i, value in enumerate(diagram.scripts) if "mermaid-12.4.1.min.js" in value
            )
            guard = next(
                i
                for i, value in enumerate(diagram.scripts)
                if "Pinned Mermaid asset unavailable" in value
            )
            stock = next(i for i, value in enumerate(diagram.scripts) if "bundle." in value)
            self.assertLess(preload, guard)
            self.assertLess(guard, stock)
            plain = ScriptOrder()
            plain.feed((root / "site/plain/index.html").read_text())
            self.assertFalse(any("mermaid-12.4.1.min.js" in value for value in plain.scripts))
            self.assertTrue(
                any("Pinned Mermaid asset unavailable" in value for value in plain.scripts)
            )


if __name__ == "__main__":
    unittest.main()
