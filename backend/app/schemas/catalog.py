from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel, EmailStr, Field

from app.schemas.common import Money, ORMModel, Qty


class CategoryCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: Optional[str] = Field(default=None, max_length=255)


class CategoryResponse(ORMModel):
    id: str
    business_id: str
    name: str
    description: Optional[str] = None
    created_at: datetime


class ProductCreate(BaseModel):
    sku: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=200)
    category_id: Optional[str] = None
    category_name: Optional[str] = None
    brand: Optional[str] = Field(default=None, max_length=120)
    barcode: Optional[str] = Field(default=None, max_length=64)
    unit: str = Field(default="unit", max_length=32)
    cost_price: Decimal = Field(ge=Decimal("0"))
    selling_price: Decimal = Field(ge=Decimal("0"))
    reorder_level: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    safety_stock: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    lead_time_days: int = Field(default=3, ge=0, le=365)
    shelf_life_days: Optional[int] = Field(default=None, ge=1, le=3650)
    expiry_tracked: bool = False
    active: bool = True


class ProductUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=200)
    category_id: Optional[str] = None
    category_name: Optional[str] = None
    brand: Optional[str] = Field(default=None, max_length=120)
    barcode: Optional[str] = Field(default=None, max_length=64)
    unit: Optional[str] = Field(default=None, max_length=32)
    cost_price: Optional[Decimal] = Field(default=None, ge=Decimal("0"))
    selling_price: Optional[Decimal] = Field(default=None, ge=Decimal("0"))
    reorder_level: Optional[Decimal] = Field(default=None, ge=Decimal("0"))
    safety_stock: Optional[Decimal] = Field(default=None, ge=Decimal("0"))
    lead_time_days: Optional[int] = Field(default=None, ge=0, le=365)
    shelf_life_days: Optional[int] = Field(default=None, ge=1, le=3650)
    expiry_tracked: Optional[bool] = None
    active: Optional[bool] = None


class ProductResponse(ORMModel):
    id: str
    business_id: str
    category_id: Optional[str] = None
    category_name: Optional[str] = None
    sku: str
    name: str
    brand: Optional[str] = None
    barcode: Optional[str] = None
    unit: str
    cost_price: Money
    selling_price: Money
    reorder_level: Qty
    safety_stock: Qty
    lead_time_days: int
    shelf_life_days: Optional[int] = None
    expiry_tracked: bool
    active: bool
    stock_on_hand: Optional[Qty] = None
    created_at: datetime
    updated_at: datetime


class SupplierCreate(BaseModel):
    code: Optional[str] = Field(default=None, max_length=64)
    name: str = Field(min_length=1, max_length=200)
    phone: Optional[str] = Field(default=None, max_length=40)
    email: Optional[EmailStr] = None
    lead_time_days: int = Field(default=3, ge=0, le=365)
    payment_terms: Optional[str] = Field(default=None, max_length=120)
    active: bool = True


class SupplierResponse(ORMModel):
    id: str
    business_id: str
    code: Optional[str] = None
    name: str
    phone: Optional[str] = None
    email: Optional[str] = None
    lead_time_days: int
    payment_terms: Optional[str] = None
    active: bool
    created_at: datetime


class CustomerCreate(BaseModel):
    code: Optional[str] = Field(default=None, max_length=64)
    display_name: str = Field(min_length=1, max_length=200)
    phone: Optional[str] = Field(default=None, max_length=40)
    email: Optional[EmailStr] = None
    segment: str = Field(default="regular", max_length=64)
    contact_preference: Optional[str] = Field(default="whatsapp", max_length=32)
    notes: Optional[str] = Field(default=None, max_length=500)


class CustomerUpdate(BaseModel):
    display_name: Optional[str] = Field(default=None, min_length=1, max_length=200)
    phone: Optional[str] = Field(default=None, max_length=40)
    email: Optional[EmailStr] = None
    segment: Optional[str] = Field(default=None, max_length=64)
    contact_preference: Optional[str] = Field(default=None, max_length=32)
    notes: Optional[str] = Field(default=None, max_length=500)
    active: Optional[bool] = None


class CustomerResponse(ORMModel):
    id: str
    business_id: str
    code: Optional[str] = None
    display_name: str
    phone: Optional[str] = None
    email: Optional[str] = None
    segment: str
    contact_preference: Optional[str] = None
    active: bool
    registered_at: datetime
    created_at: datetime
