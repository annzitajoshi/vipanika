from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any, Optional
from zoneinfo import ZoneInfo


ZERO = Decimal("0.00")
ZERO_QTY = Decimal("0.000")
CENT = Decimal("0.01")
MILLI = Decimal("0.001")
TENTH_MIL = Decimal("0.0001")
HUNDRED = Decimal("100")


def to_decimal(value: Any, default: Optional[Decimal] = None) -> Decimal:
    if value is None or value == "":
        if default is not None:
            return default
        raise ValueError("Value cannot be empty.")
    if isinstance(value, Decimal):
        return value
    if isinstance(value, bool):
        raise ValueError("Boolean is not a valid decimal.")
    if isinstance(value, int):
        return Decimal(value)
    if isinstance(value, float):
        # Convert via str to avoid binary representation artifacts
        return Decimal(str(value))
    try:
        cleaned = str(value).strip().replace(",", "")
        return Decimal(cleaned)
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"Invalid decimal value: {value!r}") from exc


def to_money(value: Any) -> Decimal:
    return to_decimal(value).quantize(CENT, rounding=ROUND_HALF_UP)


def to_qty(value: Any) -> Decimal:
    return to_decimal(value).quantize(MILLI, rounding=ROUND_HALF_UP)


def to_rate(value: Any) -> Decimal:
    return to_decimal(value).quantize(TENTH_MIL, rounding=ROUND_HALF_UP)


def to_pct(numerator: Decimal, denominator: Decimal) -> Optional[Decimal]:
    if denominator is None or denominator == 0:
        return None
    return ((numerator / denominator) * HUNDRED).quantize(CENT, rounding=ROUND_HALF_UP)


def safe_div(numerator: Decimal, denominator: Decimal, scale: Decimal = CENT) -> Optional[Decimal]:
    if denominator is None or denominator == 0:
        return None
    return (numerator / denominator).quantize(scale, rounding=ROUND_HALF_UP)


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def to_business_tz(dt: datetime, tz_name: str = "Asia/Kolkata") -> datetime:
    return ensure_utc(dt).astimezone(ZoneInfo(tz_name))


def business_today(tz_name: str = "Asia/Kolkata") -> date:
    return datetime.now(ZoneInfo(tz_name)).date()


def parse_iso_datetime(raw: str, default_tz: str = "Asia/Kolkata") -> datetime:
    s = raw.strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(s)
    except ValueError:
        d = date.fromisoformat(s)
        dt = datetime(d.year, d.month, d.day, 12, 0, 0)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=ZoneInfo(default_tz))
    return dt.astimezone(timezone.utc)
