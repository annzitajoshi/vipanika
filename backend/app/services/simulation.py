from __future__ import annotations

from decimal import Decimal
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError, ValidationAppError
from app.core.money import ZERO, to_decimal, to_money, to_pct, utc_now
from app.models.catalog import Product
from app.models.intelligence import BusinessEvent, Scenario
from app.repositories.base import get_scoped_or_none
from app.services.inventory import get_inventory_summary


def _delta(base: Decimal, scen: Decimal) -> dict[str, Any]:
    diff = to_money(scen - base)
    pct = to_pct(diff, abs(base)) if base != 0 else None
    return {
        "baseline": f"{base:.2f}",
        "scenario": f"{scen:.2f}",
        "delta_abs": f"{diff:.2f}",
        "delta_pct": f"{pct:.2f}" if pct is not None else None,
    }


# ---------------------------------------------------------------------------
# Pure calculation functions (ZERO database reads or writes — Section 9 Phase 5)
# ---------------------------------------------------------------------------
def simulate_price_change(
    *,
    baseline_units: Decimal,
    unit_price: Decimal,
    unit_cost: Decimal,
    price_change_pct: Decimal,
    elasticity: Optional[Decimal] = None,
    expected_unit_change_pct: Optional[Decimal] = None,
) -> dict[str, Any]:
    price_frac = price_change_pct / Decimal("100")
    if expected_unit_change_pct is not None:
        unit_delta_frac = expected_unit_change_pct / Decimal("100")
        elasticity_source = "user_provided_unit_change"
        eff_elasticity = (unit_delta_frac / price_frac) if price_frac != 0 else Decimal("0")
    else:
        eff_elasticity = elasticity if elasticity is not None else Decimal("-0.8")
        unit_delta_frac = eff_elasticity * price_frac
        elasticity_source = "explicit_assumption" if elasticity is None else "user_provided_elasticity"

    base_rev = to_money(baseline_units * unit_price)
    base_gp = to_money(baseline_units * (unit_price - unit_cost))
    base_gm = to_pct(base_gp, base_rev) or ZERO

    scen_price = to_money(unit_price * (Decimal("1") + price_frac))
    scen_units = max(Decimal("0"), baseline_units * (Decimal("1") + unit_delta_frac)).quantize(Decimal("0.01"))
    scen_rev = to_money(scen_units * scen_price)
    scen_gp = to_money(scen_units * (scen_price - unit_cost))
    scen_gm = to_pct(scen_gp, scen_rev) or ZERO

    # Sensitivity band (±25% demand response around base elasticity)
    low_units = max(Decimal("0"), baseline_units * (Decimal("1") + (unit_delta_frac * Decimal("1.25")))).quantize(Decimal("0.01"))
    high_units = max(Decimal("0"), baseline_units * (Decimal("1") + (unit_delta_frac * Decimal("0.75")))).quantize(Decimal("0.01"))
    if unit_delta_frac > 0:
        low_units, high_units = high_units, low_units

    return {
        "metrics": {
            "units": _delta(baseline_units, scen_units),
            "unit_price": _delta(unit_price, scen_price),
            "revenue": _delta(base_rev, scen_rev),
            "gross_profit": _delta(base_gp, scen_gp),
            "gross_margin_pct": _delta(base_gm, scen_gm),
        },
        "sensitivity_band": {
            "low_gross_profit": f"{to_money(low_units * (scen_price - unit_cost)):.2f}",
            "base_gross_profit": f"{scen_gp:.2f}",
            "high_gross_profit": f"{to_money(high_units * (scen_price - unit_cost)):.2f}",
        },
        "assumptions": {
            "price_change_pct": f"{price_change_pct:.2f}%",
            "elasticity_used": f"{eff_elasticity:.3f}",
            "elasticity_source": elasticity_source,
            "unit_cost_held_constant": f"{unit_cost:.2f}",
        },
    }


