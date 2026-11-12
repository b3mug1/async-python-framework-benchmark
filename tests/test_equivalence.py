from __future__ import annotations

from contextlib import asynccontextmanager
from typing import Any

import pytest

from apps.shared.database import QUERY, fetch_benchmark_item
from apps.shared.schemas import BenchmarkRequest, build_json_response
from apps.shared.workloads import cpu_workload
from tests.test_endpoints import VALID_PAYLOAD


class FakeConnection:
    async def fetchrow(self, query: str, item_id: int) -> dict[str, Any]:
        assert query == QUERY
        assert "$1" in query
        assert item_id == 42
        return {"item_id": 42, "category": "category-02", "value": 294}


class FakePool:
    @asynccontextmanager
    async def acquire(self):
        yield FakeConnection()


async def test_database_lookup_uses_parameterized_query_and_expected_row() -> None:
    assert await fetch_benchmark_item(FakePool()) == {
        "item_id": 42,
        "category": "category-02",
        "value": 294,
    }


def test_shared_json_response_has_expected_total() -> None:
    model = BenchmarkRequest.model_validate(VALID_PAYLOAD)
    response = build_json_response(model)
    assert response["total_value"] == 12.3
    assert response["total_quantity"] == 6


def test_cpu_fixture_has_a_fixed_digest() -> None:
    assert cpu_workload(250_000) == {
        "iterations": 250_000,
        "digest": "8823a2691fe58104b465268a9c164bf1d99316d53550763af71e4885dccc31eb",
    }


@pytest.mark.parametrize(
    "invalid_payload",
    [
        {**VALID_PAYLOAD, "unknown": "field"},
        {**VALID_PAYLOAD, "items": []},
        {**VALID_PAYLOAD, "items": [{"name": "x", "quantity": True, "unit_price": 1.0}]},
    ],
)
def test_schema_rejects_invalid_payloads(invalid_payload: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        BenchmarkRequest.model_validate(invalid_payload)
