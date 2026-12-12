"""Allowlisted operational HTTP adapter; authority remains on the owner thread."""

from __future__ import annotations

import asyncio
import hmac
import json
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from dataclasses import asdict
from pathlib import Path

from fastapi import Depends, FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.security import HTTPBearer
from pydantic import BaseModel, ConfigDict, Field
from starlette.exceptions import HTTPException

from axium_server.auth import read_token
from axium_server.coordinator import Coordinator
from axium_server.models import Command, OperationError, State, Status
from axium_server.player_models import (
    BacklogEntry,
    BacklogList,
    BacklogRequest,
    DeploymentList,
    DeploymentReceipt,
    DeploymentRequest,
    HomeObservation,
    Label,
    PublishRequest,
    SoftwareInfo,
    SoftwareList,
    Targets,
    WireModel,
)
from axium_server.settings import MAX_INTERVAL, MIN_INTERVAL, SettingsError


class EmptyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class IntervalRequest(EmptyRequest):
    seconds: float = Field(ge=MIN_INTERVAL, le=MAX_INTERVAL, allow_inf_nan=False)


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
    401: {"model": ErrorResponse, "description": "Management credential required"},
    404: {"model": ErrorResponse, "description": "Unknown software or backlog entry"},
    413: {"model": ErrorResponse, "description": "Management transport limit exceeded"},
    409: {"model": ErrorResponse, "description": "Command conflicts with world state"},
    422: {"model": ErrorResponse, "description": "Invalid operational request"},
    503: {"model": ErrorResponse, "description": "World unavailable or command failed"},
}


