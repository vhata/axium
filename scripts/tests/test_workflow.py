"""Exercise real Git index and hook behavior in disposable repositories."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class WorkflowTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory(prefix="axium-workflow-test-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.environment = {
            key: value for key, value in os.environ.items() if not key.startswith("GIT_")
        }
        self.environment.update({"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"})
        self.run_command("git", "init", "--quiet", "--initial-branch=main")
        shutil.copytree(
            ROOT / "scripts",
            self.root / "scripts",
            ignore=shutil.ignore_patterns("tests", "__pycache__"),
        )
        shutil.copytree(ROOT / ".githooks", self.root / ".githooks")
        shutil.copytree(ROOT / "docket/scripts", self.root / "docket/scripts")
        self.write(".gitignore", ".venv/\n.cache/\n")
        self.write("pyproject.toml", "[tool.ruff]\nline-length = 100\n")
        self.write("README.md", "# Fixture\n\n[Guide](guide.md)\n")
        self.write("guide.md", "# Guide\n")
        self.write(
            "TODO.md", "# Deferred work\n\n## Ready for separate work\n\n### Unprioritized\n"
        )
        self.write("sample.py", "value = 1\n")
        (self.root / ".venv/bin").mkdir(parents=True)
        (self.root / ".venv/bin/python").symlink_to(sys.executable)
        (self.root / ".venv/bin/ruff").symlink_to(Path(sys.executable).parent / "ruff")
        self.run_command("git", "add", ".")
        self.commit("Initial fixture")

    def run_command(
        self, *arguments: str, check: bool = True, extra_environment: dict[str, str] | None = None
    ) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            arguments,
            cwd=self.root,
            env={**self.environment, **(extra_environment or {})},
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            check=check,
        )

    def write(self, path: str, content: str) -> None:
        destination = self.root / path
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(content)

    def commit(self, message: str, *, check: bool = True) -> subprocess.CompletedProcess[str]:
        return self.run_command(
            "git",
            "-c",
            "user.name=Workflow Test",
            "-c",
            "user.email=workflow@example.invalid",
            "commit",
            "--quiet",
            "-m",
            message,
            check=check,
        )

    def check_staged(self, **environment: str) -> subprocess.CompletedProcess[str]:
        return self.run_command(
            "bash", "scripts/check-staged.sh", check=False, extra_environment=environment
        )

    def stub_uv(self) -> dict[str, str]:
        self.write(
            ".cache/bin/uv",
            """#!/usr/bin/env bash
set -euo pipefail
printf '%s\n' "$*" >> "$AXIUM_TEST_UV_LOG"
case "$*" in
  'run --no-sync '*)
    for variable in $(git rev-parse --local-env-vars); do
      if [ -n "${!variable:-}" ]; then
        echo "Git context leaked into a check: $variable" >&2
        exit 99
      fi
    done
    ;;
