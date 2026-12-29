from __future__ import annotations

import warnings
from datetime import date, timedelta
from decimal import Decimal
from typing import Any, Optional

import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError, ValidationAppError
from app.core.money import business_today, to_business_tz, to_qty, to_rate, utc_now
from app.models.catalog import Category, Product
from app.models.core import Business
from app.models.intelligence import BusinessEvent, ForecastPoint, ForecastRun
from app.models.transactions import Sale


MODEL_VERSION = "1.0.0"


def _compute_mae(actual: np.ndarray, pred: np.ndarray) -> float:
    return float(np.mean(np.abs(actual - pred))) if len(actual) > 0 else 0.0


def _compute_wape(actual: np.ndarray, pred: np.ndarray) -> Optional[float]:
    denom = float(np.sum(np.abs(actual)))
    if denom == 0.0:
        return None
    return float((np.sum(np.abs(actual - pred)) / denom) * 100.0)


def _forecast_naive(train: np.ndarray, horizon: int) -> np.ndarray:
    last = float(train[-1]) if len(train) > 0 else 0.0
    return np.full(horizon, max(0.0, last))


def _forecast_seasonal_naive(train: np.ndarray, horizon: int, period: int = 7) -> np.ndarray:
    if len(train) < period:
        return _forecast_naive(train, horizon)
    tail = train[-period:]
    preds = [float(tail[i % period]) for i in range(horizon)]
    return np.maximum(0.0, np.array(preds, dtype=float))


def _forecast_moving_average(train: np.ndarray, horizon: int, window: int = 7) -> np.ndarray:
    w = min(window, max(1, len(train)))
    avg = float(np.mean(train[-w:])) if len(train) > 0 else 0.0
    return np.full(horizon, max(0.0, avg))


def _forecast_ewma(train: np.ndarray, horizon: int, alpha: float = 0.3) -> np.ndarray:
    if len(train) == 0:
        return np.zeros(horizon)
    level = float(train[0])
    for val in train[1:]:
        level = alpha * float(val) + (1.0 - alpha) * level
    return np.full(horizon, max(0.0, level))


def _forecast_croston(train: np.ndarray, horizon: int, alpha: float = 0.2) -> np.ndarray:
    """Croston-style intermittent demand forecast (SBA-adjusted simple version)."""
    nz_idx = np.where(train > 0)[0]
    if len(nz_idx) == 0:
        return np.zeros(horizon)
    if len(nz_idx) == 1:
        rate = float(train[nz_idx[0]]) / max(1, len(train))
        return np.full(horizon, max(0.0, rate))
    z = float(train[nz_idx[0]])
    p = float(nz_idx[0] + 1)
    prev_idx = nz_idx[0]
    for idx in nz_idx[1:]:
        interval = float(idx - prev_idx)
        z = alpha * float(train[idx]) + (1.0 - alpha) * z
        p = alpha * interval + (1.0 - alpha) * p
        prev_idx = idx
    rate = (z / max(p, 1.0)) * (1.0 - alpha / 2.0)
    return np.full(horizon, max(0.0, rate))


def _forecast_ets(train: np.ndarray, horizon: int) -> Optional[np.ndarray]:
    if len(train) < 28:
        return None
    try:
        from statsmodels.tsa.holtwinters import ExponentialSmoothing

        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            model = ExponentialSmoothing(
                train,
                trend="add" if len(train) >= 42 else None,
                seasonal="add",
                seasonal_periods=7,
                initialization_method="estimated",
            ).fit(optimized=True)
            preds = np.asarray(model.forecast(horizon), dtype=float)
            if np.any(np.isnan(preds)) or np.any(np.isinf(preds)):
                return None
            return np.maximum(0.0, preds)
    except Exception:
        return None


def _build_calendar_features(dates: pd.DatetimeIndex, event_flags: np.ndarray) -> np.ndarray:
    dow = dates.day_of_week.to_numpy()
    month = dates.month.to_numpy()
    dow_onehot = np.eye(7)[dow]
    sin_m = np.sin(2 * np.pi * month / 12.0).reshape(-1, 1)
    cos_m = np.cos(2 * np.pi * month / 12.0).reshape(-1, 1)
    return np.hstack([dow_onehot, sin_m, cos_m, event_flags.reshape(-1, 1)])


