"""Local POSIX process ownership, separate from SQLite's stale-head guard."""

from __future__ import annotations

import fcntl
import os
import stat
from pathlib import Path
from types import TracebackType


class WorldInUse(RuntimeError):
    """Another local owner holds the world or its initialization directory."""


class InvalidWorldPath(ValueError):
    """The database layout permits aliases outside the supported owner lock."""


class WorldLease:
    """Hold a stable lock in the canonical world directory.

    Only a regular, singly linked database at world.sqlite3 is supported;
    database symlinks/hardlinks are rejected, directory symlinks resolve to
    the same lease. Never unlink lock files or replace the database while
    serving. Advisory ownership requires a local filesystem and cooperating
    owners. Locking the database itself conflicts with SQLite on macOS.
    """

    def __init__(self, data_dir: Path) -> None:
        self._directory = data_dir.resolve()
        self._directory_fd: int | None = None

    @classmethod
    def existing(cls, data_dir: Path) -> WorldLease:
        """Require a database before creating the lock file for an existing world."""
        lease = cls(data_dir)
        # Let the normal check under the lease reject aliases, even dangling links.
        (lease._directory / "world.sqlite3").lstat()
        return lease

    @staticmethod
    def _lock(path: Path, *, create: bool) -> int:
        flags = os.O_RDWR | (os.O_CREAT if create else 0)
        descriptor = os.open(path, flags, 0o600)
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            os.close(descriptor)
            raise WorldInUse("world already has a process owner") from error
        except BaseException:
            os.close(descriptor)
            raise
        return descriptor

    def __enter__(self) -> WorldLease:
        if self._directory_fd is not None:
            raise RuntimeError("lease is already held")
        self._directory_fd = self._lock(self._directory / ".owner.lock", create=True)
        try:
            if (self._directory / "world.sqlite3").exists() or (
                self._directory / "world.sqlite3"
            ).is_symlink():
                self.lock_database()
        except BaseException:
            self.close()
            raise
        return self

    def lock_database(self) -> None:
        if self._directory_fd is None:
            raise RuntimeError("directory lease must be held first")
        # The directory lease is the lock. Validate the newly created or
        # preexisting database cannot also be opened through another lease.
        database = self._directory / "world.sqlite3"
        info = database.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise InvalidWorldPath("database must be a regular file without aliases")

    def close(self) -> None:
        if self._directory_fd is not None:
            os.close(self._directory_fd)
            self._directory_fd = None

    def __exit__(
        self,
        exception_type: type[BaseException] | None,
        exception: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.close()
