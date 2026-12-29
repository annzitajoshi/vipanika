"""Load the Workstream 2 synthetic CSV dataset into a live running Vipanika API server.

Strictly uses the real /api/v1/import/preview -> /api/v1/import/batches/{id}/commit endpoints.
Idempotent: if demo@malabarfresh.example already exists, logs in and ensures data/recs are present.
"""
from __future__ import annotations

from pathlib import Path

import httpx


ROOT = Path(__file__).resolve().parents[1]
SAMPLE_DIR = ROOT / "data" / "sample"
BASE = "http://127.0.0.1:8000/api/v1"

EMAIL = "demo@malabarfresh.example"
PASSWORD = "demo1234"

IMPORT_ORDER = [
    ("business", "business.csv"),
    ("suppliers", "suppliers.csv"),
    ("products", "products.csv"),
    ("customers", "customers.csv"),
    ("inventory_opening", "inventory_opening.csv"),
    ("purchases", "purchases.csv"),
    ("purchase_items", "purchase_items.csv"),
    ("sales", "sales.csv"),
    ("sale_items", "sale_items.csv"),
    ("inventory_adjustments", "inventory_adjustments.csv"),
    ("stock_batches", "stock_batches.csv"),
    ("credit_payments", "credit_payments.csv"),
    ("expenses", "expenses.csv"),
    ("business_events", "business_events.csv"),
]


def main() -> None:
    with httpx.Client(timeout=60.0) as client:
        reg = client.post(
            f"{BASE}/auth/register",
            json={
                "email": EMAIL,
                "password": PASSWORD,
                "full_name": "Maya Nair",
                "business_name": "Malabar Fresh Mart",
                "sector": "grocery",
                "location": "Edappally, Kochi",
                "region": "Kerala",
                "timezone": "Asia/Kolkata",
                "currency": "INR",
            },
        )
        if reg.status_code == 201:
            token = reg.json()["access_token"]
            already_loaded = False
        else:
            login = client.post(f"{BASE}/auth/login", json={"email": EMAIL, "password": PASSWORD})
            login.raise_for_status()
            token = login.json()["access_token"]
            headers = {"Authorization": f"Bearer {token}"}
            prods = client.get(f"{BASE}/products", headers=headers).json()
            already_loaded = prods.get("total", 0) > 0

        headers = {"Authorization": f"Bearer {token}"}

        if not already_loaded:
            for ds_type, fname in IMPORT_ORDER:
                content = (SAMPLE_DIR / fname).read_bytes()
                prev = client.post(
                    f"{BASE}/import/preview",
                    headers=headers,
                    data={"dataset_type": ds_type, "import_mode": "append"},
                    files={"file": (fname, content, "text/csv")},
                )
                prev.raise_for_status()
                pdata = prev.json()
                assert pdata["error_rows"] == 0, f"Errors in {fname}: {pdata['errors'][:5]}"
                comm = client.post(f"{BASE}/import/batches/{pdata['batch_id']}/commit", headers=headers)
                comm.raise_for_status()
                print(f"Committed {fname}: {comm.json()['created_count']} created, {comm.json()['updated_count']} updated")

            recs = client.post(f"{BASE}/recommendations/refresh", headers=headers)
            recs.raise_for_status()
            print(f"Refreshed recommendations: {len(recs.json())} active")
        else:
            print("Demo account already populated; skipping CSV re-upload.")

        print(f"Ready! Sign in at http://127.0.0.1:5173 with {EMAIL} / {PASSWORD}")


if __name__ == "__main__":
    main()
