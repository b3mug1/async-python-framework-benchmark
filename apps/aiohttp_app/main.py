"""aiohttp implementation using the common validation and JSON path."""

from __future__ import annotations

import json
import os
from typing import Any

from aiohttp import web

from apps.shared.config import Settings
from apps.shared.database import BENCHMARK_ITEM_ID, create_pool, fetch_benchmark_item
from apps.shared.runtime import RUNTIME_PATH, event_loop_choice, runtime_payload, server_choice
from apps.shared.workloads import (
    DATABASE_NOT_FOUND_PAYLOAD,
    DATABASE_UNAVAILABLE_PAYLOAD,
    HEALTH_PAYLOAD,
    HTTP_PAYLOAD,
    INVALID_JSON_PAYLOAD,
    MAX_REQUEST_BODY_BYTES,
    REQUEST_TOO_LARGE_PAYLOAD,
    cpu_workload,
    encode_json,
    io_workload,
    json_workload,
)

SETTINGS_KEY = web.AppKey("settings", Settings)
POOL_KEY = web.AppKey("db_pool", Any)


def _response(payload: object, status: int = 200) -> web.Response:
    return web.Response(body=encode_json(payload), status=status, content_type="application/json")


async def on_startup(application: web.Application) -> None:
    settings = Settings.from_env()
    application[SETTINGS_KEY] = settings
    application[POOL_KEY] = None
    if settings.database_url:
        application[POOL_KEY] = await create_pool(
            settings.database_url,
            min_size=settings.db_pool_min_size,
            max_size=settings.db_pool_max_size,
        )
    else:
        application[POOL_KEY] = None


async def on_cleanup(application: web.Application) -> None:
    pool = application.get(POOL_KEY)
    if pool is not None:
        await pool.close()


async def health(_: web.Request) -> web.Response:
    return _response(HEALTH_PAYLOAD)


async def runtime(_: web.Request) -> web.Response:
    return _response(runtime_payload())


async def benchmark_http(_: web.Request) -> web.Response:
    return _response(HTTP_PAYLOAD)


async def benchmark_json(request: web.Request) -> web.Response:
    try:
        body = await request.read()
    except web.HTTPRequestEntityTooLarge:
        return _response(REQUEST_TOO_LARGE_PAYLOAD, status=413)
    if len(body) > MAX_REQUEST_BODY_BYTES:
        return _response(REQUEST_TOO_LARGE_PAYLOAD, status=413)
    try:
        payload = json.loads(body)
    except (ValueError, UnicodeDecodeError):
        return _response(INVALID_JSON_PAYLOAD, status=422)
    response, error = json_workload(payload)
    return _response(error, status=422) if error else _response(response)


async def benchmark_io(request: web.Request) -> web.Response:
    settings = request.app[SETTINGS_KEY]
    return _response(await io_workload(settings.io_delay_ms))


async def benchmark_database(request: web.Request) -> web.Response:
    pool = request.app[POOL_KEY]
    if pool is None:
        return _response(DATABASE_UNAVAILABLE_PAYLOAD, status=503)
    record = await fetch_benchmark_item(pool, BENCHMARK_ITEM_ID)
    return _response(DATABASE_NOT_FOUND_PAYLOAD, status=404) if record is None else _response(record)


async def benchmark_cpu(request: web.Request) -> web.Response:
    return _response(cpu_workload(request.app[SETTINGS_KEY].cpu_iterations))


def create_app() -> web.Application:
    application = web.Application(client_max_size=MAX_REQUEST_BODY_BYTES)
    application.on_startup.append(on_startup)
    application.on_cleanup.append(on_cleanup)
    application.add_routes(
        [
            web.get("/health", health),
            web.get(RUNTIME_PATH, runtime),
            web.get("/benchmark/http", benchmark_http),
            web.post("/benchmark/json", benchmark_json),
            web.get("/benchmark/io", benchmark_io),
            web.get("/benchmark/database", benchmark_database),
            web.get("/benchmark/cpu", benchmark_cpu),
        ]
    )
    return application


app = create_app()


def main() -> None:
    if server_choice() != "native":
        raise ValueError("aiohttp is not an ASGI application; APP_SERVER must be unset or 'native'")
    loop = None
    if event_loop_choice() == "uvloop":
        import uvloop

        loop = uvloop.new_event_loop()
    web.run_app(
        app,
        host=os.getenv("HOST", "0.0.0.0"),
        port=int(os.getenv("PORT", "8000")),
        access_log=None,
        print=None,
        loop=loop,
    )


if __name__ == "__main__":
    main()
