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
| `purchases.csv` | 714 | 714 | 0 | 0 | 0 | `committed` |
| `purchase_items.csv` | 916 | 916 | 0 | 0 | 0 | `committed` |
| `sales.csv` | 2744 | 2744 | 0 | 0 | 0 | `committed` |
| `sale_items.csv` | 13116 | 13116 | 0 | 0 | 0 | `committed` |
| `inventory_adjustments.csv` | 18 | 18 | 0 | 0 | 0 | `committed` |
| `stock_batches.csv` | 29 | 29 | 0 | 0 | 0 | `committed` |
| `credit_payments.csv` | 239 | 239 | 0 | 0 | 0 | `committed` |
| `expenses.csv` | 54 | 54 | 0 | 0 | 0 | `committed` |
| `business_events.csv` | 12 | 12 | 0 | 0 | 0 | `committed` |

## 2. Financial & Ledger Reconciliation (CSV Math vs Live API)

| Check | CSV Truth | Live API | Result |
| --- | ---: | ---: | :---: |
| Total Net Sales (2026-04-01..2026-12-28) | ₹2,346,504.43 | ₹2,346,504.43 | PASS |
| Total COGS (`qty × unit_cost_snapshot`) | ₹1,783,210.00 | ₹1,783,210.00 | PASS |
| Gross Profit (`net_sales − cogs`) | ₹563,294.43 | ₹563,294.43 | PASS |
| Operating Expenses (9 months) | ₹452,252.48 | ₹452,252.48 | PASS |
| Estimated Operating Profit | ₹111,041.95 | ₹111,041.95 | PASS |
| Credit Charges − Payments | ₹8,567.93 | ₹8,567.93 | PASS |
| Closing Stock (42 SKUs) | 0 negative SKUs | Exact 100% match across all 42 SKUs | PASS |
| Sale Header Discount == Sum(Line Discounts) | 2,744 invoices | Exact 100% match | PASS |
| Draft POs excluded from Stock | 2 draft POs | Excluded | PASS |

## 3. Credit Ageing Buckets (as of `2026-12-29`)

| Bucket | Amount (INR) |
| --- | ---: |
| `current` | ₹3,795.88 |
| `1_7` | ₹1,728.00 |
| `8_30` | ₹1,506.40 |
| `31_60` | ₹613.45 |
| `60_plus` | ₹924.20 |
| **Total Outstanding** | **₹8,567.93** |
| **Total Overdue** | **₹4,772.05** |

## 4. Inventory Intelligence & Downstream Module Verification

- **Low stock SKUs:** `3` (`GRN-007`, `BEV-003`, `SNK-004`)
- **Out of stock SKUs:** `1` (`PRC-004`)
- **Excess stock SKUs:** `5` (`BEV-005`, `HSH-003`)
- **Slow-moving SKUs:** `3` (`OIL-007`, `BEV-006`, `PRC-005`)
- **Non-moving SKUs (dead stock):** `3` (`GRN-008`, `SNK-006`, `HSH-004`) — Value: ₹3,690.00
- **Near-expiry batches (≤14d):** `21` (`DRY-002` 3d, `DRY-004` 5d, `DRY-003` 9d, `SNK-005` 12d)
- **Demand Forecast (`GRN-001`):** model=`ets`, baseline=`seasonal_naive`, confidence=`medium`, MAE=`2.166`, WAPE=`51.39%`
- **Active Recommendation Types Generated (546 total):** `credit_reminder, declining_sales, expiry_markdown, festival_prep, pause_replenishment, reorder`
- **Upcoming Event Plan (`New Year Weekend`):** `6` SKUs evaluated, total replenishment estimate ₹245.48
- **Weekly Report Generated:** period `2026-12-28 to 2027-01-03`
- **AI Copilot Verified:** `get_credit_ageing` executed with zero SQL and grounded period citation.
