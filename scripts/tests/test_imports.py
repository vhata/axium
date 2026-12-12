"""Check package boundaries without importing the code into the shared environment."""

import ast
import sys
import tomllib
import unittest
from collections.abc import Iterator
from pathlib import Path

PACKAGES = Path(__file__).resolve().parents[2] / "packages"

# A package may import itself and the standard library. Extra dependencies
# follow docs/ARCHITECTURE.md independently of what happens to be installed.
EXTRA_IMPORTS = {
    "axium_rules": {"axium_engine", "axium_protocol"},
    "axium_runtime": {"axium_protocol"},
    "axium_persistence": {"axium_engine", "axium_protocol", "axium_rules", "axium_runtime"},
    "axium_server": {
        "axium_engine",
        "axium_persistence",
        "axium_protocol",
        "axium_rules",
        "axium_runtime",
        "fastapi",
        "pydantic",
        "uvicorn",
    },
}


def imports(path: Path) -> Iterator[tuple[int, str]]:
    for node in ast.walk(ast.parse(path.read_bytes(), filename=str(path))):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield node.lineno, alias.name.partition(".")[0]
        elif isinstance(node, ast.ImportFrom) and not node.level and node.module:
            yield node.lineno, node.module.partition(".")[0]


class PackageImports(unittest.TestCase):
    def test_package_dependencies(self) -> None:
        projects = sorted(PACKAGES.glob("*/pyproject.toml"))
        self.assertTrue(projects)
        for project in projects:
            with project.open("rb") as stream:
                package = tomllib.load(stream)["project"]["name"].replace("-", "_")
            allowed = sys.stdlib_module_names | {package} | EXTRA_IMPORTS.get(package, set())
            if package in {"axium_engine", "axium_rules"}:
                # timeit.default_timer and the datetime implementations also
                # expose clocks without importing time or datetime by name.
                allowed -= {"time", "timeit", "datetime", "_datetime", "_pydatetime"}
            sources = sorted((project.parent / "src").rglob("*.py"))
            self.assertTrue(sources, f"No Python sources for {package}")
            for path in sources:
                with self.subTest(source=path.relative_to(PACKAGES)):
                    for line, name in imports(path):
                        if name not in allowed:
                            self.fail(f"{path.name}:{line}: {package} cannot import {name}")
