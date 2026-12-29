from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

from tests.conftest import register_and_auth


def test_ledger_purchase_sale_idempotency_return_void_and_fefo(client):
    ctx = register_and_auth(client, "ledger@example.com", "Kochi Mart")
    h = ctx["headers"]

    prod = client.post(
        "/api/v1/products",
        headers=h,
        json={
            "sku": "MILK-1L",
            "name": "Fresh Milk 1L",
            "category_name": "Dairy",
            "unit": "pack",
            "cost_price": "40.00",
            "selling_price": "55.00",
            "reorder_level": "5",
            "lead_time_days": 1,
            "expiry_tracked": True,
        },
    ).json()
    pid = prod["id"]

    # 1. Purchase draft MUST NOT increase stock
    po = client.post(
        "/api/v1/purchases",
        headers=h,
        json={
            "invoice_no": "PO-100",
            "idempotency_key": "po-idem-1",
            "items": [
                {
                    "product_id": pid,
                    "quantity": "10",
                    "unit_cost": "40.00",
                    "batch_code": "BATCH-EARLY",
                    "expiry_date": (date.today() + timedelta(days=3)).isoformat(),
                }
            ],
        },
    )
    assert po.status_code == 201
    po_id = po.json()["id"]
    assert client.get(f"/api/v1/products/{pid}", headers=h).json()["stock_on_hand"] == "0.000"

    # 2. Receiving purchase increases stock exactly once
    recv = client.post(f"/api/v1/purchases/{po_id}/receive", headers=h)
    assert recv.status_code == 200
    assert recv.json()["status"] == "received"
    assert client.get(f"/api/v1/products/{pid}", headers=h).json()["stock_on_hand"] == "10.000"

    # Second receive attempt fails (409 Conflict)
    assert client.post(f"/api/v1/purchases/{po_id}/receive", headers=h).status_code == 409

    # Add a later-expiring batch of 10 units
    po2 = client.post(
        "/api/v1/purchases",
        headers=h,
        json={
            "invoice_no": "PO-101",
            "items": [
                {
                    "product_id": pid,
                    "quantity": "10",
                    "unit_cost": "42.00",
                    "batch_code": "BATCH-LATE",
                    "expiry_date": (date.today() + timedelta(days=20)).isoformat(),
                }
            ],
        },
    ).json()
    client.post(f"/api/v1/purchases/{po2['id']}/receive", headers=h)
    assert client.get(f"/api/v1/products/{pid}", headers=h).json()["stock_on_hand"] == "20.000"

    # 3. Negative stock blocked by default
    too_big = client.post(
        "/api/v1/sales",
        headers=h,
        json={"payment_mode": "cash", "items": [{"product_id": pid, "quantity": "25"}]},
    )
    assert too_big.status_code == 409
    assert too_big.json()["error_code"] == "insufficient_stock"

    # 4. Sale of 12 units deducts stock once AND consumes BATCH-EARLY first (FEFO)
    s_req = {
        "payment_mode": "upi",
        "idempotency_key": "sale-idem-1",
        "items": [{"product_id": pid, "quantity": "12"}],
    }
    s1 = client.post("/api/v1/sales", headers=h, json=s_req)
    assert s1.status_code == 201
    # Duplicate retry with same idempotency_key returns existing sale without deducting again!
    s1_dup = client.post("/api/v1/sales", headers=h, json=s_req)
    assert s1_dup.status_code == 201
    assert s1_dup.json()["id"] == s1.json()["id"]
    assert client.get(f"/api/v1/products/{pid}", headers=h).json()["stock_on_hand"] == "8.000"

    batches = {b["batch_code"]: Decimal(b["quantity_remaining"]) for b in client.get("/api/v1/inventory/batches", headers=h).json()}
    assert batches["BATCH-EARLY"] == Decimal("0.000")
    assert batches["BATCH-LATE"] == Decimal("8.000")

    # 5. Partial return of 2 units restores stock to 10
    ret = client.post(
        f"/api/v1/sales/{s1.json()['id']}/return",
        headers=h,
        json={"reason": "Damaged pack", "items": [{"product_id": pid, "quantity": "2"}]},
    )
    assert ret.status_code == 200
    assert ret.json()["status"] == "partially_returned"
    assert client.get(f"/api/v1/products/{pid}", headers=h).json()["stock_on_hand"] == "10.000"

    # 6. Voiding remaining 10 units restores stock to 20 (compensating entry, never deleted!)
    vd = client.post(
        f"/api/v1/sales/{s1.json()['id']}/void",
        headers=h,
        json={"reason": "Customer cancelled"},
    )
    assert vd.status_code == 200
    assert vd.json()["status"] == "voided"
    assert client.get(f"/api/v1/products/{pid}", headers=h).json()["stock_on_hand"] == "20.000"

    # Verify hand-calculated movement ledger sum equals 20.000
    movs = client.get(f"/api/v1/inventory/movements?product_id={pid}", headers=h).json()["items"]
    total_delta = sum((Decimal(m["quantity_delta"]) for m in movs), Decimal("0"))
    assert total_delta == Decimal("20.000")
