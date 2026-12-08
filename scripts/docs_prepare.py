"""Project canonical documentation into an ignored, disposable site source tree.

Only the declared Markdown and asset inputs are published. Link rewriting is
limited to Markdown links/reference definitions and quoted HTML href/src
attributes; fenced, indented and inline code remains literal.
"""

from __future__ import annotations

import argparse
import hashlib
import html
import ipaddress
import json
import os
import posixpath
import re
import signal
import subprocess
import sys
import tempfile
import tomllib
from collections.abc import Iterator
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit, urlunsplit
from urllib.request import urlopen

REPOSITORY = "https://github.com/vhata/axium"
SOURCE_REF = "main"
STAGING = Path(".cache/docs-source")
BUILD_CONFIG = Path(".cache/zensical.yml")
MARKER = ".axium-docs-generated.json"
EXTRA_PAGES = ("packages/client/README.md", "civilization-starter/README.md")
ASSET_SUFFIXES = {".css", ".svg", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico"}
FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
REFERENCE = re.compile(r"^ {0,3}\[[^\]\n]+\]:\s*", re.MULTILINE)
HTML_LINK = re.compile(r"\b(?:href|src)\s*=\s*([\"'])(.*?)\1", re.IGNORECASE)


@dataclass(frozen=True)
class VendorAsset:
    url: str
    sha256: str
    size: int
    destination: str


def vendor_manifest(root: Path) -> tuple[VendorAsset, ...]:
    entries = json.loads(checked_path(root, "scripts/docs-assets.json").read_text())["assets"]
    assets = []
    for entry in entries:
        asset = VendorAsset(**entry)
        if (
            not asset.url.startswith("https://")
            or re.fullmatch(r"[a-f0-9]{64}", asset.sha256) is None
            or type(asset.size) is not int
            or asset.size <= 0
            or not asset.destination.startswith("docs/assets/vendor/")
        ):
            raise ValueError("invalid pinned documentation asset")
        checked_path(root, asset.destination)
        assets.append(asset)
    if len({asset.destination for asset in assets}) != len(assets):
        raise ValueError("duplicate pinned documentation asset destination")
    return tuple(assets)


def verify_asset(data: bytes, asset: VendorAsset, path: Path) -> None:
    if len(data) != asset.size or hashlib.sha256(data).hexdigest() != asset.sha256:
        raise ValueError(
            f"pinned documentation asset mismatch: {path}; remove this cache file to retry"
        )


def vendor_content(root: Path) -> dict[str, bytes]:
    content = {}
    for asset in vendor_manifest(root):
        cache = checked_path(root, Path(".cache/docs-vendor") / Path(asset.destination).name)
        if cache.exists():
            data = cache.read_bytes()
            verify_asset(data, asset, cache)
        else:
            with urlopen(asset.url, timeout=30) as response:
                data = response.read(asset.size + 1)
            verify_asset(data, asset, cache)
            cache.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=cache.parent, delete=False) as temporary:
                temporary.write(data)
            os.replace(temporary.name, cache)
        content[asset.destination] = data
    return content


def checked_path(root: Path, relative: str | Path) -> Path:
    """Reject traversal and symlinks, including symlinked parent directories."""
    path = Path(relative)
    if path.is_absolute() or ".." in path.parts:
        raise ValueError(f"path escapes documentation root: {relative}")
    current = root
    for part in path.parts:
        current /= part
        if current.is_symlink():
            raise ValueError(f"documentation paths must not be symlinks: {current}")
    return current


def source_map(root: Path) -> dict[str, str]:
    """Map reviewed source areas to stable site paths, relocating only index."""
    docs = checked_path(root, "docs")
    sources = {"docs/index.md": "index.md"}
    for path in sorted(docs.rglob("*")):
        relative = path.relative_to(root)
        if any(part.startswith(".") for part in relative.parts):
            continue
        checked_path(root, relative)
        if path.is_file() and (
            path.suffix == ".md"
            or (relative.parts[:2] == ("docs", "assets") and path.suffix in ASSET_SUFFIXES)
        ):
            sources.setdefault(relative.as_posix(), relative.as_posix())
    sources.update((path, path) for path in EXTRA_PAGES)
    for source in sources:
        if not checked_path(root, source).is_file():
            raise ValueError(f"missing canonical documentation: {source}")
    return sources


