"""Workstream 2 — Deterministic Synthetic Data Generator for MSME Business Digital Twin.

Strictly follows the shared handoff contracts in docs/HANDOFF_CONTRACTS.md,
docs/DATA_DICTIONARY.md, and data/import_templates/*.csv (Section 20.2).

Archetype: Malabar Fresh Mart — Neighbourhood Grocery & General Store, Kochi, Kerala.
Window:    2026-04-01 through 2026-12-28 (272 days / ~9 months, as-of 2026-12-29).
Seed:      42 (100% reproducible).
Privacy:   All customer names, contacts, and supplier records are strictly fictional.
"""
from __future__ import annotations

import csv
import math
import random
import zipfile
from collections import defaultdict
from datetime import date, datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SAMPLE_DIR = ROOT / "data" / "sample"
SEED = 42
CENT = Decimal("0.01")
MILLI = Decimal("0.001")

WINDOW_START = date(2026, 4, 1)
WINDOW_END = date(2026, 12, 28)  # Yesterday relative to 2026-12-29
AS_OF_DATE = date(2026, 12, 29)
OPENING_DATE = date(2026, 3, 31)


def q2(val: Decimal | float | int | str) -> Decimal:
    return Decimal(str(val)).quantize(CENT, rounding=ROUND_HALF_UP)


def q3(val: Decimal | float | int | str) -> Decimal:
    return Decimal(str(val)).quantize(MILLI, rounding=ROUND_HALF_UP)


def write_csv(filename: str, fieldnames: list[str], rows: list[dict]) -> Path:
    SAMPLE_DIR.mkdir(parents=True, exist_ok=True)
    path = SAMPLE_DIR / filename
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, lineterminator="\n")
        writer.writeheader()
        for r in rows:
            writer.writerow({k: r.get(k, "") for k in fieldnames})
    return path


# ---------------------------------------------------------------------------
# Master definitions: 7 categories, 42 products, 6 suppliers, 36 customers
# ---------------------------------------------------------------------------
SUPPLIERS = [
    ("SUP-01", "Kochi Grain Wholesalers", "+91-0000000101", "orders@kochigrain.example", 3, "Net 15"),
    ("SUP-02", "Malabar Oil & Spice Co", "+91-0000000102", "supply@malabaroil.example", 4, "Net 15"),
    ("SUP-03", "Ernakulam Fresh Dairy", "+91-0000000103", "dispatch@ekmdairy.example", 1, "COD"),
    ("SUP-04", "Waynad Tea & Bev Distributors", "+91-0000000104", "sales@waynadbev.example", 3, "Net 10"),
    ("SUP-05", "Backwater Bakery & Snacks", "+91-0000000105", "hello@backwatersnacks.example", 2, "Net 7"),
    ("SUP-06", "Travancore Care & Home", "+91-0000000106", "trade@travcare.example", 5, "Net 30"),
]

