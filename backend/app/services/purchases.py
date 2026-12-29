from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Optional
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, NotFoundError, ValidationAppError
from app.core.money import ZERO, ZERO_QTY, to_money, to_qty, utc_now
from app.models.catalog import Product, Supplier
from app.models.core import Business
from app.models.transactions import InventoryMovement, Purchase, PurchaseItem, StockBatch
from app.repositories.base import get_scoped_or_none
from app.schemas.transactions import PurchaseCreate, PurchaseReceiveRequest
from app.services.audit import record_audit_event


def create_purchase_draft(
    db: Session,
    *,
    business_id: str,
    payload: PurchaseCreate,
    actor_user_id: Optional[str] = None,
) -> Purchase:
    """Create a purchase draft WITHOUT adding stock (Section 5.1)."""
    if payload.idempotency_key:
        existing = db.scalars(
            select(Purchase).where(
                Purchase.business_id == business_id,
                Purchase.idempotency_key == payload.idempotency_key,
            )
        ).first()
        if existing is not None:
            return existing

    if payload.supplier_id:
        supplier = get_scoped_or_none(db, Supplier, business_id=business_id, entity_id=payload.supplier_id)
        if supplier is None:
            raise NotFoundError(f"Supplier '{payload.supplier_id}' not found.")

    invoice_no = payload.invoice_no or f"PO-{uuid.uuid4().hex[:8].upper()}"
    total = ZERO
    items: list[PurchaseItem] = []

    for item in payload.items:
        product = get_scoped_or_none(db, Product, business_id=business_id, entity_id=item.product_id)
        if product is None:
            raise NotFoundError(f"Product '{item.product_id}' not found.")
        qty = to_qty(item.quantity)
        unit_cost = to_money(item.unit_cost)
        total = to_money(total + (qty * unit_cost))
        items.append(
            PurchaseItem(
                business_id=business_id,
                product_id=product.id,
                quantity=qty,
                quantity_received=ZERO_QTY,
                unit_cost=unit_cost,
                batch_code=item.batch_code,
                expiry_date=item.expiry_date,
            )
        )

    purchase = Purchase(
        business_id=business_id,
        supplier_id=payload.supplier_id,
        invoice_no=invoice_no,
        purchased_at=payload.purchased_at or utc_now(),
        status="draft",
        total=total,
        notes=payload.notes,
        idempotency_key=payload.idempotency_key,
        created_by=actor_user_id,
        updated_by=actor_user_id,
        items=items,
    )
    db.add(purchase)
    db.flush()

    record_audit_event(
        db,
        business_id=business_id,
        actor_user_id=actor_user_id,
        action="purchase_draft_created",
        entity_type="purchase",
        entity_id=purchase.id,
        summary=f"Created purchase draft {purchase.invoice_no} total {total}",
    )
    return purchase


def receive_purchase(
    db: Session,
    *,
    business_id: str,
    purchase_id: str,
    payload: Optional[PurchaseReceiveRequest] = None,
    actor_user_id: Optional[str] = None,
) -> Purchase:
    """Receive a purchase draft and post InventoryMovement rows atomically."""
    purchase = get_scoped_or_none(db, Purchase, business_id=business_id, entity_id=purchase_id)
    if purchase is None:
        raise NotFoundError(f"Purchase '{purchase_id}' not found.")
    if purchase.status == "received":
        raise ConflictError(f"Purchase '{purchase.invoice_no}' has already been received.")
    if purchase.status == "cancelled":
        raise ConflictError(f"Cannot receive cancelled purchase '{purchase.invoice_no}'.")

    received_at: datetime = (payload.received_at if payload and payload.received_at else utc_now())
    overrides = {i.product_id: i for i in (payload.items or [])} if payload else {}

    total_received = ZERO
    for line in purchase.items:
        ov = overrides.get(line.product_id)
        qty_recv = to_qty(ov.quantity_received) if ov else to_qty(line.quantity)
        unit_cost = to_money(ov.unit_cost) if (ov and ov.unit_cost is not None) else to_money(line.unit_cost)
        batch_code = (ov.batch_code if ov and ov.batch_code else line.batch_code)
        expiry_date = (ov.expiry_date if ov and ov.expiry_date else line.expiry_date)

        if qty_recv <= 0:
            raise ValidationAppError("Received quantity must be positive.")

        line.quantity_received = qty_recv
        line.unit_cost = unit_cost
        line.batch_code = batch_code
        line.expiry_date = expiry_date
        total_received = to_money(total_received + (qty_recv * unit_cost))

        db.add(
            InventoryMovement(
                business_id=business_id,
                product_id=line.product_id,
                movement_type="purchase",
                quantity_delta=qty_recv,
                unit_cost=unit_cost,
                reference_type="purchase",
                reference_id=purchase.id,
                reason=f"Purchase receipt {purchase.invoice_no}",
                occurred_at=received_at,
                created_by=actor_user_id,
            )
        )

        product = db.get(Product, line.product_id)
        if product and (batch_code or expiry_date or product.expiry_tracked):
            b_code = batch_code or f"PO-{purchase.invoice_no}-{product.sku}"
            existing_batch = db.scalars(
                select(StockBatch).where(
                    StockBatch.business_id == business_id,
                    StockBatch.product_id == product.id,
                    StockBatch.batch_code == b_code,
                )
            ).first()
            if existing_batch:
                existing_batch.quantity_received = to_qty(existing_batch.quantity_received + qty_recv)
                existing_batch.quantity_remaining = to_qty(existing_batch.quantity_remaining + qty_recv)
                existing_batch.unit_cost = unit_cost
                if expiry_date:
                    existing_batch.expiry_date = expiry_date
            else:
                db.add(
                    StockBatch(
                        business_id=business_id,
                        product_id=product.id,
                        batch_code=b_code,
                        quantity_received=qty_recv,
                        quantity_remaining=qty_recv,
                        received_at=received_at,
                        expiry_date=expiry_date,
                        unit_cost=unit_cost,
                    )
                )

    purchase.status = "received"
    purchase.received_at = received_at
    purchase.total = total_received
    purchase.updated_by = actor_user_id

    business = db.get(Business, business_id)
    if business:
        business.forecasts_stale = True

    record_audit_event(
        db,
        business_id=business_id,
        actor_user_id=actor_user_id,
        action="purchase_received",
        entity_type="purchase",
        entity_id=purchase.id,
        summary=f"Received purchase {purchase.invoice_no} total {total_received}",
    )
    db.flush()
    return purchase