def _forecast_regression(
    train_dates: pd.DatetimeIndex,
    train_vals: np.ndarray,
    train_events: np.ndarray,
    future_dates: pd.DatetimeIndex,
    future_events: np.ndarray,
) -> Optional[np.ndarray]:
    if len(train_vals) < 28:
        return None
    try:
        X_train = _build_calendar_features(train_dates, train_events)
        X_future = _build_calendar_features(future_dates, future_events)
        model = Ridge(alpha=1.0)
        model.fit(X_train, train_vals)
        preds = model.predict(X_future)
        if np.any(np.isnan(preds)) or np.any(np.isinf(preds)):
            return None
        return np.maximum(0.0, preds)
    except Exception:
        return None


def _load_daily_series(
    db: Session,
    business_id: str,
    *,
    scope_type: str,
    product_id: Optional[str],
    category_id: Optional[str],
    tz_name: str,
) -> tuple[pd.Series, Optional[str]]:
    category_name: Optional[str] = None
    allowed_product_ids: Optional[set[str]] = None
    if scope_type == "product":
        if not product_id:
            raise ValidationAppError("product_id is required for product-level forecast.")
        prod = db.scalars(
            select(Product).where(Product.business_id == business_id, Product.id == product_id)
        ).first()
        if prod is None:
            raise NotFoundError(f"Product '{product_id}' not found.")
        allowed_product_ids = {prod.id}
        if prod.category_id:
            cat = db.get(Category, prod.category_id)
            category_name = cat.name if cat else None
    elif scope_type == "category":
        if not category_id:
            raise ValidationAppError("category_id is required for category-level forecast.")
        cat = db.scalars(
            select(Category).where(Category.business_id == business_id, Category.id == category_id)
        ).first()
        if cat is None:
            raise NotFoundError(f"Category '{category_id}' not found.")
        category_name = cat.name
        prods = db.scalars(
            select(Product.id).where(Product.business_id == business_id, Product.category_id == category_id)
        ).all()
        allowed_product_ids = set(prods)

    sales = db.scalars(
        select(Sale).where(
            Sale.business_id == business_id,
            Sale.status.in_(["completed", "partially_returned"]),
        )
    ).all()

    daily: dict[date, float] = {}
    for s in sales:
        ld = to_business_tz(s.sold_at, tz_name).date()
        for item in s.items:
            if allowed_product_ids is not None and item.product_id not in allowed_product_ids:
                continue
            eff_qty = float(max(to_qty(item.quantity - item.returned_quantity), Decimal("0")))
            if eff_qty > 0:
                daily[ld] = daily.get(ld, 0.0) + eff_qty

    if not daily:
        return pd.Series(dtype=float), category_name

    min_d = min(daily.keys())
    max_d = max(daily.keys())
    full_idx = pd.date_range(min_d, max_d, freq="D")
    vals = [daily.get(d.date(), 0.0) for d in full_idx]
    return pd.Series(vals, index=full_idx, dtype=float), category_name


def _event_uplift_map(
    db: Session,
    business_id: str,
    target_dates: list[date],
    category_name: Optional[str],
) -> dict[date, Decimal]:
    if not target_dates:
        return {}
    min_d, max_d = min(target_dates), max(target_dates)
    events = db.scalars(
        select(BusinessEvent).where(
            BusinessEvent.business_id == business_id,
            BusinessEvent.end_date >= min_d,
            BusinessEvent.start_date <= max_d,
        )
    ).all()
    out: dict[date, Decimal] = {}
    for d in target_dates:
        uplift = Decimal("0.0000")
        for ev in events:
            if ev.start_date <= d <= ev.end_date:
                if ev.event_type == "closure":
                    uplift = Decimal("-1.0000")
                    break
                if (
                    not ev.target_category
                    or ev.target_category.lower() == "all"
                    or (category_name and ev.target_category.lower() == category_name.lower())
                ):
                    uplift += to_rate(ev.expected_uplift)
        if uplift != 0:
            out[d] = uplift
    return out


