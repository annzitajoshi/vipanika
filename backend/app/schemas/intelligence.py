from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field

from app.schemas.common import Money, ORMModel, Qty, Rate


# ---------- Analytics ----------
class PeriodMetric(BaseModel):
    current: str
    previous: str
    delta_abs: str
    delta_pct: Optional[str] = None


class AnalyticsOverviewResponse(BaseModel):
    start_date: date
    end_date: date
    previous_start_date: date
    previous_end_date: date
    currency: str
    revenue: PeriodMetric
    orders: PeriodMetric
    average_order_value: PeriodMetric
    cogs: PeriodMetric
    gross_profit: PeriodMetric
    gross_margin_pct: PeriodMetric
    expenses: PeriodMetric
    estimated_operating_profit: PeriodMetric
    receivables_outstanding: Money
    overdue_receivables: Money
    stock_value: Money
    low_stock_count: int
    non_moving_count: int
    near_expiry_count: int
    sales_trend: list[dict[str, Any]]
    weekday_heatmap: list[dict[str, Any]]
    category_contribution: list[dict[str, Any]]
    top_products: list[dict[str, Any]]
    declining_products: list[dict[str, Any]]
    basket_pairs: list[dict[str, Any]]
    customer_intelligence: dict[str, Any]
    metric_definitions: dict[str, str]
    data_status: str = "ok"


# ---------- Forecasting ----------
class ForecastRunRequest(BaseModel):
    scope_type: Literal["product", "category", "business"] = "product"
    product_id: Optional[str] = None
    category_id: Optional[str] = None
    horizon_days: int = Field(default=14, ge=7, le=90)
    granularity: Literal["daily", "weekly"] = "daily"
    model_preference: Optional[
        Literal["auto", "naive", "seasonal_naive", "moving_average", "ewma", "ets", "regression", "croston"]
    ] = "auto"


class ForecastPointResponse(ORMModel):
    target_date: date
    predicted_qty: Qty
    lower_qty: Qty
    upper_qty: Qty
    event_uplift_applied: Rate


class ForecastRunResponse(ORMModel):
    id: str
    business_id: str
    scope_type: str
    product_id: Optional[str] = None
    category_id: Optional[str] = None
    horizon_days: int
    granularity: str
    model_name: str
    model_version: str
    baseline_model_name: Optional[str] = None
    confidence_label: str
    training_days: int
    training_window_start: Optional[date] = None
    training_window_end: Optional[date] = None
    metrics_json: Optional[dict[str, Any]] = None
    generated_at: datetime
    points: list[ForecastPointResponse] = Field(default_factory=list)


# ---------- Recommendations ----------
class RecommendationResponse(ORMModel):
    id: str
    business_id: str
    title: str
    rec_type: str
    category: str
    severity: str
    priority_score: int
    confidence: str
    suggested_action: str
    estimated_impact_json: Optional[dict[str, Any]] = None
    evidence_json: Optional[dict[str, Any]] = None
    assumptions_json: Optional[dict[str, Any]] = None
    valid_until: Optional[date] = None
    status: str
    generated_at: datetime


class RecommendationStatusUpdate(BaseModel):
    status: Literal["new", "accepted", "dismissed", "completed"]


# ---------- What-If Simulator ----------
class ScenarioRunRequest(BaseModel):
    name: str = Field(default="Unnamed Scenario", min_length=1, max_length=200)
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
    category_id: Optional[str] = None
    event_id: Optional[str] = None
    inputs: dict[str, Any]
    save: bool = True


class ScenarioResponse(ORMModel):
    id: Optional[str] = None
    business_id: str
    name: str
    scenario_type: str
    assumptions_json: dict[str, Any]
    results_json: dict[str, Any]
    created_at: Optional[datetime] = None


# ---------- Credit ----------
class CreditPaymentRequest(BaseModel):
    customer_id: str
    sale_id: Optional[str] = None
    amount: Decimal = Field(gt=Decimal("0"))
    payment_mode: Literal["cash", "upi", "card", "bank_transfer"] = "cash"
    occurred_at: Optional[datetime] = None
    notes: Optional[str] = None


