from __future__ import annotations

from decimal import Decimal

from tests.conftest import register_and_auth


def test_health_and_openapi(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"
    oa = client.get("/api/v1/openapi.json")
    assert oa.status_code == 200
    assert "/api/v1/sales" in oa.json()["paths"]
    assert "/api/v1/import/preview" in oa.json()["paths"]
    assert "/api/v1/copilot/chat" in oa.json()["paths"]


def test_tenant_isolation_and_money_precision(client):
    a = register_and_auth(client, "owner_a@example.com", "Store Alpha")
    b = register_and_auth(client, "owner_b@example.com", "Store Beta")

    # Store A creates a product with decimal pricing that fails under binary float math
    pa = client.post(
        "/api/v1/products",
        headers=a["headers"],
        json={
            "sku": "RICE-01",
            "name": "Matta Rice 1kg",
            "category_name": "Grains",
            "unit": "kg",
            "cost_price": "0.10",
            "selling_price": "0.30",
            "reorder_level": "10",
            "lead_time_days": 3,
            "expiry_tracked": False,
        },
    )
    assert pa.status_code == 201, pa.text
    prod_a = pa.json()
    assert prod_a["cost_price"] == "0.10"
    assert prod_a["selling_price"] == "0.30"

    # Store B MUST NOT see Store A's product
    list_b = client.get("/api/v1/products", headers=b["headers"])
    assert list_b.status_code == 200
    assert list_b.json()["total"] == 0

    get_cross = client.get(f"/api/v1/products/{prod_a['id']}", headers=b["headers"])
    assert get_cross.status_code == 404

    patch_cross = client.patch(
        f"/api/v1/products/{prod_a['id']}",
        headers=b["headers"],
        json={"selling_price": "999.00"},
    )
    assert patch_cross.status_code == 404

    # Attempting to switch to Store A's business with Store B's token must be forbidden
    sw = client.post(f"/api/v1/businesses/{a['business_id']}/switch", headers=b["headers"])
    assert sw.status_code == 403

    # Exact decimal check on 3 units of 0.10 + 0.20 style math
    client.post(
        "/api/v1/inventory/opening-stock",
        headers=a["headers"],
        json={"product_id": prod_a["id"], "quantity": "10", "unit_cost": "0.10"},
    )
    sale = client.post(
        "/api/v1/sales",
        headers=a["headers"],
        json={
            "payment_mode": "cash",
            "items": [{"product_id": prod_a["id"], "quantity": "3", "unit_price": "0.10"}],
        },
    )
    assert sale.status_code == 201, sale.text
    assert sale.json()["total"] == "0.30"
    assert Decimal(sale.json()["items"][0]["line_net_amount"]) == Decimal("0.30")


def test_auth_required_and_invalid_token_rejected(client):
    assert client.get("/api/v1/products").status_code == 401
    assert client.get("/api/v1/products", headers={"Authorization": "Bearer invalid.jwt.token"}).status_code == 401
