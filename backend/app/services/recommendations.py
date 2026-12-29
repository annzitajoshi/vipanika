from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.money import ZERO, business_today, to_money, to_pct, to_qty, utc_now
from app.models.catalog import Customer, Product
from app.models.core import Business
from app.models.intelligence import Alert, BusinessEvent, ForecastRun, Recommendation
from app.models.transactions import StockBatch
from app.services.analytics import get_analytics_overview, get_credit_summary_totals
from app.services.inventory import get_inventory_summary


def _upsert_recommendation(
    db: Session,
    *,
    business_id: str,
    dedup_key: str,
    payload: dict[str, Any],
) -> Recommendation:
    existing = db.scalars(
        select(Recommendation).where(
            Recommendation.business_id == business_id,
            Recommendation.dedup_key == dedup_key,
            Recommendation.status.in_(["new", "accepted"]),
        )
    ).first()
    if existing:
        existing.title = payload["title"]
        existing.severity = payload["severity"]
        existing.priority_score = payload["priority_score"]
        existing.suggested_action = payload["suggested_action"]
        existing.estimated_impact_json = payload.get("estimated_impact_json")
        existing.evidence_json = payload.get("evidence_json")
        existing.assumptions_json = payload.get("assumptions_json")
        existing.valid_until = payload.get("valid_until")
        existing.generated_at = utc_now()
        return existing
    rec = Recommendation(
        business_id=business_id,
        dedup_key=dedup_key,
        generated_at=utc_now(),
        **payload,
    )
    db.add(rec)
    return rec


def _sync_alert(
    db: Session,
    *,
    business_id: str,
    dedup_key: str,
    alert_type: str,
    severity: str,
    title: str,
    message: str,
    evidence: dict[str, Any],
) -> None:
    existing = db.scalars(
        select(Alert).where(
            Alert.business_id == business_id,
            Alert.dedup_key == dedup_key,
            Alert.status.in_(["open", "acknowledged", "snoozed"]),
        )
    ).first()
    if existing:
        existing.severity = severity
        existing.title = title
        existing.message = message
        existing.evidence_json = evidence
        return
    db.add(
        Alert(
            business_id=business_id,
            dedup_key=dedup_key,
            alert_type=alert_type,
            severity=severity,
            title=title,
            message=message,
            status="open",
            evidence_json=evidence,
        )
    )


