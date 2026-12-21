from __future__ import annotations

import os

import pytest


@pytest.fixture(autouse=True)
def isolated_service_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("EVENT_LOOP", raising=False)
    monkeypatch.delenv("APP_SERVER", raising=False)
    monkeypatch.setenv("DB_POOL_MIN_SIZE", "1")
    monkeypatch.setenv("DB_POOL_MAX_SIZE", "2")
    monkeypatch.setenv("IO_DELAY_MS", "30")
    monkeypatch.setenv("CPU_ITERATIONS", "10000")
