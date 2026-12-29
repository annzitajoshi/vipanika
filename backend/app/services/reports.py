from __future__ import annotations

import csv
import io
from datetime import date, timedelta
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.money import business_today, utc_now
from app.models.core import Business
from app.models.intelligence import Alert, BusinessEvent, ForecastRun, Recommendation, WeeklyReport
from app.services.analytics import get_analytics_overview
from app.services.credit import get_credit_ageing
from app.services.inventory import get_inventory_summary


def generate_weekly_report(
    db: Session,
    *,
    business_id: str,
    week_start: Optional[date] = None,
) -> WeeklyReport:
    """Generate a weekly summary aligned to the business timezone and Mon-Sun boundary."""
    business = db.get(Business, business_id)
    tz_name = business.timezone if business else "Asia/Kolkata"
    today = business_today(tz_name)
    if week_start is None:
        # Most recent completed or current Monday
        week_start = today - timedelta(days=today.weekday())
    week_end = week_start + timedelta(days=6)

    overview = get_analytics_overview(db, business_id, start_date=week_start, end_date=week_end)
    inv = get_inventory_summary(db, business_id, as_of=week_end)
    ageing = get_credit_ageing(db, business_id, as_of_date=week_end)

    top_recs = db.scalars(
        select(Recommendation)
        .where(Recommendation.business_id == business_id, Recommendation.status.in_(["new", "accepted"]))
        .order_by(Recommendation.priority_score.desc())
        .limit(3)
    ).all()

    upcoming_events = db.scalars(
        select(BusinessEvent).where(
            BusinessEvent.business_id == business_id,
            BusinessEvent.start_date >= week_start,
            BusinessEvent.start_date <= week_end + timedelta(days=21),
        )
    ).all()

    latest_fc = db.scalars(
        select(ForecastRun)
        .where(ForecastRun.business_id == business_id)
        .order_by(ForecastRun.generated_at.desc())
    ).first()

    summary: dict[str, Any] = {
        "business_name": business.name if business else "",
        "currency": business.currency if business else "INR",
        "period": f"{week_start.isoformat()} to {week_end.isoformat()}",
        "revenue": overview["revenue"],
        "orders": overview["orders"],
        "gross_profit": overview["gross_profit"],
        "gross_margin_pct": overview["gross_margin_pct"],
        "expenses": overview["expenses"],
        "estimated_operating_profit": overview["estimated_operating_profit"],
        "best_products": overview["top_products"][:5],
        "declining_products": overview["declining_products"][:5],
        "inventory_risks": {
            "low_stock_count": inv["low_stock_count"],
            "out_of_stock_count": inv["out_of_stock_count"],
            "non_moving_count": inv["non_moving_count"],
            "near_expiry_count": inv["near_expiry_count"],
            "dead_stock_value": f"{inv['dead_stock_value']:.2f}",
        },
        "credit_ageing": {
            "total_outstanding": ageing["total_outstanding"],
            "total_overdue": ageing["total_overdue"],
            "largest_bucket": ageing["largest_bucket"],
            "buckets": ageing["buckets"],
        },
        "forecast_outlook": (
            {
                "scope_type": latest_fc.scope_type,
                "model_name": latest_fc.model_name,
                "confidence": latest_fc.confidence_label,
                "generated_at": latest_fc.generated_at.isoformat(),
                "next_points_count": len(latest_fc.points),
            }
            if latest_fc
            else None
        ),
        "upcoming_events": [
            {
                "name": ev.name,
                "start_date": ev.start_date.isoformat(),
                "expected_uplift": str(ev.expected_uplift),
            }
            for ev in upcoming_events
        ],
        "top_3_actions": [
            {
                "id": r.id,
                "title": r.title,
                "severity": r.severity,
                "suggested_action": r.suggested_action,
            }
            for r in top_recs
        ],
    }

    existing = db.scalars(
        select(WeeklyReport).where(
            WeeklyReport.business_id == business_id,
            WeeklyReport.week_start == week_start,
        )
    ).first()
    if existing:
        existing.summary_json = summary
        existing.generated_at = utc_now()
        db.flush()
        return existing

    report = WeeklyReport(
        business_id=business_id,
        week_start=week_start,
        week_end=week_end,
        timezone=tz_name,
        summary_json=summary,
        generated_at=utc_now(),
    )
    db.add(report)
    db.flush()
    return report


def export_weekly_report_csv(report: WeeklyReport) -> str:
    s = report.summary_json
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(["metric", "current", "previous", "delta_abs", "delta_pct"])
    for key in ["revenue", "orders", "gross_profit", "gross_margin_pct", "expenses", "estimated_operating_profit"]:
        m = s.get(key, {})
        writer.writerow([key, m.get("current", ""), m.get("previous", ""), m.get("delta_abs", ""), m.get("delta_pct", "")])
    writer.writerow([])
    writer.writerow(["credit_bucket", "amount"])
    for k, v in s.get("credit_ageing", {}).get("buckets", {}).items():
        writer.writerow([k, v])
    writer.writerow([])
    writer.writerow(["top_action_title", "severity", "suggested_action"])
    for a in s.get("top_3_actions", []):
        writer.writerow([a.get("title", ""), a.get("severity", ""), a.get("suggested_action", "")])
    return buf.getvalue()
