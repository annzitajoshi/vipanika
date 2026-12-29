from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Optional

from sqlalchemy import (
    Date,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.money import ZERO, utc_now
from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.db.types import ExactDecimal, UTCDateTime


class CreditEntry(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Customer credit ledger entry (charge, payment, credit_note/reversal)."""

    __tablename__ = "credit_entries"
    __table_args__ = (
        UniqueConstraint("business_id", "external_id", name="uq_credit_entry_business_external_id"),
        Index("ix_credit_business_customer", "business_id", "customer_id"),
        Index("ix_credit_business_due_date", "business_id", "due_date"),
    )

    business_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True
    )
    external_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    customer_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("customers.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    sale_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("sales.id", ondelete="SET NULL"), nullable=True
    )
    entry_type: Mapped[str] = mapped_column(String(32), nullable=False)  # charge | payment | adjustment | reversal
    amount: Mapped[Decimal] = mapped_column(ExactDecimal(14, 2), nullable=False, default=ZERO)
    payment_mode: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    due_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True, index=True)
    occurred_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="open")  # open | partial | settled | voided
    last_reminded_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime(), nullable=True)
    reminder_status: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)  # drafted | sent | none
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_by: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)


class Expense(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "expenses"
    __table_args__ = (
        UniqueConstraint("business_id", "external_id", name="uq_expense_business_external_id"),
        Index("ix_expenses_business_occurred", "business_id", "occurred_at"),
    )

    business_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True
    )
    external_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    category: Mapped[str] = mapped_column(String(100), nullable=False)
    amount: Mapped[Decimal] = mapped_column(ExactDecimal(14, 2), nullable=False, default=ZERO)
    occurred_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now, nullable=False, index=True)
    note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_by: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
