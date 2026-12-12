"""The management credential must be private, unaliased and usable as a bearer token."""

from pathlib import Path

import pytest

from axium_server.auth import read_token
from axium_server.settings import SettingsError


def token_file(directory: Path, data: bytes) -> Path:
    path = directory / "management.token"
    path.write_bytes(data + b"\n")
    path.chmod(0o600)
    return path


@pytest.mark.parametrize("size", [32, 512])
def test_private_token_at_length_limit(tmp_path: Path, size: int) -> None:
    token = "Az0-_" + "x" * (size - 5)
    token_file(tmp_path, token.encode("ascii"))
    assert read_token(tmp_path) == token


@pytest.mark.parametrize("data", [b"x" * 31, b"x" * 513, b"x" * 31 + b"=", b"x " * 32])
def test_invalid_token_text(tmp_path: Path, data: bytes) -> None:
    token_file(tmp_path, data)
    with pytest.raises(SettingsError, match="invalid management token"):
        read_token(tmp_path)


def test_token_must_be_ascii(tmp_path: Path) -> None:
    token_file(tmp_path, ("é" * 32).encode())
    with pytest.raises(UnicodeDecodeError):
        read_token(tmp_path)


@pytest.mark.parametrize("mode", [0o640, 0o602, 0o601])
def test_token_must_be_private(tmp_path: Path, mode: int) -> None:
    path = token_file(tmp_path, b"x" * 32)
    path.chmod(mode)
    with pytest.raises(SettingsError, match="private regular file"):
        read_token(tmp_path)


@pytest.mark.parametrize("symbolic", [True, False], ids=["symlink", "hardlink"])
def test_token_must_have_one_name(tmp_path: Path, symbolic: bool) -> None:
    path = token_file(tmp_path, b"x" * 32)
    other = tmp_path / "other"
    if symbolic:
        path.rename(other)
        path.symlink_to(other)
    else:
        other.hardlink_to(path)
    with pytest.raises(SettingsError, match="private regular file"):
        read_token(tmp_path)
