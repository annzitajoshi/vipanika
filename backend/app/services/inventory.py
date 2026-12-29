from __future__ import annotations

from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import InsufficientStockError, NotFoundError, ValidationAppError
from app.core.money import ZERO, ZERO_QTY, business_today, to_money, to_qty, utc_now
from app.models.catalog import Category, Product
from app.models.core import Business
from app.models.transactions import InventoryMovement, StockBatch
from app.repositories.base import get_scoped_or_none
from app.services.audit import record_audit_event


def get_stock_map(
    db: Session,
    business_id: str,
    product_ids: Optional[list[str]] = None,
) -> dict[str, Decimal]:
    """Compute authoritative on-hand stock strictly by summing InventoryMovement rows."""
    stmt = (
        select(
            InventoryMovement.product_id,
            func.coalesce(func.sum(InventoryMovement.quantity_delta), 0),
        )
        .where(InventoryMovement.business_id == business_id)
        .group_by(InventoryMovement.product_id)
    )
    if product_ids:
        stmt = stmt.where(InventoryMovement.product_id.in_(product_ids))
    rows = db.execute(stmt).all()
    # Sum via Python Decimal in SQLite to avoid any float coercion in SQL SUM
    if db.bind and db.bind.dialect.name == "sqlite":
        mov_stmt = select(InventoryMovement.product_id, InventoryMovement.quantity_delta).where(
            InventoryMovement.business_id == business_id
        )
        if product_ids:
            mov_stmt = mov_stmt.where(InventoryMovement.product_id.in_(product_ids))
        totals: dict[str, Decimal] = {}
        for pid, delta in db.execute(mov_stmt).all():
            totals[pid] = to_qty(totals.get(pid, ZERO_QTY) + to_qty(delta))
        return totals
    return {pid: to_qty(total) for pid, total in rows}


def get_stock_on_hand(db: Session, business_id: str, product_id: str) -> Decimal:
    return get_stock_map(db, business_id, [product_id]).get(product_id, ZERO_QTY)


def record_opening_stock(
    db: Session,
    *,
    business_id: str,
    product_id: str,
    quantity: Decimal,
    unit_cost: Decimal,
    as_of_date: Optional[datetime] = None,
    batch_code: Optional[str] = None,
    expiry_date: Optional[date] = None,
    reason: str = "Opening stock",
    actor_user_id: Optional[str] = None,
) -> InventoryMovement:
    product = get_scoped_or_none(db, Product, business_id=business_id, entity_id=product_id)
    if product is None:
        raise NotFoundError(f"Product '{product_id}' not found.")
    qty = to_qty(quantity)
    cost = to_money(unit_cost)
    if qty < 0:
        raise ValidationAppError("Opening stock quantity cannot be negative.")
    ts = as_of_date or utc_now()

    movement = InventoryMovement(
        business_id=business_id,
        product_id=product.id,
        movement_type="opening",
        quantity_delta=qty,
        unit_cost=cost,
        reference_type="opening_stock",
        reference_id=product.sku,
        reason=reason,
        occurred_at=ts,
        created_by=actor_user_id,
    )
    db.add(movement)

    if (batch_code or expiry_date) and qty > 0:
        code = batch_code or f"OPEN-{product.sku}-{ts.strftime('%Y%m%d')}"
        existing_batch = db.scalars(
            select(StockBatch).where(
                StockBatch.business_id == business_id,
                StockBatch.product_id == product.id,
                StockBatch.batch_code == code,
            )
        ).first()
        if existing_batch:
            existing_batch.quantity_received = to_qty(existing_batch.quantity_received + qty)
            existing_batch.quantity_remaining = to_qty(existing_batch.quantity_remaining + qty)
            existing_batch.unit_cost = cost
            if expiry_date:
                existing_batch.expiry_date = expiry_date
        else:
            db.add(
                StockBatch(
                    business_id=business_id,
                    product_id=product.id,
                    batch_code=code,
                    quantity_received=qty,
                    quantity_remaining=qty,
                    received_at=ts,
                    expiry_date=expiry_date,
                    unit_cost=cost,
                )
            )

    record_audit_event(
        db,
        business_id=business_id,
        actor_user_id=actor_user_id,
        action="opening_stock_recorded",
        entity_type="product",
        entity_id=product.id,
        summary=f"Opening stock {qty} for SKU {product.sku}",
    )
    return movement


