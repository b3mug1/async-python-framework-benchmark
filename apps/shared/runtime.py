"""Server and event-loop selection shared by the benchmark entry points.

The baseline stacks keep each framework's documented default. Control stacks
override one factor at a time through environment variables:

* ``EVENT_LOOP``: ``asyncio`` or ``uvloop`` (unset keeps the stack default);
* ``APP_SERVER``: ``uvicorn`` runs an ASGI application under Uvicorn instead of
  the framework's native server (unset keeps the native server).
"""

from __future__ import annotations

import asyncio
import os
from typing import Any, Literal

EventLoopChoice = Literal["asyncio", "uvloop"]
ServerChoice = Literal["native", "uvicorn"]
RUNTIME_PATH = "/runtime"


def event_loop_choice() -> EventLoopChoice | None:
    value = os.getenv("EVENT_LOOP", "").strip().lower()
    if not value:
        return None
    if value not in ("asyncio", "uvloop"):
        raise ValueError("EVENT_LOOP must be 'asyncio' or 'uvloop'")
    return value  # type: ignore[return-value]


def server_choice() -> ServerChoice:
    value = os.getenv("APP_SERVER", "").strip().lower() or "native"
    if value not in ("native", "uvicorn"):
        raise ValueError("APP_SERVER must be 'native' or 'uvicorn'")
    return value  # type: ignore[return-value]


def runtime_payload() -> dict[str, str]:
    """Describe the event loop that is actually serving the current request."""
    loop = type(asyncio.get_running_loop())
    module = loop.__module__
    return {
        "event_loop": "uvloop" if module.split(".")[0] == "uvloop" else "asyncio",
        "event_loop_class": f"{module}.{loop.__qualname__}",
    }


def run_uvicorn(app: Any) -> None:
    """Run an ASGI app with the same Uvicorn settings as the FastAPI baseline."""
    import uvicorn

    uvicorn.run(
        app,
        host=os.getenv("HOST", "0.0.0.0"),
        port=int(os.getenv("PORT", "8000")),
        workers=1,
        reload=False,
        access_log=False,
        log_level="warning",
        timeout_keep_alive=120,
        loop=event_loop_choice() or "auto",
    )
