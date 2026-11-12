"""Validated environment configuration shared by the benchmark services."""

from __future__ import annotations

import os
from dataclasses import dataclass


def _integer(name: str, default: int, *, minimum: int, maximum: int) -> int:
    raw_value = os.getenv(name, str(default))
    try:
        value = int(raw_value)
    except ValueError as exc:
        raise ValueError(f"{name} must be an integer") from exc
    if not minimum <= value <= maximum:
        raise ValueError(f"{name} must be between {minimum} and {maximum}")
    return value


@dataclass(frozen=True, slots=True)
class Settings:
    database_url: str | None
    db_pool_min_size: int
    db_pool_max_size: int
    io_delay_ms: int
    cpu_iterations: int

    @classmethod
    def from_env(cls) -> "Settings":
        minimum = _integer("DB_POOL_MIN_SIZE", 5, minimum=1, maximum=100)
        maximum = _integer("DB_POOL_MAX_SIZE", 20, minimum=1, maximum=100)
        if minimum > maximum:
            raise ValueError("DB_POOL_MIN_SIZE cannot exceed DB_POOL_MAX_SIZE")
        return cls(
            database_url=os.getenv("DATABASE_URL") or None,
            db_pool_min_size=minimum,
            db_pool_max_size=maximum,
            io_delay_ms=_integer("IO_DELAY_MS", 50, minimum=0, maximum=5000),
            cpu_iterations=_integer("CPU_ITERATIONS", 250_000, minimum=1, maximum=2_000_000),
        )
