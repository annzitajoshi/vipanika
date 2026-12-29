from __future__ import annotations

from datetime import timedelta
from decimal import Decimal
from typing import Optional
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import (
    ConflictError,
    ForbiddenError,
    InsufficientStockError,
    NotFoundError,
    ValidationAppError,
)
from app.core.money import ZERO, ZERO_QTY, to_money, to_qty, utc_now
from app.models.catalog import Customer, Product
from app.models.core import Business
from app.models.finance import CreditEntry
from app.models.transactions import InventoryMovement, Sale, SaleItem
from app.repositories.base import get_scoped_or_none
from app.schemas.transactions import SaleCreate, SaleReturnRequest
from app.services.audit import record_audit_event
from app.services.inventory import consume_batches_fefo, get_stock_map, restore_batches_lifo


def create_sale(
    db: Session,
    *,
    business_id: str,
    payload: SaleCreate,
    actor_user_id: Optional[str] = None,
    actor_role: str = "owner",
) -> Sale:
    """Create and post a sale with atomic InventoryMovement deductions and idempotency."""
    if payload.idempotency_key:
        existing = db.scalars(
            select(Sale).where(
                Sale.business_id == business_id,
                Sale.idempotency_key == payload.idempotency_key,
            )
        ).first()
        if existing is not None:
            return existing

    if payload.customer_id:
        customer = get_scoped_or_none(db, Customer, business_id=business_id, entity_id=payload.customer_id)
        if customer is None:
            raise NotFoundError(f"Customer '{payload.customer_id}' not found.")

    if payload.payment_mode == "credit" and not payload.customer_id:
        raise ValidationAppError("Credit sales require a valid customer_id.")

    if payload.allow_negative_stock:
        if actor_role not in {"owner", "manager"}:
            raise ForbiddenError("Only owners or managers can override negative stock protection.")
        if not payload.negative_stock_reason or len(payload.negative_stock_reason.strip()) < 3:
            raise ValidationAppError("A reason is required when overriding negative stock protection.")

    product_ids = list({i.product_id for i in payload.items})
    products_list = db.scalars(
        select(Product).where(Product.business_id == business_id, Product.id.in_(product_ids))
    ).all()
    product_map = {p.id: p for p in products_list}
    missing = set(product_ids) - set(product_map.keys())
    if missing:
        raise NotFoundError(f"Products not found: {sorted(missing)}")

    # Aggregate requested qty per product for accurate stock check
    requested_qty: dict[str, Decimal] = {}
    for item in payload.items:
        requested_qty[item.product_id] = to_qty(
            requested_qty.get(item.product_id, ZERO_QTY) + to_qty(item.quantity)
        )

    stock_map = get_stock_map(db, business_id, product_ids)
    for pid, req in requested_qty.items():
        on_hand = stock_map.get(pid, ZERO_QTY)
        if on_hand - req < 0 and not payload.allow_negative_stock:
            prod = product_map[pid]
            raise InsufficientStockError(
                f"Insufficient stock for SKU {prod.sku} ({prod.name}): on hand {on_hand}, requested {req}.",
                details={
                    "product_id": pid,
                    "sku": prod.sku,
                    "on_hand_qty": str(on_hand),
                    "requested_qty": str(req),
                },
            )

    sold_at = payload.sold_at or utc_now()
    invoice_no = payload.invoice_no or f"INV-{uuid.uuid4().hex[:8].upper()}"

    subtotal = ZERO
    line_discounts_sum = ZERO
    line_taxes_sum = ZERO
    sale_items: list[SaleItem] = []

    for item in payload.items:
        prod = product_map[item.product_id]
        qty = to_qty(item.quantity)
        unit_price = to_money(item.unit_price) if item.unit_price is not None else to_money(prod.selling_price)
        gross_line = to_money(qty * unit_price)
        discount_amt = to_money(item.discount_amount)
        if discount_amt > gross_line:
            raise ValidationAppError(f"Discount exceeds line gross amount for SKU {prod.sku}.")
        tax_amt = to_money(item.tax_amount)
        line_net = to_money(gross_line - discount_amt)

        subtotal = to_money(subtotal + gross_line)
        line_discounts_sum = to_money(line_discounts_sum + discount_amt)
        line_taxes_sum = to_money(line_taxes_sum + tax_amt)

        sale_items.append(
            SaleItem(
                business_id=business_id,
                product_id=prod.id,
                quantity=qty,
                returned_quantity=ZERO_QTY,
                unit_price=unit_price,
                discount_amount=discount_amt,
                tax_amount=tax_amt,
                unit_cost_snapshot=to_money(prod.cost_price),
                line_net_amount=line_net,
            )
        )

    discount_total = to_money(max(line_discounts_sum, to_money(payload.discount_total)))
    tax_total = to_money(max(line_taxes_sum, to_money(payload.tax_total)))
    total = to_money(subtotal - discount_total + tax_total)

    if payload.paid_amount is not None:
        paid_amount = to_money(payload.paid_amount)
    elif payload.payment_mode == "credit":
        paid_amount = ZERO
    else:
        paid_amount = total

    due_date = payload.due_date
    if payload.payment_mode == "credit" and due_date is None:
        due_date = (sold_at + timedelta(days=15)).date()

    sale = Sale(
        business_id=business_id,
        invoice_no=invoice_no,
        customer_id=payload.customer_id,
        sold_at=sold_at,
        payment_mode=payload.payment_mode,
        status="completed",
        subtotal=subtotal,
        discount_total=discount_total,
        tax_total=tax_total,
        total=total,
        paid_amount=paid_amount,
        due_date=due_date,
        notes=payload.notes,
        idempotency_key=payload.idempotency_key,
        created_by=actor_user_id,
        updated_by=actor_user_id,
        items=sale_items,
    )
    db.add(sale)
    db.flush()

    for line in sale.items:
        reason = f"Sale {sale.invoice_no}"
        if payload.allow_negative_stock and payload.negative_stock_reason:
            reason += f" [override: {payload.negative_stock_reason}]"
        db.add(
            InventoryMovement(
                business_id=business_id,
                product_id=line.product_id,
                movement_type="sale",
                quantity_delta=to_qty(-line.quantity),
                unit_cost=line.unit_cost_snapshot,
                reference_type="sale",
                reference_id=sale.id,
                reason=reason,
                occurred_at=sold_at,
                created_by=actor_user_id,
            )
        )
        consume_batches_fefo(db, business_id=business_id, product_id=line.product_id, quantity=line.quantity)

    # Create receivable if credit/split unpaid balance exists
    unpaid = to_money(total - paid_amount)
    if unpaid > 0 and payload.customer_id:
        db.add(
            CreditEntry(
                business_id=business_id,
                customer_id=payload.customer_id,
                sale_id=sale.id,
                entry_type="charge",
                amount=unpaid,
                payment_mode=payload.payment_mode,
                due_date=due_date,
                occurred_at=sold_at,
                status="open" if paid_amount == 0 else "partial",
                notes=f"Credit balance from invoice {sale.invoice_no}",
                created_by=actor_user_id,
            )
        )

    business = db.get(Business, business_id)
    if business:
        business.forecasts_stale = True

    record_audit_event(
        db,
        business_id=business_id,
        actor_user_id=actor_user_id,
        action="sale_posted",
        entity_type="sale",
        entity_id=sale.id,
        summary=f"Posted sale {sale.invoice_no} total {total} ({sale.payment_mode})",
        metadata={
            "allow_negative_stock": payload.allow_negative_stock,
            "negative_stock_reason": payload.negative_stock_reason,
        },
    )
    db.flush()
    return sale


