"""Allowlisted operational HTTP adapter; authority remains on the owner thread."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import asdict
from pathlib import Path

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from axium_server.coordinator import Coordinator
from axium_server.models import Command, OperationError, State, Status


class EmptyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class IntervalRequest(EmptyRequest):
    seconds: float = Field(ge=0.01, le=86400, allow_inf_nan=False)


class StatusResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    state: State
    committed_tick: int | None
    tick_interval: float | None
    tick_in_progress: bool
    error_code: str | None
    recovery_required: bool
    ready: bool

    @classmethod
    def from_status(cls, status: Status) -> StatusResponse:
        return cls(**asdict(status), ready=status.ready)


class LivenessResponse(BaseModel):
    live: bool = True


class ErrorResponse(BaseModel):
    error: str


ERROR_RESPONSES: dict[int | str, dict[str, object]] = {
    409: {"model": ErrorResponse, "description": "Command conflicts with world state"},
    422: {"model": ErrorResponse, "description": "Invalid operational request"},
    503: {"model": ErrorResponse, "description": "World unavailable or command failed"},
}


def create_app(data_dir: Path, *, coordinator: Coordinator | None = None) -> FastAPI:
    """One application, one coordinator; initialization is a separate CLI action."""
    owner = coordinator if coordinator is not None else Coordinator(data_dir)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        owner.start()
        try:
            yield
        finally:
            # stop joins the dedicated owner, including an already active tick.
            # SQLite is never touched by this event loop or an arbitrary pool worker.
            await asyncio.to_thread(owner.stop)

    app = FastAPI(
        title="Axium operations",
        version="1",
        description="Trusted local single-world operations; no player or developer state API.",
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
    )

    @app.exception_handler(OperationError)
    async def operation_error(request: Request, error: OperationError) -> JSONResponse:
        return JSONResponse(status_code=error.http_status, content={"error": error.code})

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request: Request, error: RequestValidationError) -> JSONResponse:
        # Do not echo arbitrary request values or implementation exception details.
        return JSONResponse(status_code=422, content={"error": "invalid_request"})

    @app.get("/livez", response_model=LivenessResponse)
    async def live() -> LivenessResponse:
        return LivenessResponse()

    @app.get(
        "/readyz",
        response_model=StatusResponse,
        responses={503: {"model": StatusResponse, "description": "World cannot safely advance"}},
    )
    async def ready(response: Response) -> StatusResponse:
        status = owner.status()
        if not status.ready:
            response.status_code = 503
        return StatusResponse.from_status(status)

    @app.get("/status", response_model=StatusResponse)
    async def status() -> StatusResponse:
        return StatusResponse.from_status(owner.status())

    async def command(name: Command, interval: float | None = None) -> StatusResponse:
        future = asyncio.wrap_future(owner.submit(name, interval=interval))
        # An accepted command remains ordered and executes even if its client
        # disconnects. Consume a late error to avoid an unobserved-future warning.
        future.add_done_callback(lambda done: None if done.cancelled() else done.exception())
        result = await asyncio.shield(future)
        return StatusResponse.from_status(result)

    @app.post("/pause", response_model=StatusResponse, responses=ERROR_RESPONSES)
    async def pause(body: EmptyRequest) -> StatusResponse:
        return await command("pause")

    @app.post("/resume", response_model=StatusResponse, responses=ERROR_RESPONSES)
    async def resume(body: EmptyRequest) -> StatusResponse:
        return await command("resume")

    @app.post("/step", response_model=StatusResponse, responses=ERROR_RESPONSES)
    async def step(body: EmptyRequest) -> StatusResponse:
        return await command("step")

    @app.put("/interval", response_model=StatusResponse, responses=ERROR_RESPONSES)
    async def interval(body: IntervalRequest) -> StatusResponse:
        return await command("interval", body.seconds)

    return app
