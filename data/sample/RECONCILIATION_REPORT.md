# Workstream 2 — Synthetic Dataset Reconciliation Report

Generated automatically by importing all **14 CSV files** from `data/sample/` into a **clean database** via the real Workstream 3 upload endpoints (`/api/v1/import/preview` → `/api/v1/import/batches/{id}/commit`).

- **Archetype:** Malabar Fresh Mart (`MFM-KOCHI-01`) — Neighbourhood Grocery & General Store, Edappally, Kochi, Kerala
- **Window:** `2026-04-01` to `2026-12-28` (272 days / ~9 months, as-of `2026-12-29`)
- **Timezone / Currency:** `Asia/Kolkata` / `INR`
- **Random Seed:** `42` (deterministic & reproducible)
- **Contract Match:** 14/14 CSV files match `data/import_templates/*.csv` headers exactly with **0 validation errors**.

## 1. CSV Import Pipeline Results

| File | Total Rows | Created | Updated | Error Rows | Warnings | Status |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| `business.csv` | 1 | 0 | 1 | 0 | 0 | `committed` |
| `suppliers.csv` | 6 | 6 | 0 | 0 | 0 | `committed` |
| `products.csv` | 42 | 42 | 0 | 0 | 0 | `committed` |
| `customers.csv` | 36 | 36 | 0 | 0 | 0 | `committed` |
| `inventory_opening.csv` | 42 | 42 | 0 | 0 | 0 | `committed` |
| `purchases.csv` | 698 | 698 | 0 | 0 | 0 | `committed` |
| `purchase_items.csv` | 914 | 914 | 0 | 0 | 0 | `committed` |
| `sales.csv` | 3544 | 3544 | 0 | 0 | 0 | `committed` |
| `sale_items.csv` | 15506 | 15506 | 0 | 0 | 0 | `committed` |
| `inventory_adjustments.csv` | 18 | 18 | 0 | 0 | 0 | `committed` |
| `stock_batches.csv` | 29 | 29 | 0 | 0 | 0 | `committed` |
| `credit_payments.csv` | 314 | 314 | 0 | 0 | 0 | `committed` |
| `expenses.csv` | 54 | 54 | 0 | 0 | 0 | `committed` |
| `business_events.csv` | 13 | 13 | 0 | 0 | 0 | `committed` |

## 2. Financial & Ledger Reconciliation (CSV Math vs Live API)

| Check | CSV Truth | Live API | Result |
| --- | ---: | ---: | :---: |
| Total Net Sales (2026-04-01..2026-12-28) | ₹2,357,894.77 | ₹2,357,894.77 | PASS |
| Total COGS (`qty × unit_cost_snapshot`) | ₹1,792,914.00 | ₹1,792,914.00 | PASS |
| Gross Profit (`net_sales − cogs`) | ₹564,980.77 | ₹564,980.77 | PASS |
| Operating Expenses (9 months) | ₹451,673.82 | ₹451,673.82 | PASS |
| Estimated Operating Profit | ₹113,306.95 | ₹113,306.95 | PASS |
| Credit Charges − Payments | ₹6,450.37 | ₹6,450.37 | PASS |
| Closing Stock (42 SKUs) | 0 negative SKUs | Exact 100% match across all 42 SKUs | PASS |
| Sale Header Discount == Sum(Line Discounts) | 2,744 invoices | Exact 100% match | PASS |
| Draft POs excluded from Stock | 2 draft POs | Excluded | PASS |

## 3. Credit Ageing Buckets (as of `2026-12-29`)

| Bucket | Amount (INR) |
| --- | ---: |
| `current` | ₹2,883.57 |
| `1_7` | ₹1,264.40 |
| `8_30` | ₹951.40 |
| `31_60` | ₹704.80 |
| `60_plus` | ₹646.20 |
| **Total Outstanding** | **₹6,450.37** |
| **Total Overdue** | **₹3,566.80** |

## 4. Inventory Intelligence & Downstream Module Verification

- **Low stock SKUs:** `3` (`GRN-007`, `BEV-003`, `SNK-004`)
- **Out of stock SKUs:** `2` (`PRC-004`)
- **Excess stock SKUs:** `5` (`BEV-005`, `HSH-003`)
- **Slow-moving SKUs:** `3` (`OIL-007`, `BEV-006`, `PRC-005`)
- **Non-moving SKUs (dead stock):** `2` (`GRN-008`, `SNK-006`, `HSH-004`) — Value: ₹2,210.00
- **Near-expiry batches (≤14d):** `21` (`DRY-002` 3d, `DRY-004` 5d, `DRY-003` 9d, `SNK-005` 12d)
- **Demand Forecast (`GRN-001`):** model=`moving_average`, baseline=`moving_average`, confidence=`medium`, MAE=`1.857`, WAPE=`40.62%`
- **Active Recommendation Types Generated (547 total):** `credit_reminder, declining_sales, expiry_markdown, festival_prep, pause_replenishment, reorder`
- **Upcoming Event Plan (`New Year Weekend`):** `6` SKUs evaluated, total replenishment estimate ₹444.18
- **Weekly Report Generated:** period `2026-12-28 to 2027-01-03`
- **AI Copilot Verified:** `get_credit_ageing` executed with zero SQL and grounded period citation.