def void_sale(
    db: Session,
    *,
    business_id: str,
    sale_id: str,
    reason: str,
    actor_user_id: Optional[str] = None,
) -> Sale:
    """Void a sale via compensating InventoryMovement and CreditEntry reversal (no deletion)."""
    sale = get_scoped_or_none(db, Sale, business_id=business_id, entity_id=sale_id)
    if sale is None:
        raise NotFoundError(f"Sale '{sale_id}' not found.")
    if sale.status == "voided":
        raise ConflictError(f"Sale '{sale.invoice_no}' is already voided.")

    now = utc_now()
    for line in sale.items:
        remaining = to_qty(line.quantity - line.returned_quantity)
        if remaining > 0:
            db.add(
                InventoryMovement(
                    business_id=business_id,
                    product_id=line.product_id,
                    movement_type="sale_void",
                    quantity_delta=remaining,
                    unit_cost=line.unit_cost_snapshot,
                    reference_type="sale_void",
                    reference_id=sale.id,
                    reason=f"Void sale {sale.invoice_no}: {reason}",
                    occurred_at=now,
                    created_by=actor_user_id,
                )
            )
            restore_batches_lifo(db, business_id=business_id, product_id=line.product_id, quantity=remaining)
            line.returned_quantity = line.quantity

    # Compensating reversal for any open credit charges linked to this sale
    charges = db.scalars(
        select(CreditEntry).where(
            CreditEntry.business_id == business_id,
            CreditEntry.sale_id == sale.id,
            CreditEntry.entry_type == "charge",
            CreditEntry.status != "voided",
        )
    ).all()
    for ch in charges:
        db.add(
            CreditEntry(
                business_id=business_id,
                customer_id=ch.customer_id,
                sale_id=sale.id,
                entry_type="reversal",
                amount=ch.amount,
                occurred_at=now,
                status="settled",
                notes=f"Reversal due to voided invoice {sale.invoice_no}: {reason}",
                created_by=actor_user_id,
            )
        )
        ch.status = "voided"

    sale.status = "voided"
    sale.updated_by = actor_user_id

    business = db.get(Business, business_id)
    if business:
        business.forecasts_stale = True

    record_audit_event(
        db,
        business_id=business_id,
        actor_user_id=actor_user_id,
        action="sale_voided",
        entity_type="sale",
        entity_id=sale.id,
        summary=f"Voided sale {sale.invoice_no}: {reason}",
    )
    db.flush()
    return sale