# Tuple: (sku, name, category, unit, cost, sell, reorder, lead_time, expiry_tracked, safety, shelf_life, base_daily, behavior_tag)
# behavior_tag: normal | fast | slow | non_moving | low_stock | out_of_stock | excess | near_expiry
PRODUCTS = [
    # Grains & Staples (8)
    ("GRN-001", "Palakkadan Matta Rice 5kg", "Grains & Staples", "bag", "245.00", "310.00", "12", 3, "false", "5", "", 3.4, "fast"),
    ("GRN-002", "Ponni Boiled Rice 5kg", "Grains & Staples", "bag", "230.00", "290.00", "10", 3, "false", "4", "", 2.1, "normal"),
    ("GRN-003", "Basmati Rice Classic 1kg", "Grains & Staples", "pack", "110.00", "148.00", "10", 3, "false", "4", "", 1.5, "normal"),
    ("GRN-004", "Whole Wheat Atta 5kg", "Grains & Staples", "bag", "205.00", "255.00", "10", 3, "false", "4", "", 1.9, "normal"),
    ("GRN-005", "Puttu Podi 1kg", "Grains & Staples", "pack", "48.00", "68.00", "12", 3, "false", "4", "", 2.2, "fast"),
    ("GRN-006", "Toor Dal 1kg", "Grains & Staples", "pack", "128.00", "165.00", "8", 3, "false", "3", "", 1.4, "normal"),
    ("GRN-007", "Crystal Sugar 1kg", "Grains & Staples", "pack", "40.00", "49.00", "15", 3, "false", "5", "", 3.2, "low_stock"),
    ("GRN-008", "Organic Millet Mix 500g", "Grains & Staples", "pack", "95.00", "140.00", "4", 5, "false", "2", "", 0.08, "non_moving"),

    # Oils & Condiments (7)
    ("OIL-001", "Pure Coconut Oil 1L", "Oils & Condiments", "bottle", "172.00", "218.00", "10", 4, "true", "4", "180", 2.4, "fast"),
    ("OIL-002", "Sunflower Cooking Oil 1L", "Oils & Condiments", "pouch", "118.00", "148.00", "12", 4, "true", "4", "180", 2.0, "normal"),
    ("OIL-003", "Gingelly Sesame Oil 500ml", "Oils & Condiments", "bottle", "135.00", "178.00", "6", 4, "true", "2", "240", 0.9, "normal"),
    ("OIL-004", "Kashmiri Chilli Powder 200g", "Oils & Condiments", "pack", "88.00", "122.00", "8", 4, "true", "3", "270", 1.2, "normal"),
    ("OIL-005", "Turmeric Powder 200g", "Oils & Condiments", "pack", "42.00", "62.00", "8", 4, "true", "3", "300", 1.3, "normal"),
    ("OIL-006", "Malabar Black Pepper 100g", "Oils & Condiments", "pack", "74.00", "110.00", "5", 4, "true", "2", "365", 0.7, "normal"),
    ("OIL-007", "Tamarind Paste 250g", "Oils & Condiments", "jar", "58.00", "88.00", "5", 4, "true", "2", "180", 0.12, "slow"),

    # Dairy & Bakery (6)
    ("DRY-001", "Fresh Toned Milk 500ml", "Dairy & Bakery", "pouch", "24.00", "28.00", "20", 1, "true", "8", "3", 7.5, "fast"),
    ("DRY-002", "Set Curd Cup 400g", "Dairy & Bakery", "cup", "32.00", "40.00", "12", 1, "true", "5", "6", 3.6, "near_expiry"),
    ("DRY-003", "Salted Butter 100g", "Dairy & Bakery", "pack", "46.00", "58.00", "8", 1, "true", "3", "45", 1.5, "near_expiry"),
    ("DRY-004", "Fresh Paneer 200g", "Dairy & Bakery", "pack", "72.00", "95.00", "6", 1, "true", "3", "10", 1.1, "near_expiry"),
    ("DRY-005", "Whole Wheat Bread 400g", "Dairy & Bakery", "loaf", "34.00", "45.00", "10", 1, "true", "4", "4", 2.8, "normal"),
    ("DRY-006", "Rusk Toast Family Pack", "Dairy & Bakery", "pack", "45.00", "65.00", "6", 2, "true", "2", "60", 1.0, "normal"),

    # Beverages (6)
    ("BEV-001", "Wayanad Dust Tea 250g", "Beverages", "pack", "88.00", "125.00", "10", 3, "true", "4", "240", 2.0, "fast"),
    ("BEV-002", "Filter Coffee Powder 200g", "Beverages", "pack", "98.00", "138.00", "8", 3, "true", "3", "180", 1.4, "normal"),
    ("BEV-003", "Malt Health Drink 500g", "Beverages", "jar", "215.00", "268.00", "6", 3, "true", "2", "270", 0.9, "low_stock"),
    ("BEV-004", "Tender Coconut Water 200ml", "Beverages", "tetra", "22.00", "35.00", "12", 3, "true", "4", "90", 1.8, "normal"),
    ("BEV-005", "Fresh Lime Soda Bottle 750ml", "Beverages", "bottle", "28.00", "42.00", "10", 3, "true", "3", "120", 1.3, "excess"),
    ("BEV-006", "Premium Green Tea 25 Bags", "Beverages", "box", "125.00", "185.00", "4", 3, "true", "2", "300", 0.10, "slow"),

    # Snacks & Sweets (6)
    ("SNK-001", "Nendran Banana Chips 250g", "Snacks & Sweets", "pack", "78.00", "120.00", "10", 2, "true", "4", "45", 2.5, "fast"),
    ("SNK-002", "Mixture Spicy Namkeen 200g", "Snacks & Sweets", "pack", "42.00", "62.00", "8", 2, "true", "3", "60", 1.7, "normal"),
    ("SNK-003", "Cream Biscuits 120g", "Snacks & Sweets", "pack", "18.00", "25.00", "15", 2, "true", "5", "120", 3.1, "normal"),
    ("SNK-004", "Palada Payasam Mix 300g", "Snacks & Sweets", "pack", "68.00", "105.00", "8", 2, "true", "3", "180", 0.9, "low_stock"),
    ("SNK-005", "Cashew Nut Roasted 200g", "Snacks & Sweets", "pack", "185.00", "260.00", "5", 2, "true", "2", "150", 0.6, "near_expiry"),
    ("SNK-006", "Sugar-Free Date Bites 250g", "Snacks & Sweets", "box", "145.00", "210.00", "4", 2, "true", "2", "120", 0.05, "non_moving"),

    # Personal Care (5)
    ("PRC-001", "Ayurvedic Herbal Soap 100g", "Personal Care", "bar", "28.00", "42.00", "12", 5, "false", "4", "", 2.2, "normal"),
    ("PRC-002", "Coconut Hair Oil 200ml", "Personal Care", "bottle", "66.00", "92.00", "8", 5, "false", "3", "", 1.1, "normal"),
    ("PRC-003", "Herbal Toothpaste 150g", "Personal Care", "tube", "54.00", "76.00", "10", 5, "false", "3", "", 1.5, "normal"),
    ("PRC-004", "Anti-Dandruff Shampoo 180ml", "Personal Care", "bottle", "118.00", "162.00", "6", 5, "false", "2", "", 0.8, "out_of_stock"),
    ("PRC-005", "Sandalwood Talc 300g", "Personal Care", "tin", "96.00", "142.00", "4", 5, "false", "2", "", 0.14, "slow"),

    # Household Essentials (4)
    ("HSH-001", "Laundry Detergent Powder 1kg", "Household Essentials", "pack", "72.00", "98.00", "10", 5, "false", "4", "", 1.8, "normal"),
    ("HSH-002", "Dishwash Liquid Lemon 500ml", "Household Essentials", "bottle", "76.00", "108.00", "8", 5, "false", "3", "", 1.3, "normal"),
    ("HSH-003", "Floor Cleaner Pine 1L", "Household Essentials", "bottle", "82.00", "120.00", "6", 5, "false", "2", "", 0.9, "excess"),
    ("HSH-004", "Brass Lamp Oil Refill 1L", "Household Essentials", "bottle", "148.00", "210.00", "4", 5, "false", "2", "", 0.06, "non_moving"),
]

