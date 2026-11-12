"""Framework-independent benchmark payloads and workload functions."""

from __future__ import annotations

import asyncio
import hashlib
import json
from typing import Any

from pydantic import ValidationError

from apps.shared.schemas import BenchmarkRequest, build_json_response

HTTP_PAYLOAD: dict[str, Any] = {
    "message": "benchmark",
    "version": 1,
    "items": ["alpha", "beta", "gamma"],
}
HEALTH_PAYLOAD = {"status": "ok"}
INVALID_JSON_PAYLOAD = {"detail": "invalid_request"}
DATABASE_UNAVAILABLE_PAYLOAD = {"detail": "database_unavailable"}
DATABASE_NOT_FOUND_PAYLOAD = {"detail": "record_not_found"}
REQUEST_TOO_LARGE_PAYLOAD = {"detail": "request_too_large"}
MAX_REQUEST_BODY_BYTES = 1_048_576


def encode_json(payload: Any) -> bytes:
    """Serialize all framework responses through the same JSON implementation."""
    return json.dumps(
        payload,
        ensure_ascii=False,
        allow_nan=False,
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")


def parse_json_payload(value: Any) -> tuple[BenchmarkRequest | None, dict[str, str] | None]:
    try:
        return BenchmarkRequest.model_validate(value), None
    except (ValidationError, ValueError, TypeError):
        return None, INVALID_JSON_PAYLOAD


def json_workload(value: Any) -> tuple[dict[str, object] | None, dict[str, str] | None]:
    request, error = parse_json_payload(value)
    return (build_json_response(request), None) if request is not None else (None, error)


async def io_workload(delay_ms: int) -> dict[str, int]:
    """Wait without blocking the event loop."""
    await asyncio.sleep(delay_ms / 1000)
    return {"delay_ms": delay_ms}


def cpu_workload(iterations: int) -> dict[str, int | str]:
    """Run the same deterministic CPU loop synchronously in every framework."""
    state = 2_166_136_261
    for value in range(iterations):
        state = ((state ^ value) * 16_777_619) & 0xFFFFFFFF
    digest = hashlib.sha256(state.to_bytes(4, byteorder="big")).hexdigest()
    return {"iterations": iterations, "digest": digest}
