# MSME Business Digital Twin — Workstream 3 (Backend & App Core)

Complete implementation of **Workstream 3 (App Development)** covering **Roadmap Phases 1–7 (Section 9)**, **Manual CSV Upload Pipeline (Section 21)**, and **Shared Handoff Contracts (Section 22)**.

> **Scope note:** Per team split, **Workstream 1 (Frontend Design)** and **Workstream 2 (Synthetic Data Creation)** are intentionally excluded. Empty header-only CSV templates are provided in `data/import_templates/` and downloadable via the API.

## Architecture Overview

```text
backend/
├── alembic/                 # Alembic migrations (PostgreSQL & SQLite portable)
├── app/
│   ├── ai/                  # Typed-tool AI Copilot (9 allowlisted tools, zero SQL)
│   ├── api/v1/              # FastAPI REST routers matching Section 7 & 21.5
│   ├── core/                # Config, scrypt password hashing, JWT, RBAC, Decimal helpers
│   ├── db/                  # SQLAlchemy 2.0 session, ExactDecimal & UTCDateTime types
│   ├── jobs/                # APScheduler background refresh jobs
│   ├── models/              # Multi-tenant ORM models (business_id on every row)
│   ├── repositories/        # Tenant-scoped pagination & lookup helpers
│   ├── schemas/             # Pydantic v2 contracts (Decimal-safe JSON serialization)
│   └── services/            # Ledger, sales, purchases, CSV import, analytics, forecasting,
│                            # recommendations, pure-function simulator, credit, festivals, reports
└── tests/                   # Comprehensive unit & end-to-end integration test suite
data/
└── import_templates/        # 14 header-only CSV templates (no synthetic data)
docs/
├── HANDOFF_CONTRACTS.md     # Section 22 API, data, metric & integration contracts
├── DATA_DICTIONARY.md       # Exact CSV column reference
└── openapi.json             # Exported OpenAPI 3.1 schema for Frontend Workstream 1
docker-compose.yml           # PostgreSQL 16 + FastAPI reproducible deployment
```

## Quick Start (Local SQLite — zero external services)

```powershell
# 1. Activate venv (already created if running in this workspace)
.\.venv\Scripts\Activate.ps1

# 2. Run database migrations
cd backend
alembic upgrade head

# 3. Start API server
uvicorn app.main:app --reload --port 8000
```

- Swagger UI: `http://localhost:8000/docs`
- Health check: `http://localhost:8000/health`

## Quick Start (Docker + PostgreSQL 16)

```bash
docker compose up --build
```

## Running Tests

```powershell
.\.venv\Scripts\pytest.exe backend/tests -v
```

## Roadmap Coverage (Phases 1–7)

- **Phase 1 — Foundation:** FastAPI, SQLAlchemy 2.0, Alembic, Pydantic v2, scrypt + JWT auth, RBAC, Business/Category/Product/Supplier/Customer CRUD, tenant isolation, `ExactDecimal` money precision.
- **Phase 2 — Transactions & Ledger:** Append-only `InventoryMovement` ledger, `StockBatch` FEFO tracking, purchase drafts & atomic receipt posting, sales posting with idempotency keys & cost snapshots, negative-stock protection with audited override, partial/full returns & voids via compensating entries.
- **CSV Import Pipeline (Section 21):** 14 downloadable header-only templates, UTF-8 CSV parsing/preview/validation, row-level errors + downloadable error CSV, duplicate detection, atomic commit + rollback on failure, automatic `forecasts_stale` flagging.
- **Phase 3 — Dashboard & Analytics:** Exact transaction reconciliation, equal-length previous-period comparisons, revenue vs gross profit vs operating profit, weekday heatmap, category contribution, top/declining products, basket pairs, customer repeat/frequency/spend intelligence, metric definitions & empty states.
- **Phase 4 — Forecasting & Recommendations:** Daily/weekly series, chronological train/test backtesting (MAE, WAPE), naive/seasonal-naive/moving-average/EWMA/Croston/Holt-Winters ETS/Ridge regression with calendar+event features, beats-baseline selection rule, uncertainty bounds, confidence labels, and 7 recommendation types with evidence + alert sync.
- **Phase 5 — What-If Simulator:** Pure calculation functions (zero DB writes) for all 6 scenario types (`price_change`, `discount_campaign`, `reorder_decision`, `festival_demand`, `clear_dead_stock`, `cost_increase`) with sensitivity bands and non-mutating saved snapshots.
- **Phase 6 — Credit, Festival Planner & Reports:** Credit ledger with FIFO ageing buckets (`current`, `1_7`, `8_30`, `31_60`, `60_plus`), partial payments, polite English/Malayalam manual reminder drafts (`auto_sent: false`), editable event calendar with stock-gap & order-date planning, weekly Mon–Sun reports with CSV export, alert acknowledgement lifecycle, and curated Market Pulse endpoint.
- **Phase 7 — AI Business Copilot:** 9 strict Pydantic-validated allowlisted tools, server-side `business_id` injection, zero SQL/shell/arbitrary code execution, prompt-injection & mutation guardrails, correlation-vs-causation caveats, cited periods/sources/definitions, and deterministic tool routing (optional LLM pluggable via env vars).
