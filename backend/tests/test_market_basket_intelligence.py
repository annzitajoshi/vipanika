from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from tests.conftest import register_and_auth


def test_market_basket_math_void_exclusion_insufficient_data_bundle_festival_copilot(client):
    ctx = register_and_auth(client, "mba@example.com", "Basket Mart")
    h = ctx["headers"]

    # Create 3 products: Tea, Sugar, Soap
    tea = client.post(
        "/api/v1/products",
        headers=h,
        json={
            "sku": "TEA-1",
            "name": "Wayanad Tea 250g",
            "category_name": "Beverages",
            "unit": "pack",
            "cost_price": "80.00",
            "selling_price": "120.00",
            "reorder_level": "5",
            "lead_time_days": 2,
        },
    ).json()
    sugar = client.post(
        "/api/v1/products",
        headers=h,
        json={
            "sku": "SUG-1",
            "name": "Crystal Sugar 1kg",
            "category_name": "Grains",
            "unit": "pack",
            "cost_price": "40.00",
            "selling_price": "50.00",
            "reorder_level": "5",
            "lead_time_days": 2,
        },
    ).json()
    soap = client.post(
        "/api/v1/products",
        headers=h,
        json={
            "sku": "SOAP-1",
            "name": "Herbal Soap",
            "category_name": "Care",
            "unit": "bar",
            "cost_price": "20.00",
            "selling_price": "35.00",
            "reorder_level": "5",
            "lead_time_days": 3,
        },
    ).json()

    for p in (tea, sugar, soap):
        client.post(
            "/api/v1/inventory/opening-stock",
            headers=h,
            json={"product_id": p["id"], "quantity": "100", "unit_cost": p["cost_price"]},
        )

    # 1. Insufficient data check (< 10 baskets)
    insuff = client.get("/api/v1/analytics/market-basket", headers=h).json()
    assert insuff["data_status"] == "insufficient_data"
    assert insuff["frequent_combinations"] == []

    # 2. Create 10 completed baskets + 1 voided basket:
    # - 4 baskets with Tea + Sugar
    # - 2 baskets with Tea only
    # - 1 basket with Sugar only
    # - 3 baskets with Soap only
    # - 1 VOIDED basket with Soap + Sugar (must be EXCLUDED!)
    ev_start = date(2026, 8, 22)
    for i in range(4):
        client.post(
            "/api/v1/sales",
            headers=h,
            json={
                "sold_at": f"2026-08-{22 + (i % 3):02d}T10:00:00+05:30",
                "payment_mode": "cash",
                "items": [
                    {"product_id": tea["id"], "quantity": "1"},
                    {"product_id": sugar["id"], "quantity": "1"},
                ],
            },
        )
    for _ in range(2):
        client.post(
            "/api/v1/sales",
            headers=h,
            json={"sold_at": "2026-08-23T11:00:00+05:30", "payment_mode": "cash", "items": [{"product_id": tea["id"], "quantity": "1"}]},
        )
    client.post(
        "/api/v1/sales",
        headers=h,
        json={"sold_at": "2026-08-24T11:00:00+05:30", "payment_mode": "cash", "items": [{"product_id": sugar["id"], "quantity": "1"}]},
    )
    for _ in range(3):
        client.post(
            "/api/v1/sales",
            headers=h,
            json={"sold_at": "2026-08-25T11:00:00+05:30", "payment_mode": "cash", "items": [{"product_id": soap["id"], "quantity": "1"}]},
        )
    void_sale = client.post(
        "/api/v1/sales",
        headers=h,
        json={
            "sold_at": "2026-08-25T12:00:00+05:30",
            "payment_mode": "cash",
            "items": [{"product_id": soap["id"], "quantity": "1"}, {"product_id": sugar["id"], "quantity": "1"}],
        },
    ).json()
    client.post(f"/api/v1/sales/{void_sale['id']}/void", headers=h, json={"reason": "Test void exclusion"})

    # 3. Verify exact Apriori math on 10 valid baskets:
    # Total tx = 10
    # Tea count = 6 (support = 0.6), Sugar count = 5 (support = 0.5)
    # Tea + Sugar count = 4 -> Support = 4/10 = 0.4
    # Confidence(Sugar -> Tea) = 4/5 = 0.80; Lift = 0.80 / 0.60 = 1.333
    # Confidence(Tea -> Sugar) = 4/6 = 0.6667; Lift = 0.6667 / 0.50 = 1.333
    mba = client.get("/api/v1/analytics/market-basket", headers=h).json()
    assert mba["data_status"] == "ok"
    assert mba["total_transactions"] == 10
    assert len(mba["frequent_combinations"]) == 1
    combo = mba["frequent_combinations"][0]
    assert combo["transaction_count"] == 4
    assert combo["support"] == 0.4
    assert combo["best_lift"] == 1.333
    # Revenue = 4*(120+50) = 680.00; GP = 4*((120-80)+(50-40)) = 200.00
    assert combo["estimated_revenue_contribution"] == "680.00"
    assert combo["combined_gross_profit"] == "200.00"

    # Reproducibility check
    mba2 = client.get("/api/v1/analytics/market-basket", headers=h).json()
    assert mba == mba2

    # 4. Product Bundle Simulation (never mutates live stock!)
    stock_before = client.get(f"/api/v1/products/{tea['id']}", headers=h).json()["stock_on_hand"]
    scen = client.post(
        "/api/v1/scenarios",
        headers=h,
        json={
            "name": "Tea + Sugar Bundle",
            "scenario_type": "product_bundle",
            "inputs": {
                "product_ids": [tea["id"], sugar["id"]],
                "bundle_discount_pct": 10,
                "expected_additional_bundles": 10,
                "duration_days": 30,
            },
            "save": True,
        },
    )
    assert scen.status_code == 201, scen.text
    s_res = scen.json()["results_json"]
    # List price = 170.00, 10% off = 153.00, cost = 120.00 -> margin/bundle = 33.00
    assert s_res["bundle_pricing"]["bundle_offer_price"] == "153.00"
    assert s_res["bundle_pricing"]["margin_per_bundle"] == "33.00"
    assert s_res["metrics"]["discount_impact"]["scenario"] == "170.00"
    stock_after = client.get(f"/api/v1/products/{tea['id']}", headers=h).json()["stock_on_hand"]
    assert stock_before == stock_after

    # 5. Festival Planner integration (festival_specific for Onam matching dates)
    ev = client.post(
        "/api/v1/events",
        headers=h,
        json={
            "name": "Onam",
            "event_type": "festival",
            "target_category": "all",
            "start_date": ev_start.isoformat(),
            "end_date": "2026-08-26",
            "expected_uplift": "0.50",
        },
    ).json()
    plan = client.get(f"/api/v1/events/{ev['id']}/plan", headers=h).json()
    fbi = plan["festival_basket_insights"]
    assert fbi["pattern_source"] == "festival_specific"
    assert len(fbi["combinations"]) == 1

    # 6. AI Copilot integration
    cop = client.post(
        "/api/v1/copilot/chat",
        headers=h,
        json={"question": "Which products are frequently bought together?"},
    ).json()
    assert cop["refused"] is False
    assert cop["tool_calls"][0]["tool_name"] == "get_market_basket_insights"
    assert "Wayanad Tea 250g" in cop["answer"]
    assert "association" in cop["answer"].lower()

    # Regression: asking for "Onam bundle" when Vishu is earlier in the calendar must match Onam, not Vishu
    client.post(
        "/api/v1/events",
        headers=h,
        json={
            "name": "Vishu Festival",
            "event_type": "festival",
            "target_category": "all",
            "start_date": "2026-04-12",
            "end_date": "2026-04-16",
            "expected_uplift": "0.40",
        },
    )
    onam_cop = client.post(
        "/api/v1/copilot/chat",
        headers=h,
        json={"question": "Build an Onam bundle"},
    ).json()
    assert onam_cop["refused"] is False
    assert "onam" in onam_cop["answer"].lower()
    assert "vishu" not in onam_cop["answer"].lower()
