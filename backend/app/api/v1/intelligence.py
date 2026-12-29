from __future__ import annotations

from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import PlainTextResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.orchestrator import run_copilot_turn
from app.core.deps import AuthContext, get_current_auth
from app.core.exceptions import NotFoundError, ValidationAppError
from app.core.money import to_rate, utc_now
from app.db.session import get_db
from app.models.finance import CreditEntry
from app.models.intelligence import (
    Alert,
    BusinessEvent,
    ForecastRun,
    MarketContext,
    Recommendation,
    Scenario,
    WeeklyReport,
)
from app.repositories.base import get_scoped_or_none
from app.schemas.intelligence import (
    AlertResponse,
    AlertUpdateRequest,
    AnalyticsOverviewResponse,
    BusinessEventCreate,
    BusinessEventResponse,
    BusinessEventUpdate,
    CopilotChatRequest,
    CopilotChatResponse,
    CreditEntryResponse,
    CreditPaymentRequest,
    CreditReminderDraftRequest,
    ForecastRunRequest,
    ForecastRunResponse,
    MarketContextResponse,
    RecommendationResponse,
    RecommendationStatusUpdate,
    ScenarioResponse,
    ScenarioRunRequest,
    WeeklyReportResponse,
)
from app.services.analytics import get_analytics_overview, get_product_analytics
from app.services.credit import draft_credit_reminder, get_credit_ageing, record_credit_payment
from app.services.festivals import get_event_plan
from app.services.forecasting import run_demand_forecast
from app.services.market_basket import get_market_basket_insights
from app.services.recommendations import generate_recommendations
from app.services.reports import export_weekly_report_csv, generate_weekly_report
from app.services.simulation import run_scenario


router = APIRouter(tags=["Analytics, Forecasting, Simulator, Credit, Festivals & Copilot"])


