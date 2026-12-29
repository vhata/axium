"""Explicit connection configuration; credentials never enter command arguments."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from axium_client.transport import ClientError, _safe_token, _safe_url


@dataclass(frozen=True)
class Config:
    url: str
    token: str | None = field(default=None, repr=False)
    timeout: float = 30.0
    allow_insecure_http: bool = False


def load_config(
    *,
    url: str | None = None,
    token_file: Path | None = None,
    timeout: float = 30.0,
    allow_insecure_http: bool | None = None,
    environment: Mapping[str, str] | None = None,
) -> Config:
    env = os.environ if environment is None else environment
    insecure = allow_insecure_http
    if insecure is None:
        setting = env.get("AXIUM_ALLOW_INSECURE_HTTP", "")
        if setting not in ("", "0", "1"):
            raise ClientError(
                "invalid_configuration", "AXIUM_ALLOW_INSECURE_HTTP must be 1, 0 or unset"
            )
        insecure = setting == "1"
    selected_url = _safe_url(
        url if url is not None else env.get("AXIUM_URL", "http://127.0.0.1:8000"),
        allow_insecure_http=insecure,
    )
    selected_file = token_file
    if selected_file is None and env.get("AXIUM_TOKEN_FILE"):
        selected_file = Path(env["AXIUM_TOKEN_FILE"])
    token: str | None
    if selected_file is not None:
        try:
            token = selected_file.read_text(encoding="utf-8").strip()
        except (OSError, UnicodeError) as error:
            raise ClientError(
                "invalid_configuration", "Cannot read the configured token file"
            ) from error
    else:
        token = env.get("AXIUM_TOKEN")
    return Config(selected_url, _safe_token(token), timeout, insecure)
