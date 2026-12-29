from __future__ import annotations

import math
from collections import Counter, defaultdict
from datetime import date, datetime, timezone
from decimal import Decimal
from itertools import combinations
from typing import Any, Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.money import ZERO, ZERO_QTY, to_business_tz, to_money, to_qty
from app.models.catalog import Category, Product
from app.models.core import Business
from app.models.transactions import Sale
from app.services.inventory import get_stock_map


MIN_BASKETS_FOR_ANALYSIS = 10
MIN_ABSOLUTE_CO_OCCURRENCE = 3

# Simple process-local cache invalidated automatically whenever sale count/latest timestamp changes
_MBA_CACHE: dict[tuple[Any, ...], dict[str, Any]] = {}


def _sale_version_stamp(db: Session, business_id: str) -> tuple[int, str]:
    row = db.execute(
        select(func.count(Sale.id), func.max(Sale.updated_at)).where(Sale.business_id == business_id)
    ).one()
    return int(row[0] or 0), str(row[1] or "")


def _apriori_frequent_itemsets(
    baskets: list[frozenset[str]],
    min_count: int,
    max_len: int = 3,
) -> dict[frozenset[str], int]:
    """Deterministic Apriori frequent itemset miner for sizes 1..max_len."""
    if not baskets:
        return {}

    item_counts: Counter[str] = Counter()
    for b in baskets:
        for item in b:
            item_counts[item] += 1

    freq_all: dict[frozenset[str], int] = {}
    current_freq: list[frozenset[str]] = []
    for item, cnt in sorted(item_counts.items()):
        if cnt >= min_count:
            fs = frozenset([item])
            freq_all[fs] = cnt
            current_freq.append(fs)

    k = 2
    while current_freq and k <= max_len:
        # Join step + Apriori downward-closure pruning
        prev_set = set(current_freq)
        candidates: set[frozenset[str]] = set()
        for i in range(len(current_freq)):
            for j in range(i + 1, len(current_freq)):
                union = current_freq[i] | current_freq[j]
                if len(union) == k:
                    if all((union - frozenset([x])) in prev_set for x in union):
                        candidates.add(union)

        if not candidates:
            break

        cand_counts: Counter[frozenset[str]] = Counter()
        for b in baskets:
            if len(b) < k:
                continue
            for cand in candidates:
                if cand.issubset(b):
                    cand_counts[cand] += 1

        next_freq: list[frozenset[str]] = []
        for cand, cnt in cand_counts.items():
            if cnt >= min_count:
                freq_all[cand] = cnt
                next_freq.append(cand)
        next_freq.sort(key=lambda s: tuple(sorted(s)))
        current_freq = next_freq
        k += 1

    return freq_all


