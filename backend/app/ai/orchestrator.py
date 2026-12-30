from __future__ import annotations

import re
from datetime import date, timedelta
from decimal import Decimal
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.policy import check_user_prompt_policy
from app.ai.prompts import SYSTEM_PROMPT_CONTRACT
from app.ai.tools import execute_tool
from app.core.logging import get_logger
from app.core.money import business_today
from app.models.catalog import Product
from app.models.core import Business
from app.models.intelligence import BusinessEvent
from app.services.analytics import METRIC_DEFINITIONS
from app.services.festivals import get_event_plan
from app.services.recommendations import generate_recommendations


logger = get_logger("copilot")


def _match_product(db: Session, business_id: str, question: str) -> Optional[Product]:
    q_low = question.lower()
    products = db.scalars(select(Product).where(Product.business_id == business_id, Product.active.is_(True))).all()
    best: Optional[Product] = None
    best_len = 0
    for p in products:
        if p.sku.lower() in q_low or p.name.lower() in q_low:
            if len(p.name) > best_len:
                best = p
                best_len = len(p.name)
    return best


def _match_event(db: Session, business_id: str, question: str) -> Optional[BusinessEvent]:
    q_low = question.lower()
    events = db.scalars(
        select(BusinessEvent)
        .where(BusinessEvent.business_id == business_id)
        .order_by(BusinessEvent.start_date.asc())
    ).all()
    # 1. Exact full event name match
    for ev in events:
        if ev.name.lower() in q_low:
            return ev
    # 2. Specific festival/event keyword match (so "Onam" matches "Onam Harvest Peak", never "Vishu Festival")
    named_keywords = ["onam", "vishu", "eid", "christmas", "pongal", "makaravilakku", "new year", "school", "temple"]
    for kw in named_keywords:
        if kw in q_low:
            for ev in events:
                if kw in ev.name.lower():
                    return ev
            return None
    # 3. Token overlap with event name (words >= 4 chars)
    q_tokens = {w for w in re.findall(r"[a-z]+", q_low) if len(w) >= 4}
    for ev in events:
        ev_tokens = {w for w in re.findall(r"[a-z]+", ev.name.lower()) if len(w) >= 4}
        if q_tokens & ev_tokens:
            return ev
    # 4. Generic "festival" fallback only when no specific festival was named
    if "festival" in q_low:
        return events[0] if events else None
    return None


def _extract_number(question: str, default: float) -> float:
    m = re.search(r"(\d+(?:\.\d+)?)", question)
    return float(m.group(1)) if m else default


