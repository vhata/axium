"""Local privileged management credential; controller execution remains trusted."""

import stat
from pathlib import Path

from axium_server.settings import SettingsError


def read_token(data_dir: Path) -> str:
    path = data_dir / "management.token"
    st = path.lstat()
    if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1 or st.st_mode & 0o077:
        raise SettingsError("management token must be a private regular file")
    token = path.read_text(encoding="ascii").strip()
    if not 32 <= len(token) <= 512 or not all(
        character.isalnum() or character in "-_" for character in token
    ):
        raise SettingsError("invalid management token")
    return token
