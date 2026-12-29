from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError, ValidationAppError
from app.core.money import ZERO, ZERO_QTY, to_business_tz, to_money, to_qty, to_rate
from app.models.catalog import Category, Product
from app.models.core import Business
from app.models.intelligence import BusinessEvent
from app.models.transactions import Sale
from app.repositories.base import get_scoped_or_none
from app.services.inventory import get_stock_map


def get_event_plan(
    db: Session,
    *,
    business_id: str,
    event_id: str,
) -> dict[str, Any]:
    """Compute historical baseline -> uplift estimate -> predicted units -> stock gap -> suggested replenishment."""
    ev = get_scoped_or_none(db, BusinessEvent, business_id=business_id, entity_id=event_id)
    if ev is None:
        raise NotFoundError(f"Event '{event_id}' not found.")
    business = db.get(Business, business_id)
    tz_name = business.timezone if business else "Asia/Kolkata"

    duration_days = max(1, (ev.end_date - ev.start_date).days + 1)
    # Filter products by event target_category if specified
    cat_map = {c.name.lower(): c.id for c in db.scalars(select(Category).where(Category.business_id == business_id)).all()}
    prod_stmt = select(Product).where(Product.business_id == business_id, Product.active.is_(True))
    if ev.target_category and ev.target_category.lower() != "all":
        cid = cat_map.get(ev.target_category.lower())
        if cid:
            prod_stmt = prod_stmt.where(Product.category_id == cid)
    products = db.scalars(prod_stmt).all()
    product_ids = [p.id for p in products]
    stock_map = get_stock_map(db, business_id, product_ids)

    # Historical daily sales rate (last 60 days prior to event start or all available)
    sales = db.scalars(
        select(Sale).where(
            Sale.business_id == business_id,
            Sale.status.in_(["completed", "partially_returned"]),
        )
    ).all()

    sold_by_prod: dict[str, Decimal] = {}
    sale_dates: set[date] = set()
    for s in sales:
        ld = to_business_tz(s.sold_at, tz_name).date()
        sale_dates.add(ld)
        for item in s.items:
            if item.product_id in stock_map or item.product_id in product_ids:
                eff = max(to_qty(item.quantity - item.returned_quantity), ZERO_QTY)
                sold_by_prod[item.product_id] = to_qty(sold_by_prod.get(item.product_id, ZERO_QTY) + eff)

    coverage_days = (max(sale_dates) - min(sale_dates)).days + 1 if sale_dates else 0
    uplift = to_rate(ev.expected_uplift)

    product_plans = []
    total_gap_cost = ZERO
    for p in products:
        on_hand = stock_map.get(p.id, ZERO_QTY)
        hist_sold = sold_by_prod.get(p.id, ZERO_QTY)
        daily_baseline = (hist_sold / Decimal(max(1, coverage_days))).quantize(Decimal("0.01")) if coverage_days > 0 else Decimal("0.00")
        baseline_units = (daily_baseline * Decimal(duration_days)).quantize(Decimal("0.01"))
        predicted_units = max(Decimal("0"), baseline_units * (Decimal("1") + uplift)).quantize(Decimal("0.01"))
        stock_gap = max(Decimal("0"), predicted_units - max(on_hand, ZERO_QTY)).quantize(Decimal("0.01"))
        est_cost = to_money(stock_gap * to_money(p.cost_price))
        total_gap_cost = to_money(total_gap_cost + est_cost)
        order_by = ev.start_date - timedelta(days=p.lead_time_days)

        product_plans.append(
            {
                "product_id": p.id,
                "sku": p.sku,
                "name": p.name,
                "on_hand_qty": f"{on_hand:.3f}",
                "historical_daily_baseline": f"{daily_baseline:.2f}",
                "baseline_event_units": f"{baseline_units:.2f}",
                "uplift_factor": f"{uplift:.4f}",
                "predicted_event_units": f"{predicted_units:.2f}",
                "stock_gap_units": f"{stock_gap:.2f}",
                "suggested_replenishment_qty": f"{stock_gap:.0f}",
                "estimated_replenishment_cost": f"{est_cost:.2f}",
                "suggested_order_date": order_by.isoformat(),
                "lead_time_days": p.lead_time_days,
            }
        )

    product_plans.sort(key=lambda x: Decimal(x["stock_gap_units"]), reverse=True)
    return {
        "event_id": ev.id,
        "name": ev.name,
        "event_type": ev.event_type,
        "target_category": ev.target_category or "all",
        "start_date": ev.start_date.isoformat(),
        "end_date": ev.end_date.isoformat(),
        "duration_days": duration_days,
        "expected_uplift": f"{uplift:.4f}",
        "data_coverage_days": coverage_days,
        "confidence": "medium" if coverage_days >= 60 else "low",
        "total_estimated_replenishment_cost": f"{total_gap_cost:.2f}",
        "method": "historical_baseline -> event_uplift_estimate -> predicted_units -> current_stock_gap -> suggested_replenishment",
        "products": product_plans,
    }
