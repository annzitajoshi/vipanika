from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Literal, Optional

from pydantic import BaseModel, Field

from app.schemas.common import Money, ORMModel, Qty


class PurchaseItemCreate(BaseModel):
    product_id: str
    quantity: Decimal = Field(gt=Decimal("0"))
    unit_cost: Decimal = Field(ge=Decimal("0"))
    batch_code: Optional[str] = Field(default=None, max_length=100)
    expiry_date: Optional[date] = None


class PurchaseCreate(BaseModel):
    supplier_id: Optional[str] = None
    invoice_no: Optional[str] = Field(default=None, max_length=100)
    purchased_at: Optional[datetime] = None
    notes: Optional[str] = None
    idempotency_key: Optional[str] = Field(default=None, max_length=120)
    items: list[PurchaseItemCreate] = Field(min_length=1)


class PurchaseReceiveItem(BaseModel):
    product_id: str
    quantity_received: Decimal = Field(gt=Decimal("0"))
    unit_cost: Optional[Decimal] = Field(default=None, ge=Decimal("0"))
    batch_code: Optional[str] = Field(default=None, max_length=100)
    expiry_date: Optional[date] = None


class PurchaseReceiveRequest(BaseModel):
    received_at: Optional[datetime] = None
    items: Optional[list[PurchaseReceiveItem]] = None


class PurchaseItemResponse(ORMModel):
    id: str
    product_id: str
    quantity: Qty
    quantity_received: Qty
    unit_cost: Money
    batch_code: Optional[str] = None
    expiry_date: Optional[date] = None


class PurchaseResponse(ORMModel):
    id: str
    business_id: str
    external_id: Optional[str] = None
    supplier_id: Optional[str] = None
    invoice_no: str
    purchased_at: datetime
    received_at: Optional[datetime] = None
    status: str
    total: Money
    notes: Optional[str] = None
    items: list[PurchaseItemResponse] = Field(default_factory=list)
    created_at: datetime


class SaleItemCreate(BaseModel):
    product_id: str
    quantity: Decimal = Field(gt=Decimal("0"))
    unit_price: Optional[Decimal] = Field(default=None, ge=Decimal("0"))
    discount_amount: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    tax_amount: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))


class SaleCreate(BaseModel):
    invoice_no: Optional[str] = Field(default=None, max_length=100)
    customer_id: Optional[str] = None
    sold_at: Optional[datetime] = None
    payment_mode: Literal["cash", "upi", "card", "credit", "split"] = "cash"
    paid_amount: Optional[Decimal] = Field(default=None, ge=Decimal("0"))
    due_date: Optional[date] = None
    discount_total: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    tax_total: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    notes: Optional[str] = None
    idempotency_key: Optional[str] = Field(default=None, max_length=120)
    allow_negative_stock: bool = False
    negative_stock_reason: Optional[str] = Field(default=None, max_length=300)
    items: list[SaleItemCreate] = Field(min_length=1)


class SaleReturnItem(BaseModel):
    product_id: str
    quantity: Decimal = Field(gt=Decimal("0"))


class SaleReturnRequest(BaseModel):
    reason: str = Field(min_length=2, max_length=300)
    items: list[SaleReturnItem] = Field(min_length=1)


class SaleVoidRequest(BaseModel):
    reason: str = Field(min_length=2, max_length=300)


class SaleItemResponse(ORMModel):
    id: str
    product_id: str
    quantity: Qty
    returned_quantity: Qty
    unit_price: Money
    discount_amount: Money
    tax_amount: Money
    unit_cost_snapshot: Money
    line_net_amount: Money


class SaleResponse(ORMModel):
    id: str
    business_id: str
    external_id: Optional[str] = None
    invoice_no: str
    customer_id: Optional[str] = None
    sold_at: datetime
    payment_mode: str
    status: str
    subtotal: Money
    discount_total: Money
    tax_total: Money
    total: Money
    paid_amount: Money
    due_date: Optional[date] = None
    notes: Optional[str] = None
    items: list[SaleItemResponse] = Field(default_factory=list)
    created_at: datetime


class OpeningStockRequest(BaseModel):
    product_id: str
    quantity: Decimal = Field(ge=Decimal("0"))
    unit_cost: Decimal = Field(ge=Decimal("0"))
    as_of_date: Optional[datetime] = None
    batch_code: Optional[str] = None
    expiry_date: Optional[date] = None
    reason: str = "Opening stock"


class StockAdjustmentRequest(BaseModel):
    product_id: str
    quantity_delta: Decimal
    movement_type: Literal["adjustment", "damage", "expiry_writeoff"] = "adjustment"
    unit_cost: Optional[Decimal] = Field(default=None, ge=Decimal("0"))
    reason: str = Field(min_length=2, max_length=300)
    occurred_at: Optional[datetime] = None
    allow_negative_stock: bool = False


class InventoryMovementResponse(ORMModel):
    id: str
    business_id: str
    product_id: str
    movement_type: str
    quantity_delta: Qty
    unit_cost: Money
    reference_type: Optional[str] = None
    reference_id: Optional[str] = None
    reason: Optional[str] = None
    occurred_at: datetime
    created_by: Optional[str] = None
    created_at: datetime


class StockBatchResponse(ORMModel):
    id: str
    business_id: str
    product_id: str
    batch_code: str
    quantity_received: Qty
    quantity_remaining: Qty
    received_at: datetime
    expiry_date: Optional[date] = None
    unit_cost: Money


class InventoryProductStockItem(BaseModel):
    product_id: str
    sku: str
    name: str
    category_name: Optional[str] = None
    unit: str
    on_hand_qty: Qty
    stock_value: Money
    reorder_level: Qty
    reorder_status: str  # ok | low_stock | out_of_stock | excess_stock
    sales_velocity_per_day: Decimal
    days_of_cover: Optional[Decimal] = None
    last_sold_at: Optional[datetime] = None
    days_since_last_sale: Optional[int] = None
    expiry_tracked: bool
    nearest_expiry_date: Optional[date] = None
    risk_flags: list[str] = Field(default_factory=list)


class InventorySummaryResponse(BaseModel):
    total_skus: int
    total_units_on_hand: Qty
    total_stock_value: Money
    cost_basis: str = "product_cost_price"
    low_stock_count: int
    out_of_stock_count: int
    excess_stock_count: int
    slow_moving_count: int
    non_moving_count: int
    near_expiry_count: int
    dead_stock_value: Money
    expiry_tracking_available: bool
    expiry_notice: Optional[str] = None
    products: list[InventoryProductStockItem]
