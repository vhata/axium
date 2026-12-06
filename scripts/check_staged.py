"""Check index contents without stashing, rewriting or reading unstaged files."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path


def git(root: Path, *arguments: str) -> bytes:
    return subprocess.check_output(["git", *arguments], cwd=root)


def detached_environment(root: Path) -> dict[str, str]:
    """Keep the caller's index for reads, but detach subprocess checks from it."""
    local_names = set(git(root, "rev-parse", "--local-env-vars").decode().splitlines())
    return {
        key: value
        for key, value in os.environ.items()
        if key not in local_names and not key.startswith(("GIT_CONFIG_KEY_", "GIT_CONFIG_VALUE_"))
    }


def export_index(root: Path, destination: Path) -> tuple[str, ...]:
    """Read blobs directly so checkout filters cannot change staged bytes."""
    paths = []
    for entry in git(root, "ls-files", "--stage", "-z").split(b"\0"):
        if not entry:
            continue
        metadata, raw_path = entry.split(b"\t", 1)
        mode, oid, stage = metadata.decode().split()
        if stage != "0":
            raise ValueError("resolve index conflicts before committing")
        path = os.fsdecode(raw_path)
        target = destination / path
        target.parent.mkdir(parents=True, exist_ok=True)
        if mode not in ("100644", "100755", "120000"):
            raise ValueError(f"unsupported staged file mode {mode}: {path}")
        content = git(root, "cat-file", "blob", oid)
        if mode == "120000":
            target.symlink_to(os.fsdecode(content))
        else:
            target.write_bytes(content)
            target.chmod(int(mode, 8) & 0o777)
        paths.append(path)
    return tuple(paths)


def main() -> int:
    root = Path(__file__).resolve().parent.parent
    environment = detached_environment(root)
    changed = {
        os.fsdecode(path)
        for path in git(root, "diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z").split(
            b"\0"
        )
        if path
    }
    with tempfile.TemporaryDirectory(prefix="axium-staged-") as temporary:
        snapshot = Path(temporary)
        # TMPDIR may itself live inside the working tree. Do not let validators
        # discover that enclosing repository when checking this non-Git copy.
        environment["GIT_CEILING_DIRECTORIES"] = str(snapshot.parent.resolve())
        paths = export_index(root, snapshot)
        python_paths = [
            path
            for path in paths
            if path.endswith(".py") and (path in changed or "pyproject.toml" in changed)
        ]
        if python_paths:
            ruff = Path(sys.executable).parent / "ruff"
            config = snapshot / "pyproject.toml"
            for arguments in (("format", "--check"), ("check",)):
                subprocess.run(
                    [str(ruff), *arguments, "--config", str(config), "--", *python_paths],
                    cwd=snapshot,
                    env=environment,
                    check=True,
                )
        # The vendored validators support a non-Git root. With no inherited Git
        # context they examine only this complete index snapshot.
        for script, options in (("check-queues.sh", ("--strict",)), ("check-links.sh", ())):
            subprocess.run(
                ["bash", str(snapshot / "docket/scripts" / script), *options],
                cwd=snapshot,
                env=environment,
                check=True,
            )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, subprocess.CalledProcessError) as error:
        print(f"check-staged: {error}", file=sys.stderr)
        raise SystemExit(1) from error