def generate_recommendations(
    db: Session,
    business_id: str,
    *,
    as_of: Optional[date] = None,
) -> list[Recommendation]:
    """Hybrid recommendation engine (Section 6.5): rules + statistical signals + forecast outputs."""
    business = db.get(Business, business_id)
    tz_name = business.timezone if business else "Asia/Kolkata"
    today = as_of or business_today(tz_name)
    valid_until = today + timedelta(days=7)

    inv = get_inventory_summary(db, business_id, as_of=today)
    overview = get_analytics_overview(db, business_id, start_date=today - timedelta(days=29), end_date=today)
    products_by_id = {
        p.id: p for p in db.scalars(select(Product).where(Product.business_id == business_id)).all()
    }

    latest_forecasts: dict[str, ForecastRun] = {}
    for fr in db.scalars(
        select(ForecastRun)
        .where(ForecastRun.business_id == business_id, ForecastRun.scope_type == "product")
        .order_by(ForecastRun.generated_at.desc())
    ).all():
        if fr.product_id and fr.product_id not in latest_forecasts:
            latest_forecasts[fr.product_id] = fr

    generated: list[Recommendation] = []

    # 1. Low stock + forecast demand -> Reorder recommendation
    for item in inv["products"]:
        pid = item["product_id"]
        prod = products_by_id.get(pid)
        if not prod:
            continue
        on_hand = Decimal(item["on_hand_qty"])
        velocity = Decimal(item["sales_velocity_per_day"])
        lead_time = prod.lead_time_days
        safety = to_qty(prod.safety_stock)
        fr = latest_forecasts.get(pid)
        forecast_daily = None
        if fr and fr.points:
            total_fc = sum((to_qty(pt.predicted_qty) for pt in fr.points[: min(14, len(fr.points))]), Decimal("0"))
            forecast_daily = (total_fc / Decimal(min(14, len(fr.points)))).quantize(Decimal("0.01"))
        eff_daily = forecast_daily if (forecast_daily is not None and forecast_daily > 0) else velocity
        rop = (eff_daily * Decimal(lead_time)) + safety

        if item["reorder_status"] in {"low_stock", "out_of_stock"}:
            target_cover = eff_daily * Decimal(lead_time + 14) + safety
            suggested_qty = max(int(round(float(target_cover - on_hand))), int(max(1, float(prod.reorder_level))))
            est_cost = to_money(Decimal(suggested_qty) * to_money(prod.cost_price))
            sev = "critical" if item["reorder_status"] == "out_of_stock" else "high"
            dkey = f"reorder:{pid}"
            rec = _upsert_recommendation(
                db,
                business_id=business_id,
                dedup_key=dkey,
                payload={
                    "title": f"Reorder {suggested_qty} {prod.unit} of {prod.name}",
                    "rec_type": "reorder",
                    "category": "inventory",
                    "severity": sev,
                    "priority_score": 95 if sev == "critical" else 82,
                    "confidence": fr.confidence_label if fr else "medium",
                    "suggested_action": f"Order approximately {suggested_qty} {prod.unit} before expected stockout (lead time {lead_time} days).",
                    "estimated_impact_json": {
                        "estimated_cash_required": f"{est_cost:.2f}",
                        "note": "Avoids potential lost sales; actual savings depend on demand.",
                    },
                    "evidence_json": {
                        "product_id": pid,
                        "sku": prod.sku,
                        "on_hand_qty": f"{on_hand:.3f}",
                        "reorder_level": f"{prod.reorder_level:.3f}",
                        "lead_time_days": lead_time,
                        "safety_stock": f"{safety:.3f}",
                        "avg_daily_demand": f"{eff_daily:.2f}",
                        "reorder_point": f"{rop:.2f}",
                        "demand_source": "forecast" if forecast_daily is not None else "30d_velocity",
                    },
                    "assumptions_json": {"target_cover_days": lead_time + 14},
                    "valid_until": valid_until,
                },
            )
            generated.append(rec)
            _sync_alert(
                db,
                business_id=business_id,
                dedup_key=f"alert:{dkey}",
                alert_type="low_stock",
                severity=sev,
                title=f"{'Out of stock' if sev == 'critical' else 'Low stock'}: {prod.name}",
                message=f"On hand: {on_hand} {prod.unit} (reorder level: {prod.reorder_level}).",
                evidence={"sku": prod.sku, "on_hand_qty": str(on_hand)},
            )

        # 2. High days of cover + low velocity -> Pause replenishment
        days_cover = item["days_of_cover"]
        if (
            item["reorder_status"] == "excess_stock"
            or ("non_moving" in item["risk_flags"] and on_hand > 0)
        ):
            dkey = f"pause:{pid}"
            rec = _upsert_recommendation(
                db,
                business_id=business_id,
                dedup_key=dkey,
                payload={
                    "title": f"Pause replenishment for {prod.name}",
                    "rec_type": "pause_replenishment",
                    "category": "inventory",
                    "severity": "medium",
                    "priority_score": 60,
                    "confidence": "medium",
                    "suggested_action": "Hold new orders and consider bundling, shelf repositioning, or a small markdown to free tied-up cash.",
                    "estimated_impact_json": {
                        "stock_value_tied_up": f"{item['stock_value']:.2f}",
                        "note": "Working capital tied up in slow/non-moving stock (not automatically a loss).",
                    },
                    "evidence_json": {
                        "product_id": pid,
                        "sku": prod.sku,
                        "on_hand_qty": f"{on_hand:.3f}",
                        "sales_velocity_per_day": f"{velocity:.3f}",
                        "days_of_cover": str(days_cover) if days_cover is not None else "undefined (zero sales)",
                    },
                    "assumptions_json": {"lookback_days": 30},
                    "valid_until": valid_until,
                },
            )
            generated.append(rec)

    # 3. Near-expiry batches -> Markdown suggestion
    expiry_cutoff = today + timedelta(days=14)
    batches = db.scalars(
        select(StockBatch).where(
            StockBatch.business_id == business_id,
            StockBatch.expiry_date.is_not(None),
            StockBatch.expiry_date <= expiry_cutoff,
        )
    ).all()
    for b in batches:
        rem = to_qty(b.quantity_remaining)
        if rem <= 0 or b.expiry_date is None:
            continue
        prod = products_by_id.get(b.product_id)
        if not prod:
            continue
        val_at_risk = to_money(rem * to_money(b.unit_cost))
        days_left = (b.expiry_date - today).days
        sev = "critical" if days_left <= 3 else "high"
        dkey = f"expiry:{b.id}"
        rec = _upsert_recommendation(
            db,
            business_id=business_id,
            dedup_key=dkey,
            payload={
                "title": f"Clear near-expiry batch {b.batch_code} of {prod.name}",
                "rec_type": "expiry_markdown",
                "category": "expiry",
                "severity": sev,
                "priority_score": 90 if days_left <= 3 else 78,
                "confidence": "high",
                "suggested_action": "Consider a 10%–15% markdown or bundle promotion after owner approval to recover cost before expiry.",
                "estimated_impact_json": {
                    "cost_value_at_risk": f"{val_at_risk:.2f}",
                    "suggested_markdown_range_pct": "10-15%",
                },
                "evidence_json": {
                    "batch_code": b.batch_code,
                    "product_id": prod.id,
                    "sku": prod.sku,
                    "quantity_remaining": f"{rem:.3f}",
                    "expiry_date": b.expiry_date.isoformat(),
                    "days_until_expiry": days_left,
                },
                "assumptions_json": {"markdown_requires_owner_approval": True},
                "valid_until": b.expiry_date,
            },
        )
        generated.append(rec)
        _sync_alert(
            db,
            business_id=business_id,
            dedup_key=f"alert:{dkey}",
            alert_type="near_expiry",
            severity=sev,
            title=f"Near expiry ({days_left}d): {prod.name} batch {b.batch_code}",
            message=f"{rem} {prod.unit} expiring on {b.expiry_date.isoformat()} (cost value at risk: {val_at_risk}).",
            evidence={"batch_code": b.batch_code, "expiry_date": b.expiry_date.isoformat()},
        )

    # 4. Declining sales
    for dp in overview["declining_products"][:5]:
        delta_pct_str = dp.get("revenue_delta_pct")
        if delta_pct_str is None:
            continue
        delta_pct = Decimal(delta_pct_str)
        if delta_pct <= Decimal("-15"):
            dkey = f"decline:{dp['product_id']}"
            rec = _upsert_recommendation(
                db,
                business_id=business_id,
                dedup_key=dkey,
                payload={
                    "title": f"Review declining sales for {dp['name']}",
                    "rec_type": "declining_sales",
                    "category": "sales",
                    "severity": "medium",
                    "priority_score": 68,
                    "confidence": "medium",
                    "suggested_action": "Check price competitiveness, stock availability, and shelf visibility before reordering.",
                    "estimated_impact_json": {
                        "period_revenue_delta_pct": delta_pct_str,
                        "note": "Correlation only; verify stockouts or local competition.",
                    },
                    "evidence_json": {
                        "product_id": dp["product_id"],
                        "sku": dp["sku"],
                        "current_revenue": dp["revenue"],
                        "previous_revenue": dp["prev_revenue"],
                        "window": f"{overview['start_date']} to {overview['end_date']}",
                    },
                    "assumptions_json": {"comparison": "equal_length_previous_30d"},
                    "valid_until": valid_until,
                },
            )
            generated.append(rec)

    # 5. Margin erosion
    cur_gm = Decimal(overview["gross_margin_pct"]["current"])
    prev_gm = Decimal(overview["gross_margin_pct"]["previous"])
    if prev_gm > 0 and (cur_gm - prev_gm) <= Decimal("-2.0"):
        dkey = f"margin_erosion:{today.strftime('%Y-%m')}"
        rec = _upsert_recommendation(
            db,
            business_id=business_id,
            dedup_key=dkey,
            payload={
                "title": "Investigate gross margin drop",
                "rec_type": "margin_erosion",
                "category": "margin",
                "severity": "high",
                "priority_score": 80,
                "confidence": "medium",
                "suggested_action": "Review recent supplier cost changes, heavy discounting, and product mix shift.",
                "estimated_impact_json": {
                    "gross_margin_change_pp": f"{(cur_gm - prev_gm):.2f}",
                },
                "evidence_json": {
                    "current_gross_margin_pct": f"{cur_gm:.2f}",
                    "previous_gross_margin_pct": f"{prev_gm:.2f}",
                    "current_period": f"{overview['start_date']} to {overview['end_date']}",
                    "previous_period": f"{overview['previous_start_date']} to {overview['previous_end_date']}",
                },
                "assumptions_json": {"note": "Does not claim single root cause without item-level attribution."},
                "valid_until": valid_until,
            },
        )
        generated.append(rec)

    # 6. High receivables ageing -> Friendly reminder draft suggestion
    outstanding, overdue = get_credit_summary_totals(db, business_id, today)
    if overdue > 0:
        dkey = f"credit_reminder:{today.strftime('%Y-%W')}"
        rec = _upsert_recommendation(
            db,
            business_id=business_id,
            dedup_key=dkey,
            payload={
                "title": f"Follow up on overdue credit balances ({business.currency if business else 'INR'} {overdue:.2f})",
                "rec_type": "credit_reminder",
                "category": "credit",
                "severity": "high",
                "priority_score": 85,
                "confidence": "high",
                "suggested_action": "Generate polite reminder drafts for overdue customer accounts and send manually after review.",
                "estimated_impact_json": {
                    "overdue_amount": f"{overdue:.2f}",
                    "total_receivables": f"{outstanding:.2f}",
                },
                "evidence_json": {
                    "as_of_date": today.isoformat(),
                    "overdue_receivables": f"{overdue:.2f}",
                    "total_receivables": f"{outstanding:.2f}",
                },
                "assumptions_json": {"human_approval_required": True},
                "valid_until": valid_until,
            },
        )
        generated.append(rec)

    # 7. Upcoming festival uplift -> Festival prep recommendation
    upcoming_events = db.scalars(
        select(BusinessEvent).where(
            BusinessEvent.business_id == business_id,
            BusinessEvent.start_date >= today,
            BusinessEvent.start_date <= today + timedelta(days=30),
            BusinessEvent.event_type != "closure",
        )
    ).all()
    for ev in upcoming_events:
        days_away = (ev.start_date - today).days
        dkey = f"festival:{ev.id}"
        rec = _upsert_recommendation(
            db,
            business_id=business_id,
            dedup_key=dkey,
            payload={
                "title": f"Prepare stock for {ev.name} ({days_away} days away)",
                "rec_type": "festival_prep",
                "category": "festival",
                "severity": "medium" if days_away > 10 else "high",
                "priority_score": 76 if days_away > 10 else 88,
                "confidence": "medium",
                "suggested_action": f"Review festival stock gap for category '{ev.target_category or 'all'}' assuming ~{float(ev.expected_uplift) * 100:.0f}% uplift.",
                "estimated_impact_json": {
                    "expected_uplift_pct": f"{float(ev.expected_uplift) * 100:.1f}%",
                    "note": "Estimate based on configured/historical uplift assumption.",
                },
                "evidence_json": {
                    "event_id": ev.id,
                    "event_name": ev.name,
                    "start_date": ev.start_date.isoformat(),
                    "end_date": ev.end_date.isoformat(),
                    "target_category": ev.target_category or "all",
                },
                "assumptions_json": {"uplift_source": "business_event_calendar"},
                "valid_until": ev.start_date,
            },
        )
        generated.append(rec)

    db.flush()
    return generated