def rewrite_url(url: str, source: str, sources: dict[str, str], root: Path) -> str:
    parts = urlsplit(html.unescape(url))
    if parts.scheme or parts.netloc or not parts.path:
        return url
    if parts.path.startswith("/"):
        raise ValueError(f"{source}: use repository-relative links, not {url!r}")
    decoded = re.sub(r"\\([()])", r"\1", unquote(parts.path))
    target = posixpath.normpath(posixpath.join(posixpath.dirname(source), decoded))
    physical = checked_path(root, target)
    if not physical.exists():
        raise ValueError(f"{source}: link target does not exist: {url}")
    if target in sources:
        relative = posixpath.relpath(sources[target], posixpath.dirname(sources[source]) or ".")
        rewritten = quote(relative, safe="/._-~")
    else:
        kind = "tree" if physical.is_dir() else "blob"
        rewritten = f"{REPOSITORY}/{kind}/{SOURCE_REF}/{quote(target, safe='/._-~')}"
    return urlunsplit(("", "", rewritten, parts.query, parts.fragment))


def prose_mask(text: str) -> str:
    """Mask code/comments with spaces without changing source offsets."""
    lines = text.splitlines(keepends=True)
    result: list[str] = []
    fence: str | None = None
    for line in lines:
        match = FENCE.match(line)
        if fence is not None:
            if match and match[1][0] == fence[0] and len(match[1]) >= len(fence):
                if not line[match.end() :].strip():
                    fence = None
            result.append("".join("\n" if char == "\n" else " " for char in line))
        elif match or line.startswith(("    ", "\t")):
            if match:
                fence = match[1]
            result.append("".join("\n" if char == "\n" else " " for char in line))
        else:
            result.append(line)
    masked = "".join(result)
    masked = re.sub(r"<!--.*?-->", lambda m: " " * len(m[0]), masked, flags=re.DOTALL)
    return re.sub(r"(`+)(?!`)(.*?)\1(?!`)", lambda m: " " * len(m[0]), masked, flags=re.DOTALL)


def destination_span(text: str, start: int) -> tuple[int, int] | None:
    while start < len(text) and text[start].isspace():
        start += 1
    if start == len(text):
        return None
    if text[start] == "<":
        end = text.find(">", start + 1)
        return (start + 1, end) if end != -1 else None
    end, depth = start, 0
    while end < len(text):
        char = text[end]
        if char == "\\" and end + 1 < len(text):
            end += 2
            continue
        if char.isspace() or (char == ")" and depth == 0):
            break
        if char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
        end += 1
    return (start, end) if end > start else None


def link_spans(text: str) -> Iterator[tuple[int, int, bool]]:
    masked = prose_mask(text)
    for match in re.finditer(r"(?<!\\)\]\(", masked):
        span = destination_span(text, match.end())
        if span:
            yield *span, False
    for match in REFERENCE.finditer(masked):
        span = destination_span(text, match.end())
        if span:
            yield *span, False
    for tag in re.finditer(r"<(?:a|img)\b[^>]*>", masked, flags=re.IGNORECASE):
        for match in HTML_LINK.finditer(tag[0]):
            yield tag.start() + match.start(2), tag.start() + match.end(2), True


def rewrite_markdown(text: str, source: str, sources: dict[str, str], root: Path) -> str:
    replacements = []
    for start, end, is_html in link_spans(text):
        original = html.unescape(text[start:end]) if is_html else text[start:end]
        value = rewrite_url(original, source, sources, root)
        if is_html:
            value = html.escape(value, quote=True)
        replacements.append((start, end, value))
    for start, end, value in sorted(replacements, reverse=True):
        text = text[:start] + value + text[end:]
    # Per-page edit URLs must refer to the authoring file, never generated input.
    edit_url = f"{REPOSITORY}/edit/{SOURCE_REF}/{quote(source, safe='/._-~')}"
    metadata = f"edit_url: {json.dumps(edit_url)}\n"
    if text.startswith("---\n"):
        if re.search(r"^edit_url\s*:", text.split("\n---", 1)[0], flags=re.MULTILINE):
            raise ValueError(f"{source}: edit_url is managed by documentation preparation")
        return "---\n" + metadata + text[4:]
    return "---\n" + metadata + "---\n\n" + text