def simulate_discount_campaign(
    *,
    baseline_daily_units: Decimal,
    unit_price: Decimal,
    unit_cost: Decimal,
    discount_pct: Decimal,
    duration_days: int,
    expected_uplift_pct: Decimal,
    on_hand_qty: Decimal = Decimal("0"),
) -> dict[str, Any]:
    days = Decimal(max(1, duration_days))
    base_units = (baseline_daily_units * days).quantize(Decimal("0.01"))
    disc_frac = discount_pct / Decimal("100")
    uplift_frac = expected_uplift_pct / Decimal("100")

    base_rev = to_money(base_units * unit_price)
    base_unit_margin = unit_price - unit_cost
    base_gp = to_money(base_units * base_unit_margin)

    scen_price = to_money(unit_price * (Decimal("1") - disc_frac))
    scen_units = max(Decimal("0"), base_units * (Decimal("1") + uplift_frac)).quantize(Decimal("0.01"))
    scen_unit_margin = scen_price - unit_cost
    scen_rev = to_money(scen_units * scen_price)
    scen_gp = to_money(scen_units * scen_unit_margin)

    break_even_uplift_pct: Optional[Decimal] = None
    if scen_unit_margin > 0 and base_unit_margin > 0:
        break_even_uplift_pct = (((base_unit_margin / scen_unit_margin) - Decimal("1")) * Decimal("100")).quantize(Decimal("0.01"))

    stock_depletion_pct = to_pct(scen_units, on_hand_qty) if on_hand_qty > 0 else None

    return {
        "metrics": {
            "units": _delta(base_units, scen_units),
            "effective_price": _delta(unit_price, scen_price),
            "revenue": _delta(base_rev, scen_rev),
            "gross_profit": _delta(base_gp, scen_gp),
        },
        "break_even_uplift_pct": f"{break_even_uplift_pct:.2f}" if break_even_uplift_pct is not None else "impossible_negative_margin",
        "stock_depletion_pct": f"{stock_depletion_pct:.2f}" if stock_depletion_pct is not None else None,
        "stockout_risk": on_hand_qty > 0 and scen_units > on_hand_qty,
        "sensitivity_band": {
            "low_gross_profit": f"{to_money(base_units * (Decimal('1') + uplift_frac * Decimal('0.6')) * scen_unit_margin):.2f}",
            "base_gross_profit": f"{scen_gp:.2f}",
            "high_gross_profit": f"{to_money(base_units * (Decimal('1') + uplift_frac * Decimal('1.4')) * scen_unit_margin):.2f}",
        },
        "assumptions": {
            "discount_pct": f"{discount_pct:.2f}%",
            "duration_days": duration_days,
            "expected_uplift_pct": f"{expected_uplift_pct:.2f}%",
            "unit_cost": f"{unit_cost:.2f}",
        },
    }


