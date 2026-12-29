from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from itertools import combinations
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.money import ZERO, ZERO_QTY, business_today, safe_div, to_business_tz, to_money, to_pct, to_qty
from app.models.catalog import Category, Customer, Product
from app.models.core import Business
from app.models.finance import CreditEntry, Expense
from app.models.transactions import Sale, SaleItem
from app.services.inventory import get_inventory_summary


METRIC_DEFINITIONS: dict[str, str] = {
    "net_sales": "Sum of completed sale line net amounts after discounts, excluding voided/cancelled transactions.",
    "orders": "Count of completed (and partially returned) sales invoices in the selected period.",
    "average_order_value": "Net sales / number of completed orders.",
    "cogs": "Sum of (sold_qty - returned_qty) × unit_cost_snapshot for completed sale lines.",
    "gross_profit": "Net sales − COGS (distinct from operating profit).",
    "gross_margin_pct": "(Gross profit / Net sales) × 100, when net sales > 0.",
    "estimated_operating_profit": "Gross profit − recorded operating expenses in the period.",
    "stock_value": "On-hand quantity × product cost price (weighted/current cost basis).",
    "sales_velocity": "Units sold in lookback window / number of days in window.",
    "days_of_cover": "Current sellable stock / average daily demand (undefined when demand is zero).",
    "receivables_outstanding": "Posted credit charges − allocated payments − approved credits/reversals.",
    "repeat_customer_rate": "Customers with 2+ completed purchases in period / customers with 1+ purchase in period.",
}

WEEKDAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def _period_metric(current: Decimal, previous: Decimal, *, decimals: int = 2) -> dict[str, Any]:
    fmt = f".{decimals}f"
    delta = current - previous
    pct = to_pct(delta, previous) if previous > 0 else None
    return {
        "current": f"{current:{fmt}}",
        "previous": f"{previous:{fmt}}",
        "delta_abs": f"{delta:{fmt}}",
        "delta_pct": f"{pct:.2f}" if pct is not None else None,
    }


def _date_range_to_utc(start_d: date, end_d: date, tz_name: str) -> tuple[datetime, datetime]:
    from zoneinfo import ZoneInfo
    tz = ZoneInfo(tz_name)
    start_local = datetime(start_d.year, start_d.month, start_d.day, 0, 0, 0, tzinfo=tz)
    end_local = datetime(end_d.year, end_d.month, end_d.day, 23, 59, 59, 999999, tzinfo=tz)
    return start_local.astimezone(timezone.utc), end_local.astimezone(timezone.utc)


def _compute_period_totals(
    sales: list[Sale],
    expenses: list[Expense],
) -> dict[str, Decimal]:
    revenue = ZERO
    cogs = ZERO
    order_count = Decimal("0")

    for s in sales:
        if s.status in {"completed", "partially_returned"}:
            order_count += 1
            for item in s.items:
                effective_qty = max(to_qty(item.quantity - item.returned_quantity), ZERO_QTY)
                if item.quantity > 0:
                    ratio = effective_qty / item.quantity
                else:
                    ratio = Decimal("0")
                revenue = to_money(revenue + (to_money(item.line_net_amount) * ratio))
                cogs = to_money(cogs + (effective_qty * to_money(item.unit_cost_snapshot)))

    exp_total = sum((to_money(e.amount) for e in expenses), ZERO)
    gross_profit = to_money(revenue - cogs)
    gross_margin = to_pct(gross_profit, revenue) or ZERO
    aov = safe_div(revenue, order_count) or ZERO
    op_profit = to_money(gross_profit - exp_total)

    return {
        "revenue": revenue,
        "orders": order_count,
        "aov": aov,
        "cogs": cogs,
        "gross_profit": gross_profit,
        "gross_margin_pct": gross_margin,
        "expenses": exp_total,
        "operating_profit": op_profit,
    }


