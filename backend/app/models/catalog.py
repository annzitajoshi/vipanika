from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Optional

from sqlalchemy import (
    Boolean,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.money import ZERO, ZERO_QTY, utc_now
from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.db.types import ExactDecimal, UTCDateTime


class Category(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "categories"
    __table_args__ = (
        UniqueConstraint("business_id", "name", name="uq_category_business_name"),
    )

    business_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    products: Mapped[list["Product"]] = relationship(back_populates="category")


class Product(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "products"
    __table_args__ = (
        UniqueConstraint("business_id", "sku", name="uq_product_business_sku"),
        Index("ix_products_business_category", "business_id", "category_id"),
    )

    business_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True
    )
    category_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("categories.id", ondelete="SET NULL"), nullable=True
    )
    sku: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    brand: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    barcode: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    unit: Mapped[str] = mapped_column(String(32), nullable=False, default="unit")
    cost_price: Mapped[Decimal] = mapped_column(ExactDecimal(14, 2), nullable=False, default=ZERO)
    selling_price: Mapped[Decimal] = mapped_column(ExactDecimal(14, 2), nullable=False, default=ZERO)
    reorder_level: Mapped[Decimal] = mapped_column(ExactDecimal(14, 3), nullable=False, default=ZERO_QTY)
    safety_stock: Mapped[Decimal] = mapped_column(ExactDecimal(14, 3), nullable=False, default=ZERO_QTY)
    lead_time_days: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    shelf_life_days: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    expiry_tracked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_by: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    updated_by: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)

    category: Mapped[Optional["Category"]] = relationship(back_populates="products")


class Supplier(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "suppliers"
    __table_args__ = (
        UniqueConstraint("business_id", "code", name="uq_supplier_business_code"),
    )

    business_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True
    )
    code: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    phone: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    lead_time_days: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    payment_terms: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    reliability_score: Mapped[Optional[Decimal]] = mapped_column(ExactDecimal(5, 2), nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class Customer(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "customers"
    __table_args__ = (
        UniqueConstraint("business_id", "code", name="uq_customer_business_code"),
    )

    business_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True
    )
    code: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    display_name: Mapped[str] = mapped_column(String(200), nullable=False)
    phone: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    segment: Mapped[str] = mapped_column(String(64), nullable=False, default="regular")
    contact_preference: Mapped[Optional[str]] = mapped_column(String(32), nullable=True, default="whatsapp")
    notes: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    registered_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now, nullable=False)