esac
""",
        )
        stub = self.root / ".cache/bin/uv"
        stub.chmod(0o755)
        return {
            "PATH": str(stub.parent) + os.pathsep + self.environment.get("PATH", ""),
            "AXIUM_TEST_UV_LOG": str(self.root / ".cache/uv.log"),
        }

    def test_new_workspace_package_is_checked_without_listing_it(self) -> None:
        shutil.copyfile(ROOT / "pyproject.toml", self.root / "pyproject.toml")
        self.write(
            "packages/extra/pyproject.toml", '[project]\nname = "axium-extra"\nversion = "1"\n'
        )
        source = "packages/extra/src/axium_extra/__init__.py"
        test = "packages/extra/tests/test_extra.py"
        self.write(source, 'number: int = "wrong"\n')
        self.write(test, 'def test_extra() -> None:\n    value: int = "wrong"\n')
        self.write("examples/__init__.py", "")
        self.write("civilization-starter/factory.py", "")
        self.write("sample.py", "import pytest\n\nimport axium_extra\n")

        with self.subTest(tool="pytest"):
            result = self.run_command(
                sys.executable, "-m", "pytest", "--collect-only", "-q", check=False
            )
            self.assertEqual(result.returncode, 0, result.stdout)
            self.assertIn(f"{test}::test_extra", result.stdout)
        with self.subTest(tool="mypy"):
            result = self.run_command(sys.executable, "-m", "mypy", check=False)
            self.assertEqual(result.returncode, 1, result.stdout)
            for path in (source, test):
                self.assertIn(f"{path}:", result.stdout)
        with self.subTest(tool="ruff"):
            ruff = str(Path(sys.executable).parent / "ruff")
            result = self.run_command(ruff, "check", "--select", "I", "sample.py", check=False)
            self.assertEqual(result.returncode, 0, result.stdout)

    def test_valid_staged_code_ignores_and_preserves_invalid_unstaged_code(self) -> None:
        self.write("sample.py", "value = 2\n")
        self.run_command("git", "add", "sample.py")
        self.write("sample.py", "value = (\n")
        before = self.run_command("git", "diff", "--cached", "--binary").stdout
        result = self.check_staged()
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertEqual((self.root / "sample.py").read_text(), "value = (\n")
        self.assertEqual(self.run_command("git", "diff", "--cached", "--binary").stdout, before)

    def test_invalid_staged_code_is_not_hidden_by_clean_unstaged_copy(self) -> None:
        self.write("sample.py", "value = (\n")
        self.run_command("git", "add", "sample.py")
        self.write("sample.py", "value = 2\n")
        result = self.check_staged()
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertEqual(self.run_command("git", "show", ":sample.py").stdout, "value = (\n")
        self.assertEqual((self.root / "sample.py").read_text(), "value = 2\n")

    def test_invalid_unstaged_project_configuration_does_not_affect_hook(self) -> None:
        self.write("sample.py", "value = 2\n")
        self.run_command("git", "add", "sample.py")
        self.write("pyproject.toml", "[invalid\n")
        result = self.check_staged()
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertEqual((self.root / "pyproject.toml").read_text(), "[invalid\n")

    def test_staged_lint_error_is_not_hidden_by_clean_working_copy(self) -> None:
        self.write("sample.py", "import os\n\nvalue = 2\n")
        self.run_command("git", "add", "sample.py")
        self.write("sample.py", "value = 2\n")
        result = self.check_staged()
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertIn("F401", result.stdout)

    def test_checks_use_staged_ruff_configuration(self) -> None:
        self.write("pyproject.toml", "[tool.ruff]\nline-length = 50\n")
        self.write(
            "sample.py", 'values = ["one", "two", "three", "four", "five", "six", "seven"]\n'
        )
        self.run_command("git", "add", "pyproject.toml", "sample.py")
        self.write("pyproject.toml", "[tool.ruff]\nline-length = 100\n")
        result = self.check_staged()
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertIn("Would reformat: sample.py", result.stdout)

    def test_staged_queue_error_is_not_hidden_by_unstaged_repair(self) -> None:
        valid = (self.root / "TODO.md").read_text()
        self.write("TODO.md", valid + "\n- [DOCS] `no-source` — **Record the source.**\n")
        self.run_command("git", "add", "TODO.md")
        self.write("TODO.md", valid)
        result = self.check_staged()
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertIn('has no "Source:" line', result.stdout)

    def test_staged_link_target_deletion_is_not_hidden_by_working_file(self) -> None:
        self.run_command("git", "rm", "--cached", "guide.md")
        self.assertTrue((self.root / "guide.md").exists())
        result = self.check_staged()
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertIn("broken link -> guide.md", result.stdout)

    def test_repository_local_temporary_directory_keeps_snapshot_isolated(self) -> None:
        valid = (self.root / "TODO.md").read_text()
        self.write("TODO.md", valid + "\n- [DOCS] `no-source` — **Record the source.**\n")
        self.run_command("git", "add", "TODO.md")
        self.write("TODO.md", valid)
        temporary = self.root / ".cache/tmp"
        temporary.mkdir(parents=True)
        result = self.check_staged(TMPDIR=str(temporary))
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertIn('has no "Source:" line', result.stdout)
        self.assertEqual(list(temporary.iterdir()), [])

    def test_snapshot_checks_detach_inherited_git_context(self) -> None:
        valid = (self.root / "TODO.md").read_text()
        self.write("TODO.md", valid + "\n- [DOCS] `no-source` — **Record the source.**\n")
        self.run_command("git", "add", "TODO.md")
        self.write("TODO.md", valid)
        before = (self.root / ".git/config").read_bytes()
        result = self.check_staged(
            GIT_DIR=str(self.root / ".git"),
            GIT_WORK_TREE=str(self.root),
            GIT_COMMON_DIR=str(self.root / ".git"),
            GIT_INDEX_FILE=str(self.root / ".git/index"),
            GIT_CONFIG_COUNT="1",
            GIT_CONFIG_KEY_0="core.worktree",
            GIT_CONFIG_VALUE_0=str(self.root),
        )
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertIn('has no "Source:" line', result.stdout)
        self.assertEqual((self.root / ".git/config").read_bytes(), before)

    def test_setup_is_idempotent_and_installed_hook_runs_on_commits(self) -> None:
        environment = self.stub_uv()
        for _ in range(2):
            self.run_command("bash", "scripts/setup.sh", extra_environment=environment)
        self.assertEqual(
            self.run_command("git", "config", "--local", "--get", "core.hooksPath").stdout.strip(),
            ".githooks",
        )
        self.assertEqual(
            (self.root / ".cache/uv.log").read_text().splitlines(),
            ["sync --locked --all-packages"] * 2,
        )
        self.write("sample.py", "value = 2\n")
        self.run_command("git", "add", "sample.py")
        good = self.commit("Valid staged change")
        self.assertIn("check-links: all relative links and anchors resolve", good.stdout)
        self.write("sample.py", "value = (\n")
        self.run_command("git", "add", "sample.py")
        bad = self.commit("Invalid staged change", check=False)
        self.assertNotEqual(bad.returncode, 0, bad.stdout)

    def test_setup_refuses_an_effective_global_hooks_path(self) -> None:
        self.write(".cache/global-config", "[core]\n\thooksPath = /another/hooks\n")
        environment = {
            **self.stub_uv(),
            "GIT_CONFIG_GLOBAL": str(self.root / ".cache/global-config"),
        }
        result = self.run_command(
            "bash", "scripts/setup.sh", check=False, extra_environment=environment
        )
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertIn("refusing to replace configured hooks path", result.stdout)
        self.assertFalse((self.root / ".cache/uv.log").exists())
        self.assertNotEqual(
            self.run_command(
                "git", "config", "--local", "--get", "core.hooksPath", check=False
            ).returncode,
            0,
        )

    def test_setup_from_linked_worktree_uses_hooks_relative_to_each_checkout(self) -> None:
        environment = self.stub_uv()
        linked = self.root / ".cache/linked"
        self.run_command("git", "worktree", "add", "--quiet", "-b", "linked", str(linked))
        original_root = self.root
        self.root = linked
        try:
            self.run_command("bash", "scripts/setup.sh", extra_environment=environment)
            self.assertEqual(
                self.run_command("git", "config", "--get", "core.hooksPath").stdout.strip(),
                ".githooks",
            )
            # A stand-in proves Git selects this checkout's hook, rather than
            # pinning the shared repository setting to the setup checkout.
            self.write(
                ".githooks/pre-commit", "#!/usr/bin/env bash\necho linked-hook >&2\nexit 1\n"
            )
            self.write("sample.py", "value = 2\n")
            self.run_command("git", "add", "sample.py")
            result = self.commit("Linked checkout", check=False)
            self.assertNotEqual(result.returncode, 0, result.stdout)
            self.assertIn("linked-hook", result.stdout)
        finally:
            self.root = original_root
        self.write("sample.py", "value = 3\n")
        self.run_command("git", "add", "sample.py")
        result = self.commit("Original checkout")
        self.assertIn("check-links: all relative links and anchors resolve", result.stdout)

    def test_setup_refuses_to_shadow_active_default_hooks(self) -> None:
        self.write(".git/hooks/pre-commit", "#!/usr/bin/env bash\nexit 0\n")
        (self.root / ".git/hooks/pre-commit").chmod(0o755)
        result = self.run_command(
            "bash", "scripts/setup.sh", check=False, extra_environment=self.stub_uv()
        )
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertIn("refusing to shadow existing hook", result.stdout)

    def test_failed_dependency_sync_does_not_install_hooks(self) -> None:
        environment = self.stub_uv()
        self.write(".cache/bin/uv", "#!/usr/bin/env bash\nexit 23\n")
        result = self.run_command(
            "bash", "scripts/setup.sh", check=False, extra_environment=environment
        )
        self.assertEqual(result.returncode, 23, result.stdout)
        self.assertNotEqual(
            self.run_command("git", "config", "--get", "core.hooksPath", check=False).returncode,
            0,
        )

    def test_pre_push_clears_git_context_before_type_and_test_checks(self) -> None:
        environment = {
            **self.stub_uv(),
            "GIT_DIR": str(self.root / ".git"),
            "GIT_WORK_TREE": str(self.root),
            "GIT_COMMON_DIR": str(self.root / ".git"),
            "GIT_INDEX_FILE": str(self.root / ".git/index"),
            "GIT_CONFIG_COUNT": "1",
            "GIT_CONFIG_KEY_0": "core.worktree",
            "GIT_CONFIG_VALUE_0": str(self.root),
        }
        self.run_command("bash", ".githooks/pre-push", extra_environment=environment)
        self.assertEqual(
            (self.root / ".cache/uv.log").read_text().splitlines(),
            [
                "run --no-sync mypy",
                "run --no-sync pytest",
                "run --no-sync python -m unittest discover -s scripts/tests -p test_*.py",
            ],
        )


if __name__ == "__main__":
    unittest.main()
