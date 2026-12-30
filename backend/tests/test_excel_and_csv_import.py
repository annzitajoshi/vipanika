from __future__ import annotations

import io
import json
from datetime import date, datetime

import openpyxl

from tests.conftest import register_and_auth


def _make_xlsx_bytes(sheets: dict[str, list[list[object]]]) -> bytes:
    wb = openpyxl.Workbook()
    first = True
    for name, rows in sheets.items():
        ws = wb.active if first else wb.create_sheet(title=name)
        if first:
            ws.title = name
            first = False
        for r in rows:
            ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    wb.close()
    return buf.getvalue()


def test_excel_multisheet_inspect_mapping_validation_and_commit(client):
    ctx = register_and_auth(client, "xlsx_user@example.com", "Excel Mart")
    h = ctx["headers"]

    # Build a realistic multi-sheet workbook with:
    # - Custom column names (item_code, product_name, purchase_price, mrp)
    # - Blank rows interspersed
    # - A second sheet for Customers with native Excel date cells
    # - One invalid row + duplicate SKU row on a dirty sheet
    xlsx_bytes = _make_xlsx_bytes(
        {
            "Catalog_Items": [
                ["item_code", "product_name", "category", "unit", "purchase_price", "mrp", "reorder_level", "lead_time_days", "expiry_tracked"],
                [None, None, None, None, None, None, None, None, None],  # blank row must be skipped
                ["EX-001", "Excel Rice 5kg", "Grains", "bag", 220.0, 290.0, 10, 3, False],
                ["EX-002", "Excel Tea 250g", "Beverages", "pack", 85.0, 120.0, 8, 2, True],
            ],
            "Shop_Customers": [
                ["customer_code", "display_name", "segment", "created_at"],
                ["EXC-1", "Anu Thomas", "regular", date(2026, 6, 15)],
                ["EXC-2", "Babu Nair", "credit", datetime(2026, 7, 1, 10, 30, 0)],
            ],
            "Dirty_Products": [
                ["sku", "name", "category", "unit", "cost_price", "selling_price", "reorder_level", "lead_time_days", "expiry_tracked"],
                ["BAD-X1", "Broken Price Item", "Grains", "kg", -10, 50, 5, 2, False],
                ["BAD-X1", "Duplicate SKU", "Grains", "kg", 20, 50, 5, 2, False],
            ],
        }
    )

    # 1. Inspect detects all 3 worksheets + suggests dataset types & column mappings
    insp = client.post(
        "/api/v1/import/inspect",
        headers=h,
        files={"file": ("store_data.xlsx", xlsx_bytes, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert insp.status_code == 200, insp.text
    idata = insp.json()
    assert idata["file_format"] == "xlsx"
    assert len(idata["sheets"]) == 3
    cat_sheet = idata["sheets"][0]
    assert cat_sheet["sheet_name"] == "Catalog_Items"
    assert cat_sheet["row_count"] == 2
    assert cat_sheet["suggested_dataset_type"] == "products"
    assert cat_sheet["suggested_mapping"]["item_code"] == "sku"
    assert cat_sheet["suggested_mapping"]["mrp"] == "selling_price"

    # 2. Preview & commit Catalog_Items using auto/explicit mapping
    prev_prod = client.post(
        "/api/v1/import/preview",
        headers=h,
        data={
            "dataset_type": "products",
            "import_mode": "append",
            "sheet_name": "Catalog_Items",
            "column_mapping": json.dumps(cat_sheet["suggested_mapping"]),
        },
        files={"file": ("store_data.xlsx", xlsx_bytes, "application/octet-stream")},
    )
    assert prev_prod.status_code == 200, prev_prod.text
    pdata = prev_prod.json()
    assert pdata["file_format"] == "xlsx"
    assert pdata["sheet_name"] == "Catalog_Items"
    assert pdata["error_rows"] == 0
    assert pdata["valid_rows"] == 2
    # Preview must NOT write products to DB
    assert client.get("/api/v1/products", headers=h).json()["total"] == 0

    comm_prod = client.post(f"/api/v1/import/batches/{pdata['batch_id']}/commit", headers=h).json()
    assert comm_prod["created_count"] == 2
    assert comm_prod["total_rows"] == 2
    assert comm_prod["error_rows"] == 0

    # 3. Preview & commit Shop_Customers (Excel native date/datetime cells)
    prev_cust = client.post(
        "/api/v1/import/preview",
        headers=h,
        data={"dataset_type": "auto", "sheet_name": "Shop_Customers"},
        files={"file": ("store_data.xlsx", xlsx_bytes, "application/octet-stream")},
    )
    assert prev_cust.status_code == 200, prev_cust.text
    cdata = prev_cust.json()
    assert cdata["dataset_type"] == "customers"
    assert cdata["error_rows"] == 0
    client.post(f"/api/v1/import/batches/{cdata['batch_id']}/commit", headers=h)
    assert client.get("/api/v1/customers", headers=h).json()["total"] == 2

    # 4. Dirty_Products sheet detects negative price + duplicate SKU & exports error CSV
    prev_dirty = client.post(
        "/api/v1/import/preview",
        headers=h,
        data={"dataset_type": "products", "sheet_name": "Dirty_Products"},
        files={"file": ("store_data.xlsx", xlsx_bytes, "application/octet-stream")},
    ).json()
    assert prev_dirty["error_rows"] == 2
    err_csv = client.get(f"/api/v1/import/batches/{prev_dirty['batch_id']}/errors?format=csv", headers=h)
    assert err_csv.status_code == 200
    assert "duplicate_in_file" in err_csv.text


def test_equivalent_excel_and_csv_produce_identical_results_and_large_xlsx(client):
    biz_csv = register_and_auth(client, "equiv_csv@example.com", "CSV Store")
    biz_xlsx = register_and_auth(client, "equiv_xlsx@example.com", "XLSX Store")

    csv_text = (
        "sku,name,category,unit,cost_price,selling_price,reorder_level,lead_time_days,expiry_tracked\n"
        "EQ-1,Coconut Oil 1L,Oils,bottle,170.00,215.00,10,4,true\n"
        "EQ-2,Banana Chips 250g,Snacks,pack,75.00,115.00,8,2,true\n"
    )
    xlsx_bytes = _make_xlsx_bytes(
        {
            "Products": [
                ["sku", "name", "category", "unit", "cost_price", "selling_price", "reorder_level", "lead_time_days", "expiry_tracked"],
                ["EQ-1", "Coconut Oil 1L", "Oils", "bottle", 170.0, 215.0, 10, 4, True],
                ["EQ-2", "Banana Chips 250g", "Snacks", "pack", 75.0, 115.0, 8, 2, True],
            ]
        }
    )

    p_csv = client.post(
        "/api/v1/import/preview",
        headers=biz_csv["headers"],
        data={"dataset_type": "products"},
        files={"file": ("products.csv", csv_text.encode("utf-8"), "text/csv")},
    ).json()
    client.post(f"/api/v1/import/batches/{p_csv['batch_id']}/commit", headers=biz_csv["headers"])

    p_xlsx = client.post(
        "/api/v1/import/preview",
        headers=biz_xlsx["headers"],
        data={"dataset_type": "products"},
        files={"file": ("products.xlsx", xlsx_bytes, "application/octet-stream")},
    ).json()
    client.post(f"/api/v1/import/batches/{p_xlsx['batch_id']}/commit", headers=biz_xlsx["headers"])

    list_csv = client.get("/api/v1/products", headers=biz_csv["headers"]).json()["items"]
    list_xlsx = client.get("/api/v1/products", headers=biz_xlsx["headers"]).json()["items"]
    assert [(i["sku"], i["cost_price"], i["selling_price"], i["expiry_tracked"]) for i in list_csv] == [
        (i["sku"], i["cost_price"], i["selling_price"], i["expiry_tracked"]) for i in list_xlsx
    ]

    # Unsupported & corrupted file checks
    bad_ext = client.post(
        "/api/v1/import/inspect",
        headers=biz_xlsx["headers"],
        files={"file": ("notes.txt", b"hello", "text/plain")},
    )
    assert bad_ext.status_code == 422

    corrupt_xlsx = client.post(
        "/api/v1/import/inspect",
        headers=biz_xlsx["headers"],
        files={"file": ("fake.xlsx", b"not-a-zip-file", "application/octet-stream")},
    )
    assert corrupt_xlsx.status_code == 422

    # Large 500-row Excel import
    large_rows: list[list[object]] = [
        ["sku", "name", "category", "unit", "cost_price", "selling_price", "reorder_level", "lead_time_days", "expiry_tracked"]
    ]
    for i in range(500):
        large_rows.append([f"LRG-{i:04d}", f"Bulk Item {i}", "Groceries", "unit", 50.0, 75.0, 5, 3, False])
    large_xlsx = _make_xlsx_bytes({"LargeCatalog": large_rows})
    p_large = client.post(
        "/api/v1/import/preview",
        headers=biz_xlsx["headers"],
        data={"dataset_type": "products"},
        files={"file": ("large.xlsx", large_xlsx, "application/octet-stream")},
    ).json()
    assert p_large["total_rows"] == 500
    assert p_large["valid_rows"] == 500
    c_large = client.post(f"/api/v1/import/batches/{p_large['batch_id']}/commit", headers=biz_xlsx["headers"]).json()
    assert c_large["created_count"] == 500