def simulate_reorder_decision(
    *,
    current_stock: Decimal,
    avg_daily_demand: Decimal,
    unit_cost: Decimal,
    unit_price: Decimal,
    lead_time_days: int,
    order_qty: Decimal,
    planning_horizon_days: int = 30,
    safety_stock: Decimal = Decimal("0"),
    min_order_qty: Decimal = Decimal("0"),
) -> dict[str, Any]:
    horizon = Decimal(max(1, planning_horizon_days))
    eff_order = max(order_qty, min_order_qty) if order_qty > 0 else Decimal("0")
    demand_in_horizon = (avg_daily_demand * horizon).quantize(Decimal("0.01"))
    demand_lead = (avg_daily_demand * Decimal(lead_time_days)).quantize(Decimal("0.01"))
    rop = (demand_lead + safety_stock).quantize(Decimal("0.01"))
    suggested_order = max(Decimal("0"), demand_in_horizon + safety_stock - current_stock).quantize(Decimal("0.01"))

    base_stock_cover = (current_stock / avg_daily_demand).quantize(Decimal("0.1")) if avg_daily_demand > 0 else None
    scen_total_stock = current_stock + eff_order
    scen_stock_cover = (scen_total_stock / avg_daily_demand).quantize(Decimal("0.1")) if avg_daily_demand > 0 else None

    base_lost_units = max(Decimal("0"), demand_in_horizon - current_stock)
    scen_lost_units = max(Decimal("0"), demand_in_horizon - scen_total_stock)
    cash_required = to_money(eff_order * unit_cost)
    capital_tied_up = to_money(max(Decimal("0"), scen_total_stock - demand_in_horizon) * unit_cost)
    margin_at_risk_base = to_money(base_lost_units * (unit_price - unit_cost))
    margin_at_risk_scen = to_money(scen_lost_units * (unit_price - unit_cost))

    return {
        "metrics": {
            "projected_stock_cover_days": _delta(base_stock_cover or ZERO, scen_stock_cover or ZERO),
            "lost_sales_units": _delta(base_lost_units, scen_lost_units),
            "gross_profit_at_risk": _delta(margin_at_risk_base, margin_at_risk_scen),
            "cash_required": _delta(ZERO, cash_required),
        },
        "reorder_point": f"{rop:.2f}",
        "suggested_order_qty": f"{suggested_order:.2f}",
        "capital_tied_up_after_horizon": f"{capital_tied_up:.2f}",
        "stockout_risk": "high" if scen_lost_units > 0 else ("low" if scen_stock_cover and scen_stock_cover >= Decimal(lead_time_days + 7) else "medium"),
        "sensitivity_band": {
            "high_demand_lost_units": f"{max(Decimal('0'), (demand_in_horizon * Decimal('1.25')) - scen_total_stock):.2f}",
            "base_demand_lost_units": f"{scen_lost_units:.2f}",
            "low_demand_capital_tied_up": f"{to_money(max(Decimal('0'), scen_total_stock - (demand_in_horizon * Decimal('0.75'))) * unit_cost):.2f}",
        },
        "assumptions": {
            "avg_daily_demand": f"{avg_daily_demand:.3f}",
            "lead_time_days": lead_time_days,
            "planning_horizon_days": planning_horizon_days,
            "safety_stock": f"{safety_stock:.2f}",
            "order_qty_evaluated": f"{eff_order:.2f}",
        },
    }


def simulate_festival_demand(
    *,
    baseline_daily_units: Decimal,
    current_stock: Decimal,
    unit_cost: Decimal,
    unit_price: Decimal,
    event_days: int,
    uplift_pct: Decimal,
) -> dict[str, Any]:
    days = Decimal(max(1, event_days))
    uplift_frac = uplift_pct / Decimal("100")
    base_units = (baseline_daily_units * days).quantize(Decimal("0.01"))
    scen_units = (base_units * (Decimal("1") + uplift_frac)).quantize(Decimal("0.01"))
    low_units = (base_units * (Decimal("1") + uplift_frac * Decimal("0.6"))).quantize(Decimal("0.01"))
    high_units = (base_units * (Decimal("1") + uplift_frac * Decimal("1.4"))).quantize(Decimal("0.01"))

    stock_gap = max(Decimal("0"), scen_units - current_stock).quantize(Decimal("0.01"))
    cash_for_gap = to_money(stock_gap * unit_cost)

    return {
        "metrics": {
            "expected_units": _delta(base_units, scen_units),
            "expected_revenue": _delta(to_money(base_units * unit_price), to_money(scen_units * unit_price)),
            "expected_gross_profit": _delta(
                to_money(base_units * (unit_price - unit_cost)),
                to_money(scen_units * (unit_price - unit_cost)),
            ),
        },
        "stock_gap_units": f"{stock_gap:.2f}",
        "estimated_replenishment_cost": f"{cash_for_gap:.2f}",
        "sensitivity_band": {
            "low_units": f"{low_units:.2f}",
            "base_units": f"{scen_units:.2f}",
            "high_units": f"{high_units:.2f}",
        },
        "assumptions": {
            "event_days": event_days,
            "uplift_pct": f"{uplift_pct:.2f}%",
            "current_stock": f"{current_stock:.2f}",
        },
    }


