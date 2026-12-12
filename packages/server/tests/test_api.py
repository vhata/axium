"""Transport contracts using a controlled pending command, never real-time sleeps."""

import asyncio
import threading
from collections.abc import AsyncIterator
from concurrent.futures import Future
from dataclasses import replace
from pathlib import Path

import httpx2 as httpx
import pytest
from fastapi.testclient import TestClient

from axium_server.app import create_app
from axium_server.coordinator import Coordinator
from axium_server.models import Command, OperationError, Status


class ControlledOwner(Coordinator):
    def __init__(self) -> None:
        self.current = Status(state="paused", committed_tick=7, tick_interval=5.0)
        self.commands: list[tuple[Command, float | None, Future[Status]]] = []
        self.started = False
        self.start_thread: int | None = None
        self.stop_thread: int | None = None
        self.submitted: asyncio.Event | None = None

    def start(self) -> None:
        self.started = True
        self.start_thread = threading.get_ident()

    def stop(self) -> None:
        self.stop_thread = threading.get_ident()

    def status(self) -> Status:
        return self.current

    def submit(self, command: Command, *, interval: float | None = None) -> Future[Status]:
        future: Future[Status] = Future()
        self.commands.append((command, interval, future))
        if self.submitted is not None:
            self.submitted.set()
        return future


def test_status_liveness_readiness_and_lifespan(tmp_path: Path) -> None:
    owner = ControlledOwner()
    with TestClient(
        create_app(tmp_path, coordinator=owner, management_token="test-token"),
        headers={"Authorization": "Bearer test-token"},
    ) as client:
        assert owner.started
        assert client.get("/livez").json() == {"live": True}
        status = client.get("/status")
        assert status.status_code == 200
        assert status.json() == {
            "state": "paused",
            "committed_tick": 7,
            "tick_interval": 5.0,
            "tick_in_progress": False,
            "error_code": None,
            "recovery_required": False,
            "ready": True,
        }
        assert client.get("/readyz").status_code == 200
        owner.current = replace(owner.current, state="failed", recovery_required=True)
        assert client.get("/livez").status_code == 200
        assert client.get("/readyz").status_code == 503
        assert client.get("/status").json()["ready"] is False
        owner.current = Status()
        assert client.get("/readyz").status_code == 503
        assert client.get("/status").json()["committed_tick"] is None
    assert owner.stop_thread is not None and owner.stop_thread != owner.start_thread


@pytest.mark.parametrize("seconds", [0, -1, 0.001, 86401, True, "5", None, {}, []])
def test_invalid_interval_never_reaches_owner(tmp_path: Path, seconds: object) -> None:
    owner = ControlledOwner()
    with TestClient(
        create_app(tmp_path, coordinator=owner, management_token="test-token"),
        headers={"Authorization": "Bearer test-token"},
    ) as client:
        response = client.put("/interval", json={"seconds": seconds})
        assert response.status_code == 422
        assert response.json() == {"error": "invalid_request"}
        assert not owner.commands


def test_explicit_schema_and_information_boundary(tmp_path: Path) -> None:
    owner = ControlledOwner()
    with TestClient(
        create_app(tmp_path, coordinator=owner, management_token="test-token"),
        headers={"Authorization": "Bearer test-token"},
    ) as client:
        for route in ("/pause", "/resume", "/step"):
            assert client.post(route).status_code == 422
            assert client.post(route, json={"memory": "hidden"}).json() == {
                "error": "invalid_request"
            }
            error = client.get(route)
            assert error.status_code == 405
            assert error.json() == {"error": "method_not_allowed"}
            assert error.headers["allow"] == "POST"
        for route in ("/snapshot", "/world", "/journal", "/deployments", "/memories", "/messages"):
            assert client.get(route).status_code == 404
        for raw in ('{"seconds": NaN}', '{"seconds": Infinity}', '{"seconds": 1e999}'):
            result = client.put(
                "/interval", content=raw, headers={"content-type": "application/json"}
            )
            assert result.status_code == 422
            assert result.json() == {"error": "invalid_request"}
        assert not owner.commands
        schema = client.get("/openapi.json").json()
        assert {path for path in schema["paths"] if not path.startswith("/player/")} == {
            "/livez",
            "/readyz",
            "/status",
            "/pause",
            "/resume",
            "/step",
            "/interval",
        }
        assert schema["paths"]["/step"]["post"]["responses"]["422"]["content"]["application/json"][
            "schema"
        ]["$ref"].endswith("/ErrorResponse")


def test_commands_wait_for_boundary_without_blocking_event_loop(tmp_path: Path) -> None:
    async def run() -> None:
        owner = ControlledOwner()
        owner.submitted = asyncio.Event()
        transport = httpx.ASGITransport(
            app=create_app(tmp_path, coordinator=owner, management_token="test-token")
        )
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://local",
            headers={"Authorization": "Bearer test-token"},
        ) as client:
            for route, command, body in (
                ("/pause", "pause", {}),
                ("/resume", "resume", {}),
                ("/step", "step", {}),
                ("/interval", "interval", {"seconds": 2}),
            ):
                owner.submitted.clear()
                pending = asyncio.create_task(
                    client.request("PUT" if route == "/interval" else "POST", route, json=body)
                )
                await asyncio.wait_for(owner.submitted.wait(), 2)
                assert not pending.done()
                # Pending SQLite/controller work must not occupy the HTTP loop.
                assert (await client.get("/livez")).json() == {"live": True}
                assert (await client.get("/status")).json()["committed_tick"] == 7
                name, interval, future = owner.commands[-1]
                assert name == command
                assert interval == (2.0 if route == "/interval" else None)
                future.set_result(replace(owner.current, committed_tick=8))
                response = await asyncio.wait_for(pending, 2)
                assert response.status_code == 200
                assert response.json()["committed_tick"] == 8

    asyncio.run(run())


