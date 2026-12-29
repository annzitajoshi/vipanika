# Malabar Fresh Mart — Synthetic Demo Dataset (Workstream 2)

> **Notice:** All data in this directory is **100% synthetic** and generated deterministically (`seed=42`) by [`data/generate_synthetic_data.py`](../generate_synthetic_data.py). No real customer phone numbers, emails, or financial records are used.

## Business Archetype

- **Name:** Malabar Fresh Mart (`MFM-KOCHI-01`)
- **Sector:** Neighbourhood Grocery & General Store
- **Location:** Edappally, Kochi, Kerala (`region=Kerala`)
- **Timezone / Currency:** `Asia/Kolkata` / `INR`
- **Operating Hours:** Mon–Sun, `07:30–21:30`
- **Date Coverage:** `2026-04-01` to `2026-12-28` (**272 days / ~9 months**, as-of `2026-12-29`)
- **Bundled Archive:** `malabar_fresh_mart_dataset.zip` (all 14 CSV files)

## Contract Alignment (Section 20.2 & Section 22)

Every CSV strictly matches the header contract in [`data/import_templates/`](../import_templates) and [`docs/DATA_DICTIONARY.md`](../../docs/DATA_DICTIONARY.md). Import in dependency order:

1. `business.csv`
2. `suppliers.csv`
3. `products.csv`
4. `customers.csv`
5. `inventory_opening.csv`
6. `purchases.csv`
7. `purchase_items.csv`
8. `sales.csv`
9. `sale_items.csv`
10. `inventory_adjustments.csv`
11. `stock_batches.csv`
12. `credit_payments.csv`
13. `expenses.csv`
14. `business_events.csv`

## Deliberately Seeded Analytics & Edge Cases

| Scenario | SKUs / Records | What It Exercises |
| --- | --- | --- |
| **Out of stock** | `PRC-004` (qty `0`) | Critical reorder recommendation & stockout alert |
| **Low stock** | `GRN-007`, `BEV-003`, `SNK-004` | High-priority reorder alerts |
| **Non-moving (dead stock)** | `GRN-008`, `SNK-006`, `HSH-004` | Zero sales in last 45 days while holding positive stock |
| **Slow-moving** | `OIL-007`, `BEV-006`, `PRC-005` | Low velocity relative to category |
| **Excess stock** | `BEV-005`, `HSH-003` | High days of cover / pause-replenishment suggestion |
| **Near-expiry batches** | `DRY-002` (3d), `DRY-004` (5d), `DRY-003` (9d), `SNK-005` (12d) | FEFO tracking & markdown recommendations |
| **Draft POs** | 2 draft POs on `GRN-007` & `PRC-004` | Verifies draft purchases do NOT inflate stock |
| **Declining sales** | `BEV-004` (drop starting Nov 20, 2026) | `declining_sales` recommendation |
| **Supplier cost hike** | `OIL-001` & `GRN-001` in Dec 2026 + Dec promo discounts | Margin compression & simulator review |
| **Credit ageing buckets** | All 5 buckets (`current`, `1_7`, `8_30`, `31_60`, `60_plus`) | Credit Book ageing, partial payments & EN/ML reminders |
| **Festival seasonality** | Vishu (Apr), School Reopening (Jun), Onam (Aug), Christmas (Dec) + upcoming New Year/Pongal/Temple Fest | Category-specific uplift (NOT uniform!) & Festival Planner |
| **Operating expenses** | Rent, Wages, Electricity, Internet/POS, Delivery, Packaging (9 months) | Separates Gross Profit vs Estimated Operating Profit |

See [`RECONCILIATION_REPORT.md`](./RECONCILIATION_REPORT.md) for the exact import & reconciliation audit.

## Regenerate & Re-verify

```powershell
.\.venv\Scripts\python.exe data/generate_synthetic_data.py
.\.venv\Scripts\python.exe data/verify_and_reconcile.py
```