def create_app(
    data_dir: Path, *, coordinator: Coordinator | None = None, management_token: str | None = None
) -> FastAPI:
    """One application, one coordinator; initialization is a separate CLI action."""
    owner = coordinator if coordinator is not None else Coordinator(data_dir)
    token = management_token
    if token is None:
        try:
            token = read_token(data_dir)
        except (OSError, ValueError, SettingsError):
            # Health remains available while initialization/recovery fails.
            token = None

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
        title="Axium player management",
        version="1",
        description=(
            "Trusted single-player operations and home-base knowledge. "
            "Publishing executes trusted code; this is not a sandbox."
        ),
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
    )
    protected = [Depends(HTTPBearer(auto_error=False))]

    @app.middleware("http")
    async def boundary(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        if request.url.path not in ("/livez", "/readyz", "/openapi.json"):
            if token is None:
                return JSONResponse(status_code=503, content={"error": "management_unavailable"})
            supplied = request.headers.get("authorization", "")
            if not hmac.compare_digest(
                supplied.encode("utf-8"), ("Bearer " + token).encode("utf-8")
            ):
                return JSONResponse(
                    status_code=401,
                    content={"error": "unauthorized"},
                    headers={"WWW-Authenticate": "Bearer"},
                )
        if request.method in ("POST", "PUT"):
            chunks = []
            size = 0
            async for chunk in request.stream():
                size += len(chunk)
                if size > 8 * 1024 * 1024:
                    return JSONResponse(status_code=413, content={"error": "request_too_large"})
                chunks.append(chunk)
            request._body = b"".join(chunks)
            if request._body:

                def pairs(items: list[tuple[str, object]]) -> dict[str, object]:
                    value: dict[str, object] = {}
                    for key, item in items:
                        if key in value:
                            raise ValueError("duplicate key")
                        value[key] = item
                    return value

                try:
                    parsed = json.loads(request._body, object_pairs_hook=pairs)
                    json.dumps(parsed, allow_nan=False, ensure_ascii=False).encode("utf-8")
                except (ValueError, UnicodeError, RecursionError):
                    return JSONResponse(status_code=422, content={"error": "invalid_request"})
        return await call_next(request)

    @app.exception_handler(404)
    @app.exception_handler(405)
    async def routing_error(request: Request, error: HTTPException) -> JSONResponse:
        code = "not_found" if error.status_code == 404 else "method_not_allowed"
        return JSONResponse({"error": code}, status_code=error.status_code, headers=error.headers)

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

    @app.get("/status", response_model=StatusResponse, dependencies=protected)
    async def status() -> StatusResponse:
        return StatusResponse.from_status(owner.status())

    async def command(name: Command, interval: float | None = None) -> StatusResponse:
        future = asyncio.wrap_future(owner.submit(name, interval=interval))
        # An accepted command remains ordered and executes even if its client
        # disconnects. Consume a late error to avoid an unobserved-future warning.
        future.add_done_callback(lambda done: None if done.cancelled() else done.exception())
        result = await asyncio.shield(future)
        return StatusResponse.from_status(result)

    @app.post(
        "/pause", response_model=StatusResponse, responses=ERROR_RESPONSES, dependencies=protected
    )
    async def pause(body: EmptyRequest) -> StatusResponse:
        return await command("pause")

    @app.post(
        "/resume", response_model=StatusResponse, responses=ERROR_RESPONSES, dependencies=protected
    )
    async def resume(body: EmptyRequest) -> StatusResponse:
        return await command("resume")

    @app.post(
        "/step", response_model=StatusResponse, responses=ERROR_RESPONSES, dependencies=protected
    )
    async def step(body: EmptyRequest) -> StatusResponse:
        return await command("step")

    @app.put(
        "/interval",
        response_model=StatusResponse,
        responses=ERROR_RESPONSES,
        dependencies=protected,
    )
    async def interval(body: IntervalRequest) -> StatusResponse:
        return await command("interval", body.seconds)

    async def player(name: str, payload: str = "{}") -> WireModel:
        future = asyncio.wrap_future(owner.submit_player(name, payload))
        future.add_done_callback(lambda done: None if done.cancelled() else done.exception())
        return await asyncio.shield(future)

    @app.get(
        "/player/observation",
        response_model=HomeObservation,
        responses=ERROR_RESPONSES,
        dependencies=protected,
    )
    async def observation() -> WireModel:
        return await player("observation")

    @app.get(
        "/player/targets", response_model=Targets, responses=ERROR_RESPONSES, dependencies=protected
    )
    async def targets() -> WireModel:
        return await player("targets")

    @app.get(
        "/player/software",
        response_model=SoftwareList,
        responses=ERROR_RESPONSES,
        dependencies=protected,
    )
    async def catalog() -> WireModel:
        return await player("catalog")

    @app.post(
        "/player/software",
        response_model=SoftwareInfo,
        responses=ERROR_RESPONSES,
        dependencies=protected,
    )
    async def publish(body: PublishRequest) -> WireModel:
        return await player("publish", body.model_dump_json())

    @app.get(
        "/player/deployments",
        response_model=DeploymentList,
        responses=ERROR_RESPONSES,
        dependencies=protected,
    )
    async def deployments() -> WireModel:
        return await player("deployments")

    @app.post(
        "/player/deployments",
        response_model=DeploymentReceipt,
        responses=ERROR_RESPONSES,
        dependencies=protected,
    )
    async def deploy(body: DeploymentRequest) -> WireModel:
        return await player("deploy", body.model_dump_json(exclude_unset=True))

    @app.get(
        "/player/backlog",
        response_model=BacklogList,
        responses=ERROR_RESPONSES,
        dependencies=protected,
    )
    async def backlog() -> WireModel:
        return await player("backlog")

    @app.get(
        "/player/backlog/{entry_id}",
        response_model=BacklogEntry,
        responses=ERROR_RESPONSES,
        dependencies=protected,
    )
    async def backlog_get(entry_id: Label) -> WireModel:
        return await player("backlog_get", json.dumps({"entry_id": entry_id}))

    @app.put(
        "/player/backlog/{entry_id}",
        response_model=BacklogEntry,
        responses=ERROR_RESPONSES,
        dependencies=protected,
    )
    async def backlog_put(entry_id: Label, body: BacklogRequest) -> WireModel:
        return await player(
            "backlog_put", json.dumps({"entry_id": entry_id, "entry": body.model_dump()})
        )

    return app