def simulate_clear_dead_stock(
    *,
    units_on_hand: Decimal,
    unit_cost: Decimal,
    unit_price: Decimal,
    markdown_pct: Decimal,
    target_clearance_pct: Decimal,
) -> dict[str, Any]:
    cleared_units = (units_on_hand * (target_clearance_pct / Decimal("100"))).quantize(Decimal("0.01"))
    markdown_price = to_money(unit_price * (Decimal("1") - (markdown_pct / Decimal("100"))))
    expected_recovery = to_money(cleared_units * markdown_price)
    cost_of_cleared = to_money(cleared_units * unit_cost)
    margin_impact = to_money(expected_recovery - cost_of_cleared)
    stock_val_released = to_money(cleared_units * unit_cost)
    remaining_stock_val = to_money((units_on_hand - cleared_units) * unit_cost)

    return {
        "metrics": {
            "cash_recovered": _delta(ZERO, expected_recovery),
            "stock_value_remaining": _delta(to_money(units_on_hand * unit_cost), remaining_stock_val),
            "net_margin_vs_cost": _delta(ZERO, margin_impact),
        },
        "cleared_units": f"{cleared_units:.2f}",
        "markdown_unit_price": f"{markdown_price:.2f}",
        "stock_value_released": f"{stock_val_released:.2f}",
        "sensitivity_band": {
            "low_recovery_50pct_clearance": f"{to_money(units_on_hand * Decimal('0.5') * markdown_price):.2f}",
            "base_recovery": f"{expected_recovery:.2f}",
            "high_recovery_100pct_clearance": f"{to_money(units_on_hand * markdown_price):.2f}",
        },
        "assumptions": {
            "markdown_pct": f"{markdown_pct:.2f}%",
            "target_clearance_pct": f"{target_clearance_pct:.2f}%",
            "unit_cost": f"{unit_cost:.2f}",
        },
    }


def simulate_cost_increase(
    *,
    baseline_units: Decimal,
    unit_cost: Decimal,
    unit_price: Decimal,
    supplier_cost_change_pct: Decimal,
) -> dict[str, Any]:
    new_cost = to_money(unit_cost * (Decimal("1") + (supplier_cost_change_pct / Decimal("100"))))
    base_rev = to_money(baseline_units * unit_price)
    base_gp = to_money(baseline_units * (unit_price - unit_cost))
    scen_gp = to_money(baseline_units * (unit_price - new_cost))
    base_gm = to_pct(base_gp, base_rev) or ZERO
    scen_gm = to_pct(scen_gp, base_rev) or ZERO
    # Selling price required to preserve baseline gross margin %
    break_even_price = (
        to_money(new_cost / (Decimal("1") - (base_gm / Decimal("100"))))
        if base_gm < Decimal("100")
        else unit_price
    )
    return {
        "metrics": {
            "unit_cost": _delta(unit_cost, new_cost),
            "gross_profit": _delta(base_gp, scen_gp),
            "gross_margin_pct": _delta(base_gm, scen_gm),
            "break_even_selling_price": _delta(unit_price, break_even_price),
        },
        "sensitivity_band": {
            "half_pass_through_gp": f"{to_money(baseline_units * (((unit_price + break_even_price) / Decimal('2')) - new_cost)):.2f}",
            "no_price_change_gp": f"{scen_gp:.2f}",
            "full_pass_through_gp": f"{to_money(baseline_units * (break_even_price - new_cost)):.2f}",
        },
        "assumptions": {
            "supplier_cost_change_pct": f"{supplier_cost_change_pct:.2f}%",
            "baseline_units": f"{baseline_units:.2f}",
        },
    }


