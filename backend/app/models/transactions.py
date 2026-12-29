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
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.money import ZERO, ZERO_QTY, utc_now
from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.db.types import ExactDecimal, UTCDateTime


class Sale(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "sales"
    __table_args__ = (
        UniqueConstraint("business_id", "external_id", name="uq_sale_business_external_id"),
        UniqueConstraint("business_id", "idempotency_key", name="uq_sale_business_idempotency"),
        Index("ix_sales_business_sold_at", "business_id", "sold_at"),
        Index("ix_sales_business_customer", "business_id", "customer_id"),
    )

    business_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True
    )
    external_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    invoice_no: Mapped[str] = mapped_column(String(100), nullable=False)
    customer_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("customers.id", ondelete="SET NULL"), nullable=True, index=True
    )
    sold_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now, nullable=False)
    payment_mode: Mapped[str] = mapped_column(String(32), nullable=False, default="cash")  # cash|upi|card|credit|split
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="completed"
    )  # completed | voided | partially_returned | returned
    subtotal: Mapped[Decimal] = mapped_column(ExactDecimal(14, 2), nullable=False, default=ZERO)
    discount_total: Mapped[Decimal] = mapped_column(ExactDecimal(14, 2), nullable=False, default=ZERO)
    tax_total: Mapped[Decimal] = mapped_column(ExactDecimal(14, 2), nullable=False, default=ZERO)
    total: Mapped[Decimal] = mapped_column(ExactDecimal(14, 2), nullable=False, default=ZERO)
    paid_amount: Mapped[Decimal] = mapped_column(ExactDecimal(14, 2), nullable=False, default=ZERO)
    due_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True, index=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    idempotency_key: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    created_by: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    updated_by: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)

    items: Mapped[list["SaleItem"]] = relationship(
        back_populates="sale", cascade="all, delete-orphan"
    )


class SaleItem(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "sale_items"
    __table_args__ = (
        Index("ix_sale_items_sale_id", "sale_id"),
        Index("ix_sale_items_product_id", "product_id"),
    )

    sale_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("sales.id", ondelete="CASCADE"), nullable=False
    )
    business_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True
    )
    product_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("products.id", ondelete="RESTRICT"), nullable=False
    )
    quantity: Mapped[Decimal] = mapped_column(ExactDecimal(14, 3), nullable=False)
    returned_quantity: Mapped[Decimal] = mapped_column(ExactDecimal(14, 3), nullable=False, default=ZERO_QTY)
    unit_price: Mapped[Decimal] = mapped_column(ExactDecimal(14, 2), nullable=False)
    discount_amount: Mapped[Decimal] = mapped_column(ExactDecimal(14, 2), nullable=False, default=ZERO)
    tax_amount: Mapped[Decimal] = mapped_column(ExactDecimal(14, 2), nullable=False, default=ZERO)
    unit_cost_snapshot: Mapped[Decimal] = mapped_column(ExactDecimal(14, 2), nullable=False, default=ZERO)
    line_net_amount: Mapped[Decimal] = mapped_column(ExactDecimal(14, 2), nullable=False, default=ZERO)

    sale: Mapped["Sale"] = relationship(back_populates="items")


class Purchase(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "purchases"
    __table_args__ = (
        UniqueConstraint("business_id", "external_id", name="uq_purchase_business_external_id"),
        UniqueConstraint("business_id", "idempotency_key", name="uq_purchase_business_idempotency"),
        Index("ix_purchases_business_purchased_at", "business_id", "purchased_at"),
    )

    business_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True
    )
    external_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    supplier_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("suppliers.id", ondelete="SET NULL"), nullable=True
    )
    invoice_no: Mapped[str] = mapped_column(String(100), nullable=False)
    purchased_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now, nullable=False)
    received_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime(), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="draft")  # draft | received | cancelled
    total: Mapped[Decimal] = mapped_column(ExactDecimal(14, 2), nullable=False, default=ZERO)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    idempotency_key: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    created_by: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    updated_by: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)

    items: Mapped[list["PurchaseItem"]] = relationship(
        back_populates="purchase", cascade="all, delete-orphan"
    )


class PurchaseItem(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "purchase_items"
    __table_args__ = (
        Index("ix_purchase_items_purchase_id", "purchase_id"),
        Index("ix_purchase_items_product_id", "product_id"),
    )

    purchase_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("purchases.id", ondelete="CASCADE"), nullable=False
    )
    business_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True
    )
    product_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("products.id", ondelete="RESTRICT"), nullable=False
    )
    quantity: Mapped[Decimal] = mapped_column(ExactDecimal(14, 3), nullable=False)
    quantity_received: Mapped[Decimal] = mapped_column(ExactDecimal(14, 3), nullable=False, default=ZERO_QTY)
    unit_cost: Mapped[Decimal] = mapped_column(ExactDecimal(14, 2), nullable=False)
    batch_code: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    expiry_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)

    purchase: Mapped["Purchase"] = relationship(back_populates="items")


class InventoryMovement(UUIDPrimaryKeyMixin, Base):
    """Append-only stock ledger. Sale negative, purchase/opening/return positive."""

    __tablename__ = "inventory_movements"
    __table_args__ = (
        Index("ix_inv_mov_business_product", "business_id", "product_id"),
        Index("ix_inv_mov_business_occurred", "business_id", "occurred_at"),
        Index("ix_inv_mov_ref", "business_id", "reference_type", "reference_id"),
    )

    business_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True
    )
    product_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("products.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    movement_type: Mapped[str] = mapped_column(
        String(40), nullable=False
    )  # opening | purchase | sale | sale_void | sale_return | adjustment | damage | expiry_writeoff
    quantity_delta: Mapped[Decimal] = mapped_column(ExactDecimal(14, 3), nullable=False)
    unit_cost: Mapped[Decimal] = mapped_column(ExactDecimal(14, 2), nullable=False, default=ZERO)
    reference_type: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    reference_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    reason: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    occurred_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now, nullable=False, index=True)
    created_by: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now, nullable=False)


class StockBatch(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "stock_batches"
    __table_args__ = (
        UniqueConstraint("business_id", "product_id", "batch_code", name="uq_batch_business_product_code"),
        Index("ix_stock_batches_expiry", "business_id", "expiry_date"),
    )

    business_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True
    )
    product_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("products.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    batch_code: Mapped[str] = mapped_column(String(100), nullable=False)
    quantity_received: Mapped[Decimal] = mapped_column(ExactDecimal(14, 3), nullable=False, default=ZERO_QTY)
    quantity_remaining: Mapped[Decimal] = mapped_column(ExactDecimal(14, 3), nullable=False, default=ZERO_QTY)
    received_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now, nullable=False)
    expiry_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    unit_cost: Mapped[Decimal] = mapped_column(ExactDecimal(14, 2), nullable=False, default=ZERO)