def run_copilot_turn(
    db: Session,
    *,
    business_id: str,
    question: str,
    as_of_date: Optional[date] = None,
) -> dict[str, Any]:
    """Deterministic tool-routed AI Business Copilot with strict allowlist & zero SQL."""
    policy = check_user_prompt_policy(question)
    if not policy.allowed:
        logger.info(
            "Copilot request refused by policy",
            extra={"extra_fields": {"business_id": business_id, "category": policy.refusal_category}},
        )
        return {
            "answer": policy.refusal_reason or "Request refused by policy.",
            "period_cited": None,
            "data_sources": [],
            "assumptions": [],
            "metric_definitions": {},
            "dashboard_links": [],
            "tool_calls": [],
            "suggested_next_step": "Ask a read-only question about sales, inventory, forecasts, credit, or scenarios.",
            "engine_mode": "policy_guardrail",
            "refused": True,
        }

    business = db.get(Business, business_id)
    tz_name = business.timezone if business else "Asia/Kolkata"
    currency = business.currency if business else "INR"
    sym = "₹" if currency == "INR" else f"{currency} "
    today = as_of_date or business_today(tz_name)
    q_low = question.lower()

    tool_calls: list[dict[str, Any]] = []
    sources: list[str] = []
    assumptions: list[str] = []
    defs: dict[str, str] = {}
    links: list[str] = []
    answer_parts: list[str] = []
    period_cited: Optional[str] = None
    next_step: Optional[str] = None

    def call(name: str, args: dict[str, Any]) -> dict[str, Any]:
        # Pydantic serializes dates nicely; store clean JSON-serializable copy
        serial_args = {k: (v.isoformat() if isinstance(v, date) else v) for k, v in args.items()}
        res = execute_tool(db, business_id=business_id, tool_name=name, raw_args=args)
        tool_calls.append(
            {
                "tool_name": name,
                "arguments": serial_args,
                "status": "ok",
                "summary": f"Executed {name} successfully for authenticated business.",
            }
        )
        if name not in sources:
            sources.append(name)
        return res

    # Intent routing covering ALL Section 16 acceptance questions + Market Basket Intelligence + general queries
    if any(
        k in q_low
        for k in [
            "bought together",
            "co-purchased",
            "bundle",
            "combination",
            "basket",
            "association",
            "promote together",
            "pair",
        ]
    ):
        prod = _match_product(db, business_id, question)
        ev = _match_event(db, business_id, question) if any(w in q_low for w in ["onam", "vishu", "eid", "christmas", "festival", "pongal"]) else None
        mba_args: dict[str, Any] = {"limit": 5}
        if prod:
            mba_args["product_id"] = prod.id
        if ev:
            mba_args["event_id"] = ev.id
        res = call("get_market_basket_insights", mba_args)
        period_cited = (
            f"{res['period_start']} to {res['period_end']} ({res['total_transactions']} baskets)"
            if res.get("period_start") and res.get("period_end")
            else f"As of {today.isoformat()}"
        )
        if res["data_status"] != "ok" or not res.get("frequent_combinations"):
            answer_parts.append(
                res.get("notice")
                or "Not enough multi-item sales baskets were found to identify reliable product combinations yet."
            )
        else:
            combos = res["frequent_combinations"][:3]
            rules = res.get("association_rules", [])
            top_c = combos[0]
            combo_lines = [
                f"{i+1}. {c['label']} ({c['transaction_count']} baskets, "
                f"support {c['support']*100:.1f}%, confidence {c['best_confidence']*100:.0f}%, "
                f"lift {c['best_lift']}x, est. GP {sym}{c['combined_gross_profit']})"
                for i, c in enumerate(combos)
            ]
            src_note = (
                f" during {res['event_name']} ({res['pattern_source'].replace('_', ' ')})"
                if res.get("event_name")
                else ""
            )
            answer_parts.append(
                f"Top co-purchased combinations{src_note}: " + "; ".join(combo_lines) + "."
            )
            if rules:
                r0 = rules[0]
                answer_parts.append(
                    f"Strongest rule: {r0['rule_label']} — when customers buy the first item, "
                    f"{r0['confidence']*100:.0f}% also buy the paired item ({r0['lift']}x more likely than average)."
                )
            stock_risks = [
                p["name"]
                for c in combos
                for p in c["products"]
                if p["stock_status"] in {"out_of_stock", "low_stock"}
            ]
            if stock_risks:
                uniq_risks = list(dict.fromkeys(stock_risks))
                answer_parts.append(
                    f"Inventory warning: {', '.join(uniq_risks)} currently has low/zero stock and may bottleneck a bundle."
                )
            else:
                answer_parts.append("Current stock is sufficient across the top recommended combinations.")
            answer_parts.append(
                "Note: Co-purchase metrics show historical association, not guaranteed future uplift if bundled."
            )
            assumptions.append(
                "Support = % of all invoices containing both items; Confidence = % of item-A buyers who also buy item B; Lift > 1 indicates positive co-purchase association."
            )
            defs["market_basket_lift"] = "Confidence(A → B) / Support(B). Values > 1 indicate positive co-purchase association."
        links.extend(["/simulator", "/festivals"] if ev else ["/simulator"])
        next_step = f"Open the What-if Simulator (Product Bundle tab) to test bundle pricing for {combos[0]['label']}." if res.get("frequent_combinations") else "Upload or record more multi-item sales baskets."

    elif any(k in q_low for k in ["overdue", "ageing", "aging", "credit", "receivable", "owe", "unpaid"]):
        res = call("get_credit_ageing", {"as_of_date": today})
        period_cited = f"As of {res['as_of_date']}"
        answer_parts.append(
            f"Total receivables outstanding: {sym}{res['total_outstanding']}. "
            f"Overdue amount: {sym}{res['total_overdue']} across {res['overdue_accounts_count']} account(s). "
            f"Largest ageing bucket: {res['largest_bucket']} ({sym}{res['buckets'].get(res['largest_bucket'], '0.00')})."
        )
        defs["receivables_outstanding"] = METRIC_DEFINITIONS["receivables_outstanding"]
        links.append("/credit")
        next_step = "Open Credit Book to draft polite manual reminders for overdue accounts."

    elif any(k in q_low for k in ["what happens if", "if i order", "order ", "discount", "reduce my gross profit", "price change", "simulate"]):
        prod = _match_product(db, business_id, question)
        if "discount" in q_low:
            disc = _extract_number(question, 10.0)
            args = {
                "scenario_type": "discount_campaign",
                "product_id": prod.id if prod else None,
                "inputs": {"discount_pct": disc, "duration_days": 7, "expected_uplift_pct": 20},
            }
            res = call("run_scenario", args)
            gp = res["metrics"]["gross_profit"]
            target = prod.name if prod else "a sample product (specify a product SKU/name for exact baseline)"
            answer_parts.append(
                f"Simulated a {disc:.0f}% discount on {target} for 7 days (assuming 20% volume uplift): "
                f"baseline gross profit {sym}{gp['baseline']} → scenario {sym}{gp['scenario']} "
                f"(delta {sym}{gp['delta_abs']}, break-even uplift required: {res['break_even_uplift_pct']}%)."
            )
            assumptions.append("Assumed 7-day duration and 20% unit uplift unless overridden in the What-if Lab.")
        else:
            qty = _extract_number(question, 20.0)
            args = {
                "scenario_type": "reorder_decision",
                "product_id": prod.id if prod else None,
                "inputs": {"order_qty": qty, "planning_horizon_days": 30},
            }
            res = call("run_scenario", args)
            cash = res["metrics"]["cash_required"]["scenario"]
            cover = res["metrics"]["projected_stock_cover_days"]
            target = prod.name if prod else "a sample product (specify a product SKU/name for exact baseline)"
            answer_parts.append(
                f"Simulated ordering {qty:.0f} extra units of {target}: "
                f"cash required {sym}{cash}, stock cover {cover['baseline']} → {cover['scenario']} days, "
                f"stockout risk: {res['stockout_risk']}, capital tied up after 30d: {sym}{res['capital_tied_up_after_horizon']}."
            )
            assumptions.append("Read-only simulation; live stock and purchases were NOT modified.")
        period_cited = f"Baseline as of {today.isoformat()}"
        links.append("/simulator")
        next_step = "Open What-if Lab to adjust assumptions and save scenario snapshots."

    elif any(k in q_low for k in ["festival", "onam", "vishu", "eid", "christmas", "stock up"]):
        ev = _match_event(db, business_id, question)
        recs = call("get_recommendations", {"status": "new", "limit": 5})
        fc = call("get_demand_forecast", {"horizon_days": 14})
        period_cited = f"Next 14 days from {today.isoformat()}"
        if ev:
            plan = get_event_plan(db, business_id=business_id, event_id=ev.id)
            top_gaps = [p for p in plan["products"] if Decimal(p["stock_gap_units"]) > 0][:5]
            gap_text = ", ".join(f"{p['name']} (+{p['suggested_replenishment_qty']})" for p in top_gaps) or "no immediate gaps detected"
            answer_parts.append(
                f"For {ev.name} ({ev.start_date} to {ev.end_date}, assumed uplift {float(ev.expected_uplift)*100:.0f}%): "
                f"priority stock gaps are {gap_text}. Estimated replenishment cost: {sym}{plan['total_estimated_replenishment_cost']}."
            )
            assumptions.append(f"Uses configured uplift assumption ({float(ev.expected_uplift)*100:.0f}%) and {plan['data_coverage_days']} days of historical data.")
        else:
            answer_parts.append(
                f"No upcoming festival event is currently configured in your calendar. "
                f"Overall 14-day demand forecast is {fc['total_predicted_qty']} units (range {fc['lower_bound_qty']}–{fc['upper_bound_qty']}, confidence: {fc['confidence_label']})."
            )
        if recs["items"]:
            answer_parts.append(f"Active recommendations to review: {len(recs['items'])} item(s).")
        links.extend(["/festival-planner", "/forecasts"])
        next_step = "Verify event uplift assumptions in Festival Planner before ordering."

    elif any(k in q_low for k in ["not sold", "non-moving", "non moving", "dead stock", "slow", "expiry", "expire"]):
        risk_type = "near_expiry" if ("expiry" in q_low or "expire" in q_low) else "non_moving"
        res = call("get_inventory_risks", {"risk_type": risk_type, "lookback_days": 30})
        period_cited = f"Last {res['lookback_days']} days ending {today.isoformat()}"
        if risk_type == "near_expiry" and not res["expiry_tracking_available"]:
            answer_parts.append(res["expiry_notice"] or "Expiry tracking data is unavailable.")
        elif res["items"]:
            names = ", ".join(f"{i['name']} ({i['on_hand_qty']} on hand)" for i in res["items"][:5])
            answer_parts.append(
                f"Found {len(res['items'])} {risk_type.replace('_', ' ')} product(s): {names}. "
                f"Total dead-stock cost value (30d no sales): {sym}{res['dead_stock_value']} (not automatically a loss)."
            )
        else:
            answer_parts.append(f"No {risk_type.replace('_', ' ')} products were flagged for the last 30 days.")
        links.append("/inventory")
        next_step = "Review flagged items in Inventory Health before deciding on bundles or markdowns."

    elif any(k in q_low for k in ["run out", "low stock", "stockout", "out of stock", "reorder"]):
        res = call("get_inventory_risks", {"risk_type": "low_stock", "lookback_days": 30})
        oos = call("get_inventory_risks", {"risk_type": "out_of_stock", "lookback_days": 30})
        combined = oos["items"] + res["items"]
        period_cited = f"As of {today.isoformat()} (30d velocity)"
        if combined:
            names = ", ".join(f"{i['name']} ({i['on_hand_qty']} left)" for i in combined[:6])
            answer_parts.append(
                f"Found {res['out_of_stock_count']} out-of-stock and {res['low_stock_count']} low-stock SKU(s): {names}."
            )
        else:
            answer_parts.append("All active products are currently above their configured reorder levels.")
        defs["days_of_cover"] = METRIC_DEFINITIONS["days_of_cover"]
        links.append("/inventory")
        next_step = "Use the What-if Lab reorder simulator to compare order quantities and cash required."

    elif any(k in q_low for k in ["top", "most gross profit", "best", "highest", "product"]):
        start_d = today - timedelta(days=29)
        sort_by = "gross_profit" if "profit" in q_low or "margin" in q_low else "revenue"
        res = call("get_product_performance", {"start_date": start_d, "end_date": today, "sort_by": sort_by, "limit": 5})
        period_cited = f"{res['start_date']} to {res['end_date']}"
        if res["items"]:
            lines = [f"{idx+1}. {it['name']} (GP {sym}{it['gross_profit']}, Rev {sym}{it['revenue']}, Margin {it['gross_margin_pct']}%)" for idx, it in enumerate(res["items"])]
            answer_parts.append(f"Top {len(res['items'])} products by {sort_by.replace('_', ' ')}: " + "; ".join(lines) + ".")
        else:
            answer_parts.append("No completed sales found in this period to rank products.")
        defs["gross_profit"] = METRIC_DEFINITIONS["gross_profit"]
        links.append("/dashboard")
        next_step = "Focus stock availability on top gross-profit contributors."

    elif any(k in q_low for k in ["why", "margin fell", "margin drop", "gross margin"]):
        start_d = today - timedelta(days=29)
        res = call("get_sales_summary", {"start_date": start_d, "end_date": today, "group_by": "day"})
        period_cited = f"{res['period']} vs {res['previous_period']}"
        gm = res["gross_margin_pct"]
        answer_parts.append(
            f"Gross margin moved from {gm['previous']}% to {gm['current']}% "
            f"(change: {gm['delta_abs']} pp). "
            f"Revenue: {sym}{res['revenue']['previous']} → {sym}{res['revenue']['current']}; "
            f"COGS: {sym}{res['cogs']['previous']} → {sym}{res['cogs']['current']}. "
            "Note: This shows observed period correlation, not proven causation — review supplier cost increases, discounts, and category mix changes."
        )
        assumptions.append("Gross margin excludes operating expenses (rent, wages, utilities).")
        defs["gross_margin_pct"] = METRIC_DEFINITIONS["gross_margin_pct"]
        defs["cogs"] = METRIC_DEFINITIONS["cogs"]
        links.append("/dashboard")
        next_step = "Check product-level margins and recent purchase cost changes."

    elif any(k in q_low for k in ["three most important", "top 3", "summarise", "summarize", "action", "recommend", "what should i do"]):
        recs_res = call("get_recommendations", {"status": "new", "limit": 3})
        if not recs_res["items"]:
            generate_recommendations(db, business_id, as_of=today)
            recs_res = call("get_recommendations", {"status": "new", "limit": 3})
        period_cited = f"Generated as of {today.isoformat()}"
        if recs_res["items"]:
            items_txt = [f"{i+1}. [{r['severity'].upper()}] {r['title']} — {r['suggested_action']}" for i, r in enumerate(recs_res["items"])]
            answer_parts.append("Top priority actions this week: " + " | ".join(items_txt))
        else:
            answer_parts.append("No urgent recommendations are currently triggered. Keep recording sales and purchases to keep insights fresh.")
        links.append("/dashboard")
        next_step = "Accept or dismiss each recommendation from the Action Centre."

    elif any(k in q_low for k in ["market", "external", "sector", "trend"]):
        res = call("get_market_context", {})
        period_cited = f"Curated context as of {today.isoformat()}"
        if res["items"]:
            items_txt = "; ".join(f"{it['title']} ({it['publisher']}, {it['published_at']})" for it in res["items"])
            answer_parts.append(f"Curated market context (not live feed, possible relevance only): {items_txt}.")
        else:
            answer_parts.append("No curated market context items are loaded for this sector/region yet.")
        links.append("/dashboard")

    elif any(k in q_low for k in ["customer", "repeat", "loyal"]):
        start_d = today - timedelta(days=29)
        res = call("get_customer_metrics", {"start_date": start_d, "end_date": today})
        period_cited = res["period"]
        answer_parts.append(
            f"Active customers: {res['active_customers']}, repeat customers: {res['repeat_customers']} "
            f"(repeat rate: {res['repeat_customer_rate_pct'] or 'N/A'}%). Avg order frequency: {res['avg_frequency']}."
        )
        defs["repeat_customer_rate"] = METRIC_DEFINITIONS["repeat_customer_rate"]
        links.append("/credit")

    else:
        # Default: sales summary comparing current week vs previous week (or 30 days)
        days = 7 if "week" in q_low else 30
        start_d = today - timedelta(days=days - 1)
        res = call("get_sales_summary", {"start_date": start_d, "end_date": today, "group_by": "day"})
        period_cited = f"{res['period']} vs {res['previous_period']}"
        rev = res["revenue"]
        ord_m = res["orders"]
        gp = res["gross_profit"]
        pct_txt = f" ({rev['delta_pct']}%)" if rev["delta_pct"] is not None else ""
        if res["data_status"] == "empty":
            answer_parts.append(
                f"No completed sales were recorded between {start_d} and {today}. "
                "Upload historical sales CSVs or record a sale to populate business metrics."
            )
        else:
            answer_parts.append(
                f"Net sales were {sym}{rev['current']} compared with {sym}{rev['previous']} in the previous equal period "
                f"(change: {sym}{rev['delta_abs']}{pct_txt}). "
                f"Orders: {ord_m['current']} (prev {ord_m['previous']}). "
                f"Gross profit: {sym}{gp['current']} (margin {res['gross_margin_pct']['current']}%)."
            )
        defs["net_sales"] = METRIC_DEFINITIONS["net_sales"]
        defs["gross_profit"] = METRIC_DEFINITIONS["gross_profit"]
        links.append("/dashboard")
        next_step = "Ask about top products, stockout risks, overdue credit, or run a what-if scenario."

    logger.info(
        "Copilot turn completed",
        extra={
            "extra_fields": {
                "business_id": business_id,
                "tools": [t["tool_name"] for t in tool_calls],
                "period_cited": period_cited,
                "prompt_contract_len": len(SYSTEM_PROMPT_CONTRACT),
            }
        },
    )

    return {
        "answer": " ".join(answer_parts),
        "period_cited": period_cited,
        "data_sources": sources,
        "assumptions": assumptions,
        "metric_definitions": defs,
        "dashboard_links": list(dict.fromkeys(links)),
        "tool_calls": tool_calls,
        "suggested_next_step": next_step,
        "engine_mode": "deterministic_tool_router",
        "refused": False,
    }