def prepare(root: Path) -> dict[str, str]:
    # Zensical also writes its output here. Reject redirected output before it runs.
    site = checked_path(root, ".cache/site")
    if site.exists():
        for path in site.rglob("*"):
            checked_path(root, path.relative_to(root))
    sources = source_map(root)
    content: dict[str, bytes] = {}
    for source, destination in sources.items():
        path = checked_path(root, source)
        content[destination] = (
            rewrite_markdown(path.read_text(), source, sources, root).encode()
            if path.suffix == ".md"
            else path.read_bytes()
        )
    vendor = vendor_content(root)
    if vendor.keys() & content.keys():
        raise ValueError("pinned vendor assets must not replace canonical source files")
    content.update(vendor)
    # Validate and render every source before changing the last usable projection.
    output = checked_path(root, STAGING)
    marker = checked_path(output, MARKER)
    previous: list[str] = []
    if output.exists():
        if not marker.is_file():
            raise ValueError(f"refusing to replace unowned documentation output: {output}")
        manifest = json.loads(marker.read_text())
        if not isinstance(manifest, list) or not all(isinstance(item, str) for item in manifest):
            raise ValueError(f"invalid documentation output manifest: {marker}")
        previous = manifest
        for name in previous:
            checked_path(output, name)
        for path in output.rglob("*"):
            relative = path.relative_to(output).as_posix()
            checked_path(output, relative)
            if path.is_file() and relative not in {*previous, MARKER}:
                raise ValueError(f"unexpected file in generated documentation: {path}")
    output.mkdir(parents=True, exist_ok=True)
    for destination, data in content.items():
        path = checked_path(output, destination)
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.is_file() and path.read_bytes() == data:
            continue
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as temporary:
            temporary.write(data)
        os.replace(temporary.name, path)
    for name in set(previous) - content.keys():
        checked_path(output, name).unlink(missing_ok=True)
    marker.write_text(json.dumps(sorted(content)) + "\n")
    return sources


def snapshot(root: Path) -> tuple[tuple[str, bytes], ...]:
    theme = tuple(
        path.relative_to(root).as_posix()
        for path in sorted(checked_path(root, "docs/theme").rglob("*"))
        if path.is_file()
    )
    return tuple(
        (source, checked_path(root, source).read_bytes())
        for source in (*source_map(root), *theme, "zensical.toml", "scripts/docs-assets.json")
    )


def prepare_configuration(root: Path) -> Path:
    """Isolate Zensical's nonconfigurable cache from the generated source tree.

    Zensical --clean removes .cache beside its config. A derived config keeps
    that operation inside .cache/.cache. JSON is valid YAML and
    lets us preserve TOML values without another serializer dependency.
    """
    configuration = tomllib.loads(checked_path(root, "zensical.toml").read_text())
    if set(configuration) != {"project"}:
        raise ValueError("documentation configuration must contain only [project]")
    project = configuration["project"]
    if project.get("docs_dir") != STAGING.as_posix() or project.get("site_dir") != ".cache/site":
        raise ValueError("documentation source/output paths must match the preparation script")
    project["docs_dir"] = "docs-source"
    project["site_dir"] = "site"
    if "watch" in project:
        raise ValueError(
            "canonical inputs are watched by docs-serve, not the generated configuration"
        )
    theme = project.get("theme", {})
    if "custom_dir" in theme:
        if theme["custom_dir"] != "docs/theme":
            raise ValueError("custom documentation theme must use docs/theme")
        directory = checked_path(root, "docs/theme")
        if not directory.is_dir():
            raise ValueError("missing documentation theme: docs/theme")
        for path in directory.rglob("*"):
            checked_path(root, path.relative_to(root))
        theme["custom_dir"] = "../docs/theme"
    destination = checked_path(root, BUILD_CONFIG)
    cache = checked_path(root, ".cache/.cache")
    if cache.exists():
        for path in cache.rglob("*"):
            checked_path(root, path.relative_to(root))
    destination.parent.mkdir(parents=True, exist_ok=True)
    content = json.dumps(project, indent=2, ensure_ascii=False) + "\n"
    if not destination.is_file() or destination.read_text() != content:
        destination.write_text(content)
    return destination