def adjust_stock(
    db: Session,
    *,
    business_id: str,
    product_id: str,
    quantity_delta: Decimal,
    movement_type: str = "adjustment",
    unit_cost: Optional[Decimal] = None,
    reason: str,
    occurred_at: Optional[datetime] = None,
    allow_negative_stock: bool = False,
    actor_user_id: Optional[str] = None,
) -> InventoryMovement:
    product = get_scoped_or_none(db, Product, business_id=business_id, entity_id=product_id)
    if product is None:
        raise NotFoundError(f"Product '{product_id}' not found.")
    delta = to_qty(quantity_delta)
    if delta == 0:
        raise ValidationAppError("Adjustment quantity_delta cannot be zero.")
    current = get_stock_on_hand(db, business_id, product.id)
    projected = to_qty(current + delta)
    if projected < 0 and not allow_negative_stock:
        raise InsufficientStockError(
            f"Adjustment would result in negative stock ({projected}) for SKU {product.sku}.",
            details={"current_stock": str(current), "delta": str(delta), "sku": product.sku},
        )
    cost = to_money(unit_cost) if unit_cost is not None else to_money(product.cost_price)
    movement = InventoryMovement(
        business_id=business_id,
        product_id=product.id,
        movement_type=movement_type,
        quantity_delta=delta,
        unit_cost=cost,
        reference_type="manual_adjustment",
        reference_id=product.sku,
        reason=reason,
        occurred_at=occurred_at or utc_now(),
        created_by=actor_user_id,
    )
    db.add(movement)
    if delta < 0:
        consume_batches_fefo(db, business_id=business_id, product_id=product.id, quantity=abs(delta))

    business = db.get(Business, business_id)
    if business:
        business.forecasts_stale = True

    record_audit_event(
        db,
        business_id=business_id,
        actor_user_id=actor_user_id,
        action="stock_adjusted",
        entity_type="product",
        entity_id=product.id,
        summary=f"{movement_type} {delta} for SKU {product.sku}: {reason}",
        metadata={"allow_negative_stock": allow_negative_stock, "projected_stock": str(projected)},
    )
    return movement


def consume_batches_fefo(
    db: Session,
    *,
    business_id: str,
    product_id: str,
    quantity: Decimal,
) -> None:
    """First-Expiry-First-Out deduction from available StockBatch rows."""
    remaining_to_deduct = to_qty(quantity)
    if remaining_to_deduct <= 0:
        return
    batches = db.scalars(
        select(StockBatch)
        .where(
            StockBatch.business_id == business_id,
            StockBatch.product_id == product_id,
        )
        .order_by(
            StockBatch.expiry_date.is_(None),
            StockBatch.expiry_date.asc(),
            StockBatch.received_at.asc(),
        )
    ).all()
    for batch in batches:
        if remaining_to_deduct <= 0:
            break
        avail = to_qty(batch.quantity_remaining)
        if avail <= 0:
            continue
        take = min(avail, remaining_to_deduct)
        batch.quantity_remaining = to_qty(avail - take)
        remaining_to_deduct = to_qty(remaining_to_deduct - take)


def restore_batches_lifo(
    db: Session,
    *,
    business_id: str,
    product_id: str,
    quantity: Decimal,
) -> None:
    """Restore returned/voided quantity back into the most recently expiring active batch."""
    qty_to_restore = to_qty(quantity)
    if qty_to_restore <= 0:
        return
    batch = db.scalars(
        select(StockBatch)
        .where(
            StockBatch.business_id == business_id,
            StockBatch.product_id == product_id,
        )
        .order_by(
            StockBatch.expiry_date.is_(None),
            StockBatch.expiry_date.desc(),
            StockBatch.received_at.desc(),
        )
    ).first()
    if batch is not None:
        batch.quantity_remaining = to_qty(batch.quantity_remaining + qty_to_restore)