def test_disconnect_preserves_accepted_command_and_handles_late_failure(tmp_path: Path) -> None:
    async def run() -> None:
        owner = ControlledOwner()
        owner.submitted = asyncio.Event()
        transport = httpx.ASGITransport(
            app=create_app(tmp_path, coordinator=owner, management_token="test-token")
        )
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://local",
            headers={"Authorization": "Bearer test-token"},
        ) as client:
            pending = asyncio.create_task(client.post("/step", json={}))
            await asyncio.wait_for(owner.submitted.wait(), 2)
            future = owner.commands[-1][2]
            pending.cancel()
            with pytest.raises(asyncio.CancelledError):
                await pending
            assert not future.cancelled()
            future.set_exception(OperationError("tick_failed", 503))
            # Drain callbacks without a clock-based sleep or leaked-future warning.
            drained = asyncio.Event()
            asyncio.get_running_loop().call_soon(drained.set)
            await drained.wait()

    asyncio.run(run())


@pytest.mark.parametrize("code, status", [("not_paused", 409), ("world_failed", 503)])
def test_operational_errors_have_predictable_schema(tmp_path: Path, code: str, status: int) -> None:
    async def run() -> None:
        owner = ControlledOwner()
        owner.submitted = asyncio.Event()
        transport = httpx.ASGITransport(
            app=create_app(tmp_path, coordinator=owner, management_token="test-token")
        )
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://local",
            headers={"Authorization": "Bearer test-token"},
        ) as client:
            pending = asyncio.create_task(client.post("/step", json={}))
            await asyncio.wait_for(owner.submitted.wait(), 2)
            owner.commands[-1][2].set_exception(OperationError(code, status))
            response = await pending
            assert response.status_code == status
            assert response.json() == {"error": code}

    asyncio.run(run())


def test_authentication_precedes_routing(tmp_path: Path) -> None:
    app = create_app(tmp_path, coordinator=ControlledOwner(), management_token="test-token")
    with TestClient(app) as client:
        for path in ("/status", "/player/software", "/unknown"):
            for authorization in ("", "Bearer wrong-token", "Basic test-token"):
                headers = {"Authorization": authorization} if authorization else {}
                response = client.get(path, headers=headers)
                assert response.status_code == 401
                assert response.json() == {"error": "unauthorized"}
                assert response.headers["WWW-Authenticate"] == "Bearer"
        client.headers["Authorization"] = "Bearer test-token"
        for path in ("/unknown", "/docs", "/redoc"):
            error = client.get(path)
            assert error.status_code == 404
            assert error.json() == {"error": "not_found"}
        assert client.get("/status").status_code == 200


@pytest.mark.parametrize("invalid", [False, True], ids=["missing", "invalid"])
def test_unusable_token_disables_management_only(tmp_path: Path, invalid: bool) -> None:
    if invalid:
        token_path = tmp_path / "management.token"
        token_path.write_text("short")
        token_path.chmod(0o600)
    with TestClient(create_app(tmp_path, coordinator=ControlledOwner())) as client:
        for path in ("/livez", "/readyz", "/openapi.json"):
            assert client.get(path).status_code == 200
        for path in ("/status", "/player/software"):
            response = client.get(path, headers={"Authorization": "Bearer short"})
            assert response.status_code == 503
            assert response.json() == {"error": "management_unavailable"}


@pytest.mark.parametrize(("method", "route"), [("POST", "/step"), ("PUT", "/interval")])
def test_body_limit_counts_all_chunks(tmp_path: Path, method: str, route: str) -> None:
    async def body(extra: int) -> AsyncIterator[bytes]:
        yield b" " * (4 * 1024 * 1024)
        yield b" " * (4 * 1024 * 1024 - 2 + extra) + b"[]"

    async def run() -> None:
        owner = ControlledOwner()
        app = create_app(tmp_path, coordinator=owner, management_token="test-token")
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://local",
            headers={"Authorization": "Bearer test-token", "Content-Type": "application/json"},
        ) as client:
            # Exactly 8 MiB reaches request validation. Neither body is a command.
            response = await client.request(method, route, content=body(0))
            assert response.status_code == 422
            assert response.json() == {"error": "invalid_request"}
            response = await client.request(method, route, content=body(1))
            assert response.status_code == 413
            assert response.json() == {"error": "request_too_large"}
            assert not owner.commands

    asyncio.run(run())


def test_clock_and_player_requests_share_one_queue_limit(tmp_path: Path) -> None:
    async def run() -> None:
        # Leave the worker stopped so no request can drain while filling the queue.
        owner = Coordinator(tmp_path)
        owner._publish(state="paused")
        try:
            for _ in range(64):
                assert not owner.submit("step").done()
                assert not owner.submit_player("observation").done()
            app = create_app(tmp_path, coordinator=owner, management_token="test-token")
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app),
                base_url="http://local",
                headers={"Authorization": "Bearer test-token"},
            ) as client:
                for response in (
                    await asyncio.wait_for(client.post("/step", json={}), 2),
                    await asyncio.wait_for(client.get("/player/observation"), 2),
                ):
                    assert response.status_code == 503
                    assert response.json() == {"error": "command_queue_full"}
                assert len(owner._queue) == 128
                assert (await client.get("/status")).status_code == 200
        finally:
            owner.stop()

    asyncio.run(run())