# ---------- Analytics ----------
@router.get("/analytics/overview", response_model=AnalyticsOverviewResponse)
def analytics_overview(
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> AnalyticsOverviewResponse:
    data = get_analytics_overview(db, auth.business_id, start_date=start_date, end_date=end_date)
    return AnalyticsOverviewResponse.model_validate(data)


@router.get("/analytics/products")
def analytics_products(
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    category_id: Optional[str] = None,
    sort_by: str = Query(default="revenue", pattern="^(revenue|gross_profit|units|margin)$"),
    limit: int = Query(default=20, ge=1, le=100),
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> dict:
    return get_product_analytics(
        db,
        auth.business_id,
        start_date=start_date,
        end_date=end_date,
        category_id=category_id,
        sort_by=sort_by,
        limit=limit,
    )


@router.get("/analytics/market-basket")
def analytics_market_basket(
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    min_support: float = Query(default=0.015, ge=0.001, le=1.0),
    min_confidence: float = Query(default=0.20, ge=0.01, le=1.0),
    min_lift: float = Query(default=1.05, ge=0.1, le=50.0),
    product_id: Optional[str] = None,
    category_id: Optional[str] = None,
    limit: int = Query(default=25, ge=1, le=100),
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> dict:
    return get_market_basket_insights(
        db,
        auth.business_id,
        start_date=start_date,
        end_date=end_date,
        min_support=min_support,
        min_confidence=min_confidence,
        min_lift=min_lift,
        product_id=product_id,
        category_id=category_id,
        limit=limit,
    )


# ---------- Forecasting ----------
@router.post("/forecasts/run", response_model=ForecastRunResponse, status_code=status.HTTP_201_CREATED)
def post_run_forecast(
    payload: ForecastRunRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> ForecastRunResponse:
    run = run_demand_forecast(
        db,
        business_id=auth.business_id,
        scope_type=payload.scope_type,
        product_id=payload.product_id,
        category_id=payload.category_id,
        horizon_days=payload.horizon_days,
        granularity=payload.granularity,
        model_preference=payload.model_preference,
    )
    db.commit()
    db.refresh(run)
    return ForecastRunResponse.model_validate(run)


@router.get("/forecasts/latest", response_model=Optional[ForecastRunResponse])
def get_latest_forecast(
    scope_type: Optional[str] = None,
    product_id: Optional[str] = None,
    category_id: Optional[str] = None,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> Optional[ForecastRunResponse]:
    stmt = select(ForecastRun).where(ForecastRun.business_id == auth.business_id)
    if scope_type:
        stmt = stmt.where(ForecastRun.scope_type == scope_type)
    if product_id:
        stmt = stmt.where(ForecastRun.product_id == product_id)
    if category_id:
        stmt = stmt.where(ForecastRun.category_id == category_id)
    run = db.scalars(stmt.order_by(ForecastRun.generated_at.desc())).first()
    if run is None:
        return None
    return ForecastRunResponse.model_validate(run)


# ---------- Recommendations ----------
@router.get("/recommendations", response_model=list[RecommendationResponse])
def list_recommendations(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    severity: Optional[str] = None,
    refresh: bool = False,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> list[RecommendationResponse]:
    if refresh:
        generate_recommendations(db, auth.business_id)
        db.commit()
    stmt = select(Recommendation).where(Recommendation.business_id == auth.business_id)
    if status_filter:
        stmt = stmt.where(Recommendation.status == status_filter)
    if severity:
        stmt = stmt.where(Recommendation.severity == severity)
    rows = db.scalars(stmt.order_by(Recommendation.priority_score.desc(), Recommendation.generated_at.desc())).all()
    return [RecommendationResponse.model_validate(r) for r in rows]


@router.post("/recommendations/refresh", response_model=list[RecommendationResponse])
def refresh_recommendations(
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> list[RecommendationResponse]:
    generate_recommendations(db, auth.business_id)
    db.commit()
    rows = db.scalars(
        select(Recommendation)
        .where(Recommendation.business_id == auth.business_id)
        .order_by(Recommendation.priority_score.desc())
    ).all()
    return [RecommendationResponse.model_validate(r) for r in rows]


@router.patch("/recommendations/{rec_id}", response_model=RecommendationResponse)
def update_recommendation_status(
    rec_id: str,
    payload: RecommendationStatusUpdate,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> RecommendationResponse:
    rec = get_scoped_or_none(db, Recommendation, business_id=auth.business_id, entity_id=rec_id)
    if rec is None:
        raise NotFoundError(f"Recommendation '{rec_id}' not found.")
    rec.status = payload.status
    db.commit()
    db.refresh(rec)
    return RecommendationResponse.model_validate(rec)


# ---------- What-If Simulator ----------
@router.post("/scenarios", response_model=ScenarioResponse, status_code=status.HTTP_201_CREATED)
def post_run_scenario(
    payload: ScenarioRunRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> ScenarioResponse:
    res = run_scenario(
        db,
        business_id=auth.business_id,
        name=payload.name,
        scenario_type=payload.scenario_type,
        inputs=payload.inputs,
        product_id=payload.product_id,
        event_id=payload.event_id,
        save=payload.save,
        actor_user_id=auth.user_id,
    )
    if payload.save:
        db.commit()
    return ScenarioResponse.model_validate(res)


@router.get("/scenarios", response_model=list[ScenarioResponse])
def list_scenarios(
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> list[ScenarioResponse]:
    rows = db.scalars(
        select(Scenario)
        .where(Scenario.business_id == auth.business_id)
        .order_by(Scenario.created_at.desc())
    ).all()
    return [ScenarioResponse.model_validate(s) for s in rows]


# ---------- Credit Book ----------
@router.get("/credit/ageing")
def credit_ageing(
    as_of_date: Optional[date] = None,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> dict:
    return get_credit_ageing(db, auth.business_id, as_of_date=as_of_date)


@router.post("/credit/payments", response_model=CreditEntryResponse, status_code=status.HTTP_201_CREATED)
def post_credit_payment(
    payload: CreditPaymentRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> CreditEntryResponse:
    entry = record_credit_payment(
        db,
        business_id=auth.business_id,
        customer_id=payload.customer_id,
        amount=payload.amount,
        payment_mode=payload.payment_mode,
        sale_id=payload.sale_id,
        occurred_at=payload.occurred_at,
        notes=payload.notes,
        actor_user_id=auth.user_id,
    )
    db.commit()
    db.refresh(entry)
    return CreditEntryResponse.model_validate(entry)


@router.get("/credit/ledger/{customer_id}", response_model=list[CreditEntryResponse])
def customer_credit_ledger(
    customer_id: str,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> list[CreditEntryResponse]:
    rows = db.scalars(
        select(CreditEntry)
        .where(CreditEntry.business_id == auth.business_id, CreditEntry.customer_id == customer_id)
        .order_by(CreditEntry.occurred_at.desc())
    ).all()
    return [CreditEntryResponse.model_validate(r) for r in rows]


@router.post("/credit/reminders/draft")
def post_draft_reminder(
    payload: CreditReminderDraftRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> dict:
    res = draft_credit_reminder(
        db,
        business_id=auth.business_id,
        customer_id=payload.customer_id,
        tone=payload.tone,
        language=payload.language,
        mark_drafted=payload.mark_drafted,
    )
    db.commit()
    return res


# ---------- Events / Festival Planner ----------
@router.get("/events", response_model=list[BusinessEventResponse])
def list_events(
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> list[BusinessEventResponse]:
    rows = db.scalars(
        select(BusinessEvent)
        .where(BusinessEvent.business_id == auth.business_id)
        .order_by(BusinessEvent.start_date.asc())
    ).all()
    return [BusinessEventResponse.model_validate(e) for e in rows]


@router.post("/events", response_model=BusinessEventResponse, status_code=status.HTTP_201_CREATED)
def create_event(
    payload: BusinessEventCreate,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> BusinessEventResponse:
    if payload.end_date < payload.start_date:
        raise ValidationAppError("end_date cannot be before start_date.")
    ev = BusinessEvent(
        business_id=auth.business_id,
        name=payload.name,
        event_type=payload.event_type,
        region=payload.region or auth.business.region,
        target_category=payload.target_category,
        start_date=payload.start_date,
        end_date=payload.end_date,
        expected_uplift=to_rate(payload.expected_uplift),
        notes=payload.notes,
    )
    db.add(ev)
    db.commit()
    db.refresh(ev)
    return BusinessEventResponse.model_validate(ev)


@router.patch("/events/{event_id}", response_model=BusinessEventResponse)
def update_event(
    event_id: str,
    payload: BusinessEventUpdate,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> BusinessEventResponse:
    ev = get_scoped_or_none(db, BusinessEvent, business_id=auth.business_id, entity_id=event_id)
    if ev is None:
        raise NotFoundError(f"Event '{event_id}' not found.")
    for k, v in payload.model_dump(exclude_unset=True).items():
        if k == "expected_uplift" and v is not None:
            v = to_rate(v)
        setattr(ev, k, v)
    if ev.end_date < ev.start_date:
        raise ValidationAppError("end_date cannot be before start_date.")
    db.commit()
    db.refresh(ev)
    return BusinessEventResponse.model_validate(ev)


@router.delete("/events/{event_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_event(
    event_id: str,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> None:
    ev = get_scoped_or_none(db, BusinessEvent, business_id=auth.business_id, entity_id=event_id)
    if ev is None:
        raise NotFoundError(f"Event '{event_id}' not found.")
    db.delete(ev)
    db.commit()


@router.get("/events/{event_id}/plan")
def event_replenishment_plan(
    event_id: str,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> dict:
    return get_event_plan(db, business_id=auth.business_id, event_id=event_id)


# ---------- Alerts & Weekly Reports ----------
@router.get("/alerts", response_model=list[AlertResponse])
def list_alerts(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> list[AlertResponse]:
    stmt = select(Alert).where(Alert.business_id == auth.business_id)
    if status_filter:
        stmt = stmt.where(Alert.status == status_filter)
    rows = db.scalars(stmt.order_by(Alert.created_at.desc())).all()
    return [AlertResponse.model_validate(a) for a in rows]


@router.patch("/alerts/{alert_id}", response_model=AlertResponse)
def update_alert(
    alert_id: str,
    payload: AlertUpdateRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> AlertResponse:
    alert = get_scoped_or_none(db, Alert, business_id=auth.business_id, entity_id=alert_id)
    if alert is None:
        raise NotFoundError(f"Alert '{alert_id}' not found.")
    alert.status = payload.status
    alert.snoozed_until = payload.snoozed_until
    if payload.status == "resolved":
        alert.resolved_at = utc_now()
    db.commit()
    db.refresh(alert)
    return AlertResponse.model_validate(alert)


@router.get("/reports/weekly", response_model=WeeklyReportResponse)
def get_or_generate_weekly_report(
    week_start: Optional[date] = None,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> WeeklyReportResponse:
    report = generate_weekly_report(db, business_id=auth.business_id, week_start=week_start)
    db.commit()
    db.refresh(report)
    return WeeklyReportResponse.model_validate(report)


@router.get("/reports/weekly/{report_id}/export")
def export_weekly_report(
    report_id: str,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> PlainTextResponse:
    report = get_scoped_or_none(db, WeeklyReport, business_id=auth.business_id, entity_id=report_id)
    if report is None:
        raise NotFoundError(f"Weekly report '{report_id}' not found.")
    csv_text = export_weekly_report_csv(report)
    return PlainTextResponse(
        content=csv_text,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="weekly_report_{report.week_start}.csv"'},
    )


# ---------- Market Pulse (P2 Curated Context) ----------
@router.get("/market/context", response_model=list[MarketContextResponse])
def list_market_context(
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> list[MarketContextResponse]:
    rows = db.scalars(
        select(MarketContext)
        .where(
            (MarketContext.business_id == auth.business_id) | (MarketContext.business_id.is_(None))
        )
        .order_by(MarketContext.published_at.desc())
    ).all()
    return [MarketContextResponse.model_validate(r) for r in rows]


# ---------- AI Business Copilot ----------
@router.post("/copilot/chat", response_model=CopilotChatResponse)
def copilot_chat(
    payload: CopilotChatRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> CopilotChatResponse:
    res = run_copilot_turn(
        db,
        business_id=auth.business_id,
        question=payload.question,
        as_of_date=payload.as_of_date,
    )
    db.commit()
    return CopilotChatResponse.model_validate(res)