def get_inventory_summary(
    db: Session,
    business_id: str,
    *,
    lookback_days: Optional[int] = None,
    near_expiry_days: Optional[int] = None,
    excess_days_cover: Optional[int] = None,
    slow_velocity_threshold: Optional[Decimal] = None,
    as_of: Optional[date] = None,
) -> dict:
    settings = get_settings()
    business = db.get(Business, business_id)
    tz_name = business.timezone if business else "Asia/Kolkata"
    today = as_of or business_today(tz_name)
    lookback = lookback_days or settings.non_moving_lookback_days
    expiry_window = near_expiry_days or settings.near_expiry_days
    excess_cover = excess_days_cover or settings.excess_stock_days_cover
    slow_thresh = slow_velocity_threshold or Decimal(str(settings.slow_moving_velocity_threshold))

    products = db.scalars(
        select(Product).where(Product.business_id == business_id, Product.active.is_(True)).order_by(Product.name)
    ).all()
    categories = {
        c.id: c.name
        for c in db.scalars(select(Category).where(Category.business_id == business_id)).all()
    }
    stock_map = get_stock_map(db, business_id)

    window_start = datetime(today.year, today.month, today.day) - timedelta(days=lookback)
    from datetime import timezone as _tz
    window_start_utc = window_start.replace(tzinfo=_tz.utc)

    # Units sold in lookback window & last sold timestamp per product
    sale_movs = db.execute(
        select(
            InventoryMovement.product_id,
            InventoryMovement.quantity_delta,
            InventoryMovement.occurred_at,
        ).where(
            InventoryMovement.business_id == business_id,
            InventoryMovement.movement_type == "sale",
        )
    ).all()

    sold_qty_window: dict[str, Decimal] = {}
    last_sold_map: dict[str, datetime] = {}
    for pid, delta, occurred_at in sale_movs:
        if pid not in last_sold_map or occurred_at > last_sold_map[pid]:
            last_sold_map[pid] = occurred_at
        if occurred_at >= window_start_utc:
            sold_qty_window[pid] = sold_qty_window.get(pid, ZERO_QTY) + abs(to_qty(delta))

    # Batch expiry tracking
    batches = db.scalars(
        select(StockBatch).where(StockBatch.business_id == business_id)
    ).all()
    active_batches_by_product: dict[str, list[StockBatch]] = {}
    has_any_expiry_data = False
    for b in batches:
        if to_qty(b.quantity_remaining) > 0:
            active_batches_by_product.setdefault(b.product_id, []).append(b)
            if b.expiry_date is not None:
                has_any_expiry_data = True

    expiry_cutoff = today + timedelta(days=expiry_window)

    total_units = ZERO_QTY
    total_value = ZERO
    dead_stock_value = ZERO
    low_stock_count = 0
    out_of_stock_count = 0
    excess_stock_count = 0
    slow_moving_count = 0
    non_moving_count = 0
    near_expiry_count = 0

    product_items = []
    for p in products:
        on_hand = stock_map.get(p.id, ZERO_QTY)
        positive_stock = max(on_hand, ZERO_QTY)
        stock_val = to_money(positive_stock * to_money(p.cost_price))
        total_units = to_qty(total_units + on_hand)
        total_value = to_money(total_value + stock_val)

        sold_in_window = sold_qty_window.get(p.id, ZERO_QTY)
        velocity = (sold_in_window / Decimal(max(1, lookback))).quantize(Decimal("0.001"))
        days_of_cover = (
            (positive_stock / velocity).quantize(Decimal("0.1"))
            if velocity > 0
            else None
        )

        last_sold_at = last_sold_map.get(p.id)
        days_since_last_sale = (
            (today - last_sold_at.date()).days if last_sold_at is not None else None
        )

        risk_flags: list[str] = []
        if on_hand <= 0:
            reorder_status = "out_of_stock"
            out_of_stock_count += 1
            risk_flags.append("out_of_stock")
        elif on_hand <= to_qty(p.reorder_level):
            reorder_status = "low_stock"
            low_stock_count += 1
            risk_flags.append("low_stock")
        elif days_of_cover is not None and days_of_cover > Decimal(excess_cover):
            reorder_status = "excess_stock"
            excess_stock_count += 1
            risk_flags.append("excess_stock")
        else:
            reorder_status = "ok"

        if positive_stock > 0:
            if sold_in_window == 0:
                non_moving_count += 1
                risk_flags.append("non_moving")
                dead_stock_value = to_money(dead_stock_value + stock_val)
            elif velocity < slow_thresh:
                slow_moving_count += 1
                risk_flags.append("slow_moving")

        nearest_expiry: Optional[date] = None
        p_batches = active_batches_by_product.get(p.id, [])
        expiry_dates = [b.expiry_date for b in p_batches if b.expiry_date is not None]
        if expiry_dates:
            nearest_expiry = min(expiry_dates)
            if nearest_expiry <= expiry_cutoff:
                near_expiry_count += 1
                risk_flags.append("near_expiry" if nearest_expiry >= today else "expired")

        product_items.append(
            {
                "product_id": p.id,
                "sku": p.sku,
                "name": p.name,
                "category_name": categories.get(p.category_id) if p.category_id else None,
                "unit": p.unit,
                "on_hand_qty": on_hand,
                "stock_value": stock_val,
                "reorder_level": to_qty(p.reorder_level),
                "reorder_status": reorder_status,
                "sales_velocity_per_day": velocity,
                "days_of_cover": days_of_cover,
                "last_sold_at": last_sold_at,
                "days_since_last_sale": days_since_last_sale,
                "expiry_tracked": p.expiry_tracked,
                "nearest_expiry_date": nearest_expiry,
                "risk_flags": risk_flags,
            }
        )

    expiry_notice = (
        None
        if has_any_expiry_data
        else "Expiry alerts are unavailable because no batch expiry dates have been recorded."
    )

    return {
        "total_skus": len(products),
        "total_units_on_hand": total_units,
        "total_stock_value": total_value,
        "cost_basis": "product_cost_price",
        "low_stock_count": low_stock_count,
        "out_of_stock_count": out_of_stock_count,
        "excess_stock_count": excess_stock_count,
        "slow_moving_count": slow_moving_count,
        "non_moving_count": non_moving_count,
        "near_expiry_count": near_expiry_count,
        "dead_stock_value": dead_stock_value,
        "expiry_tracking_available": has_any_expiry_data,
        "expiry_notice": expiry_notice,
        "products": product_items,
    }