CATEGORY_SUPPLIER = {
    "Grains & Staples": "SUP-01",
    "Oils & Condiments": "SUP-02",
    "Dairy & Bakery": "SUP-03",
    "Beverages": "SUP-04",
    "Snacks & Sweets": "SUP-05",
    "Personal Care": "SUP-06",
    "Household Essentials": "SUP-06",
}

FIRST_NAMES = [
    "Asha", "Ravi", "Meera", "Arjun", "Lakshmi", "Suresh", "Divya", "Vijay",
    "Ananya", "Kiran", "Nisha", "Pradeep", "Reshma", "Manoj", "Sneha", "Rajesh",
    "Priya", "Biju", "Kavya", "Ajith", "Geetha", "Santhosh", "Deepa", "Nikhil",
    "Vidya", "Harish", "Sruthi", "Vinod", "Maya", "Gokul", "Revathi", "Ramesh",
    "Aswathy", "Faisal", "Roshni", "Thomas",
]
LAST_NAMES = [
    "Nair", "Menon", "Krishnan", "Pillai", "Kurian", "Joseph", "Varma", "Shetty",
    "Mathew", "Nambiar", "Warrier", "George", "Rajan", "Babu", "Hameed", "Varghese",
]

# Business events: past events drive realistic category-specific uplift; future events drive Festival Planner
EVENTS = [
    ("EV-001", "Vishu Festival", "2026-04-12", "2026-04-16", "Grains & Staples", "0.55", "festival", "Kerala", "Traditional Vishu Sadya demand."),
    ("EV-002", "Vishu Sweets & Oil", "2026-04-12", "2026-04-16", "Oils & Condiments", "0.45", "festival", "Kerala", "Higher coconut oil and spice demand."),
    ("EV-003", "School Reopening Week", "2026-05-29", "2026-06-05", "Snacks & Sweets", "0.35", "local_event", "Kerala", "Tiffin snacks and biscuits boost."),
    ("EV-004", "School Reopening Drinks", "2026-05-29", "2026-06-05", "Beverages", "0.30", "local_event", "Kerala", "Health drinks and morning beverages."),
    ("EV-005", "Onam Harvest Peak", "2026-08-22", "2026-08-28", "Grains & Staples", "0.85", "festival", "Kerala", "Peak Sadya season for rice & dal."),
    ("EV-006", "Onam Chips & Payasam", "2026-08-22", "2026-08-28", "Snacks & Sweets", "0.95", "festival", "Kerala", "Banana chips & payasam mix surge."),
    ("EV-007", "Onam Oils & Spices", "2026-08-22", "2026-08-28", "Oils & Condiments", "0.60", "festival", "Kerala", "Cooking oil and spices peak."),
    ("EV-008", "Christmas & Year-End", "2026-12-20", "2026-12-26", "Dairy & Bakery", "0.60", "festival", "Kerala", "Baking butter, bread, and curd peak."),
    ("EV-009", "Christmas Beverages", "2026-12-20", "2026-12-26", "Beverages", "0.50", "festival", "Kerala", "Guests & celebration drink demand."),
    ("EV-013", "Eid Mubarak", "2026-05-25", "2026-05-28", "Snacks & Sweets", "0.55", "festival", "Kerala", "Festive biryani & sweet nuts demand."),
    # Upcoming events (after 2026-12-29) for Festival Planner & Recommendations
    ("EV-010", "New Year Weekend", "2026-12-30", "2027-01-03", "Snacks & Sweets", "0.45", "promotion", "Kerala", "New Year gathering snacks promotion."),
    ("EV-011", "Pongal / Makaravilakku", "2027-01-13", "2027-01-17", "Grains & Staples", "0.50", "festival", "Kerala", "Rice, sugar, and staples seasonal uplift."),
    ("EV-012", "Local Temple Festival", "2027-01-22", "2027-01-26", "Beverages", "0.35", "local_event", "Ernakulam", "Expected footfall surge near store."),
]


def _event_multiplier(d: date, category: str) -> float:
    mult = 1.0
    for _eid, _name, sd_s, ed_s, cat, up_s, etype, _reg, _note in EVENTS:
        if etype == "closure":
            continue
        sd = date.fromisoformat(sd_s)
        ed = date.fromisoformat(ed_s)
        if sd <= d <= ed and cat == category:
            mult += float(up_s)
    return mult


def _weekday_multiplier(d: date) -> float:
    # Mon=0 .. Sun=6; typical neighbourhood grocery pattern
    return [0.95, 0.85, 0.88, 0.96, 1.15, 1.32, 1.24][d.weekday()]


