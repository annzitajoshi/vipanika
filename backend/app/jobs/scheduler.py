from __future__ import annotations

from apscheduler.schedulers.background import BackgroundScheduler
from sqlalchemy import select

from app.core.logging import get_logger
from app.db.session import SessionLocal
from app.models.core import Business
from app.services.recommendations import generate_recommendations
from app.services.reports import generate_weekly_report


logger = get_logger("scheduler")
_scheduler: BackgroundScheduler | None = None


def refresh_all_recommendations() -> None:
    db = SessionLocal()
    try:
        businesses = db.scalars(select(Business).where(Business.active.is_(True))).all()
        for biz in businesses:
            generate_recommendations(db, biz.id)
        db.commit()
    except Exception:
        db.rollback()
        logger.exception("Failed scheduled recommendation refresh")
    finally:
        db.close()


def generate_all_weekly_reports() -> None:
    db = SessionLocal()
    try:
        businesses = db.scalars(select(Business).where(Business.active.is_(True))).all()
        for biz in businesses:
            generate_weekly_report(db, business_id=biz.id)
        db.commit()
    except Exception:
        db.rollback()
        logger.exception("Failed scheduled weekly report generation")
    finally:
        db.close()


def start_scheduler() -> None:
    global _scheduler
    if _scheduler is not None:
        return
    _scheduler = BackgroundScheduler()
    _scheduler.add_job(refresh_all_recommendations, "interval", hours=6, id="refresh_recommendations")
    _scheduler.add_job(generate_all_weekly_reports, "cron", day_of_week="mon", hour=6, minute=0, id="weekly_reports")
    _scheduler.start()
    logger.info("Background scheduler started")


def stop_scheduler() -> None:
    global _scheduler
    if _scheduler is not None:
        _scheduler.shutdown(wait=False)
        _scheduler = None
        logger.info("Background scheduler stopped")
