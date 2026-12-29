from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.deps import AuthContext, get_current_auth
from app.core.exceptions import NotFoundError
from app.core.money import to_money, utc_now
from app.db.session import get_db
from app.models.finance import Expense
from app.models.transactions import InventoryMovement, Purchase, Sale, StockBatch
from app.repositories.base import get_scoped_or_none, paginate_query
from app.schemas.common import PaginatedResponse
from app.schemas.intelligence import ExpenseCreate, ExpenseResponse
from app.schemas.transactions import (
    InventoryMovementResponse,
    InventorySummaryResponse,
    OpeningStockRequest,
    PurchaseCreate,
    PurchaseReceiveRequest,
    PurchaseResponse,
    SaleCreate,
    SaleResponse,
    SaleReturnRequest,
    SaleVoidRequest,
    StockAdjustmentRequest,
    StockBatchResponse,
)
from app.services.inventory import adjust_stock, get_inventory_summary, record_opening_stock
from app.services.purchases import create_purchase_draft, receive_purchase
from app.services.sales import create_sale, return_sale_items, void_sale


router = APIRouter(tags=["Inventory, Sales & Purchases"])


# ---------- Inventory ----------
@router.get("/inventory/summary", response_model=InventorySummaryResponse)
def inventory_summary(
    lookback_days: Optional[int] = Query(default=None, ge=1, le=365),
    near_expiry_days: Optional[int] = Query(default=None, ge=1, le=180),
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> InventorySummaryResponse:
    data = get_inventory_summary(
        db,
        auth.business_id,
        lookback_days=lookback_days,
        near_expiry_days=near_expiry_days,
    )
    return InventorySummaryResponse.model_validate(data)


@router.get("/inventory/movements", response_model=PaginatedResponse[InventoryMovementResponse])
def list_movements(
    product_id: Optional[str] = None,
    movement_type: Optional[str] = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=500),
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> PaginatedResponse[InventoryMovementResponse]:
    stmt = select(InventoryMovement).where(InventoryMovement.business_id == auth.business_id)
    if product_id:
        stmt = stmt.where(InventoryMovement.product_id == product_id)
    if movement_type:
        stmt = stmt.where(InventoryMovement.movement_type == movement_type)
    stmt = stmt.order_by(InventoryMovement.occurred_at.desc(), InventoryMovement.created_at.desc())
    rows, total, pages = paginate_query(db, stmt, page=page, page_size=page_size)
    return PaginatedResponse(
        items=[InventoryMovementResponse.model_validate(r) for r in rows],
        total=total,
        page=page,
        page_size=page_size,
        pages=pages,
    )


@router.post("/inventory/opening-stock", response_model=InventoryMovementResponse, status_code=status.HTTP_201_CREATED)
def post_opening_stock(
    payload: OpeningStockRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> InventoryMovementResponse:
    mov = record_opening_stock(
        db,
        business_id=auth.business_id,
        product_id=payload.product_id,
        quantity=payload.quantity,
        unit_cost=payload.unit_cost,
        as_of_date=payload.as_of_date,
        batch_code=payload.batch_code,
        expiry_date=payload.expiry_date,
        reason=payload.reason,
        actor_user_id=auth.user_id,
    )
    db.commit()
    db.refresh(mov)
    return InventoryMovementResponse.model_validate(mov)


@router.post("/inventory/adjustments", response_model=InventoryMovementResponse, status_code=status.HTTP_201_CREATED)
def post_stock_adjustment(
    payload: StockAdjustmentRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> InventoryMovementResponse:
    mov = adjust_stock(
        db,
        business_id=auth.business_id,
        product_id=payload.product_id,
        quantity_delta=payload.quantity_delta,
        movement_type=payload.movement_type,
        unit_cost=payload.unit_cost,
        reason=payload.reason,
        occurred_at=payload.occurred_at,
        allow_negative_stock=payload.allow_negative_stock,
        actor_user_id=auth.user_id,
    )
    db.commit()
    db.refresh(mov)
    return InventoryMovementResponse.model_validate(mov)


@router.get("/inventory/batches", response_model=list[StockBatchResponse])
def list_batches(
    product_id: Optional[str] = None,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> list[StockBatchResponse]:
    stmt = select(StockBatch).where(StockBatch.business_id == auth.business_id)
    if product_id:
        stmt = stmt.where(StockBatch.product_id == product_id)
    rows = db.scalars(stmt.order_by(StockBatch.expiry_date.is_(None), StockBatch.expiry_date.asc())).all()
    return [StockBatchResponse.model_validate(b) for b in rows]


# ---------- Purchases ----------
@router.get("/purchases", response_model=PaginatedResponse[PurchaseResponse])
def list_purchases(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=500),
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> PaginatedResponse[PurchaseResponse]:
    stmt = select(Purchase).where(Purchase.business_id == auth.business_id)
    if status_filter:
        stmt = stmt.where(Purchase.status == status_filter)
    stmt = stmt.order_by(Purchase.purchased_at.desc())
    rows, total, pages = paginate_query(db, stmt, page=page, page_size=page_size)
    return PaginatedResponse(
        items=[PurchaseResponse.model_validate(p) for p in rows],
        total=total,
        page=page,
        page_size=page_size,
        pages=pages,
    )


@router.post("/purchases", response_model=PurchaseResponse, status_code=status.HTTP_201_CREATED)
def post_purchase(
    payload: PurchaseCreate,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> PurchaseResponse:
    purchase = create_purchase_draft(
        db,
        business_id=auth.business_id,
        payload=payload,
        actor_user_id=auth.user_id,
    )
    db.commit()
    db.refresh(purchase)
    return PurchaseResponse.model_validate(purchase)


@router.post("/purchases/{purchase_id}/receive", response_model=PurchaseResponse)
def post_receive_purchase(
    purchase_id: str,
    payload: Optional[PurchaseReceiveRequest] = None,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> PurchaseResponse:
    purchase = receive_purchase(
        db,
        business_id=auth.business_id,
        purchase_id=purchase_id,
        payload=payload,
        actor_user_id=auth.user_id,
    )
    db.commit()
    db.refresh(purchase)
    return PurchaseResponse.model_validate(purchase)


# ---------- Sales ----------
@router.get("/sales", response_model=PaginatedResponse[SaleResponse])
def list_sales(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    payment_mode: Optional[str] = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=500),
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> PaginatedResponse[SaleResponse]:
    stmt = select(Sale).where(Sale.business_id == auth.business_id)
    if status_filter:
        stmt = stmt.where(Sale.status == status_filter)
    if payment_mode:
        stmt = stmt.where(Sale.payment_mode == payment_mode)
    stmt = stmt.order_by(Sale.sold_at.desc())
    rows, total, pages = paginate_query(db, stmt, page=page, page_size=page_size)
    return PaginatedResponse(
        items=[SaleResponse.model_validate(s) for s in rows],
        total=total,
        page=page,
        page_size=page_size,
        pages=pages,
    )


@router.post("/sales", response_model=SaleResponse, status_code=status.HTTP_201_CREATED)
def post_sale(
    payload: SaleCreate,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> SaleResponse:
    sale = create_sale(
        db,
        business_id=auth.business_id,
        payload=payload,
        actor_user_id=auth.user_id,
        actor_role=auth.role,
    )
    db.commit()
    db.refresh(sale)
    return SaleResponse.model_validate(sale)


@router.get("/sales/{sale_id}", response_model=SaleResponse)
def get_sale(
    sale_id: str,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> SaleResponse:
    sale = get_scoped_or_none(db, Sale, business_id=auth.business_id, entity_id=sale_id)
    if sale is None:
        raise NotFoundError(f"Sale '{sale_id}' not found.")
    return SaleResponse.model_validate(sale)


@router.post("/sales/{sale_id}/void", response_model=SaleResponse)
def post_void_sale(
    sale_id: str,
    payload: SaleVoidRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> SaleResponse:
    sale = void_sale(
        db,
        business_id=auth.business_id,
        sale_id=sale_id,
        reason=payload.reason,
        actor_user_id=auth.user_id,
    )
    db.commit()
    db.refresh(sale)
    return SaleResponse.model_validate(sale)


@router.post("/sales/{sale_id}/return", response_model=SaleResponse)
def post_return_sale(
    sale_id: str,
    payload: SaleReturnRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> SaleResponse:
    sale = return_sale_items(
        db,
        business_id=auth.business_id,
        sale_id=sale_id,
        payload=payload,
        actor_user_id=auth.user_id,
    )
    db.commit()
    db.refresh(sale)
    return SaleResponse.model_validate(sale)


# ---------- Expenses ----------
@router.get("/expenses", response_model=list[ExpenseResponse])
def list_expenses(
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> list[ExpenseResponse]:
    rows = db.scalars(
        select(Expense).where(Expense.business_id == auth.business_id).order_by(Expense.occurred_at.desc())
    ).all()
    return [ExpenseResponse.model_validate(e) for e in rows]


@router.post("/expenses", response_model=ExpenseResponse, status_code=status.HTTP_201_CREATED)
def create_expense(
    payload: ExpenseCreate,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> ExpenseResponse:
    exp = Expense(
        business_id=auth.business_id,
        category=payload.category,
        amount=to_money(payload.amount),
        occurred_at=payload.occurred_at or utc_now(),
        note=payload.note,
        created_by=auth.user_id,
    )
    db.add(exp)
    db.commit()
    db.refresh(exp)
    return ExpenseResponse.model_validate(exp)