class EditLinks(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.urls: list[str | None] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        if tag == "a" and "edit" in (attributes.get("rel") or "").split():
            self.urls.append(attributes.get("href"))


def check_output(root: Path) -> None:
    """A successful generator exit is insufficient: check every expected page."""
    project = tomllib.loads((root / "zensical.toml").read_text())["project"]
    for source, destination in source_map(root).items():
        path = Path(destination)
        if path.suffix == ".md":
            if path.stem in {"index", "README"}:
                path = path.with_name("index.html")
            elif project.get("use_directory_urls", True):
                path = path.with_suffix("") / "index.html"
            else:
                path = path.with_suffix(".html")
        output = checked_path(root, Path(".cache/site") / path)
        if not output.is_file() or not output.stat().st_size:
            raise ValueError(f"documentation build omitted expected output: {path}")
        if source.endswith(".md"):
            parser = EditLinks()
            parser.feed(output.read_text())
            expected = f"{REPOSITORY}/edit/{SOURCE_REF}/{quote(source, safe='/._-~')}"
            if parser.urls != [expected]:
                raise ValueError(f"{path}: edit link must point to canonical source {source}")
    search = checked_path(root, ".cache/site/search.json")
    if not search.is_file() or not search.stat().st_size:
        raise ValueError("documentation build omitted its search index")
    for asset in vendor_manifest(root):
        path = checked_path(root, Path(".cache/site") / asset.destination)
        verify_asset(path.read_bytes(), asset, path)


def preview_address(value: str) -> str:
    try:
        parsed = urlsplit(f"http://{value}")
        host = parsed.hostname
        if host != "localhost" and (host is None or not ipaddress.ip_address(host).is_loopback):
            raise ValueError("preview address must use loopback")
        if not parsed.port or parsed.path or parsed.query or parsed.fragment or parsed.username:
            raise ValueError("preview address must be HOST:PORT")
    except ValueError as error:
        raise argparse.ArgumentTypeError(str(error)) from error
    return value


def start_preview(root: Path, configuration: Path, address: str) -> subprocess.Popen[bytes]:
    return subprocess.Popen(
        [
            sys.executable,
            "-m",
            "zensical",
            "serve",
            "-f",
            str(configuration),
            "--dev-addr",
            address,
        ],
        cwd=root,
    )


def stop_preview(process: subprocess.Popen[bytes]) -> None:
    if process.poll() is None:
        process.terminate()
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()


def serve(root: Path, address: str) -> int:
    """Refresh the projection while Zensical serves it on loopback only."""
    prepare(root)
    configuration = prepare_configuration(root)
    previous = snapshot(root)
    process = start_preview(root, configuration, address)
    try:
        while True:
            try:
                return process.wait(timeout=1)
            except subprocess.TimeoutExpired:
                current = snapshot(root)
                if current != previous:
                    prepare(root)
                    prepare_configuration(root)
                    # The generator does not reliably watch themes outside its
                    # config directory. Restart after template/config changes.
                    settings_before = {
                        name: data
                        for name, data in previous
                        if name.startswith("docs/theme/") or name == "zensical.toml"
                    }
                    settings_after = {
                        name: data
                        for name, data in current
                        if name.startswith("docs/theme/") or name == "zensical.toml"
                    }
                    if settings_before != settings_after:
                        stop_preview(process)
                        process = start_preview(root, configuration, address)
                    previous = current
    except KeyboardInterrupt:
        return 0
    finally:
        stop_preview(process)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serve", action="store_true", help="prepare and preview on loopback")
    parser.add_argument("--dev-addr", type=preview_address, default="127.0.0.1:8001")
    parser.add_argument(
        "--check-output", action="store_true", help="verify generated pages and edit links"
    )
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    try:
        if args.check_output:
            check_output(root)
            print("All canonical pages, assets, edit links and search output are present")
            return 0
        if args.serve:
            # Let the finally block reap the preview child on normal termination.
            signal.signal(signal.SIGTERM, lambda _number, _frame: sys.exit(0))
            return serve(root, args.dev_addr)
        sources = prepare(root)
        prepare_configuration(root)
    except (OSError, ValueError) as error:
        print(f"Documentation preparation failed: {error}", file=sys.stderr)
        return 1
    print(f"Prepared {len(sources)} canonical files in {STAGING}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