def main() -> None:
    rng = random.Random(SEED)

    # 1. business.csv
    business_rows = [
        {
            "business_code": "MFM-KOCHI-01",
            "business_name": "Malabar Fresh Mart",
            "sector": "grocery",
            "location": "Edappally, Kochi",
            "timezone": "Asia/Kolkata",
            "currency": "INR",
            "opening_days": "Mon,Tue,Wed,Thu,Fri,Sat,Sun",
            "opening_hours": "07:30-21:30",
            "region": "Kerala",
        }
    ]

    # 2. suppliers.csv
    supplier_rows = [
        {
            "supplier_code": s[0],
            "name": s[1],
            "phone": s[2],
            "email": s[3],
            "lead_time_days": s[4],
            "payment_terms": s[5],
        }
        for s in SUPPLIERS
    ]

    # 3. products.csv
    product_rows = []
    prod_meta = {}
    for p in PRODUCTS:
        (sku, name, cat, unit, cost, sell, reorder, lead, exp, safety, shelf, base_daily, tag) = p
        product_rows.append(
            {
                "sku": sku,
                "name": name,
                "category": cat,
                "unit": unit,
                "cost_price": cost,
                "selling_price": sell,
                "reorder_level": reorder,
                "lead_time_days": lead,
                "expiry_tracked": exp,
                "brand": "Malabar Choice" if rng.random() < 0.4 else "Demo Local",
                "barcode": f"890000{len(product_rows)+1001:06d}",
                "safety_stock": safety,
                "shelf_life_days": shelf,
            }
        )
        prod_meta[sku] = {
            "name": name,
            "category": cat,
            "unit": unit,
            "cost": Decimal(cost),
            "sell": Decimal(sell),
            "reorder": int(reorder),
            "lead": int(lead),
            "expiry_tracked": exp == "true",
            "base_daily": float(base_daily),
            "tag": tag,
        }

    # 4. customers.csv (36 fictional customers)
    customer_rows = []
    cust_segments: dict[str, str] = {}
    for idx in range(36):
        code = f"CUST-{idx+1:03d}"
        fname = FIRST_NAMES[idx]
        lname = LAST_NAMES[idx % len(LAST_NAMES)]
        if idx < 8:
            seg = "credit"
        elif idx < 16:
            seg = "vip"
        elif idx < 28:
            seg = "regular"
        else:
            seg = "occasional"
        created_offset = rng.randint(180, 320)
        created_d = WINDOW_END - timedelta(days=created_offset)
        customer_rows.append(
            {
                "customer_code": code,
                "display_name": f"{fname} {lname} (Demo)",
                "segment": seg,
                "created_at": created_d.isoformat(),
                "phone": f"+91-00000{idx+10000:05d}",
                "email": f"demo.cust{idx+1:03d}@example.invalid",
                "contact_preference": "whatsapp" if idx % 3 != 0 else "sms",
            }
        )
        cust_segments[code] = seg

    # Track live stock ledger simulation so ZERO negative stock occurs!
    stock: dict[str, int] = {}
    opening_rows: list[dict] = []
    purchase_rows: list[dict] = []
    purchase_item_rows: list[dict] = []
    sale_rows: list[dict] = []
    sale_item_rows: list[dict] = []
    adj_rows: list[dict] = []
    batch_rows: list[dict] = []
    credit_pay_rows: list[dict] = []
    expense_rows: list[dict] = []

    purchase_seq = 1
    sale_seq = 1
    adj_seq = 1
    pay_seq = 1
    exp_seq = 1

    def record_purchase(p_date: date, supplier_code: str, lines: list[tuple[str, int, Decimal, str | None, date | None]], status: str = "received") -> None:
        nonlocal purchase_seq
        pid = f"PO-{purchase_seq:04d}"
        purchase_seq += 1
        purchase_rows.append(
            {
                "purchase_id": pid,
                "supplier_code": supplier_code,
                "purchased_at": f"{p_date.isoformat()}T09:00:00+05:30",
                "status": status,
                "received_at": f"{p_date.isoformat()}T11:30:00+05:30" if status == "received" else "",
                "invoice_no": pid,
                "notes": "Synthetic restock" if status == "received" else "Pending supplier delivery (draft)",
            }
        )
        for sku, qty, cost, bcode, exp_d in lines:
            purchase_item_rows.append(
                {
                    "purchase_id": pid,
                    "sku": sku,
                    "quantity_received": str(qty),
                    "unit_cost": f"{q2(cost):.2f}",
                    "batch_code": bcode or "",
                    "expiry_date": exp_d.isoformat() if exp_d else "",
                }
            )
            if status == "received":
                stock[sku] = stock.get(sku, 0) + qty

    # 5. Opening stock as of 2026-03-31
    for sku, meta in prod_meta.items():
        if meta["tag"] == "excess":
            qty = 220
        elif meta["tag"] == "non_moving":
            qty = 18
        elif meta["tag"] == "slow":
            qty = 45
        elif meta["tag"] == "out_of_stock":
            qty = 24
        elif meta["tag"] == "low_stock":
            qty = max(25, int(meta["base_daily"] * 12))
        else:
            qty = max(25, int(meta["base_daily"] * 18))
        stock[sku] = qty
        opening_rows.append(
            {
                "sku": sku,
                "opening_quantity": str(qty),
                "as_of_date": OPENING_DATE.isoformat(),
                "unit_cost": f"{q2(meta['cost']):.2f}",
                "batch_code": f"OPEN-{sku}" if meta["expiry_tracked"] else "",
                "expiry_date": "",
            }
        )

    # 6. Simulate day-by-day purchases, sales, adjustments & expenses across 2026-04-01 .. 2026-12-28
    # Keep track of credit sales so we can build exact ageing buckets!
    credit_sales_tracker: list[dict] = []

    # Pre-assign a slight cost inflation on 2 SKUs in Dec 2026 to trigger margin erosion / price review
    cost_override_dec = {
        "OIL-001": Decimal("188.00"),  # coconut oil supplier hike in Dec
        "GRN-001": Decimal("262.00"),  # rice supplier hike in Dec
    }

    current_d = WINDOW_START
    while current_d <= WINDOW_END:
        days_until_end = (WINDOW_END - current_d).days

        # Automatic supplier replenishment for normal/fast products (suppress for engineered edge cases late in window!)
        by_supplier: dict[str, list[tuple[str, int, Decimal, str | None, date | None]]] = defaultdict(list)
        for sku, meta in prod_meta.items():
            tag = meta["tag"]
            sup = CATEGORY_SUPPLIER[meta["category"]]
            cur_cost = cost_override_dec.get(sku, meta["cost"]) if current_d >= date(2026, 12, 1) else meta["cost"]

            # Stop restocking engineered edge cases near the end so they naturally finish in target states
            if tag in {"non_moving", "slow"}:
                continue
            if tag == "excess":
                # Deliberately over-order excess-stock SKUs once ~15 days before end
                if current_d == WINDOW_END - timedelta(days=15):
                    by_supplier[sup].append((sku, 140, cur_cost, f"B-{sku}-EXCESS" if meta["expiry_tracked"] else None, current_d + timedelta(days=180) if meta["expiry_tracked"] else None))
                elif stock[sku] <= 60:
                    by_supplier[sup].append((sku, 160, cur_cost, f"B-{sku}-{current_d.strftime('%m%d')}" if meta["expiry_tracked"] else None, current_d + timedelta(days=180) if meta["expiry_tracked"] else None))
                continue
            if tag == "out_of_stock" and days_until_end <= 40:
                continue
            if tag == "low_stock" and days_until_end <= 14:
                continue

            trigger = meta["reorder"] + int(meta["base_daily"] * max(meta["lead"], 2))
            if stock[sku] <= trigger:
                target_days = 14 if meta["category"] != "Dairy & Bakery" else 5
                order_qty = max(12, int(meta["base_daily"] * target_days))
                bcode = f"B-{sku}-{current_d.strftime('%m%d')}" if meta["expiry_tracked"] else None
                exp_d = None
                if meta["expiry_tracked"]:
                    # Ordinary historical batches have healthy future expiry
                    shelf = 90 if meta["category"] != "Dairy & Bakery" else 12
                    exp_d = current_d + timedelta(days=shelf)
                by_supplier[sup].append((sku, order_qty, cur_cost, bcode, exp_d))

        for sup, lines in by_supplier.items():
            record_purchase(current_d, sup, lines, status="received")

        # Simulate daily customer baskets (6–18 invoices per day depending on weekday/events)
        wk_mult = _weekday_multiplier(current_d)
        base_orders = int(round(9 * wk_mult + rng.uniform(-1.5, 2.5)))
        if date(2026, 8, 22) <= current_d <= date(2026, 8, 28):
            base_orders = int(base_orders * 1.45)  # Onam week footfall
        elif date(2026, 12, 20) <= current_d <= date(2026, 12, 26):
            base_orders = int(base_orders * 1.25)  # Christmas week
        base_orders = max(4, base_orders)

        # Decide which SKU lines are sold today
        daily_qty_to_sell: dict[str, int] = {}
        for sku, meta in prod_meta.items():
            tag = meta["tag"]
            # Non-moving: ZERO sales in last 45 days (early small sales only)
            if tag == "non_moving":
                if days_until_end <= 45 or rng.random() > 0.05:
                    continue
                qty = 1
            elif tag == "slow":
                if rng.random() > 0.09:
                    continue
                qty = 1
            else:
                lam = meta["base_daily"] * wk_mult * _event_multiplier(current_d, meta["category"])
                # Mild organic growth across months + promo spike
                month_idx = (current_d.year - 2026) * 12 + current_d.month - 4
                lam *= 1.0 + (month_idx * 0.015)
                if current_d.day in {1, 2, 15}:
                    lam *= 1.18  # payday bump
                # Slight decline for a product to test declining_sales rec
                if sku == "BEV-004" and current_d >= date(2026, 11, 20):
                    lam *= 0.45
                qty = max(0, int(round(rng.gauss(lam, max(0.6, math.sqrt(lam))))))

            # Clamp to available stock so inventory NEVER goes negative
            if qty > 0 and stock[sku] > 0:
                if tag == "low_stock" and days_until_end <= 14:
                    # Ensure we leave small positive qty <= reorder_level
                    max_allowed = max(0, stock[sku] - max(2, meta["reorder"] // 2))
                    qty = min(qty, max_allowed)
                else:
                    qty = min(qty, stock[sku])
                if qty > 0:
                    daily_qty_to_sell[sku] = qty

        # Distribute daily quantities into invoices with realistic co-purchase & festival basket affinities
        sku_chunks: dict[str, list[int]] = defaultdict(list)
        for sku, q in daily_qty_to_sell.items():
            rem = q
            while rem > 0:
                chunk = min(rem, rng.randint(1, 2))
                sku_chunks[sku].append(chunk)
                rem -= chunk

        buckets: list[list[tuple[str, int]]] = [[] for _ in range(max(base_orders, 6))]
        b_cursor = 0

        def _place_combo(combo_skus: tuple[str, ...], prob: float) -> None:
            nonlocal b_cursor
            while all(sku_chunks[s] for s in combo_skus):
                if rng.random() > prob:
                    break
                target_b = buckets[b_cursor % len(buckets)]
                for s in combo_skus:
                    target_b.append((s, sku_chunks[s].pop()))
                b_cursor += 1

        # Festival-specific combinations (higher co-purchase affinity on event dates)
        if date(2026, 8, 22) <= current_d <= date(2026, 8, 28):  # Onam
            _place_combo(("GRN-001", "GRN-006", "SNK-001"), 0.85)
            _place_combo(("SNK-001", "SNK-004"), 0.85)
        elif date(2026, 4, 12) <= current_d <= date(2026, 4, 16):  # Vishu
            _place_combo(("GRN-001", "OIL-001", "OIL-005"), 0.85)
        elif date(2026, 5, 25) <= current_d <= date(2026, 5, 28):  # Eid
            _place_combo(("GRN-003", "SNK-005", "BEV-001"), 0.85)
        elif date(2026, 12, 20) <= current_d <= date(2026, 12, 26):  # Christmas
            _place_combo(("DRY-003", "DRY-005", "BEV-002"), 0.85)

        # Strong everyday grocery associations
        _place_combo(("BEV-001", "GRN-007"), 0.72)  # Tea + Sugar
        _place_combo(("DRY-005", "DRY-003"), 0.70)  # Bread + Butter
        _place_combo(("GRN-001", "GRN-006"), 0.68)  # Matta Rice + Toor Dal
        _place_combo(("OIL-001", "OIL-004"), 0.65)  # Coconut Oil + Chilli Powder

        # Moderate associations
        _place_combo(("BEV-001", "SNK-003"), 0.45)  # Tea + Cream Biscuits
        _place_combo(("DRY-001", "DRY-005"), 0.42)  # Milk + Bread
        _place_combo(("OIL-001", "OIL-005"), 0.40)  # Coconut Oil + Turmeric

        # Remaining chunks distributed across invoices (including solo-item runs)
        leftover: list[tuple[str, int]] = []
        for s, ch_list in sku_chunks.items():
            for ch in ch_list:
                leftover.append((s, ch))
        rng.shuffle(leftover)
        for s_code, q_val in leftover:
            # Keep some solo milk/household purchases as standalone single-item invoices
            if s_code in {"DRY-001", "HSH-001", "PRC-003"} and rng.random() < 0.35:
                buckets.append([(s_code, q_val)])
            else:
                buckets[b_cursor % len(buckets)].append((s_code, q_val))
                b_cursor += 1

        for inv_items in buckets:
            if not inv_items:
                continue
            # Merge duplicate SKUs in same invoice
            merged: dict[str, int] = defaultdict(int)
            for s_code, q in inv_items:
                merged[s_code] += q

            # Pick customer (weighted toward VIP/regular/credit)
            r_val = rng.random()
            if r_val < 0.22:
                cust_code = f"CUST-{rng.randint(1, 8):03d}"  # credit segment
            elif r_val < 0.52:
                cust_code = f"CUST-{rng.randint(9, 16):03d}"  # vip
            elif r_val < 0.85:
                cust_code = f"CUST-{rng.randint(17, 28):03d}"  # regular
            else:
                cust_code = f"CUST-{rng.randint(29, 36):03d}"  # occasional

            seg = cust_segments[cust_code]
            pm_roll = rng.random()
            if seg == "credit" and pm_roll < 0.42:
                pm = "credit"
            elif pm_roll < 0.45:
                pm = "upi"
            elif pm_roll < 0.82:
                pm = "cash"
            else:
                pm = "card"

            sid = f"SAL-{sale_seq:05d}"
            sale_seq += 1
            hour = rng.randint(8, 20)
            minute = rng.randint(0, 59)
            sold_at_str = f"{current_d.isoformat()}T{hour:02d}:{minute:02d}:00+05:30"
            due_date = (current_d + timedelta(days=15)) if pm == "credit" else None

            inv_total = Decimal("0.00")
            inv_disc = Decimal("0.00")
            # Slight discount promotion in Dec on beverages/snacks to contrast margin
            for sku, qty in merged.items():
                meta = prod_meta[sku]
                cur_cost = cost_override_dec.get(sku, meta["cost"]) if current_d >= date(2026, 12, 1) else meta["cost"]
                unit_price = meta["sell"]
                gross = q2(Decimal(qty) * unit_price)
                disc = Decimal("0.00")
                if current_d >= date(2026, 12, 10) and meta["category"] in {"Snacks & Sweets", "Beverages"} and rng.random() < 0.35:
                    disc = q2(gross * Decimal("0.08"))
                elif rng.random() < 0.08:
                    disc = q2(gross * Decimal("0.05"))
                inv_disc = q2(inv_disc + disc)
                inv_total = q2(inv_total + (gross - disc))
                sale_item_rows.append(
                    {
                        "sale_id": sid,
                        "sku": sku,
                        "quantity": str(qty),
                        "unit_price": f"{q2(unit_price):.2f}",
                        "discount_amount": f"{disc:.2f}",
                        "unit_cost_snapshot": f"{q2(cur_cost):.2f}",
                        "tax_amount": "0.00",
                    }
                )
                stock[sku] -= qty

            sale_rows.append(
                {
                    "sale_id": sid,
                    "sold_at": sold_at_str,
                    "customer_code": cust_code,
                    "payment_mode": pm,
                    "status": "completed",
                    "discount_total": f"{inv_disc:.2f}",
                    "tax_total": "0.00",
                    "invoice_no": sid,
                    "due_date": due_date.isoformat() if due_date else "",
                    "notes": "Demo POS transaction",
                }
            )
            if pm == "credit":
                credit_sales_tracker.append(
                    {
                        "sale_id": sid,
                        "customer_code": cust_code,
                        "sold_at": current_d,
                        "due_date": due_date,
                        "total": inv_total,
                    }
                )

        # Occasional damage/shrinkage adjustment (~2 times a month)
        if current_d.day in {11, 25} and stock["DRY-005"] >= 3:
            adj_rows.append(
                {
                    "adjustment_id": f"ADJ-{adj_seq:04d}",
                    "sku": "DRY-005",
                    "quantity_delta": "-1",
                    "reason": "Damaged loaf expired shelf check",
                    "occurred_at": f"{current_d.isoformat()}T19:00:00+05:30",
                    "movement_type": "damage",
                    "unit_cost": f"{prod_meta['DRY-005']['cost']:.2f}",
                }
            )
            stock["DRY-005"] -= 1
            adj_seq += 1

        # Monthly operating expenses on the 5th of each month
        if current_d.day == 5:
            monthly_items = [
                ("Rent", "18000.00", "Shop monthly lease"),
                ("Staff Wages", "24000.00", "2 store assistants salary"),
                ("Electricity", f"{q2(rng.uniform(3200, 4400)):.2f}", "Refrigeration & lighting bill"),
                ("Internet & POS", "1200.00", "Broadband & billing software"),
                ("Delivery & Fuel", f"{q2(rng.uniform(1500, 2600)):.2f}", "Local supply pickup"),
                ("Packaging", f"{q2(rng.uniform(900, 1500)):.2f}", "Carry bags & paper wraps"),
            ]
            for cat, amt, note in monthly_items:
                expense_rows.append(
                    {
                        "expense_id": f"EXP-{exp_seq:04d}",
                        "category": cat,
                        "amount": amt,
                        "occurred_at": f"{current_d.isoformat()}T10:00:00+05:30",
                        "note": note,
                    }
                )
                exp_seq += 1

        current_d += timedelta(days=1)

    # Guarantee exact out_of_stock state on PRC-004 (shampoo) via explicit sale/writeoff if any remains
    if stock["PRC-004"] > 0:
        rem = stock["PRC-004"]
        adj_rows.append(
            {
                "adjustment_id": f"ADJ-{adj_seq:04d}",
                "sku": "PRC-004",
                "quantity_delta": str(-rem),
                "reason": "Final damaged lot clearance (out of stock)",
                "occurred_at": f"{WINDOW_END.isoformat()}T18:00:00+05:30",
                "movement_type": "damage",
                "unit_cost": f"{prod_meta['PRC-004']['cost']:.2f}",
            }
        )
        stock["PRC-004"] = 0
        adj_seq += 1

    # Add 2 DRAFT purchase orders (must NOT increase stock!)
    record_purchase(
        WINDOW_END,
        "SUP-01",
        [("GRN-007", 25, prod_meta["GRN-007"]["cost"], None, None)],
        status="draft",
    )
    record_purchase(
        WINDOW_END,
        "SUP-06",
        [("PRC-004", 20, prod_meta["PRC-004"]["cost"], None, None)],
        status="draft",
    )

    # 7. Stock batches for expiry-tracked products (including 4 deliberate NEAR-EXPIRY batches!)
    near_expiry_schedule = {
        "DRY-002": AS_OF_DATE + timedelta(days=3),   # Set Curd expiring in 3 days (critical!)
        "DRY-004": AS_OF_DATE + timedelta(days=5),   # Fresh Paneer expiring in 5 days
        "DRY-003": AS_OF_DATE + timedelta(days=9),   # Salted Butter expiring in 9 days
        "SNK-005": AS_OF_DATE + timedelta(days=12),  # Cashew Nut expiring in 12 days
    }
    for sku, meta in prod_meta.items():
        if not meta["expiry_tracked"]:
            continue
        rem = max(0, stock[sku])
        if rem == 0:
            continue
        if sku in near_expiry_schedule:
            exp_d = near_expiry_schedule[sku]
            batch_qty = min(rem, 8 if sku != "SNK-005" else 5)
            batch_rows.append(
                {
                    "batch_code": f"EXP-{sku}-NEAR",
                    "sku": sku,
                    "quantity_remaining": str(batch_qty),
                    "received_at": (WINDOW_END - timedelta(days=10)).isoformat(),
                    "expiry_date": exp_d.isoformat(),
                    "unit_cost": f"{q2(meta['cost']):.2f}",
                    "quantity_received": str(batch_qty + 4),
                }
            )
            if rem > batch_qty:
                batch_rows.append(
                    {
                        "batch_code": f"FRESH-{sku}-01",
                        "sku": sku,
                        "quantity_remaining": str(rem - batch_qty),
                        "received_at": (WINDOW_END - timedelta(days=1)).isoformat(),
                        "expiry_date": (AS_OF_DATE + timedelta(days=60)).isoformat(),
                        "unit_cost": f"{q2(meta['cost']):.2f}",
                        "quantity_received": str(rem - batch_qty),
                    }
                )
        else:
            batch_rows.append(
                {
                    "batch_code": f"FRESH-{sku}-01",
                    "sku": sku,
                    "quantity_remaining": str(rem),
                    "received_at": (WINDOW_END - timedelta(days=3)).isoformat(),
                    "expiry_date": (AS_OF_DATE + timedelta(days=90)).isoformat(),
                    "unit_cost": f"{q2(meta['cost']):.2f}",
                    "quantity_received": str(rem),
                }
            )

    # 8. Credit payments — engineer realistic mix: settled, partial, and ALL ageing buckets!
    # Keep oldest unpaid charges across 60+, 31-60, 8-30, 1-7, and current as of 2026-12-29
    credit_sales_tracker.sort(key=lambda c: c["due_date"])
    target_unpaid_buckets = {"60_plus": 0, "31_60": 0, "8_30": 0, "1_7": 0, "current": 0}
    for cs in credit_sales_tracker:
        days_overdue = (AS_OF_DATE - cs["due_date"]).days
        if days_overdue > 60:
            bkey = "60_plus"
        elif days_overdue > 30:
            bkey = "31_60"
        elif days_overdue > 7:
            bkey = "8_30"
        elif days_overdue > 0:
            bkey = "1_7"
        else:
            bkey = "current"

        # Leave 2 unpaid/partial invoices per overdue bucket and 4 in current
        cap = 4 if bkey == "current" else 2
        if target_unpaid_buckets[bkey] < cap:
            target_unpaid_buckets[bkey] += 1
            # Partial payment on half of them
            if target_unpaid_buckets[bkey] % 2 == 0 and cs["total"] > Decimal("100"):
                pay_amt = q2(cs["total"] * Decimal("0.40"))
                pay_date = min(WINDOW_END, cs["sold_at"] + timedelta(days=12))
                credit_pay_rows.append(
                    {
                        "payment_id": f"PAY-{pay_seq:04d}",
                        "sale_id": cs["sale_id"],
                        "customer_code": cs["customer_code"],
                        "amount": f"{pay_amt:.2f}",
                        "paid_at": f"{pay_date.isoformat()}T15:00:00+05:30",
                        "payment_mode": "upi",
                        "notes": "Partial repayment (demo)",
                    }
                )
                pay_seq += 1
        else:
            # Fully settled invoice
            pay_date = min(WINDOW_END, cs["sold_at"] + timedelta(days=rng.randint(3, 18)))
            credit_pay_rows.append(
                {
                    "payment_id": f"PAY-{pay_seq:04d}",
                    "sale_id": cs["sale_id"],
                    "customer_code": cs["customer_code"],
                    "amount": f"{q2(cs['total']):.2f}",
                    "paid_at": f"{pay_date.isoformat()}T14:00:00+05:30",
                    "payment_mode": rng.choice(["upi", "cash"]),
                    "notes": "Full settlement (demo)",
                }
            )
            pay_seq += 1

    # 9. business_events.csv
    event_rows = [
        {
            "event_id": e[0],
            "name": e[1],
            "start_date": e[2],
            "end_date": e[3],
            "category": e[4],
            "uplift_assumption": e[5],
            "event_type": e[6],
            "region": e[7],
            "notes": e[8],
        }
        for e in EVENTS
    ]

    # Write ALL 14 CSV files matching exact template headers!
    files_spec = [
        ("business.csv", ["business_code", "business_name", "sector", "location", "timezone", "currency", "opening_days", "opening_hours", "region"], business_rows),
        ("suppliers.csv", ["supplier_code", "name", "phone", "email", "lead_time_days", "payment_terms"], supplier_rows),
        ("products.csv", ["sku", "name", "category", "unit", "cost_price", "selling_price", "reorder_level", "lead_time_days", "expiry_tracked", "brand", "barcode", "safety_stock", "shelf_life_days"], product_rows),
        ("customers.csv", ["customer_code", "display_name", "segment", "created_at", "phone", "email", "contact_preference"], customer_rows),
        ("inventory_opening.csv", ["sku", "opening_quantity", "as_of_date", "unit_cost", "batch_code", "expiry_date"], opening_rows),
        ("purchases.csv", ["purchase_id", "supplier_code", "purchased_at", "status", "received_at", "invoice_no", "notes"], purchase_rows),
        ("purchase_items.csv", ["purchase_id", "sku", "quantity_received", "unit_cost", "batch_code", "expiry_date"], purchase_item_rows),
        ("sales.csv", ["sale_id", "sold_at", "customer_code", "payment_mode", "status", "discount_total", "tax_total", "invoice_no", "due_date", "notes"], sale_rows),
        ("sale_items.csv", ["sale_id", "sku", "quantity", "unit_price", "discount_amount", "unit_cost_snapshot", "tax_amount"], sale_item_rows),
        ("inventory_adjustments.csv", ["adjustment_id", "sku", "quantity_delta", "reason", "occurred_at", "movement_type", "unit_cost"], adj_rows),
        ("stock_batches.csv", ["batch_code", "sku", "quantity_remaining", "received_at", "expiry_date", "unit_cost", "quantity_received"], batch_rows),
        ("credit_payments.csv", ["payment_id", "sale_id", "customer_code", "amount", "paid_at", "payment_mode", "notes"], credit_pay_rows),
        ("expenses.csv", ["expense_id", "category", "amount", "occurred_at", "note"], expense_rows),
        ("business_events.csv", ["event_id", "name", "start_date", "end_date", "category", "uplift_assumption", "event_type", "region", "notes"], event_rows),
    ]

    written_paths = [write_csv(fname, cols, rows) for fname, cols, rows in files_spec]

    # Bundle into a single ZIP pack as suggested in Section 20.2 / Milestone M7
    zip_path = SAMPLE_DIR / "malabar_fresh_mart_dataset.zip"
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for p in written_paths:
            zf.write(p, arcname=p.name)

    # Assert zero negative stock & print summary
    negatives = {k: v for k, v in stock.items() if v < 0}
    assert not negatives, f"Impossible negative stock found: {negatives}"

    print(f"Generated {len(written_paths)} CSV files + ZIP bundle at {SAMPLE_DIR}")
    for fname, _cols, rows in files_spec:
        print(f"  {fname:26s}: {len(rows):6d} rows")
    print("Engineered edge cases final stock:")
    for tag in ["out_of_stock", "low_stock", "non_moving", "slow", "excess", "near_expiry"]:
        items = [f"{sku}={stock[sku]}" for sku, m in prod_meta.items() if m["tag"] == tag]
        print(f"  {tag:14s}: {', '.join(items)}")
    print(f"Credit sales total: {len(credit_sales_tracker)}, Credit payments: {len(credit_pay_rows)}")
    print(f"Unpaid invoice counts by bucket: {target_unpaid_buckets}")


if __name__ == "__main__":
    main()
