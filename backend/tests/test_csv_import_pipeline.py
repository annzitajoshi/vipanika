from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

from tests.conftest import register_and_auth


def _upload_and_commit(client, headers, dataset_type: str, csv_text: str, mode: str = "append"):
    prev = client.post(
        "/api/v1/import/preview",
        headers=headers,
        data={"dataset_type": dataset_type, "import_mode": mode},
        files={"file": (f"{dataset_type}.csv", csv_text.encode("utf-8"), "text/csv")},
    )
    assert prev.status_code == 200, prev.text
    pdata = prev.json()
    assert pdata["error_rows"] == 0, f"Unexpected errors for {dataset_type}: {pdata['errors']}"
    commit = client.post(f"/api/v1/import/batches/{pdata['batch_id']}/commit", headers=headers)
    assert commit.status_code == 200, commit.text
    return pdata, commit.json()


def test_import_templates_and_full_pipeline_reconciliation(client):
    ctx = register_and_auth(client, "import@example.com", "Malabar Fresh")
    h = ctx["headers"]

    templates = client.get("/api/v1/import/templates").json()
    assert len(templates) == 14
    dl = client.get("/api/v1/import/templates/products/download")
    assert dl.status_code == 200
    assert "sku,name,category" in dl.text

    # 1. Invalid CSV preview (missing column & bad price) must NOT commit
    bad_csv = "sku,name,category,unit,cost_price,selling_price,reorder_level,lead_time_days,expiry_tracked\n" \
              "BAD-1,Sugar,Groceries,kg,-5,50,10,2,false\n" \
              "BAD-1,Duplicate Sugar,Groceries,kg,30,50,10,2,false\n"
    prev_bad = client.post(
        "/api/v1/import/preview",
        headers=h,
        data={"dataset_type": "products", "import_mode": "append"},
        files={"file": ("products.csv", bad_csv.encode("utf-8"), "text/csv")},
    ).json()
    assert prev_bad["error_rows"] == 2
    assert client.get("/api/v1/products", headers=h).json()["total"] == 0

    err_csv = client.get(f"/api/v1/import/batches/{prev_bad['batch_id']}/errors?format=csv", headers=h)
    assert err_csv.status_code == 200
    assert "row_number,column_name" in err_csv.text

    # Missing required columns marks batch failed & blocks commit
    missing_col_prev = client.post(
        "/api/v1/import/preview",
        headers=h,
        data={"dataset_type": "products"},
        files={"file": ("products.csv", b"sku,name\nX1,Test\n", "text/csv")},
    ).json()
    assert missing_col_prev["status"] == "failed"
    assert client.post(f"/api/v1/import/batches/{missing_col_prev['batch_id']}/commit", headers=h).status_code == 422

    # 2. Valid end-to-end CSV import in dependency order
    today = date.today()
    _upload_and_commit(
        client,
        h,
        "products",
        "sku,name,category,unit,cost_price,selling_price,reorder_level,lead_time_days,expiry_tracked\n"
        "SKU-RICE,Ponni Rice 5kg,Grains,bag,250.00,320.00,5,3,false\n"
        "SKU-TEA,Kerala Tea 250g,Beverages,pack,90.00,130.00,8,2,true\n"
        "SKU-SOAP,Herbal Soap,Personal Care,unit,25.00,40.00,4,5,false\n",
    )
    _upload_and_commit(
        client,
        h,
        "customers",
        "customer_code,display_name,segment,created_at\n"
        f"C001,Asha Nair,regular,{(today - timedelta(days=90)).isoformat()}\n"
        f"C002,Ravi Menon,credit,{(today - timedelta(days=60)).isoformat()}\n",
    )
    _upload_and_commit(
        client,
        h,
        "inventory_opening",
        "sku,opening_quantity,as_of_date,unit_cost\n"
        f"SKU-RICE,50,{(today - timedelta(days=30)).isoformat()},250.00\n"
        f"SKU-TEA,40,{(today - timedelta(days=30)).isoformat()},90.00\n"
        f"SKU-SOAP,20,{(today - timedelta(days=30)).isoformat()},25.00\n",
    )
    _upload_and_commit(
        client,
        h,
        "purchases",
        "purchase_id,supplier_code,purchased_at,status\n"
        f"P001,SUP-1,{(today - timedelta(days=10)).isoformat()},received\n"
        f"P002,SUP-1,{(today - timedelta(days=5)).isoformat()},draft\n",
    )
    _upload_and_commit(
        client,
        h,
        "purchase_items",
        "purchase_id,sku,quantity_received,unit_cost\n"
        "P001,SKU-RICE,10,250.00\n"
        "P002,SKU-RICE,100,250.00\n",  # draft purchase must NOT add stock
    )
    _upload_and_commit(
        client,
        h,
        "sales",
        "sale_id,sold_at,customer_code,payment_mode,status,discount_total,tax_total\n"
        f"S001,{(today - timedelta(days=2)).isoformat()},C001,cash,completed,0.00,0.00\n"
        f"S002,{(today - timedelta(days=1)).isoformat()},C002,credit,completed,0.00,0.00\n",
    )
    _, sale_items_commit = _upload_and_commit(
        client,
        h,
        "sale_items",
        "sale_id,sku,quantity,unit_price,discount_amount,unit_cost_snapshot\n"
        "S001,SKU-RICE,5,320.00,0.00,250.00\n"
        "S001,SKU-TEA,2,130.00,10.00,90.00\n"
        "S002,SKU-TEA,3,130.00,0.00,90.00\n",
    )
    assert sale_items_commit["forecasts_marked_stale"] is True
    assert "Import completed" in sale_items_commit["message"]

    _upload_and_commit(
        client,
        h,
        "credit_payments",
        "payment_id,sale_id,customer_code,amount,paid_at\n"
        f"PAY-1,S002,C002,100.00,{today.isoformat()}\n",
    )
    _upload_and_commit(
        client,
        h,
        "expenses",
        "expense_id,category,amount,occurred_at,note\n"
        f"EXP-1,Electricity,500.00,{today.isoformat()},Monthly bill\n",
    )
    _upload_and_commit(
        client,
        h,
        "business_events",
        "event_id,name,start_date,end_date,category,uplift_assumption\n"
        f"EV-1,Onam,{(today + timedelta(days=10)).isoformat()},{(today + timedelta(days=15)).isoformat()},Grains,0.40\n",
    )

    # Reconcile stock balances:
    # SKU-RICE = 50 opening + 10 received PO - 5 sold = 55.000 (draft PO ignored!)
    # SKU-TEA  = 40 opening - 2 - 3 sold = 35.000
    # SKU-SOAP = 20 opening (non-moving!)
    inv = client.get("/api/v1/inventory/summary", headers=h).json()
    by_sku = {p["sku"]: p for p in inv["products"]}
    assert by_sku["SKU-RICE"]["on_hand_qty"] == "55.000"
    assert by_sku["SKU-TEA"]["on_hand_qty"] == "35.000"
    assert by_sku["SKU-SOAP"]["on_hand_qty"] == "20.000"
    assert "non_moving" in by_sku["SKU-SOAP"]["risk_flags"]

    # Reconcile analytics overview:
    # S001 net = 5*320 + (2*130 - 10) = 1600 + 250 = 1850
    # S002 net = 3*130 = 390
    # Total net sales = 2240.00
    # COGS = 5*250 + 5*90 = 1250 + 450 = 1700.00
    # Gross Profit = 540.00
    # Expenses = 500.00
    # Operating Profit = 40.00
    # Credit outstanding = 390 - 100 = 290.00
    ov = client.get("/api/v1/analytics/overview", headers=h).json()
    assert ov["revenue"]["current"] == "2240.00"
    assert ov["cogs"]["current"] == "1700.00"
    assert ov["gross_profit"]["current"] == "540.00"
    assert ov["expenses"]["current"] == "500.00"
    assert ov["estimated_operating_profit"]["current"] == "40.00"
    assert ov["receivables_outstanding"] == "290.00"


def test_two_businesses_can_import_same_business_csv(client):
    a = register_and_auth(client, "biz_a@example.com", "Store A")
    b = register_and_auth(client, "biz_b@example.com", "Store B")
    biz_csv = (
        "business_code,business_name,sector,location,timezone,currency,opening_days,opening_hours,region\n"
        "MFM-SHARED-01,Malabar Fresh Mart,grocery,Kochi,Asia/Kolkata,INR,\"Mon,Tue,Wed,Thu,Fri,Sat,Sun\",07:30-21:30,Kerala\n"
    )
    _upload_and_commit(client, a["headers"], "business", biz_csv)
    _, commit_b = _upload_and_commit(client, b["headers"], "business", biz_csv)
    assert commit_b["updated_count"] == 1
    assert commit_b["warning_count"] == 1
    biz_a = client.get("/api/v1/businesses/current", headers=a["headers"]).json()
    biz_b = client.get("/api/v1/businesses/current", headers=b["headers"]).json()
    assert biz_a["code"] == "MFM-SHARED-01"
    assert biz_b["code"].startswith("MFM-SHARED-01-")
    assert biz_b["name"] == "Malabar Fresh Mart"