class CreditEntryResponse(ORMModel):
    id: str
    business_id: str
    customer_id: str
    sale_id: Optional[str] = None
    entry_type: str
    amount: Money
    payment_mode: Optional[str] = None
    due_date: Optional[date] = None
    occurred_at: datetime
    status: str
    last_reminded_at: Optional[datetime] = None
    reminder_status: Optional[str] = None
    notes: Optional[str] = None


class CreditReminderDraftRequest(BaseModel):
    customer_id: str
    tone: Literal["polite", "gentle", "firm"] = "polite"
    language: Literal["en", "ml"] = "en"
    mark_drafted: bool = True


# ---------- Expenses ----------
class ExpenseCreate(BaseModel):
    category: str = Field(min_length=1, max_length=100)
    amount: Decimal = Field(gt=Decimal("0"))
    occurred_at: Optional[datetime] = None
    note: Optional[str] = None


class ExpenseResponse(ORMModel):
    id: str
    business_id: str
    category: str
    amount: Money
    occurred_at: datetime
    note: Optional[str] = None


# ---------- Business Events / Festivals ----------
class BusinessEventCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    event_type: Literal["festival", "local_event", "promotion", "closure"] = "festival"
    region: Optional[str] = None
    target_category: Optional[str] = None
    start_date: date
    end_date: date
    expected_uplift: Decimal = Field(default=Decimal("0.0000"), ge=Decimal("-1.0"), le=Decimal("10.0"))
    notes: Optional[str] = None


class BusinessEventUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=200)
    event_type: Optional[Literal["festival", "local_event", "promotion", "closure"]] = None
    region: Optional[str] = None
    target_category: Optional[str] = None
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    expected_uplift: Optional[Decimal] = Field(default=None, ge=Decimal("-1.0"), le=Decimal("10.0"))
    notes: Optional[str] = None


class BusinessEventResponse(ORMModel):
    id: str
    business_id: str
    external_id: Optional[str] = None
    name: str
    event_type: str
    region: Optional[str] = None
    target_category: Optional[str] = None
    start_date: date
    end_date: date
    expected_uplift: Rate
    notes: Optional[str] = None


# ---------- Alerts & Weekly Reports ----------
class AlertResponse(ORMModel):
    id: str
    business_id: str
    dedup_key: str
    alert_type: str
    severity: str
    title: str
    message: str
    status: str
    snoozed_until: Optional[datetime] = None
    evidence_json: Optional[dict[str, Any]] = None
    resolved_at: Optional[datetime] = None
    created_at: datetime


class AlertUpdateRequest(BaseModel):
    status: Literal["open", "acknowledged", "snoozed", "dismissed", "resolved"]
    snoozed_until: Optional[datetime] = None


class WeeklyReportResponse(ORMModel):
    id: str
    business_id: str
    week_start: date
    week_end: date
    timezone: str
    summary_json: dict[str, Any]
    generated_at: datetime


# ---------- Market Context ----------
class MarketContextResponse(ORMModel):
    id: str
    sector: str
    region: str
    indicator_type: str
    title: str
    summary: str
    publisher: str
    source_url: Optional[str] = None
    published_at: date
    retrieved_at: datetime
    relevance_note: str
    is_live: bool


# ---------- AI Copilot ----------
class CopilotChatRequest(BaseModel):
    question: str = Field(min_length=2, max_length=1000)
    as_of_date: Optional[date] = None


class CopilotToolCallTrace(BaseModel):
    tool_name: str
    arguments: dict[str, Any]
    status: str
    summary: str


class CopilotChatResponse(BaseModel):
    answer: str
    period_cited: Optional[str] = None
    data_sources: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    metric_definitions: dict[str, str] = Field(default_factory=dict)
    dashboard_links: list[str] = Field(default_factory=list)
    tool_calls: list[CopilotToolCallTrace] = Field(default_factory=list)
    suggested_next_step: Optional[str] = None
    engine_mode: str = "deterministic_tool_router"
    refused: bool = False