def simulate_product_bundle(
    *,
    items: list[dict[str, Any]],
    bundle_discount_pct: Decimal,
    expected_additional_bundles: Decimal,
    duration_days: int = 30,
) -> dict[str, Any]:
    """Pure-function Product Bundle Simulation (never mutates live inventory/prices/sales)."""
    if len(items) < 2:
        raise ValidationAppError("Product Bundle simulation requires at least 2 products.")
    days = Decimal(max(1, duration_days))
    disc_frac = bundle_discount_pct / Decimal("100")

    bundle_list_price = sum((to_money(it["unit_price"]) for it in items), ZERO)
    bundle_unit_cost = sum((to_money(it["unit_cost"]) for it in items), ZERO)
    bundle_price = to_money(bundle_list_price * (Decimal("1") - disc_frac))
    bundle_margin_per_unit = to_money(bundle_price - bundle_unit_cost)
    discount_per_bundle = to_money(bundle_list_price - bundle_price)

    base_orders = ZERO
    base_units_total = ZERO
    base_rev = ZERO
    base_gp = ZERO
    item_stock_checks: list[dict[str, Any]] = []
    max_additional_stock_needed = Decimal("0")
    bottleneck_products: list[str] = []

    for it in items:
        vel = to_decimal(it.get("daily_velocity", "1"))
        u_base = (vel * days).quantize(Decimal("0.01"))
        u_price = to_money(it["unit_price"])
        u_cost = to_money(it["unit_cost"])
        on_hand = to_decimal(it.get("on_hand_qty", "0"))

        base_units_total += u_base
        base_orders += u_base
        base_rev = to_money(base_rev + (u_base * u_price))
        base_gp = to_money(base_gp + (u_base * (u_price - u_cost)))

        needed_total = (u_base + expected_additional_bundles).quantize(Decimal("0.01"))
        shortfall = max(Decimal("0"), needed_total - max(on_hand, Decimal("0"))).quantize(Decimal("0.01"))
        max_additional_stock_needed += shortfall
        if shortfall > 0:
            bottleneck_products.append(str(it["name"]))
        item_stock_checks.append(
            {
                "product_id": it["product_id"],
                "name": it["name"],
                "sku": it.get("sku", ""),
                "on_hand_qty": f"{on_hand:.2f}",
                "projected_needed_qty": f"{needed_total:.2f}",
                "additional_stock_required": f"{shortfall:.2f}",
                "stockout_risk": shortfall > 0,
            }
        )

    n_items = Decimal(len(items))
    # Baseline revenue/GP + incremental bundle revenue/GP
    add_bundles = max(Decimal("0"), expected_additional_bundles)
    scen_orders = (base_orders + add_bundles).quantize(Decimal("0.01"))
    scen_bundle_units = (add_bundles * n_items).quantize(Decimal("0.01"))
    scen_rev = to_money(base_rev + (add_bundles * bundle_price))
    scen_gp = to_money(base_gp + (add_bundles * bundle_margin_per_unit))
    base_gm = to_pct(base_gp, base_rev) or ZERO
    scen_gm = to_pct(scen_gp, scen_rev) or ZERO
    total_discount_impact = to_money(add_bundles * discount_per_bundle)

    # Conservative (0.6x) and Best-case (1.4x) sensitivity estimates
    cons_bundles = (add_bundles * Decimal("0.6")).quantize(Decimal("0.01"))
    best_bundles = (add_bundles * Decimal("1.4")).quantize(Decimal("0.01"))

    return {
        "metrics": {
            "expected_orders": _delta(base_orders, scen_orders),
            "expected_bundle_units": _delta(ZERO, scen_bundle_units),
            "projected_revenue": _delta(base_rev, scen_rev),
            "estimated_gross_profit": _delta(base_gp, scen_gp),
            "gross_margin_pct": _delta(base_gm, scen_gm),
            "discount_impact": _delta(ZERO, total_discount_impact),
            "additional_stock_required": _delta(ZERO, max_additional_stock_needed),
        },
        "bundle_pricing": {
            "combined_list_price": f"{bundle_list_price:.2f}",
            "bundle_offer_price": f"{bundle_price:.2f}",
            "combined_unit_cost": f"{bundle_unit_cost:.2f}",
            "margin_per_bundle": f"{bundle_margin_per_unit:.2f}",
        },
        "stock_checks": item_stock_checks,
        "stockout_risk": len(bottleneck_products) > 0,
        "bottleneck_products": bottleneck_products,
        "sensitivity_band": {
            "conservative_gross_profit": f"{to_money(base_gp + (cons_bundles * bundle_margin_per_unit)):.2f}",
            "base_gross_profit": f"{scen_gp:.2f}",
            "best_case_gross_profit": f"{to_money(base_gp + (best_bundles * bundle_margin_per_unit)):.2f}",
        },
        "assumptions": {
            "bundle_discount_pct": f"{bundle_discount_pct:.2f}%",
            "expected_additional_bundles": f"{add_bundles:.0f}",
            "duration_days": duration_days,
            "products_count": len(items),
        },
    }


