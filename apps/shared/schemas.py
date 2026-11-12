"""Common request schema and deterministic response construction."""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_EVEN
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StrictStr


class Item(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    name: Annotated[StrictStr, Field(min_length=1, max_length=80)]
    quantity: Annotated[int, Field(strict=True, ge=1, le=1000)]
    unit_price: Annotated[float, Field(ge=0, le=1_000_000)]


class Options(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    enabled: bool
    threshold: Annotated[float, Field(ge=0, le=1)]


class Metadata(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    source: Annotated[StrictStr, Field(min_length=1, max_length=80)]
    tags: list[Annotated[StrictStr, Field(max_length=40)]] = Field(max_length=20)


class BenchmarkRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    request_id: Annotated[StrictStr, Field(min_length=1, max_length=64)]
    metadata: Metadata
    items: list[Item] = Field(min_length=1, max_length=100)
    options: Options


def build_json_response(payload: BenchmarkRequest) -> dict[str, object]:
    total_quantity = sum(item.quantity for item in payload.items)
    exact_total = sum(
        (Decimal(str(item.unit_price)) * item.quantity for item in payload.items),
        start=Decimal("0"),
    ).quantize(Decimal("0.01"), rounding=ROUND_HALF_EVEN)
    return {
        "request_id": payload.request_id,
        "accepted": True,
        "item_count": len(payload.items),
        "total_quantity": total_quantity,
        "total_value": float(exact_total),
        "echo": {
            "source": payload.metadata.source,
            "tags": payload.metadata.tags,
            "options": payload.options.model_dump(mode="json"),
            "items": [item.model_dump(mode="json") for item in payload.items],
        },
    }