def get_credit_summary_totals(db: Session, business_id: str, as_of: date) -> tuple[Decimal, Decimal]:
    from app.services.credit import get_credit_ageing

    ageing = get_credit_ageing(db, business_id, as_of_date=as_of)
    return to_money(ageing["total_outstanding"]), to_money(ageing["total_overdue"])


def get_analytics_overview(
    db: Session,
    business_id: str,
    *,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
) -> dict[str, Any]:
    business = db.get(Business, business_id)
    tz_name = business.timezone if business else "Asia/Kolkata"
    currency = business.currency if business else "INR"
    today = business_today(tz_name)

    end_d = end_date or today
    start_d = start_date or (end_d - timedelta(days=29))
    if end_d < start_d:
        start_d, end_d = end_d, start_d
    window_len = (end_d - start_d).days + 1
    prev_end_d = start_d - timedelta(days=1)
    prev_start_d = prev_end_d - timedelta(days=window_len - 1)

    cur_start_utc, cur_end_utc = _date_range_to_utc(start_d, end_d, tz_name)
    prev_start_utc, prev_end_utc = _date_range_to_utc(prev_start_d, prev_end_d, tz_name)

    all_sales = db.scalars(
        select(Sale).where(
            Sale.business_id == business_id,
            Sale.sold_at >= prev_start_utc,
            Sale.sold_at <= cur_end_utc,
        )
    ).all()
    cur_sales = [s for s in all_sales if cur_start_utc <= s.sold_at <= cur_end_utc]
    prev_sales = [s for s in all_sales if prev_start_utc <= s.sold_at <= prev_end_utc]

    all_expenses = db.scalars(
        select(Expense).where(
            Expense.business_id == business_id,
            Expense.occurred_at >= prev_start_utc,
            Expense.occurred_at <= cur_end_utc,
        )
    ).all()
    cur_expenses = [e for e in all_expenses if cur_start_utc <= e.occurred_at <= cur_end_utc]
    prev_expenses = [e for e in all_expenses if prev_start_utc <= e.occurred_at <= prev_end_utc]

    cur = _compute_period_totals(cur_sales, cur_expenses)
    prev = _compute_period_totals(prev_sales, prev_expenses)

    inv_summary = get_inventory_summary(db, business_id, as_of=end_d)
    receivables_outstanding, overdue_receivables = get_credit_summary_totals(db, business_id, end_d)

    products = {
        p.id: p
        for p in db.scalars(select(Product).where(Product.business_id == business_id)).all()
    }
    categories = {
        c.id: c.name
        for c in db.scalars(select(Category).where(Category.business_id == business_id)).all()
    }

    # Daily trend, weekday heatmap, category contribution, product stats, basket pairs
    daily_rev: dict[date, Decimal] = defaultdict(lambda: ZERO)
    daily_orders: dict[date, int] = defaultdict(int)
    daily_gp: dict[date, Decimal] = defaultdict(lambda: ZERO)
    weekday_rev: dict[int, Decimal] = defaultdict(lambda: ZERO)
    weekday_orders: dict[int, int] = defaultdict(int)
    cat_rev: dict[str, Decimal] = defaultdict(lambda: ZERO)
    cat_gp: dict[str, Decimal] = defaultdict(lambda: ZERO)
    prod_cur: dict[str, dict[str, Decimal]] = defaultdict(lambda: {"units": ZERO_QTY, "revenue": ZERO, "gross_profit": ZERO})
    prod_prev: dict[str, dict[str, Decimal]] = defaultdict(lambda: {"units": ZERO_QTY, "revenue": ZERO, "gross_profit": ZERO})
    basket_counter: Counter[tuple[str, str]] = Counter()
    cust_orders: dict[str, int] = defaultdict(int)
    cust_spend: dict[str, Decimal] = defaultdict(lambda: ZERO)
    cust_last: dict[str, date] = {}

    for s in cur_sales:
        if s.status not in {"completed", "partially_returned"}:
            continue
        local_dt = to_business_tz(s.sold_at, tz_name)
        ld = local_dt.date()
        daily_orders[ld] += 1
        weekday_orders[local_dt.weekday()] += 1
        basket_pids: set[str] = set()
        sale_rev = ZERO
        for item in s.items:
            eff_qty = max(to_qty(item.quantity - item.returned_quantity), ZERO_QTY)
            ratio = (eff_qty / item.quantity) if item.quantity > 0 else Decimal("0")
            line_rev = to_money(to_money(item.line_net_amount) * ratio)
            line_cogs = to_money(eff_qty * to_money(item.unit_cost_snapshot))
            line_gp = to_money(line_rev - line_cogs)
            sale_rev = to_money(sale_rev + line_rev)
            daily_rev[ld] = to_money(daily_rev[ld] + line_rev)
            daily_gp[ld] = to_money(daily_gp[ld] + line_gp)
            weekday_rev[local_dt.weekday()] = to_money(weekday_rev[local_dt.weekday()] + line_rev)

            p = products.get(item.product_id)
            cname = categories.get(p.category_id, "Uncategorised") if (p and p.category_id) else "Uncategorised"
            cat_rev[cname] = to_money(cat_rev[cname] + line_rev)
            cat_gp[cname] = to_money(cat_gp[cname] + line_gp)

            ps = prod_cur[item.product_id]
            ps["units"] = to_qty(ps["units"] + eff_qty)
            ps["revenue"] = to_money(ps["revenue"] + line_rev)
            ps["gross_profit"] = to_money(ps["gross_profit"] + line_gp)
            if eff_qty > 0:
                basket_pids.add(item.product_id)

        for a, b in combinations(sorted(basket_pids), 2):
            basket_counter[(a, b)] += 1

        if s.customer_id:
            cust_orders[s.customer_id] += 1
            cust_spend[s.customer_id] = to_money(cust_spend[s.customer_id] + sale_rev)
            if s.customer_id not in cust_last or ld > cust_last[s.customer_id]:
                cust_last[s.customer_id] = ld

    for s in prev_sales:
        if s.status not in {"completed", "partially_returned"}:
            continue
        for item in s.items:
            eff_qty = max(to_qty(item.quantity - item.returned_quantity), ZERO_QTY)
            ratio = (eff_qty / item.quantity) if item.quantity > 0 else Decimal("0")
            line_rev = to_money(to_money(item.line_net_amount) * ratio)
            line_cogs = to_money(eff_qty * to_money(item.unit_cost_snapshot))
            ps = prod_prev[item.product_id]
            ps["units"] = to_qty(ps["units"] + eff_qty)
            ps["revenue"] = to_money(ps["revenue"] + line_rev)
            ps["gross_profit"] = to_money(ps["gross_profit"] + (line_rev - line_cogs))

    sales_trend = []
    d_cursor = start_d
    while d_cursor <= end_d:
        sales_trend.append(
            {
                "date": d_cursor.isoformat(),
                "revenue": f"{daily_rev[d_cursor]:.2f}",
                "gross_profit": f"{daily_gp[d_cursor]:.2f}",
                "orders": daily_orders[d_cursor],
            }
        )
        d_cursor += timedelta(days=1)

    weekday_heatmap = [
        {
            "weekday_index": idx,
            "weekday": name,
            "revenue": f"{weekday_rev[idx]:.2f}",
            "orders": weekday_orders[idx],
        }
        for idx, name in enumerate(WEEKDAY_NAMES)
    ]

    total_rev_for_share = cur["revenue"]
    category_contribution = sorted(
        [
            {
                "category": cname,
                "revenue": f"{rev:.2f}",
                "gross_profit": f"{cat_gp[cname]:.2f}",
                "share_pct": f"{(to_pct(rev, total_rev_for_share) or ZERO):.2f}",
            }
            for cname, rev in cat_rev.items()
        ],
        key=lambda x: Decimal(x["revenue"]),
        reverse=True,
    )

    product_rows = []
    for pid, st in prod_cur.items():
        p = products.get(pid)
        prev_st = prod_prev.get(pid, {"units": ZERO_QTY, "revenue": ZERO, "gross_profit": ZERO})
        rev_delta_pct = to_pct(st["revenue"] - prev_st["revenue"], prev_st["revenue"])
        product_rows.append(
            {
                "product_id": pid,
                "sku": p.sku if p else pid,
                "name": p.name if p else pid,
                "category": categories.get(p.category_id, "Uncategorised") if (p and p.category_id) else "Uncategorised",
                "units": f"{st['units']:.3f}",
                "revenue": f"{st['revenue']:.2f}",
                "gross_profit": f"{st['gross_profit']:.2f}",
                "gross_margin_pct": f"{(to_pct(st['gross_profit'], st['revenue']) or ZERO):.2f}",
                "prev_revenue": f"{prev_st['revenue']:.2f}",
                "revenue_delta_pct": f"{rev_delta_pct:.2f}" if rev_delta_pct is not None else None,
            }
        )

    top_products = sorted(product_rows, key=lambda x: Decimal(x["revenue"]), reverse=True)[:10]
    declining_products = [
        r for r in product_rows
        if Decimal(r["prev_revenue"]) > 0 and Decimal(r["revenue"]) < Decimal(r["prev_revenue"])
    ]
    declining_products.sort(key=lambda x: Decimal(x["revenue"]) - Decimal(x["prev_revenue"]))
    declining_products = declining_products[:10]

    basket_pairs = [
        {
            "product_a_id": a,
            "product_a_name": products[a].name if a in products else a,
            "product_b_id": b,
            "product_b_name": products[b].name if b in products else b,
            "co_occurrence_count": count,
        }
        for (a, b), count in basket_counter.most_common(10)
    ]

    # Customer intelligence
    active_cust_count = len(cust_orders)
    repeat_cust_count = sum(1 for cnt in cust_orders.values() if cnt >= 2)
    repeat_rate = to_pct(Decimal(repeat_cust_count), Decimal(active_cust_count)) if active_cust_count > 0 else None
    spend_bands = {"low": 0, "medium": 0, "high": 0}
    for spend in cust_spend.values():
        if spend < Decimal("500"):
            spend_bands["low"] += 1
        elif spend < Decimal("2500"):
            spend_bands["medium"] += 1
        else:
            spend_bands["high"] += 1

    customer_intelligence = {
        "active_customers": active_cust_count,
        "repeat_customers": repeat_cust_count,
        "repeat_customer_rate_pct": f"{repeat_rate:.2f}" if repeat_rate is not None else None,
        "avg_frequency": f"{(sum(cust_orders.values()) / active_cust_count):.2f}" if active_cust_count > 0 else "0.00",
        "spend_bands": spend_bands,
        "spend_band_thresholds": {"low": "< 500", "medium": "500 - 2499.99", "high": ">= 2500"},
    }

    data_status = "empty" if len(cur_sales) == 0 else "ok"

    return {
        "start_date": start_d,
        "end_date": end_d,
        "previous_start_date": prev_start_d,
        "previous_end_date": prev_end_d,
        "currency": currency,
        "revenue": _period_metric(cur["revenue"], prev["revenue"]),
        "orders": _period_metric(cur["orders"], prev["orders"], decimals=0),
        "average_order_value": _period_metric(cur["aov"], prev["aov"]),
        "cogs": _period_metric(cur["cogs"], prev["cogs"]),
        "gross_profit": _period_metric(cur["gross_profit"], prev["gross_profit"]),
        "gross_margin_pct": _period_metric(cur["gross_margin_pct"], prev["gross_margin_pct"]),
        "expenses": _period_metric(cur["expenses"], prev["expenses"]),
        "estimated_operating_profit": _period_metric(cur["operating_profit"], prev["operating_profit"]),
        "receivables_outstanding": receivables_outstanding,
        "overdue_receivables": overdue_receivables,
        "stock_value": inv_summary["total_stock_value"],
        "low_stock_count": inv_summary["low_stock_count"],
        "non_moving_count": inv_summary["non_moving_count"],
        "near_expiry_count": inv_summary["near_expiry_count"],
        "sales_trend": sales_trend,
        "weekday_heatmap": weekday_heatmap,
        "category_contribution": category_contribution,
        "top_products": top_products,
        "declining_products": declining_products,
        "basket_pairs": basket_pairs,
        "customer_intelligence": customer_intelligence,
        "metric_definitions": METRIC_DEFINITIONS,
        "data_status": data_status,
    }


