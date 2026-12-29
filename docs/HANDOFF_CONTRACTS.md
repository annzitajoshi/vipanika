# Shared Handoff Contracts (Section 22)

This document captures the agreed contracts between **Workstream 3 (App Development)**, **Workstream 1 (Frontend Design)**, and **Workstream 2 (Synthetic Data Creation)**.

> Note: Synthetic datasets (`data/sample/`) and frontend UI (`frontend/`) are owned by Workstreams 2 and 1 respectively and are intentionally excluded from this backend delivery.

## 1. Data Format Contract (aligned with Section 20.2 & 21)

- Encoding: **UTF-8 CSV** with header row (BOM `utf-8-sig` tolerated).
- Timestamps: ISO 8601 (`YYYY-MM-DD` or `YYYY-MM-DDTHH:MM:SS[Z|+HH:MM]`). Naive dates/timestamps are interpreted in the business timezone (`Asia/Kolkata` by default) and persisted in UTC.
- Money: Fixed-precision `Decimal` (`2` decimal places), serialized in JSON as exact strings (e.g. `"1250.50"`). Never binary float.
- Quantities: Fixed-precision `Decimal` (`3` decimal places), serialized as exact strings (e.g. `"24.000"`).
- Empty header-only templates are committed under `data/import_templates/` and downloadable live from:
  - `GET /api/v1/import/templates`
  - `GET /api/v1/import/templates/{dataset_type}/download`
- Recommended import dependency order:
  1. `business`
  2. `suppliers` *(optional)*
  3. `products`
  4. `customers`
  5. `inventory_opening`
  6. `purchases`
  7. `purchase_items`
  8. `sales`
  9. `sale_items`
  10. `inventory_adjustments`
  11. `stock_batches`
  12. `credit_payments`
  13. `expenses`
  14. `business_events`

## 2. API Contract

- Machine-readable OpenAPI 3.1 schema: [`docs/openapi.json`](./openapi.json)
- Interactive docs when server is running:
  - Swagger UI: `http://localhost:8000/docs`
  - ReDoc: `http://localhost:8000/redoc`
  - OpenAPI JSON: `http://localhost:8000/api/v1/openapi.json`
- Authentication:
  - `Authorization: Bearer <JWT>` returned by `/api/v1/auth/register`, `/api/v1/auth/login`, `/api/v1/businesses`, or `/api/v1/businesses/{id}/switch`.
  - **Tenant isolation:** `business_id` is ALWAYS derived from the verified JWT and membership table — NEVER trusted from a request body.
- Pagination envelope (list endpoints):
  ```json
  { "items": [], "total": 0, "page": 1, "page_size": 50, "pages": 1 }
  ```
- Error envelope (all domain errors):
  ```json
  { "error_code": "insufficient_stock", "message": "...", "details": {} }
  ```
- Idempotency: `POST /api/v1/sales` and `POST /api/v1/purchases` accept an optional `idempotency_key` scoped per business. Re-sending the same key returns the original record without duplicating stock movements.

### Key Sample Response Payloads (Frontend Reference)

#### `GET /api/v1/analytics/overview`
```json
{
  "start_date": "2026-12-01",
  "end_date": "2026-12-30",
  "previous_start_date": "2026-11-01",
  "previous_end_date": "2026-11-30",
  "currency": "INR",
  "revenue": { "current": "124500.00", "previous": "110200.00", "delta_abs": "14300.00", "delta_pct": "12.98" },
  "orders": { "current": "320", "previous": "295", "delta_abs": "25", "delta_pct": "8.47" },
  "average_order_value": { "current": "389.06", "previous": "373.56", "delta_abs": "15.50", "delta_pct": "4.15" },
  "cogs": { "current": "89640.00", "previous": "79344.00", "delta_abs": "10296.00", "delta_pct": "12.98" },
  "gross_profit": { "current": "34860.00", "previous": "30856.00", "delta_abs": "4004.00", "delta_pct": "12.98" },
  "gross_margin_pct": { "current": "28.00", "previous": "28.00", "delta_abs": "0.00", "delta_pct": "0.00" },
  "expenses": { "current": "12000.00", "previous": "12000.00", "delta_abs": "0.00", "delta_pct": "0.00" },
  "estimated_operating_profit": { "current": "22860.00", "previous": "18856.00", "delta_abs": "4004.00", "delta_pct": "21.24" },
  "receivables_outstanding": "8400.00",
  "overdue_receivables": "2100.00",
  "stock_value": "95400.00",
  "low_stock_count": 4,
  "non_moving_count": 2,
  "near_expiry_count": 1,
  "data_status": "ok"
}
```

