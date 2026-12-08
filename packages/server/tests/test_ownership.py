"""One local process owns each supported world directory; aliases fail closed."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

from axium_server.ownership import InvalidWorldPath, WorldInUse, WorldLease


def test_directory_creation_is_explicit(tmp_path: Path) -> None:
    path = tmp_path / "missing"
    with pytest.raises(FileNotFoundError), WorldLease(path):
        pass
    assert not path.exists()


def test_directory_lock_retained_and_reusable(tmp_path: Path) -> None:
    with WorldLease(tmp_path):
        with pytest.raises(WorldInUse), WorldLease(tmp_path):
            pass
    inode = (tmp_path / ".owner.lock").stat().st_ino
    with WorldLease(tmp_path):
        assert (tmp_path / ".owner.lock").stat().st_ino == inode


def test_locks_database_created_during_initialization(tmp_path: Path) -> None:
    alternate = tmp_path / "alternate"
    alternate.mkdir()
    with WorldLease(tmp_path) as lease:
        database = tmp_path / "world.sqlite3"
        database.touch()
        lease.lock_database()
        os.link(database, alternate / "world.sqlite3")
        with pytest.raises(InvalidWorldPath), WorldLease(alternate):
            pass
    with pytest.raises(InvalidWorldPath), WorldLease(tmp_path):
        pass
    (alternate / "world.sqlite3").unlink()
    (alternate / "world.sqlite3").symlink_to(database)
    with pytest.raises(InvalidWorldPath), WorldLease(alternate):
        pass
    with WorldLease(tmp_path):
        pass


def test_process_and_symlink_alias_cannot_compete(tmp_path: Path) -> None:
    alias = tmp_path / "alias"
    alias.symlink_to(tmp_path, target_is_directory=True)
    code = """from pathlib import Path
from axium_server.ownership import WorldLease, WorldInUse
import sys
try:
    with WorldLease(Path(sys.argv[1])):
        sys.exit(2)
except WorldInUse:
    sys.exit(0)
"""
    with WorldLease(tmp_path):
        result = subprocess.run([sys.executable, "-c", code, str(alias)], check=False)
        assert result.returncode == 0
