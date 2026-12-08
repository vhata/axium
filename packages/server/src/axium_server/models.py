"""Small immutable operational values shared by the owner and HTTP adapter."""

from dataclasses import dataclass
from typing import Literal

type State = Literal["initializing", "running", "paused", "stopping", "stopped", "failed"]
type Command = Literal["pause", "resume", "step", "interval"]


@dataclass(frozen=True)
class Status:
    state: State = "initializing"
    committed_tick: int | None = None
    tick_interval: float | None = None
    tick_in_progress: bool = False
    error_code: str | None = None
    recovery_required: bool = False

    @property
    def ready(self) -> bool:
        return self.state in ("running", "paused") and not self.recovery_required


class OperationError(Exception):
    """Only the allowlisted code is safe for HTTP; internal exceptions stay local."""

    def __init__(self, code: str, http_status: int = 409) -> None:
        super().__init__(code)
        self.code = code
        self.http_status = http_status