#### `POST /api/v1/import/batches/{batch_id}/commit`
```json
{
  "batch_id": "uuid",
  "dataset_type": "sales",
  "status": "committed_with_warnings",
  "created_count": 1240,
  "updated_count": 0,
  "skipped_count": 6,
  "warning_count": 3,
  "message": "Import completed — 1240 created, 0 updated, 6 skipped. 0 error rows skipped. 3 warnings need review.",
  "forecasts_marked_stale": true,
  "dashboard_link": "/dashboard",
  "errors_link": "/api/v1/import/batches/uuid/errors"
}
```

#### `POST /api/v1/copilot/chat`
```json
{
  "answer": "Total receivables outstanding: ₹8400.00. Overdue amount: ₹2100.00 across 3 account(s)...",
  "period_cited": "As of 2026-12-29",
  "data_sources": ["get_credit_ageing"],
  "assumptions": [],
  "metric_definitions": { "receivables_outstanding": "Posted credit charges − allocated payments − approved credits/reversals." },
  "dashboard_links": ["/credit"],
  "tool_calls": [{ "tool_name": "get_credit_ageing", "arguments": { "as_of_date": "2026-12-29" }, "status": "ok", "summary": "..." }],
  "suggested_next_step": "Open Credit Book to draft polite manual reminders for overdue accounts.",
  "engine_mode": "deterministic_tool_router",
  "refused": false
}
```

## 3. Metric Contract (Section 13)

| Metric | Exact Definition |
| --- | --- |
| `net_sales` | Sum of completed (and partially returned) sale line net amounts after discounts, excluding voided/cancelled transactions. |
| `average_order_value` | `net_sales / completed_orders` |
| `cogs` | Sum of `(quantity - returned_quantity) × unit_cost_snapshot` for completed sale lines. |
| `gross_profit` | `net_sales − cogs` *(never labelled operating/net profit)* |
| `gross_margin_pct` | `(gross_profit / net_sales) × 100`, when `net_sales > 0` |
| `estimated_operating_profit` | `gross_profit − recorded operating expenses` |
| `stock_value` | On-hand quantity (from `InventoryMovement` sum) × product cost price |
| `sales_velocity` | Units sold in lookback window / number of days in window |
| `days_of_cover` | Current sellable stock / average daily demand (`null` when demand is zero) |
| `reorder_point` | `(average_daily_demand × supplier_lead_time_days) + safety_stock` |
| `receivables_outstanding` | Posted credit charges − allocated payments − reversals/adjustments |
| `wape` | `sum(|actual − forecast|) / sum(|actual|) × 100` (`null` when total actual is zero) |
| `repeat_customer_rate` | Customers with 2+ completed purchases / customers with 1+ purchase in period |

## 4. Design Contract (Workstream 1 States to Handle)

Every frontend screen should handle:
- `loading`
- `data_status: "empty"` (before CSV upload)
- `low` confidence / `< 28` training days warning on forecasts
- `expiry_tracking_available: false` with `expiry_notice` message
- Upload preview with row-level `errors` (`row_number`, `column_name`, `invalid_value`, `message`, `severity`) and downloadable error CSV (`GET /api/v1/import/batches/{id}/errors?format=csv`)
- Human-in-the-loop reminder drafts (`auto_sent: false`)

## 5. Integration Cadence & Demo Contract

- Integrate daily against `docs/openapi.json` and a running backend (`uvicorn app.main:app --reload` or `docker compose up`).
- Final demo **starts from a clean database**, creates a business profile, uploads Workstream 2's CSV dataset through `/api/v1/import/preview` → `/api/v1/import/batches/{id}/commit`, and runs the full loop:
  `upload CSV → validate/import → analytics dashboard → forecast → recommendations → what-if simulator → AI copilot`.