def return_sale_items(
    db: Session,
    *,
    business_id: str,
    sale_id: str,
    payload: SaleReturnRequest,
    actor_user_id: Optional[str] = None,
) -> Sale:
    """Process partial or full sale returns with compensating movements & credit adjustments."""
    sale = get_scoped_or_none(db, Sale, business_id=business_id, entity_id=sale_id)
    if sale is None:
        raise NotFoundError(f"Sale '{sale_id}' not found.")
    if sale.status == "voided":
        raise ConflictError(f"Cannot return items from voided sale '{sale.invoice_no}'.")

    line_by_product = {line.product_id: line for line in sale.items}
    now = utc_now()
    credit_return_amount = ZERO

    for req in payload.items:
        line = line_by_product.get(req.product_id)
        if line is None:
            raise NotFoundError(f"Product '{req.product_id}' is not part of sale '{sale.invoice_no}'.")
        qty_ret = to_qty(req.quantity)
        available_to_return = to_qty(line.quantity - line.returned_quantity)
        if qty_ret > available_to_return:
            raise ValidationAppError(
                f"Return quantity {qty_ret} exceeds returnable quantity {available_to_return}."
            )
        line.returned_quantity = to_qty(line.returned_quantity + qty_ret)
        unit_net = to_money(line.line_net_amount / line.quantity) if line.quantity > 0 else line.unit_price
        credit_return_amount = to_money(credit_return_amount + (qty_ret * unit_net))

        db.add(
            InventoryMovement(
                business_id=business_id,
                product_id=line.product_id,
                movement_type="sale_return",
                quantity_delta=qty_ret,
                unit_cost=line.unit_cost_snapshot,
                reference_type="sale_return",
                reference_id=sale.id,
                reason=f"Return on {sale.invoice_no}: {payload.reason}",
                occurred_at=now,
                created_by=actor_user_id,
            )
        )
        restore_batches_lifo(db, business_id=business_id, product_id=line.product_id, quantity=qty_ret)

    if sale.customer_id and sale.payment_mode in {"credit", "split"} and credit_return_amount > 0:
        db.add(
            CreditEntry(
                business_id=business_id,
                customer_id=sale.customer_id,
                sale_id=sale.id,
                entry_type="adjustment",
                amount=credit_return_amount,
                occurred_at=now,
                status="settled",
                notes=f"Return credit note on {sale.invoice_no}: {payload.reason}",
                created_by=actor_user_id,
            )
        )

    all_returned = all(line.returned_quantity >= line.quantity for line in sale.items)
    sale.status = "returned" if all_returned else "partially_returned"
    sale.updated_by = actor_user_id

    business = db.get(Business, business_id)
    if business:
        business.forecasts_stale = True

    record_audit_event(
        db,
        business_id=business_id,
        actor_user_id=actor_user_id,
        action="sale_returned",
        entity_type="sale",
        entity_id=sale.id,
        summary=f"Processed return on {sale.invoice_no}: {payload.reason}",
    )
    db.flush()
    return sale
