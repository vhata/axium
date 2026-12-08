"""Local POSIX process ownership, separate from SQLite's stale-head guard."""

from __future__ import annotations

import fcntl
import os
from pathlib import Path
from types import TracebackType


class WorldInUse(RuntimeError):
    """Another local owner holds the world or its initialization directory."""


class WorldLease:
    """Hold both the stable directory lock and the actual database inode.

    The directory must already exist. Initialization creates it explicitly,
    enters this lease, then calls lock_database after Store.create. Never
    unlink lock files: an open descriptor must keep naming the same inode.
    These advisory locks require a local filesystem and cooperating owners.
    """

    def __init__(self, data_dir: Path) -> None:
        self._directory = data_dir.resolve()
        self._directory_fd: int | None = None
        self._database_fd: int | None = None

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
            if (self._directory / "world.sqlite3").exists():
                self.lock_database()
        except BaseException:
            self.close()
            raise
        return self

    def lock_database(self) -> None:
        if self._directory_fd is None:
            raise RuntimeError("directory lease must be held first")
        if self._database_fd is None:
            self._database_fd = self._lock(self._directory / "world.sqlite3", create=False)

    def close(self) -> None:
        for attribute in ("_database_fd", "_directory_fd"):
            descriptor = getattr(self, attribute)
            if descriptor is not None:
                os.close(descriptor)
                setattr(self, attribute, None)

    def __exit__(
        self,
        exception_type: type[BaseException] | None,
        exception: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.close()