def get_market_basket_insights(
    db: Session,
    business_id: str,
    *,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    min_support: float = 0.015,
    min_confidence: float = 0.20,
    min_lift: float = 1.05,
    product_id: Optional[str] = None,
    category_id: Optional[str] = None,
    limit: int = 25,
) -> dict[str, Any]:
    """Compute Apriori frequent itemsets & association rules strictly from completed sales baskets."""
    stamp = _sale_version_stamp(db, business_id)
    cache_key = (
        business_id,
        stamp,
        start_date.isoformat() if start_date else None,
        end_date.isoformat() if end_date else None,
        round(min_support, 4),
        round(min_confidence, 4),
        round(min_lift, 4),
        product_id,
        category_id,
        limit,
    )
    if cache_key in _MBA_CACHE:
        return _MBA_CACHE[cache_key]

    business = db.get(Business, business_id)
    tz_name = business.timezone if business else "Asia/Kolkata"
    currency = business.currency if business else "INR"

    products = {
        p.id: p
        for p in db.scalars(select(Product).where(Product.business_id == business_id)).all()
    }
    categories = {
        c.id: c.name
        for c in db.scalars(select(Category).where(Category.business_id == business_id)).all()
    }
    stock_map = get_stock_map(db, business_id)

    stmt = select(Sale).where(
        Sale.business_id == business_id,
        Sale.status.in_(["completed", "partially_returned"]),
    )
    sales = db.scalars(stmt.order_by(Sale.sold_at.asc())).all()

    baskets: list[frozenset[str]] = []
    # Track per-product revenue & GP per sale so we can compute exact combo revenue & GP
    sale_product_financials: list[dict[str, tuple[Decimal, Decimal]]] = []
    basket_dates: list[date] = []

    for s in sales:
        ld = to_business_tz(s.sold_at, tz_name).date()
        if start_date and ld < start_date:
            continue
        if end_date and ld > end_date:
            continue

        basket_items: set[str] = set()
        fin_map: dict[str, tuple[Decimal, Decimal]] = {}
        for item in s.items:
            eff_qty = max(to_qty(item.quantity - item.returned_quantity), ZERO_QTY)
            if eff_qty <= 0:
                continue
            ratio = (eff_qty / item.quantity) if item.quantity > 0 else Decimal("0")
            rev = to_money(to_money(item.line_net_amount) * ratio)
            cogs = to_money(eff_qty * to_money(item.unit_cost_snapshot))
            gp = to_money(rev - cogs)
            prev_r, prev_g = fin_map.get(item.product_id, (ZERO, ZERO))
            fin_map[item.product_id] = (to_money(prev_r + rev), to_money(prev_g + gp))
            basket_items.add(item.product_id)

        if basket_items:
            baskets.append(frozenset(basket_items))
            sale_product_financials.append(fin_map)
            basket_dates.append(ld)

    total_tx = len(baskets)
    multi_item_tx = sum(1 for b in baskets if len(b) >= 2)
    period_start = min(basket_dates).isoformat() if basket_dates else (start_date.isoformat() if start_date else None)
    period_end = max(basket_dates).isoformat() if basket_dates else (end_date.isoformat() if end_date else None)

    if total_tx < MIN_BASKETS_FOR_ANALYSIS or multi_item_tx < MIN_ABSOLUTE_CO_OCCURRENCE:
        result = {
            "data_status": "insufficient_data",
            "notice": (
                f"Insufficient transaction baskets for reliable Market Basket Analysis "
                f"({total_tx} total baskets, {multi_item_tx} multi-item baskets; "
                f"need at least {MIN_BASKETS_FOR_ANALYSIS} total and {MIN_ABSOLUTE_CO_OCCURRENCE} multi-item)."
            ),
            "currency": currency,
            "period_start": period_start,
            "period_end": period_end,
            "total_transactions": total_tx,
            "multi_item_transactions": multi_item_tx,
            "thresholds": {
                "min_support": min_support,
                "min_confidence": min_confidence,
                "min_lift": min_lift,
            },
            "frequent_combinations": [],
            "association_rules": [],
        }
        _MBA_CACHE[cache_key] = result
        return result

    min_count = max(MIN_ABSOLUTE_CO_OCCURRENCE, math.ceil(min_support * total_tx))
    freq_itemsets = _apriori_frequent_itemsets(baskets, min_count=min_count, max_len=3)

    def _product_info(pid: str) -> dict[str, Any]:
        p = products.get(pid)
        on_hand = stock_map.get(pid, ZERO_QTY)
        if not p:
            return {
                "product_id": pid,
                "sku": pid,
                "name": pid,
                "category": "Uncategorised",
                "selling_price": "0.00",
                "cost_price": "0.00",
                "on_hand_qty": f"{on_hand:.3f}",
                "stock_status": "unknown",
            }
        if on_hand <= 0:
            st = "out_of_stock"
        elif on_hand <= to_qty(p.reorder_level):
            st = "low_stock"
        else:
            st = "ok"
        return {
            "product_id": pid,
            "sku": p.sku,
            "name": p.name,
            "category": categories.get(p.category_id, "Uncategorised") if p.category_id else "Uncategorised",
            "selling_price": f"{to_money(p.selling_price):.2f}",
            "cost_price": f"{to_money(p.cost_price):.2f}",
            "on_hand_qty": f"{on_hand:.3f}",
            "stock_status": st,
        }

    def _matches_filters(pids: frozenset[str]) -> bool:
        if product_id and product_id not in pids:
            return False
        if category_id:
            if not any(products.get(pid) and products[pid].category_id == category_id for pid in pids):
                return False
        return True

    # Build frequent combinations (size >= 2)
    combo_list: list[dict[str, Any]] = []
    for itemset, cnt in freq_itemsets.items():
        if len(itemset) < 2 or not _matches_filters(itemset):
            continue
        sup = cnt / total_tx
        # Compute exact revenue & GP contribution from matching baskets
        combo_rev = ZERO
        combo_gp = ZERO
        for b, fin in zip(baskets, sale_product_financials):
            if itemset.issubset(b):
                for pid in itemset:
                    r_p, g_p = fin.get(pid, (ZERO, ZERO))
                    combo_rev = to_money(combo_rev + r_p)
                    combo_gp = to_money(combo_gp + g_p)

        # Best pairwise/subset lift inside the itemset
        best_lift = 1.0
        best_conf = 0.0
        for r_len in range(1, len(itemset)):
            for ant_tuple in combinations(sorted(itemset), r_len):
                ant = frozenset(ant_tuple)
                cons = itemset - ant
                cnt_ant = freq_itemsets.get(ant, 0)
                cnt_cons = freq_itemsets.get(cons, 0)
                if cnt_ant > 0 and cnt_cons > 0:
                    conf = cnt / cnt_ant
                    lift = conf / (cnt_cons / total_tx)
                    if lift > best_lift:
                        best_lift = lift
                    if conf > best_conf:
                        best_conf = conf

        p_infos = [_product_info(pid) for pid in sorted(itemset, key=lambda x: products[x].name if x in products else x)]
        has_stock_risk = any(pi["stock_status"] in {"out_of_stock", "low_stock"} for pi in p_infos)
        combo_list.append(
            {
                "combo_id": "|".join(sorted(itemset)),
                "size": len(itemset),
                "product_ids": [pi["product_id"] for pi in p_infos],
                "products": p_infos,
                "label": " + ".join(pi["name"] for pi in p_infos),
                "support": round(sup, 4),
                "best_confidence": round(best_conf, 4),
                "best_lift": round(best_lift, 3),
                "transaction_count": cnt,
                "estimated_revenue_contribution": f"{combo_rev:.2f}",
                "combined_gross_profit": f"{combo_gp:.2f}",
                "has_stock_risk": has_stock_risk,
            }
        )

    combo_list.sort(key=lambda c: (c["best_lift"], c["transaction_count"]), reverse=True)

    # Generate Association Rules (A -> B)
    rules: list[dict[str, Any]] = []
    for itemset, cnt_ab in freq_itemsets.items():
        if len(itemset) < 2 or not _matches_filters(itemset):
            continue
        sup_ab = cnt_ab / total_tx
        for r_len in range(1, len(itemset)):
            for ant_tuple in combinations(sorted(itemset), r_len):
                ant = frozenset(ant_tuple)
                cons = itemset - ant
                cnt_a = freq_itemsets.get(ant, 0)
                cnt_b = freq_itemsets.get(cons, 0)
                if cnt_a == 0 or cnt_b == 0:
                    continue
                conf = cnt_ab / cnt_a
                sup_b = cnt_b / total_tx
                lift = conf / sup_b if sup_b > 0 else 0.0
                if conf < min_confidence or lift < min_lift:
                    continue

                combo_rev = ZERO
                combo_gp = ZERO
                for b, fin in zip(baskets, sale_product_financials):
                    if itemset.issubset(b):
                        for pid in itemset:
                            r_p, g_p = fin.get(pid, (ZERO, ZERO))
                            combo_rev = to_money(combo_rev + r_p)
                            combo_gp = to_money(combo_gp + g_p)

                ant_infos = [_product_info(pid) for pid in sorted(ant)]
                cons_infos = [_product_info(pid) for pid in sorted(cons)]
                all_infos = ant_infos + cons_infos
                strength = "strong" if lift >= 1.5 and conf >= 0.35 else ("moderate" if lift >= 1.15 else "weak")

                rules.append(
                    {
                        "rule_id": f"{'+'.join(sorted(ant))}=>{'+'.join(sorted(cons))}",
                        "antecedent_ids": [p["product_id"] for p in ant_infos],
                        "consequent_ids": [p["product_id"] for p in cons_infos],
                        "antecedents": ant_infos,
                        "consequents": cons_infos,
                        "rule_label": f"{' + '.join(p['name'] for p in ant_infos)} → {' + '.join(p['name'] for p in cons_infos)}",
                        "support": round(sup_ab, 4),
                        "confidence": round(conf, 4),
                        "lift": round(lift, 3),
                        "strength": strength,
                        "transaction_count": cnt_ab,
                        "estimated_revenue_contribution": f"{combo_rev:.2f}",
                        "combined_gross_profit": f"{combo_gp:.2f}",
                        "has_stock_risk": any(pi["stock_status"] in {"out_of_stock", "low_stock"} for pi in all_infos),
                    }
                )

    rules.sort(key=lambda r: (r["lift"], r["confidence"], r["transaction_count"]), reverse=True)

    result = {
        "data_status": "ok" if (combo_list or rules) else "no_patterns",
        "notice": (
            None
            if (combo_list or rules)
            else "No combinations met the configured support, confidence, and lift thresholds."
        ),
        "currency": currency,
        "period_start": period_start,
        "period_end": period_end,
        "total_transactions": total_tx,
        "multi_item_transactions": multi_item_tx,
        "thresholds": {
            "min_support": min_support,
            "min_confidence": min_confidence,
            "min_lift": min_lift,
            "min_count": min_count,
        },
        "frequent_combinations": combo_list[:limit],
        "association_rules": rules[:limit],
    }
    _MBA_CACHE[cache_key] = result
    return result
