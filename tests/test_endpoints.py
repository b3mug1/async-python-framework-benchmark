from __future__ import annotations

import asyncio
import json
import time
import uuid
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator, Callable, Awaitable

import httpx
import pytest
from aiohttp.test_utils import TestClient as AiohttpTestClient
from aiohttp.test_utils import TestServer

from apps.aiohttp_app.main import create_app as create_aiohttp_app
from apps.fastapi_app.main import create_app as create_fastapi_app
from apps.sanic_app.main import create_app as create_sanic_app
from apps.shared.config import Settings
from apps.shared.workloads import io_workload

Framework = str
RequestFunction = Callable[..., Awaitable[tuple[int, dict[str, Any]]]]
FRAMEWORKS = ["fastapi", "aiohttp", "sanic"]
VALID_PAYLOAD = {
    "request_id": "test-request",
    "metadata": {"source": "pytest", "tags": ["one", "two"]},
    "items": [
        {"name": "book", "quantity": 2, "unit_price": 3.75},
        {"name": "pen", "quantity": 4, "unit_price": 1.2},
    ],
    "options": {"enabled": True, "threshold": 0.75},
}


@asynccontextmanager
async def open_client(framework: Framework) -> AsyncIterator[RequestFunction]:
    if framework == "fastapi":
        app = create_fastapi_app()
        app.state.settings = Settings.from_env()
        app.state.db_pool = None
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            async def request(method: str, path: str, body: Any = None) -> tuple[int, dict[str, Any]]:
                response = await client.request(method, path, json=body)
                return response.status_code, response.json()

            yield request
    elif framework == "aiohttp":
        async with AiohttpTestClient(TestServer(create_aiohttp_app())) as client:
            async def request(method: str, path: str, body: Any = None) -> tuple[int, dict[str, Any]]:
                response = await client.request(method, path, json=body)
                return response.status, await response.json()

            yield request
    else:
        app = create_sanic_app(f"test_sanic_{uuid.uuid4().hex}")
        client = app.asgi_client

        async def request(method: str, path: str, body: Any = None) -> tuple[int, dict[str, Any]]:
            if method == "GET":
                _, response = await client.get(path)
            else:
                _, response = await client.post(path, json=body)
            return response.status, json.loads(response.body)

        try:
            yield request
        finally:
            await client.aclose()


@pytest.mark.parametrize("framework", FRAMEWORKS)
async def test_required_endpoints_and_status_codes(framework: Framework) -> None:
    async with open_client(framework) as request:
        status, health = await request("GET", "/health")
        assert (status, health) == (200, {"status": "ok"})

        status, http_payload = await request("GET", "/benchmark/http")
        assert status == 200
        assert http_payload == {
            "message": "benchmark",
            "version": 1,
            "items": ["alpha", "beta", "gamma"],
        }

        status, io_payload = await request("GET", "/benchmark/io")
        assert status == 200
        assert io_payload == {"delay_ms": 30}

        status, database_payload = await request("GET", "/benchmark/database")
        assert (status, database_payload) == (503, {"detail": "database_unavailable"})

        status, cpu_payload = await request("GET", "/benchmark/cpu")
        assert status == 200
        assert cpu_payload["iterations"] == 10_000
        assert len(cpu_payload["digest"]) == 64


@pytest.mark.parametrize("framework", FRAMEWORKS)
async def test_json_validation_and_response_are_consistent(framework: Framework) -> None:
    async with open_client(framework) as request:
        status, valid = await request("POST", "/benchmark/json", VALID_PAYLOAD)
        assert status == 200
        assert valid["request_id"] == "test-request"
        assert valid["item_count"] == 2
        assert valid["total_quantity"] == 6
        assert valid["total_value"] == 12.3
        assert valid["echo"]["tags"] == ["one", "two"]

        invalid = {**VALID_PAYLOAD, "items": [{"name": "book", "quantity": True, "unit_price": 3.75}]}
        status, error = await request("POST", "/benchmark/json", invalid)
        assert (status, error) == (422, {"detail": "invalid_request"})


@pytest.mark.parametrize("framework", FRAMEWORKS)
async def test_oversized_json_is_rejected_consistently(framework: Framework) -> None:
    async with open_client(framework) as request:
        status, error = await request("POST", "/benchmark/json", {"large": "x" * 1_100_000})
        assert (status, error) == (413, {"detail": "request_too_large"})


@pytest.mark.parametrize("framework", FRAMEWORKS)
async def test_cpu_workload_is_deterministic(framework: Framework) -> None:
    async with open_client(framework) as request:
        first_status, first = await request("GET", "/benchmark/cpu")
        second_status, second = await request("GET", "/benchmark/cpu")
        assert first_status == second_status == 200
        assert first == second


async def test_shared_io_workload_allows_concurrent_waits() -> None:
    started = time.perf_counter()
    responses = await asyncio.gather(*(io_workload(30) for _ in range(6)))
    elapsed = time.perf_counter() - started
    assert responses == [{"delay_ms": 30}] * 6
    assert elapsed < 0.15


async def test_all_frameworks_return_equivalent_payloads() -> None:
    outcomes: dict[str, list[tuple[int, dict[str, Any]]]] = {}
    for framework in FRAMEWORKS:
        async with open_client(framework) as request:
            outcomes[framework] = [
                await request("GET", "/health"),
                await request("GET", "/benchmark/http"),
                await request("POST", "/benchmark/json", VALID_PAYLOAD),
                await request("GET", "/benchmark/io"),
                await request("GET", "/benchmark/database"),
                await request("GET", "/benchmark/cpu"),
            ]
    assert outcomes["fastapi"] == outcomes["aiohttp"] == outcomes["sanic"]


@pytest.mark.parametrize("framework", FRAMEWORKS)
async def test_runtime_endpoint_reports_the_serving_event_loop(framework: Framework) -> None:
    async with open_client(framework) as request:
        status, runtime = await request("GET", "/runtime")
    assert status == 200
    # The test clients run on the standard asyncio loop.
    assert runtime["event_loop"] == "asyncio"
    assert runtime["event_loop_class"].startswith("asyncio.")


def test_runtime_settings_reject_unknown_values(monkeypatch: pytest.MonkeyPatch) -> None:
    from apps.shared import runtime

    monkeypatch.setenv("EVENT_LOOP", "trio")
    with pytest.raises(ValueError):
        runtime.event_loop_choice()
    monkeypatch.setenv("APP_SERVER", "gunicorn")
    with pytest.raises(ValueError):
        runtime.server_choice()


def test_aiohttp_refuses_an_asgi_server(monkeypatch: pytest.MonkeyPatch) -> None:
    from apps.aiohttp_app import main as aiohttp_main

    monkeypatch.setenv("APP_SERVER", "uvicorn")
    with pytest.raises(ValueError, match="not an ASGI application"):
        aiohttp_main.main()


def test_sanic_event_loop_override_sets_use_uvloop(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("EVENT_LOOP", "asyncio")
    app = create_sanic_app(f"test_sanic_{uuid.uuid4().hex}")
    assert app.config.USE_UVLOOP is False


def test_sanic_uvicorn_entry_point_passes_the_app_object(monkeypatch: pytest.MonkeyPatch) -> None:
    from apps.sanic_app import main as sanic_main

    started: list[Any] = []
    monkeypatch.setenv("APP_SERVER", "uvicorn")
    monkeypatch.setattr(sanic_main, "run_uvicorn", started.append)
    sanic_main.main()
    assert started == [sanic_main.app]
