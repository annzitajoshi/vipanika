from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from typing import Any, Callable, Literal, Optional, Type

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.money import business_today
from app.models.catalog import Product
from app.models.core import Business
from app.models.intelligence import BusinessEvent, ForecastRun, MarketContext, Recommendation
from app.services.analytics import get_analytics_overview, get_product_analytics
from app.services.credit import get_credit_ageing
from app.services.forecasting import run_demand_forecast
from app.services.inventory import get_inventory_summary
from app.services.market_basket import get_market_basket_insights
from app.services.simulation import run_scenario


class StrictToolArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")


class GetSalesSummaryArgs(StrictToolArgs):
    start_date: date
    end_date: date
    group_by: Literal["day", "week", "month"] = "day"


class GetProductPerformanceArgs(StrictToolArgs):
    start_date: date
    end_date: date
    sort_by: Literal["revenue", "gross_profit", "units", "margin"] = "revenue"
    limit: int = Field(default=5, ge=1, le=25)
    category_id: Optional[str] = None


class GetInventoryRisksArgs(StrictToolArgs):
    risk_type: Literal["all", "low_stock", "out_of_stock", "non_moving", "slow_moving", "near_expiry", "excess_stock"] = "all"
    lookback_days: int = Field(default=30, ge=7, le=180)
    near_expiry_days: int = Field(default=14, ge=1, le=90)


class GetCustomerMetricsArgs(StrictToolArgs):
    start_date: date
    end_date: date
    segment: Optional[str] = None


class GetCreditAgeingArgs(StrictToolArgs):
    as_of_date: date


class GetDemandForecastArgs(StrictToolArgs):
    product_id: Optional[str] = None
    category_id: Optional[str] = None
    horizon_days: int = Field(default=14, ge=7, le=60)


class RunScenarioToolArgs(StrictToolArgs):
    scenario_type: Literal[
        "price_change",
        "discount_campaign",
        "reorder_decision",
        "festival_demand",
        "clear_dead_stock",
        "cost_increase",
        "product_bundle",
    ]
    product_id: Optional[str] = None
    event_id: Optional[str] = None
    inputs: dict[str, Any] = Field(default_factory=dict)


class GetMarketBasketInsightsArgs(StrictToolArgs):
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    product_id: Optional[str] = None
    category_id: Optional[str] = None
    event_id: Optional[str] = None
    min_support: float = Field(default=0.015, ge=0.001, le=1.0)
    min_confidence: float = Field(default=0.20, ge=0.01, le=1.0)
    min_lift: float = Field(default=1.05, ge=0.1, le=50.0)
    limit: int = Field(default=10, ge=1, le=25)


class GetRecommendationsArgs(StrictToolArgs):
    status: Optional[Literal["new", "accepted", "dismissed", "completed"]] = "new"
    priority: Optional[Literal["critical", "high", "medium", "low"]] = None
    limit: int = Field(default=5, ge=1, le=20)


class GetMarketContextArgs(StrictToolArgs):
    sector: Optional[str] = None
    region: Optional[str] = None
    start_date: Optional[date] = None
    end_date: Optional[date] = None


# ---------------------------------------------------------------------------
# Tool Implementations (business_id ALWAYS injected server-side!)
# ---------------------------------------------------------------------------
def _tool_get_sales_summary(db: Session, business_id: str, args: GetSalesSummaryArgs) -> dict[str, Any]:
    ov = get_analytics_overview(db, business_id, start_date=args.start_date, end_date=args.end_date)
    return {
        "period": f"{ov['start_date']} to {ov['end_date']}",
        "previous_period": f"{ov['previous_start_date']} to {ov['previous_end_date']}",
        "currency": ov["currency"],
        "revenue": ov["revenue"],
        "orders": ov["orders"],
        "average_order_value": ov["average_order_value"],
        "cogs": ov["cogs"],
        "gross_profit": ov["gross_profit"],
        "gross_margin_pct": ov["gross_margin_pct"],
        "expenses": ov["expenses"],
        "estimated_operating_profit": ov["estimated_operating_profit"],
        "data_status": ov["data_status"],
    }


def _tool_get_product_performance(db: Session, business_id: str, args: GetProductPerformanceArgs) -> dict[str, Any]:
    return get_product_analytics(
        db,
        business_id,
        start_date=args.start_date,
        end_date=args.end_date,
        category_id=args.category_id,
        sort_by=args.sort_by,
        limit=args.limit,
    )


