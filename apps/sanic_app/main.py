"""Sanic implementation using the common validation and JSON path."""

from __future__ import annotations

import json
import os
from typing import Any

from sanic import Request, Sanic
from sanic.exceptions import PayloadTooLarge
from sanic.response import raw

from apps.shared.config import Settings
from apps.shared.database import BENCHMARK_ITEM_ID, create_pool, fetch_benchmark_item
from apps.shared.runtime import RUNTIME_PATH, event_loop_choice, run_uvicorn, runtime_payload, server_choice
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


def _response(payload: object, status: int = 200) -> Any:
    return raw(encode_json(payload), status=status, content_type="application/json")


def create_app(name: str = "benchmark_sanic") -> Sanic:
    application = Sanic(name)
    application.config.REQUEST_MAX_SIZE = MAX_REQUEST_BODY_BYTES
    application.config.ACCESS_LOG = False
    application.config.KEEP_ALIVE_TIMEOUT = 120
    application.config.RESPONSE_TIMEOUT = 120
    application.config.REQUEST_TIMEOUT = 120
    loop_choice = event_loop_choice()
    if loop_choice is not None:
        application.config.USE_UVLOOP = loop_choice == "uvloop"
    application.ctx.settings = Settings.from_env()
    application.ctx.db_pool = None

    @application.exception(PayloadTooLarge)
    async def request_too_large(_: Request, __: PayloadTooLarge) -> Any:
        return _response(REQUEST_TOO_LARGE_PAYLOAD, status=413)

    @application.before_server_start
    async def initialize(service: Sanic) -> None:
        settings = Settings.from_env()
        service.ctx.settings = settings
        if settings.database_url:
            service.ctx.db_pool = await create_pool(
                settings.database_url,
                min_size=settings.db_pool_min_size,
                max_size=settings.db_pool_max_size,
            )

    @application.after_server_stop
    async def close_pool(service: Sanic) -> None:
        if service.ctx.db_pool is not None:
            await service.ctx.db_pool.close()

    @application.get("/health")
    async def health(_: Request) -> Any:
        return _response(HEALTH_PAYLOAD)

    @application.get(RUNTIME_PATH)
    async def runtime(_: Request) -> Any:
        return _response(runtime_payload())

    @application.get("/benchmark/http")
    async def benchmark_http(_: Request) -> Any:
        return _response(HTTP_PAYLOAD)

    @application.post("/benchmark/json")
    async def benchmark_json(request: Request) -> Any:
        if len(request.body) > MAX_REQUEST_BODY_BYTES:
            return _response(REQUEST_TOO_LARGE_PAYLOAD, status=413)
        try:
            payload = json.loads(request.body)
        except (ValueError, UnicodeDecodeError):
            return _response(INVALID_JSON_PAYLOAD, status=422)
        response, error = json_workload(payload)
        return _response(error, status=422) if error else _response(response)

    @application.get("/benchmark/io")
    async def benchmark_io(request: Request) -> Any:
        return _response(await io_workload(request.app.ctx.settings.io_delay_ms))

    @application.get("/benchmark/database")
    async def benchmark_database(request: Request) -> Any:
        pool = request.app.ctx.db_pool
        if pool is None:
            return _response(DATABASE_UNAVAILABLE_PAYLOAD, status=503)
        record = await fetch_benchmark_item(pool, BENCHMARK_ITEM_ID)
        return _response(DATABASE_NOT_FOUND_PAYLOAD, status=404) if record is None else _response(record)

    @application.get("/benchmark/cpu")
    async def benchmark_cpu(request: Request) -> Any:
        return _response(cpu_workload(request.app.ctx.settings.cpu_iterations))

    return application


app = create_app()


def main() -> None:
    if server_choice() == "uvicorn":
        # Pass the object, not an import string: re-importing the module would
        # register a second Sanic app under the same name.
        run_uvicorn(app)
        return
    app.run(
        host=os.getenv("HOST", "0.0.0.0"),
        port=int(os.getenv("PORT", "8000")),
        workers=1,
        auto_reload=False,
        access_log=False,
        dev=False,
        backlog=4096,
    )


if __name__ == "__main__":
    main()