def run_demand_forecast(
    db: Session,
    *,
    business_id: str,
    scope_type: str = "product",
    product_id: Optional[str] = None,
    category_id: Optional[str] = None,
    horizon_days: int = 14,
    granularity: str = "daily",
    model_preference: Optional[str] = "auto",
) -> ForecastRun:
    business = db.get(Business, business_id)
    if business is None:
        raise NotFoundError("Business not found.")
    tz_name = business.timezone
    today = business_today(tz_name)

    series, category_name = _load_daily_series(
        db,
        business_id,
        scope_type=scope_type,
        product_id=product_id,
        category_id=category_id,
        tz_name=tz_name,
    )

    n_days = len(series)
    zero_share = float((series == 0).mean()) if n_days > 0 else 1.0
    train_start = series.index[0].date() if n_days > 0 else None
    train_end = series.index[-1].date() if n_days > 0 else None

    forecast_start = max(today, (train_end + timedelta(days=1)) if train_end else today)
    future_dates_idx = pd.date_range(forecast_start, periods=horizon_days, freq="D")
    future_date_list = [d.date() for d in future_dates_idx]

    hist_dates_list = [d.date() for d in series.index] if n_days > 0 else []
    hist_uplifts = _event_uplift_map(db, business_id, hist_dates_list, category_name)
    hist_event_flags = np.array([1.0 if d in hist_uplifts else 0.0 for d in hist_dates_list], dtype=float)
    future_uplifts = _event_uplift_map(db, business_id, future_date_list, category_name)
    future_event_flags = np.array([1.0 if d in future_uplifts else 0.0 for d in future_date_list], dtype=float)

    # Confidence & cold-start check (Section 6.4)
    if n_days == 0:
        confidence = "low"
        chosen_name = "no_history_zero_baseline"
        baseline_name = "no_history_zero_baseline"
        preds = np.zeros(horizon_days)
        residual_std = 0.0
        metrics_json: dict[str, Any] = {
            "warning": "No historical completed sales found. Forecast is zero baseline.",
            "mae": None,
            "wape": None,
            "zero_share": 1.0,
        }
    elif n_days < 28:
        confidence = "low"
        vals = series.to_numpy(dtype=float)
        baseline_name = "moving_average_7d" if n_days >= 7 else "naive"
        chosen_name = baseline_name
        preds = _forecast_moving_average(vals, horizon_days, window=min(7, n_days))
        residual_std = float(np.std(vals)) if len(vals) > 1 else max(0.5, float(vals[0]) * 0.3)
        metrics_json = {
            "warning": f"Only {n_days} days of history (<28). Using simple baseline with low confidence.",
            "mae": None,
            "wape": None,
            "zero_share": round(zero_share, 3),
        }
    else:
        vals = series.to_numpy(dtype=float)
        # Chronological train/test split (never random!)
        holdout = min(14, max(7, n_days // 5))
        train_vals = vals[:-holdout]
        test_vals = vals[-holdout:]
        train_dates_idx = series.index[:-holdout]
        test_dates_idx = series.index[-holdout:]
        train_ev = hist_event_flags[:-holdout]
        test_ev = hist_event_flags[-holdout:]

        candidates: dict[str, tuple[np.ndarray, np.ndarray]] = {}

        # Always compute baseline candidates
        candidates["seasonal_naive"] = (
            _forecast_seasonal_naive(train_vals, holdout),
            _forecast_seasonal_naive(vals, horizon_days),
        )
        candidates["moving_average"] = (
            _forecast_moving_average(train_vals, holdout, window=7),
            _forecast_moving_average(vals, horizon_days, window=7),
        )
        candidates["ewma"] = (
            _forecast_ewma(train_vals, holdout),
            _forecast_ewma(vals, horizon_days),
        )
        candidates["naive"] = (
            _forecast_naive(train_vals, holdout),
            _forecast_naive(vals, horizon_days),
        )
        if zero_share >= 0.35:
            candidates["croston"] = (
                _forecast_croston(train_vals, holdout),
                _forecast_croston(vals, horizon_days),
            )

        ets_test = _forecast_ets(train_vals, holdout)
        ets_fut = _forecast_ets(vals, horizon_days)
        if ets_test is not None and ets_fut is not None:
            candidates["ets"] = (ets_test, ets_fut)

        reg_test = _forecast_regression(train_dates_idx, train_vals, train_ev, test_dates_idx, test_ev)
        reg_fut = _forecast_regression(series.index, vals, hist_event_flags, future_dates_idx, future_event_flags)
        if reg_test is not None and reg_fut is not None:
            candidates["regression"] = (reg_test, reg_fut)

        # Evaluate all candidates chronologically
        scores: dict[str, dict[str, Any]] = {}
        for name, (test_pred, _) in candidates.items():
            mae = _compute_mae(test_vals, test_pred)
            wape = _compute_wape(test_vals, test_pred)
            scores[name] = {
                "mae": round(mae, 3),
                "wape": round(wape, 2) if wape is not None else None,
            }

        # Pick best simple baseline first
        baseline_pool = [k for k in ["seasonal_naive", "moving_average", "ewma", "naive"] if k in scores]
        baseline_name = min(baseline_pool, key=lambda k: scores[k]["mae"])
        baseline_mae = scores[baseline_name]["mae"]

        if model_preference and model_preference != "auto" and model_preference in candidates:
            chosen_name = model_preference
        else:
            # Show advanced model ONLY if it beats the baseline on holdout MAE (Section 6.4)
            chosen_name = baseline_name
            best_mae = baseline_mae
            for name in scores:
                if name in {"ets", "regression", "croston"}:
                    if scores[name]["mae"] < best_mae * 0.99:
                        chosen_name = name
                        best_mae = scores[name]["mae"]

        test_pred_chosen, preds = candidates[chosen_name]
        residuals = test_vals - test_pred_chosen
        residual_std = float(np.std(residuals)) if len(residuals) > 1 else max(0.5, scores[chosen_name]["mae"])
        if residual_std == 0:
            residual_std = max(0.25, float(np.mean(vals)) * 0.1)

        chosen_wape = scores[chosen_name]["wape"]
        if n_days >= 90 and chosen_wape is not None and chosen_wape <= 30.0:
            confidence = "high"
        elif n_days >= 42 and (chosen_wape is None or chosen_wape <= 55.0):
            confidence = "medium"
        else:
            confidence = "low"

        metrics_json = {
            "mae": scores[chosen_name]["mae"],
            "wape": chosen_wape,
            "baseline_model": baseline_name,
            "baseline_mae": baseline_mae,
            "baseline_wape": scores[baseline_name]["wape"],
            "beat_baseline": scores[chosen_name]["mae"] < baseline_mae,
            "holdout_days": holdout,
            "zero_share": round(zero_share, 3),
            "candidates": scores,
        }

    # Build forecast points with uncertainty bounds (approx 80% PI = ±1.28 * sigma) & event uplift
    points: list[ForecastPoint] = []
    if granularity == "weekly":
        # Aggregate into weekly buckets
        for w_start in range(0, horizon_days, 7):
            w_end = min(w_start + 7, horizon_days)
            w_dates = future_date_list[w_start:w_end]
            w_sum = 0.0
            w_uplifts = []
            for idx_i, d in enumerate(w_dates, start=w_start):
                up = float(future_uplifts.get(d, Decimal("0")))
                # Regression already receives event flags; only apply uplift if non-regression
                factor = 1.0 if chosen_name == "regression" else max(0.0, 1.0 + up)
                w_sum += float(preds[idx_i]) * factor
                w_uplifts.append(up)
            band = 1.28 * residual_std * np.sqrt(len(w_dates))
            points.append(
                ForecastPoint(
                    target_date=w_dates[0],
                    predicted_qty=to_qty(Decimal(str(max(0.0, w_sum)))),
                    lower_qty=to_qty(Decimal(str(max(0.0, w_sum - band)))),
                    upper_qty=to_qty(Decimal(str(max(0.0, w_sum + band)))),
                    event_uplift_applied=to_rate(Decimal(str(np.mean(w_uplifts) if w_uplifts else 0.0))),
                )
            )
    else:
        for i, d in enumerate(future_date_list):
            up = float(future_uplifts.get(d, Decimal("0")))
            factor = 1.0 if chosen_name == "regression" else max(0.0, 1.0 + up)
            base_val = max(0.0, float(preds[i]) * factor)
            # Widen slightly over horizon
            horizon_scale = 1.0 + (i / max(horizon_days, 1)) * 0.25
            band = 1.28 * residual_std * horizon_scale
            points.append(
                ForecastPoint(
                    target_date=d,
                    predicted_qty=to_qty(Decimal(str(base_val))),
                    lower_qty=to_qty(Decimal(str(max(0.0, base_val - band)))),
                    upper_qty=to_qty(Decimal(str(max(0.0, base_val + band)))),
                    event_uplift_applied=to_rate(future_uplifts.get(d, Decimal("0"))),
                )
            )

    run = ForecastRun(
        business_id=business_id,
        scope_type=scope_type,
        product_id=product_id if scope_type == "product" else None,
        category_id=category_id if scope_type == "category" else None,
        horizon_days=horizon_days,
        granularity=granularity,
        model_name=chosen_name,
        model_version=MODEL_VERSION,
        baseline_model_name=baseline_name,
        confidence_label=confidence,
        training_days=n_days,
        training_window_start=train_start,
        training_window_end=train_end,
        metrics_json=metrics_json,
        generated_at=utc_now(),
        points=points,
    )
    db.add(run)
    business.forecasts_stale = False
    db.flush()
    return run
