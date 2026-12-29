from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Optional

from sqlalchemy import DateTime, Numeric, String, TypeDecorator
from sqlalchemy.engine import Dialect


class ExactDecimal(TypeDecorator[Decimal]):
    """Store exact fixed-precision decimals without IEEE-754 float artifacts.

    - PostgreSQL / standard SQL: native NUMERIC(precision, scale)
    - SQLite: exact TEXT string so Decimal never passes through binary float
    """

    impl = String
    cache_ok = True

    def __init__(self, precision: int = 14, scale: int = 2) -> None:
        super().__init__()
        self.precision = precision
        self.scale = scale
        self._quant = Decimal(10) ** (-scale)

    def load_dialect_impl(self, dialect: Dialect) -> Any:
        if dialect.name == "sqlite":
            return dialect.type_descriptor(String(self.precision + 6))
        return dialect.type_descriptor(Numeric(self.precision, self.scale))

    def process_bind_param(self, value: Optional[Any], dialect: Dialect) -> Optional[Any]:
        if value is None:
            return None
        dec = value if isinstance(value, Decimal) else Decimal(str(value))
        quantized = dec.quantize(self._quant, rounding=ROUND_HALF_UP)
        if dialect.name == "sqlite":
            return format(quantized, "f")
        return quantized

    def process_result_value(self, value: Optional[Any], dialect: Dialect) -> Optional[Decimal]:
        if value is None:
            return None
        dec = value if isinstance(value, Decimal) else Decimal(str(value))
        return dec.quantize(self._quant, rounding=ROUND_HALF_UP)


class UTCDateTime(TypeDecorator[datetime]):
    """Always persist timezone-aware UTC datetimes and load them as UTC-aware."""

    impl = DateTime
    cache_ok = True

    def load_dialect_impl(self, dialect: Dialect) -> Any:
        return dialect.type_descriptor(DateTime(timezone=True))

    def process_bind_param(self, value: Optional[datetime], dialect: Dialect) -> Optional[datetime]:
        if value is None:
            return None
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)

    def process_result_value(self, value: Optional[datetime], dialect: Dialect) -> Optional[datetime]:
        if value is None:
            return None
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)