def _tool_get_inventory_risks(db: Session, business_id: str, args: GetInventoryRisksArgs) -> dict[str, Any]:
    inv = get_inventory_summary(
        db,
        business_id,
        lookback_days=args.lookback_days,
        near_expiry_days=args.near_expiry_days,
    )
    items = inv["products"]
    if args.risk_type == "all":
        filtered = [i for i in items if i["risk_flags"]]
    else:
        filtered = [i for i in items if args.risk_type in i["risk_flags"]]
    return {
        "risk_type": args.risk_type,
        "lookback_days": args.lookback_days,
        "expiry_tracking_available": inv["expiry_tracking_available"],
        "expiry_notice": inv["expiry_notice"],
        "low_stock_count": inv["low_stock_count"],
        "out_of_stock_count": inv["out_of_stock_count"],
        "non_moving_count": inv["non_moving_count"],
        "slow_moving_count": inv["slow_moving_count"],
        "near_expiry_count": inv["near_expiry_count"],
        "dead_stock_value": f"{inv['dead_stock_value']:.2f}",
        "items": [
            {
                "product_id": i["product_id"],
                "sku": i["sku"],
                "name": i["name"],
                "on_hand_qty": f"{i['on_hand_qty']:.3f}",
                "reorder_level": f"{i['reorder_level']:.3f}",
                "stock_value": f"{i['stock_value']:.2f}",
                "days_of_cover": str(i["days_of_cover"]) if i["days_of_cover"] is not None else None,
                "days_since_last_sale": i["days_since_last_sale"],
                "nearest_expiry_date": i["nearest_expiry_date"].isoformat() if i["nearest_expiry_date"] else None,
                "risk_flags": i["risk_flags"],
            }
            for i in filtered[:15]
        ],
    }


def _tool_get_customer_metrics(db: Session, business_id: str, args: GetCustomerMetricsArgs) -> dict[str, Any]:
    ov = get_analytics_overview(db, business_id, start_date=args.start_date, end_date=args.end_date)
    return {
        "period": f"{ov['start_date']} to {ov['end_date']}",
        **ov["customer_intelligence"],
    }


def _tool_get_credit_ageing(db: Session, business_id: str, args: GetCreditAgeingArgs) -> dict[str, Any]:
    # Aggregates + bucket totals; avoids exposing PII beyond display_name
    ageing = get_credit_ageing(db, business_id, as_of_date=args.as_of_date)
    return {
        "as_of_date": ageing["as_of_date"],
        "currency": ageing["currency"],
        "total_outstanding": ageing["total_outstanding"],
        "total_overdue": ageing["total_overdue"],
        "largest_bucket": ageing["largest_bucket"],
        "buckets": ageing["buckets"],
        "overdue_accounts_count": len(ageing["customers"]),
        "top_accounts": [
            {
                "customer_name": c["customer_name"],
                "outstanding_balance": c["outstanding_balance"],
                "earliest_due_date": c["earliest_due_date"],
            }
            for c in ageing["customers"][:5]
        ],
    }


def _tool_get_demand_forecast(db: Session, business_id: str, args: GetDemandForecastArgs) -> dict[str, Any]:
    if args.product_id:
        scope_type = "product"
    elif args.category_id:
        scope_type = "category"
    else:
        scope_type = "business"

    fr = run_demand_forecast(
        db,
        business_id=business_id,
        scope_type=scope_type,
        product_id=args.product_id,
        category_id=args.category_id,
        horizon_days=args.horizon_days,
    )
    total_pred = sum((Decimal(str(pt.predicted_qty)) for pt in fr.points), Decimal("0"))
    total_low = sum((Decimal(str(pt.lower_qty)) for pt in fr.points), Decimal("0"))
    total_high = sum((Decimal(str(pt.upper_qty)) for pt in fr.points), Decimal("0"))
    return {
        "forecast_run_id": fr.id,
        "scope_type": fr.scope_type,
        "model_name": fr.model_name,
        "baseline_model_name": fr.baseline_model_name,
        "confidence_label": fr.confidence_label,
        "training_days": fr.training_days,
        "horizon_days": fr.horizon_days,
        "total_predicted_qty": f"{total_pred:.2f}",
        "lower_bound_qty": f"{total_low:.2f}",
        "upper_bound_qty": f"{total_high:.2f}",
        "metrics": fr.metrics_json,
    }


def _tool_run_scenario(db: Session, business_id: str, args: RunScenarioToolArgs) -> dict[str, Any]:
    # Strictly read-only simulation (save=False) from copilot!
    res = run_scenario(
        db,
        business_id=business_id,
        name=f"Copilot simulation ({args.scenario_type})",
        scenario_type=args.scenario_type,
        product_id=args.product_id,
        event_id=args.event_id,
        inputs=args.inputs,
        save=False,
    )
    return res["results_json"]


