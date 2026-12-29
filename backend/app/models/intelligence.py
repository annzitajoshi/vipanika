from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Optional

from sqlalchemy import (
    Date,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.money import utc_now
from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.db.types import ExactDecimal, UTCDateTime


class BusinessEvent(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "business_events"
    __table_args__ = (
        UniqueConstraint("business_id", "external_id", name="uq_event_business_external_id"),
        Index("ix_events_business_dates", "business_id", "start_date", "end_date"),
    )

    business_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True
    )
    external_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    event_type: Mapped[str] = mapped_column(
        String(40), nullable=False, default="festival"
    )  # festival | local_event | promotion | closure
    region: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    target_category: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    expected_uplift: Mapped[Decimal] = mapped_column(ExactDecimal(8, 4), nullable=False, default=Decimal("0.0000"))
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)


class ForecastRun(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "forecast_runs"
    __table_args__ = (
        Index("ix_forecast_runs_business_scope", "business_id", "product_id", "category_id", "generated_at"),
    )

    business_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True
    )
    scope_type: Mapped[str] = mapped_column(String(20), nullable=False, default="product")  # product | category | business
    product_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("products.id", ondelete="CASCADE"), nullable=True
    )
    category_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("categories.id", ondelete="CASCADE"), nullable=True
    )
    horizon_days: Mapped[int] = mapped_column(Integer, nullable=False, default=14)
    granularity: Mapped[str] = mapped_column(String(16), nullable=False, default="daily")  # daily | weekly
    model_name: Mapped[str] = mapped_column(String(80), nullable=False)
    model_version: Mapped[str] = mapped_column(String(40), nullable=False, default="1.0.0")
    baseline_model_name: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    confidence_label: Mapped[str] = mapped_column(String(24), nullable=False, default="low")  # low | medium | high
    training_days: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    training_window_start: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    training_window_end: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    metrics_json: Mapped[Optional[Any]] = mapped_column(JSON, nullable=True)
    generated_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now, nullable=False)

    points: Mapped[list["ForecastPoint"]] = relationship(
        back_populates="forecast_run", cascade="all, delete-orphan"
    )


class ForecastPoint(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "forecast_points"
    __table_args__ = (
        Index("ix_forecast_points_run_date", "forecast_run_id", "target_date"),
    )

    forecast_run_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("forecast_runs.id", ondelete="CASCADE"), nullable=False
    )
    target_date: Mapped[date] = mapped_column(Date, nullable=False)
    predicted_qty: Mapped[Decimal] = mapped_column(ExactDecimal(14, 3), nullable=False)
    lower_qty: Mapped[Decimal] = mapped_column(ExactDecimal(14, 3), nullable=False)
    upper_qty: Mapped[Decimal] = mapped_column(ExactDecimal(14, 3), nullable=False)
    event_uplift_applied: Mapped[Decimal] = mapped_column(ExactDecimal(8, 4), nullable=False, default=Decimal("0.0000"))

    forecast_run: Mapped["ForecastRun"] = relationship(back_populates="points")


class Recommendation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "recommendations"
    __table_args__ = (
        Index("ix_recs_business_status", "business_id", "status", "severity"),
    )

    business_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True
    )
    dedup_key: Mapped[Optional[str]] = mapped_column(String(160), nullable=True, index=True)
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    rec_type: Mapped[str] = mapped_column(String(60), nullable=False)  # reorder|pause_replenishment|expiry_markdown|declining_sales|credit_reminder|festival_prep|margin_erosion
    category: Mapped[str] = mapped_column(String(60), nullable=False, default="inventory")
    severity: Mapped[str] = mapped_column(String(24), nullable=False, default="medium")  # low|medium|high|critical
    priority_score: Mapped[int] = mapped_column(Integer, nullable=False, default=50)
    confidence: Mapped[str] = mapped_column(String(24), nullable=False, default="medium")
    suggested_action: Mapped[str] = mapped_column(Text, nullable=False)
    estimated_impact_json: Mapped[Optional[Any]] = mapped_column(JSON, nullable=True)
    evidence_json: Mapped[Optional[Any]] = mapped_column(JSON, nullable=True)
    assumptions_json: Mapped[Optional[Any]] = mapped_column(JSON, nullable=True)
    valid_until: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="new")  # new|accepted|dismissed|completed
    generated_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now, nullable=False)


class Scenario(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "scenarios"
    __table_args__ = (
        Index("ix_scenarios_business_created", "business_id", "created_at"),
    )

    business_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    scenario_type: Mapped[str] = mapped_column(String(40), nullable=False)
    assumptions_json: Mapped[Any] = mapped_column(JSON, nullable=False)
    results_json: Mapped[Any] = mapped_column(JSON, nullable=False)
    created_by: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)


class Alert(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "alerts"
    __table_args__ = (
        Index("ix_alerts_business_status", "business_id", "status"),
    )

    business_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True
    )
    dedup_key: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    alert_type: Mapped[str] = mapped_column(String(60), nullable=False)
    severity: Mapped[str] = mapped_column(String(24), nullable=False, default="medium")
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="open"
    )  # open | acknowledged | snoozed | dismissed | resolved
    snoozed_until: Mapped[Optional[datetime]] = mapped_column(UTCDateTime(), nullable=True)
    evidence_json: Mapped[Optional[Any]] = mapped_column(JSON, nullable=True)
    resolved_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime(), nullable=True)


class WeeklyReport(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "weekly_reports"
    __table_args__ = (
        UniqueConstraint("business_id", "week_start", name="uq_weekly_report_business_week"),
    )

    business_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True
    )
    week_start: Mapped[date] = mapped_column(Date, nullable=False)
    week_end: Mapped[date] = mapped_column(Date, nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), nullable=False, default="Asia/Kolkata")
    summary_json: Mapped[Any] = mapped_column(JSON, nullable=False)
    generated_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now, nullable=False)


class MarketContext(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "market_context"
    __table_args__ = (
        Index("ix_market_context_sector_region", "sector", "region"),
    )

    business_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=True, index=True
    )
    sector: Mapped[str] = mapped_column(String(100), nullable=False, default="retail")
    region: Mapped[str] = mapped_column(String(100), nullable=False, default="Kerala")
    indicator_type: Mapped[str] = mapped_column(String(60), nullable=False, default="seasonal_note")
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    publisher: Mapped[str] = mapped_column(String(160), nullable=False, default="Curated Demo Feed")
    source_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    published_at: Mapped[date] = mapped_column(Date, nullable=False)
    retrieved_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now, nullable=False)
    relevance_note: Mapped[str] = mapped_column(String(300), nullable=False, default="Possible relevance only; not a causal claim.")
    is_live: Mapped[bool] = mapped_column(default=False, nullable=False)