def run_scenario(
    db: Session,
    *,
    business_id: str,
    name: str,
    scenario_type: str,
    inputs: dict[str, Any],
    product_id: Optional[str] = None,
    event_id: Optional[str] = None,
    save: bool = True,
    actor_user_id: Optional[str] = None,
) -> dict[str, Any]:
    """Hydrate optional baseline from live DB (read-only), execute pure calculation, optionally save snapshot."""
    prod: Optional[Product] = None
    on_hand = Decimal("0")
    velocity = Decimal("1")

    if product_id:
        prod = get_scoped_or_none(db, Product, business_id=business_id, entity_id=product_id)
        if prod is None:
            raise NotFoundError(f"Product '{product_id}' not found.")
        inv = get_inventory_summary(db, business_id)
        for item in inv["products"]:
            if item["product_id"] == prod.id:
                on_hand = Decimal(item["on_hand_qty"])
                velocity = Decimal(item["sales_velocity_per_day"])
                break

    ev: Optional[BusinessEvent] = None
    if event_id:
        ev = get_scoped_or_none(db, BusinessEvent, business_id=business_id, entity_id=event_id)
        if ev is None:
            raise NotFoundError(f"Event '{event_id}' not found.")

    def num(key: str, default: Decimal) -> Decimal:
        raw = inputs.get(key)
        return to_decimal(raw) if raw is not None and raw != "" else default

    unit_cost = num("unit_cost", to_money(prod.cost_price) if prod else Decimal("50"))
    unit_price = num("unit_price", to_money(prod.selling_price) if prod else Decimal("75"))
    base_daily = num("baseline_daily_units", velocity if velocity > 0 else Decimal("1"))
    base_units_30 = num("baseline_units", base_daily * Decimal("30"))

    if scenario_type == "price_change":
        result = simulate_price_change(
            baseline_units=base_units_30,
            unit_price=unit_price,
            unit_cost=unit_cost,
            price_change_pct=num("price_change_pct", Decimal("5")),
            elasticity=to_decimal(inputs["elasticity"]) if inputs.get("elasticity") is not None else None,
            expected_unit_change_pct=(
                to_decimal(inputs["expected_unit_change_pct"])
                if inputs.get("expected_unit_change_pct") is not None
                else None
            ),
        )
    elif scenario_type == "discount_campaign":
        result = simulate_discount_campaign(
            baseline_daily_units=base_daily,
            unit_price=unit_price,
            unit_cost=unit_cost,
            discount_pct=num("discount_pct", Decimal("10")),
            duration_days=int(num("duration_days", Decimal("7"))),
            expected_uplift_pct=num("expected_uplift_pct", Decimal("25")),
            on_hand_qty=num("on_hand_qty", on_hand),
        )
    elif scenario_type == "reorder_decision":
        result = simulate_reorder_decision(
            current_stock=num("current_stock", on_hand),
            avg_daily_demand=num("avg_daily_demand", base_daily),
            unit_cost=unit_cost,
            unit_price=unit_price,
            lead_time_days=int(num("lead_time_days", Decimal(prod.lead_time_days if prod else 3))),
            order_qty=num("order_qty", Decimal("20")),
            planning_horizon_days=int(num("planning_horizon_days", Decimal("30"))),
            safety_stock=num("safety_stock", Decimal(prod.safety_stock if prod else 0)),
            min_order_qty=num("min_order_qty", Decimal("0")),
        )
    elif scenario_type == "festival_demand":
        ev_days = int(num("event_days", Decimal((ev.end_date - ev.start_date).days + 1 if ev else 7)))
        uplift_pct = num("uplift_pct", (ev.expected_uplift * Decimal("100")) if ev else Decimal("40"))
        result = simulate_festival_demand(
            baseline_daily_units=base_daily,
            current_stock=num("current_stock", on_hand),
            unit_cost=unit_cost,
            unit_price=unit_price,
            event_days=ev_days,
            uplift_pct=uplift_pct,
        )
    elif scenario_type == "clear_dead_stock":
        result = simulate_clear_dead_stock(
            units_on_hand=num("units_on_hand", on_hand),
            unit_cost=unit_cost,
            unit_price=unit_price,
            markdown_pct=num("markdown_pct", Decimal("20")),
            target_clearance_pct=num("target_clearance_pct", Decimal("80")),
        )
    elif scenario_type == "cost_increase":
        result = simulate_cost_increase(
            baseline_units=base_units_30,
            unit_cost=unit_cost,
            unit_price=unit_price,
            supplier_cost_change_pct=num("supplier_cost_change_pct", Decimal("10")),
        )
    elif scenario_type == "product_bundle":
        raw_pids = inputs.get("product_ids") or ([product_id] if product_id else [])
        if not isinstance(raw_pids, list) or len(raw_pids) < 2:
            raise ValidationAppError("Product Bundle simulation requires at least 2 product_ids.")
        prods = db.scalars(
            select(Product).where(Product.business_id == business_id, Product.id.in_(raw_pids))
        ).all()
        prod_map = {p.id: p for p in prods}
        if len(prod_map) < 2:
            raise NotFoundError("Selected bundle products were not found for this business.")
        inv = get_inventory_summary(db, business_id)
        inv_map = {row["product_id"]: row for row in inv["products"]}
        bundle_items = []
        for pid in raw_pids:
            p = prod_map.get(pid)
            if not p:
                continue
            inv_row = inv_map.get(pid, {})
            bundle_items.append(
                {
                    "product_id": p.id,
                    "sku": p.sku,
                    "name": p.name,
                    "unit_price": to_money(p.selling_price),
                    "unit_cost": to_money(p.cost_price),
                    "on_hand_qty": inv_row.get("on_hand_qty", "0"),
                    "daily_velocity": inv_row.get("sales_velocity_per_day", "1"),
                }
            )
        result = simulate_product_bundle(
            items=bundle_items,
            bundle_discount_pct=num("bundle_discount_pct", Decimal("10")),
            expected_additional_bundles=num("expected_additional_bundles", Decimal("25")),
            duration_days=int(num("duration_days", Decimal("30"))),
        )
    else:
        raise ValidationAppError(f"Unsupported scenario_type '{scenario_type}'.")

    assumptions_payload = {
        "product_id": product_id,
        "event_id": event_id,
        "inputs": inputs,
        "derived": result.get("assumptions", {}),
    }

    if save:
        scenario = Scenario(
            business_id=business_id,
            name=name,
            scenario_type=scenario_type,
            assumptions_json=assumptions_payload,
            results_json=result,
            created_by=actor_user_id,
        )
        db.add(scenario)
        db.flush()
        return {
            "id": scenario.id,
            "business_id": business_id,
            "name": scenario.name,
            "scenario_type": scenario.scenario_type,
            "assumptions_json": scenario.assumptions_json,
            "results_json": scenario.results_json,
            "created_at": scenario.created_at,
        }

    return {
        "id": None,
        "business_id": business_id,
        "name": name,
        "scenario_type": scenario_type,
        "assumptions_json": assumptions_payload,
        "results_json": result,
        "created_at": utc_now(),
    }