def _tool_get_recommendations(db: Session, business_id: str, args: GetRecommendationsArgs) -> dict[str, Any]:
    stmt = select(Recommendation).where(Recommendation.business_id == business_id)
    if args.status:
        stmt = stmt.where(Recommendation.status == args.status)
    if args.priority:
        stmt = stmt.where(Recommendation.severity == args.priority)
    recs = db.scalars(stmt.order_by(Recommendation.priority_score.desc()).limit(args.limit)).all()
    return {
        "count": len(recs),
        "items": [
            {
                "id": r.id,
                "title": r.title,
                "rec_type": r.rec_type,
                "severity": r.severity,
                "suggested_action": r.suggested_action,
                "estimated_impact": r.estimated_impact_json,
                "evidence": r.evidence_json,
            }
            for r in recs
        ],
    }


def _tool_get_market_context(db: Session, business_id: str, args: GetMarketContextArgs) -> dict[str, Any]:
    business = db.get(Business, business_id)
    sector = args.sector or (business.sector if business else "retail")
    region = args.region or (business.region if business else "Kerala")
    stmt = select(MarketContext).where(
        (MarketContext.business_id == business_id) | (MarketContext.business_id.is_(None))
    )
    rows = db.scalars(stmt.order_by(MarketContext.published_at.desc()).limit(5)).all()
    return {
        "sector": sector,
        "region": region,
        "is_live": False,
        "note": "Curated/cached context only; possible relevance, not causal attribution.",
        "items": [
            {
                "title": r.title,
                "summary": r.summary,
                "publisher": r.publisher,
                "published_at": r.published_at.isoformat(),
                "source_url": r.source_url,
            }
            for r in rows
        ],
    }


def _tool_get_market_basket_insights(db: Session, business_id: str, args: GetMarketBasketInsightsArgs) -> dict[str, Any]:
    s_date = args.start_date
    e_date = args.end_date
    event_name: Optional[str] = None
    pattern_source = "general_pattern"
    if args.event_id:
        ev = db.scalars(
            select(BusinessEvent).where(BusinessEvent.business_id == business_id, BusinessEvent.id == args.event_id)
        ).first()
        if ev is not None:
            event_name = ev.name
            s_date = s_date or ev.start_date
            e_date = e_date or ev.end_date
            pattern_source = "festival_specific"

    res = get_market_basket_insights(
        db,
        business_id,
        start_date=s_date,
        end_date=e_date,
        min_support=args.min_support,
        min_confidence=args.min_confidence,
        min_lift=args.min_lift,
        product_id=args.product_id,
        category_id=args.category_id,
        limit=args.limit,
    )
    if args.event_id and res["data_status"] != "ok":
        pattern_source = "general_pattern_fallback"
        res = get_market_basket_insights(
            db,
            business_id,
            min_support=args.min_support,
            min_confidence=args.min_confidence,
            min_lift=args.min_lift,
            product_id=args.product_id,
            category_id=args.category_id,
            limit=args.limit,
        )
    return {
        **res,
        "event_name": event_name,
        "pattern_source": pattern_source,
    }


TOOL_REGISTRY: dict[str, tuple[Type[StrictToolArgs], Callable[[Session, str, Any], dict[str, Any]]]] = {
    "get_sales_summary": (GetSalesSummaryArgs, _tool_get_sales_summary),
    "get_product_performance": (GetProductPerformanceArgs, _tool_get_product_performance),
    "get_inventory_risks": (GetInventoryRisksArgs, _tool_get_inventory_risks),
    "get_customer_metrics": (GetCustomerMetricsArgs, _tool_get_customer_metrics),
    "get_credit_ageing": (GetCreditAgeingArgs, _tool_get_credit_ageing),
    "get_demand_forecast": (GetDemandForecastArgs, _tool_get_demand_forecast),
    "run_scenario": (RunScenarioToolArgs, _tool_run_scenario),
    "get_recommendations": (GetRecommendationsArgs, _tool_get_recommendations),
    "get_market_context": (GetMarketContextArgs, _tool_get_market_context),
    "get_market_basket_insights": (GetMarketBasketInsightsArgs, _tool_get_market_basket_insights),
}


def execute_tool(
    db: Session,
    *,
    business_id: str,
    tool_name: str,
    raw_args: dict[str, Any],
) -> dict[str, Any]:
    """Validate tool name against strict allowlist and validate args with Pydantic before execution."""
    if tool_name not in TOOL_REGISTRY:
        raise ValueError(f"Tool '{tool_name}' is not in the approved allowlist.")
    schema_cls, fn = TOOL_REGISTRY[tool_name]
    validated = schema_cls.model_validate(raw_args)
    return fn(db, business_id, validated)
