from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Annotated, Any, Generic, Optional, TypeVar

from pydantic import BaseModel, ConfigDict, PlainSerializer


Money = Annotated[
    Decimal,
    PlainSerializer(lambda v: f"{Decimal(v):.2f}", return_type=str, when_used="json"),
]
Qty = Annotated[
    Decimal,
    PlainSerializer(lambda v: f"{Decimal(v):.3f}", return_type=str, when_used="json"),
]
Rate = Annotated[
    Decimal,
    PlainSerializer(lambda v: f"{Decimal(v):.4f}", return_type=str, when_used="json"),
]

T = TypeVar("T")


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class PaginatedResponse(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int
    pages: int


class APIErrorResponse(BaseModel):
    error_code: str
    message: str
    details: Optional[Any] = None


class MessageResponse(BaseModel):
    message: str
    timestamp: datetime
