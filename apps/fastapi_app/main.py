"""FastAPI implementation using the common validation and JSON path."""

from __future__ import annotations

import json
import os
from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI, Request, Response

from apps.shared.config import Settings
from apps.shared.database import BENCHMARK_ITEM_ID, create_pool, fetch_benchmark_item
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


def _response(payload: object, status_code: int = 200) -> Response:
    return Response(encode_json(payload), status_code=status_code, media_type="application/json")


async def _read_limited_body(request: Request) -> bytes | None:
    content_length = request.headers.get("content-length")
    if content_length is not None:
        try:
            if int(content_length) > MAX_REQUEST_BODY_BYTES:
                return None
        except ValueError:
            pass

    chunks: list[bytes] = []
    body_size = 0
    async for chunk in request.stream():
        body_size += len(chunk)
        if body_size > MAX_REQUEST_BODY_BYTES:
            return None
        chunks.append(chunk)
    return b"".join(chunks)


@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncIterator[None]:
    settings = Settings.from_env()
    application.state.settings = settings
    application.state.db_pool = None
    if settings.database_url:
        application.state.db_pool = await create_pool(
            settings.database_url,
            min_size=settings.db_pool_min_size,
            max_size=settings.db_pool_max_size,
        )
    try:
        yield
    finally:
        if application.state.db_pool is not None:
            await application.state.db_pool.close()


def create_app() -> FastAPI:
    application = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)

    @application.get("/health")
    async def health() -> Response:
        return _response(HEALTH_PAYLOAD)

    @application.get("/benchmark/http")
    async def benchmark_http() -> Response:
        return _response(HTTP_PAYLOAD)

    @application.post("/benchmark/json")
    async def benchmark_json(request: Request) -> Response:
        body = await _read_limited_body(request)
        if body is None:
            return _response(REQUEST_TOO_LARGE_PAYLOAD, status_code=413)
        try:
            payload = json.loads(body)
        except (ValueError, UnicodeDecodeError):
            return _response(INVALID_JSON_PAYLOAD, status_code=422)
        response, error = json_workload(payload)
        return _response(error, status_code=422) if error else _response(response)

    @application.get("/benchmark/io")
    async def benchmark_io() -> Response:
        settings: Settings = application.state.settings
        return _response(await io_workload(settings.io_delay_ms))

    @application.get("/benchmark/database")
    async def benchmark_database() -> Response:
        pool = application.state.db_pool
        if pool is None:
            return _response(DATABASE_UNAVAILABLE_PAYLOAD, status_code=503)
        record = await fetch_benchmark_item(pool, BENCHMARK_ITEM_ID)
        return _response(DATABASE_NOT_FOUND_PAYLOAD, status_code=404) if record is None else _response(record)

    @application.get("/benchmark/cpu")
    async def benchmark_cpu() -> Response:
        settings: Settings = application.state.settings
        return _response(cpu_workload(settings.cpu_iterations))

    return application


app = create_app()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "apps.fastapi_app.main:app",
        host=os.getenv("HOST", "0.0.0.0"),
        port=int(os.getenv("PORT", "8000")),
        workers=1,
        reload=False,
        access_log=False,
        log_level="warning",
        timeout_keep_alive=120,
    )