def get_product_analytics(
    db: Session,
    business_id: str,
    *,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    category_id: Optional[str] = None,
    sort_by: str = "revenue",
    limit: int = 20,
) -> dict[str, Any]:
    overview = get_analytics_overview(db, business_id, start_date=start_date, end_date=end_date)
    # Build full product breakdown with optional category filter
    business = db.get(Business, business_id)
    tz_name = business.timezone if business else "Asia/Kolkata"
    cur_start_utc, cur_end_utc = _date_range_to_utc(overview["start_date"], overview["end_date"], tz_name)

    prod_stmt = select(Product).where(Product.business_id == business_id)
    if category_id:
        prod_stmt = prod_stmt.where(Product.category_id == category_id)
    products = {p.id: p for p in db.scalars(prod_stmt).all()}
    cats = {c.id: c.name for c in db.scalars(select(Category).where(Category.business_id == business_id)).all()}

    stats: dict[str, dict[str, Decimal]] = defaultdict(lambda: {"units": ZERO_QTY, "revenue": ZERO, "cogs": ZERO, "gross_profit": ZERO})
    sales = db.scalars(
        select(Sale).where(
            Sale.business_id == business_id,
            Sale.sold_at >= cur_start_utc,
            Sale.sold_at <= cur_end_utc,
            Sale.status.in_(["completed", "partially_returned"]),
        )
    ).all()
    for s in sales:
        for item in s.items:
            if item.product_id not in products:
                continue
            eff_qty = max(to_qty(item.quantity - item.returned_quantity), ZERO_QTY)
            ratio = (eff_qty / item.quantity) if item.quantity > 0 else Decimal("0")
            rev = to_money(to_money(item.line_net_amount) * ratio)
            cogs = to_money(eff_qty * to_money(item.unit_cost_snapshot))
            st = stats[item.product_id]
            st["units"] = to_qty(st["units"] + eff_qty)
            st["revenue"] = to_money(st["revenue"] + rev)
            st["cogs"] = to_money(st["cogs"] + cogs)
            st["gross_profit"] = to_money(st["gross_profit"] + (rev - cogs))

    items = []
    for pid, st in stats.items():
        p = products[pid]
        items.append(
            {
                "product_id": pid,
                "sku": p.sku,
                "name": p.name,
                "category": cats.get(p.category_id, "Uncategorised") if p.category_id else "Uncategorised",
                "units": f"{st['units']:.3f}",
                "revenue": f"{st['revenue']:.2f}",
                "cogs": f"{st['cogs']:.2f}",
                "gross_profit": f"{st['gross_profit']:.2f}",
                "gross_margin_pct": f"{(to_pct(st['gross_profit'], st['revenue']) or ZERO):.2f}",
            }
        )

    key_map = {
        "revenue": lambda x: Decimal(x["revenue"]),
        "gross_profit": lambda x: Decimal(x["gross_profit"]),
        "units": lambda x: Decimal(x["units"]),
        "margin": lambda x: Decimal(x["gross_margin_pct"]),
    }
    sort_fn = key_map.get(sort_by, key_map["revenue"])
    items.sort(key=sort_fn, reverse=True)

    return {
        "start_date": overview["start_date"].isoformat(),
        "end_date": overview["end_date"].isoformat(),
        "sort_by": sort_by,
        "items": items[: min(max(limit, 1), 100)],
        "category_contribution": overview["category_contribution"],
    }
