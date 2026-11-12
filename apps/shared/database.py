"""Identical asynchronous PostgreSQL pool and indexed lookup for all services."""

from __future__ import annotations

from typing import Any

import asyncpg

QUERY = """
SELECT item_id, category, value
FROM benchmark_items
WHERE item_id = $1
""".strip()
BENCHMARK_ITEM_ID = 42


async def create_pool(database_url: str, *, min_size: int, max_size: int) -> asyncpg.Pool:
    return await asyncpg.create_pool(
        dsn=database_url,
        min_size=min_size,
        max_size=max_size,
        command_timeout=5.0,
        server_settings={"application_name": "async-framework-benchmark"},
    )


async def fetch_benchmark_item(pool: Any, item_id: int = BENCHMARK_ITEM_ID) -> dict[str, object] | None:
    async with pool.acquire() as connection:
        row = await connection.fetchrow(QUERY, item_id)
    if row is None:
        return None
    return {"item_id": row["item_id"], "category": row["category"], "value": row["value"]}
