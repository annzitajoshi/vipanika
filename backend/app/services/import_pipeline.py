from __future__ import annotations

import csv
import hashlib
import io
import math
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Optional
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import ConflictError, NotFoundError, ValidationAppError
from app.core.money import ZERO, ZERO_QTY, parse_iso_datetime, to_decimal, to_money, to_qty, to_rate, utc_now
from app.models.catalog import Category, Customer, Product, Supplier
from app.models.core import Business
from app.models.finance import CreditEntry, Expense
from app.models.imports import ImportBatch, ImportRowError
from app.models.intelligence import BusinessEvent
from app.models.transactions import (
    InventoryMovement,
    Purchase,
    PurchaseItem,
    Sale,
    SaleItem,
    StockBatch,
)
from app.services.audit import record_audit_event


@dataclass(frozen=True)
class TemplateSpec:
    dataset_type: str
    filename: str
    description: str
    required_columns: list[str]
    optional_columns: list[str]
    dependency_order: int

    @property
    def all_columns(self) -> list[str]:
        return [*self.required_columns, *self.optional_columns]


TEMPLATES: dict[str, TemplateSpec] = {
    "business": TemplateSpec(
        dataset_type="business",
        filename="business.csv",
        description="Business profile and operating settings.",
        required_columns=["business_code", "business_name", "sector", "location", "timezone", "currency", "opening_days"],
        optional_columns=["opening_hours", "region"],
        dependency_order=1,
    ),
    "suppliers": TemplateSpec(
        dataset_type="suppliers",
        filename="suppliers.csv",
        description="Optional supplier directory used by purchases.",
        required_columns=["supplier_code", "name"],
        optional_columns=["phone", "email", "lead_time_days", "payment_terms"],
        dependency_order=2,
    ),
    "products": TemplateSpec(
        dataset_type="products",
        filename="products.csv",
        description="Product catalogue with SKU, unit, costs, selling prices and reorder levels.",
        required_columns=["sku", "name", "category", "unit", "cost_price", "selling_price", "reorder_level", "lead_time_days", "expiry_tracked"],
        optional_columns=["brand", "barcode", "safety_stock", "shelf_life_days"],
        dependency_order=3,
    ),
    "customers": TemplateSpec(
        dataset_type="customers",
        filename="customers.csv",
        description="Customer master (use fictional/masked details for demo data).",
        required_columns=["customer_code", "display_name", "segment", "created_at"],
        optional_columns=["phone", "email", "contact_preference"],
        dependency_order=4,
    ),
    "inventory_opening": TemplateSpec(
        dataset_type="inventory_opening",
        filename="inventory_opening.csv",
        description="Opening stock balances posted to the append-only inventory ledger.",
        required_columns=["sku", "opening_quantity", "as_of_date", "unit_cost"],
        optional_columns=["batch_code", "expiry_date"],
        dependency_order=5,
    ),
    "purchases": TemplateSpec(
        dataset_type="purchases",
        filename="purchases.csv",
        description="Purchase headers and receipt statuses.",
        required_columns=["purchase_id", "supplier_code", "purchased_at", "status"],
        optional_columns=["received_at", "invoice_no", "notes"],
        dependency_order=6,
    ),
    "purchase_items": TemplateSpec(
        dataset_type="purchase_items",
        filename="purchase_items.csv",
        description="Purchase line items; posts stock movements when purchase status is received.",
        required_columns=["purchase_id", "sku", "quantity_received", "unit_cost"],
        optional_columns=["batch_code", "expiry_date"],
        dependency_order=7,
    ),
    "sales": TemplateSpec(
        dataset_type="sales",
        filename="sales.csv",
        description="Sales invoice headers.",
        required_columns=["sale_id", "sold_at", "customer_code", "payment_mode", "status", "discount_total", "tax_total"],
        optional_columns=["invoice_no", "due_date", "notes"],
        dependency_order=8,
    ),
    "sale_items": TemplateSpec(
        dataset_type="sale_items",
        filename="sale_items.csv",
        description="Sales line items; deducts stock movements and snapshots cost price.",
        required_columns=["sale_id", "sku", "quantity", "unit_price", "discount_amount", "unit_cost_snapshot"],
        optional_columns=["tax_amount"],
        dependency_order=9,
    ),
    "inventory_adjustments": TemplateSpec(
        dataset_type="inventory_adjustments",
        filename="inventory_adjustments.csv",
        description="Manual, damaged, or returned inventory movements.",
        required_columns=["adjustment_id", "sku", "quantity_delta", "reason", "occurred_at"],
        optional_columns=["movement_type", "unit_cost"],
        dependency_order=10,
    ),
    "stock_batches": TemplateSpec(
        dataset_type="stock_batches",
        filename="stock_batches.csv",
        description="Batch and expiry tracking records for FEFO inventory alerts.",
        required_columns=["batch_code", "sku", "quantity_remaining", "received_at", "expiry_date", "unit_cost"],
        optional_columns=["quantity_received"],
        dependency_order=11,
    ),
    "credit_payments": TemplateSpec(
        dataset_type="credit_payments",
        filename="credit_payments.csv",
        description="Payments received against customer credit invoices.",
        required_columns=["payment_id", "sale_id", "customer_code", "amount", "paid_at"],
        optional_columns=["payment_mode", "notes"],
        dependency_order=12,
    ),
    "expenses": TemplateSpec(
        dataset_type="expenses",
        filename="expenses.csv",
        description="Operating expenses kept distinct from COGS and gross profit.",
        required_columns=["expense_id", "category", "amount", "occurred_at", "note"],
        optional_columns=[],
        dependency_order=13,
    ),
    "business_events": TemplateSpec(
        dataset_type="business_events",
        filename="business_events.csv",
        description="Festival, promotion, local event, and closure calendar.",
        required_columns=["event_id", "name", "start_date", "end_date", "category", "uplift_assumption"],
        optional_columns=["event_type", "region", "notes"],
        dependency_order=14,
    ),
}

VALID_PAYMENT_MODES = {"cash", "upi", "card", "credit", "split", "bank_transfer"}
VALID_SALE_STATUSES = {"completed", "voided", "partially_returned", "returned", "cancelled"}
VALID_PURCHASE_STATUSES = {"draft", "received", "cancelled"}
VALID_EVENT_TYPES = {"festival", "local_event", "promotion", "closure"}


def list_templates() -> list[dict[str, Any]]:
    ordered = sorted(TEMPLATES.values(), key=lambda t: t.dependency_order)
    return [
        {
            "dataset_type": t.dataset_type,
            "filename": t.filename,
            "description": t.description,
            "required_columns": t.required_columns,
            "optional_columns": t.optional_columns,
            "all_columns": t.all_columns,
            "dependency_order": t.dependency_order,
        }
        for t in ordered
    ]


def get_template_csv(dataset_type: str) -> tuple[str, str]:
    spec = TEMPLATES.get(dataset_type)
    if spec is None:
        raise NotFoundError(
            f"Unknown dataset template '{dataset_type}'.",
            details={"supported_types": list(TEMPLATES.keys())},
        )
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(spec.all_columns)
    return spec.filename, buf.getvalue()


def _parse_bool(raw: str) -> bool:
    v = raw.strip().lower()
    if v in {"true", "1", "yes", "y"}:
        return True
    if v in {"false", "0", "no", "n", ""}:
        return False
    raise ValueError(f"Expected boolean (true/false/yes/no), got {raw!r}.")


def _parse_date_strict(raw: str) -> date:
    s = raw.strip()
    if "T" in s:
        s = s.split("T", 1)[0]
    try:
        return date.fromisoformat(s)
    except ValueError:
        for fmt in ("%d/%m/%Y", "%d-%m-%Y", "%Y/%m/%d", "%m/%d/%Y"):
            try:
                return datetime.strptime(s, fmt).date()
            except ValueError:
                continue
        raise ValueError(f"Invalid date format '{raw}'. Expected YYYY-MM-DD.")


def _parse_datetime_flexible(raw: str, tz_name: str) -> datetime:
    s = raw.strip()
    try:
        return parse_iso_datetime(s, tz_name)
    except ValueError:
        for fmt in (
            "%d/%m/%Y %H:%M:%S",
            "%d/%m/%Y %H:%M",
            "%d-%m-%Y %H:%M:%S",
            "%d-%m-%Y %H:%M",
            "%d/%m/%Y",
            "%d-%m-%Y",
            "%Y/%m/%d",
        ):
            try:
                dt = datetime.strptime(s, fmt)
                if "%H" not in fmt:
                    dt = datetime(dt.year, dt.month, dt.day, 12, 0, 0)
                return dt.replace(tzinfo=ZoneInfo(tz_name)).astimezone(timezone.utc)
            except ValueError:
                continue
        raise ValueError(f"Invalid date/time format '{raw}'.")


def _add_err(
    errors: list[dict[str, Any]],
    row_number: int,
    column_name: Optional[str],
    invalid_value: Optional[str],
    error_code: str,
    message: str,
    severity: str = "error",
) -> None:
    errors.append(
        {
            "row_number": row_number,
            "column_name": column_name,
            "invalid_value": str(invalid_value)[:300] if invalid_value is not None else None,
            "error_code": error_code,
            "message": message,
            "severity": severity,
        }
    )


COLUMN_ALIASES: dict[str, str] = {
    "item_code": "sku",
    "product_code": "sku",
    "product_sku": "sku",
    "item_sku": "sku",
    "product_name": "name",
    "item_name": "name",
    "title": "name",
    "category_name": "category",
    "uom": "unit",
    "purchase_price": "cost_price",
    "cost": "cost_price",
    "buy_price": "cost_price",
    "price": "selling_price",
    "mrp": "selling_price",
    "sale_price": "selling_price",
    "reorder_point": "reorder_level",
    "min_stock": "reorder_level",
    "lead_time": "lead_time_days",
    "has_expiry": "expiry_tracked",
    "customer_id": "customer_code",
    "cust_code": "customer_code",
    "customer_name": "display_name",
    "full_name": "display_name",
    "registered_at": "created_at",
    "invoice_id": "sale_id",
    "bill_id": "sale_id",
    "bill_no": "sale_id",
    "sale_date": "sold_at",
    "bill_date": "sold_at",
    "payment_method": "payment_mode",
    "discount": "discount_total",
    "tax": "tax_total",
    "qty": "quantity",
    "rate": "unit_price",
    "cost_snapshot": "unit_cost_snapshot",
    "po_id": "purchase_id",
    "supplier_id": "supplier_code",
    "purchase_date": "purchased_at",
    "qty_received": "quantity_received",
    "opening_qty": "opening_quantity",
    "stock_qty": "opening_quantity",
    "date": "occurred_at",
    "expense_date": "occurred_at",
    "description": "note",
    "remarks": "note",
    "event_name": "name",
    "uplift": "uplift_assumption",
    "expected_uplift": "uplift_assumption",
}


def _normalize_header(raw: Any) -> str:
    s = str(raw or "").strip().lstrip("\ufeff").lower()
    return s.replace(" ", "_").replace("-", "_")


def _excel_cell_to_str(val: Any) -> str:
    if val is None:
        return ""
    if isinstance(val, bool):
        return "true" if val else "false"
    if isinstance(val, datetime):
        if val.hour == 0 and val.minute == 0 and val.second == 0:
            return val.date().isoformat()
        return val.replace(microsecond=0).isoformat()
    if isinstance(val, date):
        return val.isoformat()
    if isinstance(val, int):
        return str(val)
    if isinstance(val, float):
        if math.isnan(val) or math.isinf(val):
            return ""
        if val.is_integer():
            return str(int(val))
        return format(Decimal(str(val)), "f")
    if isinstance(val, Decimal):
        return format(val, "f")
    return str(val).strip()


def _validate_upload_basics(content: bytes, filename: str) -> str:
    settings = get_settings()
    if len(content) == 0:
        raise ValidationAppError("Uploaded file is empty.")
    if len(content) > settings.max_upload_bytes:
        raise ValidationAppError(
            f"Uploaded file exceeds maximum allowed size of {settings.max_upload_bytes} bytes."
        )
    low = filename.lower().strip()
    if low.endswith(".csv"):
        return "csv"
    if low.endswith(".xlsx"):
        if not content.startswith(b"PK"):
            raise ValidationAppError("Invalid .xlsx file (corrupted or unsupported Excel format).")
        return "xlsx"
    raise ValidationAppError("Unsupported file type. Please upload a .xlsx (Excel) or .csv file.")


def _read_csv_bytes(content: bytes, filename: str) -> tuple[list[str], list[dict[str, str]]]:
    _validate_upload_basics(content, filename)
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValidationAppError("CSV file must be valid UTF-8 encoded.") from exc

    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise ValidationAppError("CSV file is missing a header row.")
    detected = [_normalize_header(h) for h in reader.fieldnames if h is not None and str(h).strip()]
    rows = []
    for r in reader:
        norm = {_normalize_header(k): (v or "").strip() for k, v in r.items() if k is not None}
        if any(val != "" for val in norm.values()):
            rows.append(norm)
    return detected, rows


def _read_xlsx_sheets(content: bytes) -> dict[str, tuple[list[str], list[dict[str, str]]]]:
    import openpyxl

    wb = None
    try:
        wb = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        sheets: dict[str, tuple[list[str], list[dict[str, str]]]] = {}
        for sname in wb.sheetnames:
            ws = wb[sname]
            row_iter = ws.iter_rows(values_only=True)
            header_raw = None
            for candidate in row_iter:
                if candidate and any(_excel_cell_to_str(c) != "" for c in candidate):
                    header_raw = candidate
                    break
            if not header_raw:
                continue

            headers: list[str] = []
            col_indices: list[int] = []
            for idx, cell in enumerate(header_raw):
                h = _normalize_header(cell)
                if h:
                    headers.append(h)
                    col_indices.append(idx)
            if not headers:
                continue

            parsed_rows: list[dict[str, str]] = []
            for raw_row in row_iter:
                row_dict: dict[str, str] = {}
                has_data = False
                for col_i, h in zip(col_indices, headers):
                    val = _excel_cell_to_str(raw_row[col_i] if col_i < len(raw_row) else None)
                    row_dict[h] = val
                    if val != "":
                        has_data = True
                if has_data:
                    parsed_rows.append(row_dict)

            sheets[sname] = (headers, parsed_rows)
        if not sheets:
            raise ValidationAppError("Excel workbook contains no populated worksheets or headers.")
        return sheets
    except ValidationAppError:
        raise
    except Exception as exc:
        raise ValidationAppError(f"Could not parse Excel (.xlsx) workbook: {exc}") from exc
    finally:
        if wb is not None:
            wb.close()


def _auto_map_columns(headers: list[str], dataset_type: str) -> dict[str, str]:
    spec = TEMPLATES.get(dataset_type)
    if spec is None:
        return {}
    allowed = set(spec.all_columns)
    mapping: dict[str, str] = {}
    used_targets: set[str] = set()
    for h in headers:
        if h in allowed and h not in used_targets:
            mapping[h] = h
            used_targets.add(h)
    for h in headers:
        if h in mapping:
            continue
        alias = COLUMN_ALIASES.get(h)
        if alias and alias in allowed and alias not in used_targets:
            mapping[h] = alias
            used_targets.add(alias)
    return mapping


def _guess_dataset_type(headers: list[str], hint_name: str = "") -> str:
    hint = _normalize_header(hint_name.rsplit(".", 1)[0])
    for ds in TEMPLATES:
        if ds == hint or ds in hint:
            # Confirm at least 1 header overlap if hint matches
            if set(headers) & set(TEMPLATES[ds].all_columns):
                return ds

    best_ds = "products"
    best_score = -1.0
    hset = set(headers)
    for ds, spec in TEMPLATES.items():
        mapped = _auto_map_columns(headers, ds)
        matched_targets = set(mapped.values())
        req_hits = len(matched_targets & set(spec.required_columns))
        opt_hits = len(matched_targets & set(spec.optional_columns))
        score = (req_hits * 3.0) + opt_hits
        if ds == hint or ds in hint:
            score += 2.0
        if req_hits == len(spec.required_columns):
            score += 5.0
        if score > best_score:
            best_score = score
            best_ds = ds
    return best_ds


def _apply_column_mapping(
    headers: list[str],
    rows: list[dict[str, str]],
    mapping: dict[str, str],
) -> tuple[list[str], list[dict[str, str]]]:
    if not mapping:
        return headers, rows
    norm_map = {_normalize_header(k): _normalize_header(v) for k, v in mapping.items() if v}
    new_headers: list[str] = []
    for h in headers:
        target = norm_map.get(h, h)
        if target not in new_headers:
            new_headers.append(target)

    mapped_rows: list[dict[str, str]] = []
    for r in rows:
        nr: dict[str, str] = {}
        for k, v in r.items():
            target = norm_map.get(k, k)
            if target not in nr or (nr[target] == "" and v != ""):
                nr[target] = v
        mapped_rows.append(nr)
    return new_headers, mapped_rows


def inspect_import_file(content: bytes, filename: str) -> dict[str, Any]:
    """Inspect a .xlsx or .csv file without writing to the database."""
    fmt = _validate_upload_basics(content, filename)
    warnings: list[str] = []
    inspected_sheets: list[dict[str, Any]] = []

    if fmt == "csv":
        headers, rows = _read_csv_bytes(content, filename)
        ds = _guess_dataset_type(headers, filename)
        mapping = _auto_map_columns(headers, ds)
        inspected_sheets.append(
            {
                "sheet_name": "CSV",
                "row_count": len(rows),
                "headers": headers,
                "suggested_dataset_type": ds,
                "suggested_mapping": mapping,
                "sample_rows": rows[:5],
            }
        )
    else:
        sheets = _read_xlsx_sheets(content)
        for sname, (headers, rows) in sheets.items():
            if len(rows) == 0:
                warnings.append(f"Worksheet '{sname}' has headers but 0 data rows.")
            ds = _guess_dataset_type(headers, sname)
            mapping = _auto_map_columns(headers, ds)
            inspected_sheets.append(
                {
                    "sheet_name": sname,
                    "row_count": len(rows),
                    "headers": headers,
                    "suggested_dataset_type": ds,
                    "suggested_mapping": mapping,
                    "sample_rows": rows[:5],
                }
            )

    return {
        "filename": filename,
        "file_format": fmt,
        "file_size_bytes": len(content),
        "sheets": inspected_sheets,
        "warnings": warnings,
    }


def preview_csv_import(
    db: Session,
    *,
    business_id: str,
    dataset_type: str,
    filename: str,
    content: bytes,
    import_mode: str = "append",
    sheet_name: Optional[str] = None,
    column_mapping: Optional[dict[str, str]] = None,
    actor_user_id: Optional[str] = None,
) -> dict[str, Any]:
    """Unified preview & validation for both .csv and .xlsx files (writes only staging batch)."""
    if import_mode not in {"initial", "append", "update"}:
        raise ValidationAppError("import_mode must be one of: initial, append, update.")

    fmt = _validate_upload_basics(content, filename)
    available_sheets: list[str] = []
    chosen_sheet: Optional[str] = None

    if fmt == "csv":
        raw_headers, raw_rows = _read_csv_bytes(content, filename)
    else:
        sheets = _read_xlsx_sheets(content)
        available_sheets = list(sheets.keys())
        chosen_sheet = sheet_name if (sheet_name and sheet_name in sheets) else available_sheets[0]
        if sheet_name and sheet_name not in sheets:
            raise ValidationAppError(
                f"Worksheet '{sheet_name}' not found in workbook. Available: {available_sheets}"
            )
        raw_headers, raw_rows = sheets[chosen_sheet]

    if dataset_type == "auto":
        dataset_type = _guess_dataset_type(raw_headers, chosen_sheet or filename)

    spec = TEMPLATES.get(dataset_type)
    if spec is None:
        raise ValidationAppError(
            f"Unsupported dataset_type '{dataset_type}'.",
            details={"supported_types": list(TEMPLATES.keys())},
        )

    effective_mapping = column_mapping if column_mapping else _auto_map_columns(raw_headers, dataset_type)
    detected, raw_rows = _apply_column_mapping(raw_headers, raw_rows, effective_mapping)

    business = db.get(Business, business_id)
    tz_name = business.timezone if business else "Asia/Kolkata"

    missing_cols = [c for c in spec.required_columns if c not in detected]
    content_hash = hashlib.sha256(content).hexdigest()

    errors: list[dict[str, Any]] = []
    warnings: list[str] = []
    staged_rows: list[dict[str, Any]] = []
    would_create = 0
    would_update = 0
    would_skip = 0

    if missing_cols:
        _add_err(
            errors,
            1,
            ",".join(missing_cols),
            None,
            "missing_required_columns",
            f"Missing required columns: {', '.join(missing_cols)}",
        )
        batch = ImportBatch(
            business_id=business_id,
            dataset_type=dataset_type,
            import_mode=import_mode,
            filename=filename,
            content_hash=content_hash,
            status="failed",
            total_rows=len(raw_rows),
            valid_rows=0,
            error_rows=len(raw_rows),
            warnings_json=warnings,
            staged_rows_json=[],
            created_by=actor_user_id,
        )
        db.add(batch)
        db.flush()
        for e in errors:
            db.add(ImportRowError(batch_id=batch.id, **e))
        db.flush()
        return _format_preview(
            batch,
            detected,
            missing_cols,
            raw_rows[:20],
            errors,
            warnings,
            0,
            0,
            0,
            file_format=fmt,
            sheet_name=chosen_sheet,
            available_sheets=available_sheets,
            applied_mapping=effective_mapping,
        )

    # Preload reference lookups for the business
    existing_products = {
        p.sku: p for p in db.scalars(select(Product).where(Product.business_id == business_id)).all()
    }
    existing_customers = {
        (c.code or ""): c
        for c in db.scalars(select(Customer).where(Customer.business_id == business_id)).all()
        if c.code
    }
    existing_suppliers = {
        (s.code or ""): s
        for s in db.scalars(select(Supplier).where(Supplier.business_id == business_id)).all()
        if s.code
    }
    existing_sales = {
        (s.external_id or s.invoice_no): s
        for s in db.scalars(select(Sale).where(Sale.business_id == business_id)).all()
    }
    existing_purchases = {
        (p.external_id or p.invoice_no): p
        for p in db.scalars(select(Purchase).where(Purchase.business_id == business_id)).all()
    }
    existing_events = {
        e.external_id: e
        for e in db.scalars(select(BusinessEvent).where(BusinessEvent.business_id == business_id)).all()
        if e.external_id
    }
    existing_expenses = {
        e.external_id: e
        for e in db.scalars(select(Expense).where(Expense.business_id == business_id)).all()
        if e.external_id
    }
    existing_credit_ext = {
        e.external_id: e
        for e in db.scalars(select(CreditEntry).where(CreditEntry.business_id == business_id)).all()
        if e.external_id
    }
    existing_adj_ext = {
        m.reference_id
        for m in db.scalars(
            select(InventoryMovement).where(
                InventoryMovement.business_id == business_id,
                InventoryMovement.reference_type == "csv_adjustment",
            )
        ).all()
        if m.reference_id
    }

    seen_keys: set[str] = set()
    error_row_nums: set[int] = set()

    for idx, row in enumerate(raw_rows, start=2):
        row_has_error = False

        def fail(col: str, val: Optional[str], code: str, msg: str) -> None:
            nonlocal row_has_error
            row_has_error = True
            error_row_nums.add(idx)
            _add_err(errors, idx, col, val, code, msg, "error")

        def warn(col: str, val: Optional[str], code: str, msg: str) -> None:
            _add_err(errors, idx, col, val, code, msg, "warning")
            if msg not in warnings and len(warnings) < 25:
                warnings.append(msg)

        try:
            if dataset_type == "business":
                if not row["business_name"]:
                    fail("business_name", row["business_name"], "required", "business_name cannot be blank.")
                tz = row["timezone"] or tz_name
                try:
                    ZoneInfo(tz)
                except Exception:
                    fail("timezone", tz, "invalid_timezone", f"Invalid timezone '{tz}'.")
                bcode = row.get("business_code", "")
                if bcode:
                    other = db.scalars(
                        select(Business).where(Business.code == bcode, Business.id != business_id)
                    ).first()
                    if other is not None:
                        warn(
                            "business_code",
                            bcode,
                            "duplicate_business_code",
                            f"Business code '{bcode}' is already used by another account; a unique code suffix will be assigned on commit.",
                        )
                if not row_has_error:
                    would_update += 1
                    staged_rows.append({**row, "timezone": tz})

            elif dataset_type == "suppliers":
                code = row["supplier_code"]
                if not code:
                    fail("supplier_code", code, "required", "supplier_code cannot be blank.")
                elif code in seen_keys:
                    fail("supplier_code", code, "duplicate_in_file", f"Duplicate supplier_code '{code}'.")
                if not row["name"]:
                    fail("name", row["name"], "required", "Supplier name cannot be blank.")
                lead = 3
                if row.get("lead_time_days"):
                    lead = int(to_decimal(row["lead_time_days"]))
                    if lead < 0:
                        fail("lead_time_days", row["lead_time_days"], "range", "lead_time_days cannot be negative.")
                if not row_has_error:
                    seen_keys.add(code)
                    if code in existing_suppliers:
                        if import_mode == "update":
                            would_update += 1
                        else:
                            would_skip += 1
                    else:
                        would_create += 1
                    staged_rows.append({**row, "lead_time_days": lead})

            elif dataset_type == "products":
                sku = row["sku"]
                if not sku:
                    fail("sku", sku, "required", "SKU cannot be blank.")
                elif sku in seen_keys:
                    fail("sku", sku, "duplicate_in_file", f"Duplicate SKU '{sku}' inside CSV.")
                else:
                    seen_keys.add(sku)
                if not row["name"]:
                    fail("name", row["name"], "required", "Product name cannot be blank.")
                if not row["category"]:
                    fail("category", row["category"], "required", "Category cannot be blank.")
                cost = to_money(row["cost_price"])
                price = to_money(row["selling_price"])
                reorder = to_qty(row["reorder_level"])
                lead = int(to_decimal(row["lead_time_days"]))
                exp = _parse_bool(row["expiry_tracked"])
                if cost < 0:
                    fail("cost_price", row["cost_price"], "range", "cost_price cannot be negative.")
                if price < 0:
                    fail("selling_price", row["selling_price"], "range", "selling_price cannot be negative.")
                if reorder < 0:
                    fail("reorder_level", row["reorder_level"], "range", "reorder_level cannot be negative.")
                if lead < 0:
                    fail("lead_time_days", row["lead_time_days"], "range", "lead_time_days cannot be negative.")
                if price < cost and cost > 0:
                    warn("selling_price", row["selling_price"], "margin_warning", f"SKU '{sku}' selling_price is below cost_price.")
                if not row_has_error:
                    seen_keys.add(sku)
                    if sku in existing_products:
                        if import_mode == "update":
                            would_update += 1
                        else:
                            would_skip += 1
                    else:
                        would_create += 1
                    staged_rows.append(
                        {
                            **row,
                            "cost_price": str(cost),
                            "selling_price": str(price),
                            "reorder_level": str(reorder),
                            "lead_time_days": lead,
                            "expiry_tracked": exp,
                            "safety_stock": str(to_qty(row.get("safety_stock") or "0")),
                        }
                    )

            elif dataset_type == "customers":
                code = row["customer_code"]
                if not code:
                    fail("customer_code", code, "required", "customer_code cannot be blank.")
                elif code in seen_keys:
                    fail("customer_code", code, "duplicate_in_file", f"Duplicate customer_code '{code}'.")
                if not row["display_name"]:
                    fail("display_name", row["display_name"], "required", "display_name cannot be blank.")
                reg_at = _parse_datetime_flexible(row["created_at"], tz_name)
                if not row_has_error:
                    seen_keys.add(code)
                    if code in existing_customers:
                        if import_mode == "update":
                            would_update += 1
                        else:
                            would_skip += 1
                    else:
                        would_create += 1
                    staged_rows.append({**row, "created_at": reg_at.isoformat()})

            elif dataset_type == "inventory_opening":
                sku = row["sku"]
                if sku not in existing_products:
                    fail("sku", sku, "unknown_reference", f"Unknown SKU '{sku}'. Import products first.")
                qty = to_qty(row["opening_quantity"])
                cost = to_money(row["unit_cost"])
                as_of = _parse_datetime_flexible(row["as_of_date"], tz_name)
                if qty < 0:
                    fail("opening_quantity", row["opening_quantity"], "range", "opening_quantity cannot be negative.")
                if cost < 0:
                    fail("unit_cost", row["unit_cost"], "range", "unit_cost cannot be negative.")
                if not row_has_error:
                    would_create += 1
                    staged_rows.append(
                        {
                            **row,
                            "opening_quantity": str(qty),
                            "unit_cost": str(cost),
                            "as_of_date": as_of.isoformat(),
                        }
                    )

            elif dataset_type == "purchases":
                pid = row["purchase_id"]
                if not pid:
                    fail("purchase_id", pid, "required", "purchase_id cannot be blank.")
                elif pid in seen_keys:
                    fail("purchase_id", pid, "duplicate_in_file", f"Duplicate purchase_id '{pid}'.")
                st = row["status"].lower()
                if st not in VALID_PURCHASE_STATUSES:
                    fail("status", row["status"], "invalid_enum", f"Invalid status '{st}'. Allowed: {sorted(VALID_PURCHASE_STATUSES)}.")
                p_at = _parse_datetime_flexible(row["purchased_at"], tz_name)
                if row["supplier_code"] and row["supplier_code"] not in existing_suppliers:
                    warn("supplier_code", row["supplier_code"], "auto_create_supplier", f"Supplier '{row['supplier_code']}' will be auto-created on commit.")
                if not row_has_error:
                    seen_keys.add(pid)
                    if pid in existing_purchases:
                        would_skip += 1
                    else:
                        would_create += 1
                    staged_rows.append({**row, "status": st, "purchased_at": p_at.isoformat()})

            elif dataset_type == "purchase_items":
                pid = row["purchase_id"]
                sku = row["sku"]
                if pid not in existing_purchases:
                    fail("purchase_id", pid, "unknown_reference", f"Unknown purchase_id '{pid}'. Import purchases first.")
                if sku not in existing_products:
                    fail("sku", sku, "unknown_reference", f"Unknown SKU '{sku}'. Import products first.")
                qty = to_qty(row["quantity_received"])
                cost = to_money(row["unit_cost"])
                if qty <= 0:
                    fail("quantity_received", row["quantity_received"], "range", "quantity_received must be positive.")
                if cost < 0:
                    fail("unit_cost", row["unit_cost"], "range", "unit_cost cannot be negative.")
                exp_date = _parse_date_strict(row["expiry_date"]).isoformat() if row.get("expiry_date") else None
                if not row_has_error:
                    would_create += 1
                    staged_rows.append(
                        {
                            **row,
                            "quantity_received": str(qty),
                            "unit_cost": str(cost),
                            "expiry_date": exp_date,
                        }
                    )

            elif dataset_type == "sales":
                sid = row["sale_id"]
                if not sid:
                    fail("sale_id", sid, "required", "sale_id cannot be blank.")
                elif sid in seen_keys:
                    fail("sale_id", sid, "duplicate_in_file", f"Duplicate sale_id '{sid}'.")
                sold_at = _parse_datetime_flexible(row["sold_at"], tz_name)
                pm = row["payment_mode"].lower()
                st = row["status"].lower()
                if pm not in VALID_PAYMENT_MODES:
                    fail("payment_mode", row["payment_mode"], "invalid_enum", f"Invalid payment_mode '{pm}'.")
                if st not in VALID_SALE_STATUSES:
                    fail("status", row["status"], "invalid_enum", f"Invalid sale status '{st}'.")
                if row["customer_code"] and row["customer_code"] not in existing_customers:
                    fail("customer_code", row["customer_code"], "unknown_reference", f"Unknown customer_code '{row['customer_code']}'. Import customers first.")
                disc = to_money(row["discount_total"] or "0")
                tax = to_money(row["tax_total"] or "0")
                if disc < 0 or tax < 0:
                    fail("discount_total", row["discount_total"], "range", "Discounts and taxes cannot be negative.")
                if not row_has_error:
                    seen_keys.add(sid)
                    if sid in existing_sales:
                        would_skip += 1
                    else:
                        would_create += 1
                    staged_rows.append(
                        {
                            **row,
                            "sold_at": sold_at.isoformat(),
                            "payment_mode": pm,
                            "status": st,
                            "discount_total": str(disc),
                            "tax_total": str(tax),
                        }
                    )

            elif dataset_type == "sale_items":
                sid = row["sale_id"]
                sku = row["sku"]
                if sid not in existing_sales:
                    fail("sale_id", sid, "unknown_reference", f"Unknown sale_id '{sid}'. Import sales first.")
                if sku not in existing_products:
                    fail("sku", sku, "unknown_reference", f"Unknown SKU '{sku}'. Import products first.")
                qty = to_qty(row["quantity"])
                price = to_money(row["unit_price"])
                disc = to_money(row["discount_amount"] or "0")
                cost_snap = to_money(row["unit_cost_snapshot"])
                if qty <= 0:
                    fail("quantity", row["quantity"], "range", "quantity must be positive.")
                if price < 0 or disc < 0 or cost_snap < 0:
                    fail("unit_price", row["unit_price"], "range", "Prices, discounts and costs cannot be negative.")
                if not row_has_error:
                    would_create += 1
                    staged_rows.append(
                        {
                            **row,
                            "quantity": str(qty),
                            "unit_price": str(price),
                            "discount_amount": str(disc),
                            "unit_cost_snapshot": str(cost_snap),
                            "tax_amount": str(to_money(row.get("tax_amount") or "0")),
                        }
                    )

            elif dataset_type == "inventory_adjustments":
                aid = row["adjustment_id"]
                sku = row["sku"]
                if not aid:
                    fail("adjustment_id", aid, "required", "adjustment_id cannot be blank.")
                elif aid in seen_keys:
                    fail("adjustment_id", aid, "duplicate_in_file", f"Duplicate adjustment_id '{aid}'.")
                if sku not in existing_products:
                    fail("sku", sku, "unknown_reference", f"Unknown SKU '{sku}'.")
                delta = to_qty(row["quantity_delta"])
                if delta == 0:
                    fail("quantity_delta", row["quantity_delta"], "range", "quantity_delta cannot be zero.")
                if not row["reason"]:
                    fail("reason", row["reason"], "required", "Adjustment reason cannot be blank.")
                occ = _parse_datetime_flexible(row["occurred_at"], tz_name)
                if not row_has_error:
                    seen_keys.add(aid)
                    if aid in existing_adj_ext:
                        would_skip += 1
                    else:
                        would_create += 1
                    staged_rows.append({**row, "quantity_delta": str(delta), "occurred_at": occ.isoformat()})

            elif dataset_type == "stock_batches":
                bcode = row["batch_code"]
                sku = row["sku"]
                if not bcode:
                    fail("batch_code", bcode, "required", "batch_code cannot be blank.")
                if sku not in existing_products:
                    fail("sku", sku, "unknown_reference", f"Unknown SKU '{sku}'.")
                rem = to_qty(row["quantity_remaining"])
                if rem < 0:
                    fail("quantity_remaining", row["quantity_remaining"], "range", "quantity_remaining cannot be negative.")
                cost = to_money(row["unit_cost"])
                recv_at = _parse_datetime_flexible(row["received_at"], tz_name)
                exp_date = _parse_date_strict(row["expiry_date"]).isoformat() if row["expiry_date"] else None
                if not row_has_error:
                    would_create += 1
                    staged_rows.append(
                        {
                            **row,
                            "quantity_remaining": str(rem),
                            "quantity_received": str(to_qty(row.get("quantity_received") or str(rem))),
                            "unit_cost": str(cost),
                            "received_at": recv_at.isoformat(),
                            "expiry_date": exp_date,
                        }
                    )

            elif dataset_type == "credit_payments":
                pay_id = row["payment_id"]
                sid = row["sale_id"]
                ccode = row["customer_code"]
                if not pay_id:
                    fail("payment_id", pay_id, "required", "payment_id cannot be blank.")
                elif pay_id in seen_keys:
                    fail("payment_id", pay_id, "duplicate_in_file", f"Duplicate payment_id '{pay_id}'.")
                if ccode not in existing_customers:
                    fail("customer_code", ccode, "unknown_reference", f"Unknown customer_code '{ccode}'.")
                if sid and sid not in existing_sales:
                    fail("sale_id", sid, "unknown_reference", f"Unknown sale_id '{sid}'.")
                amt = to_money(row["amount"])
                if amt <= 0:
                    fail("amount", row["amount"], "range", "Payment amount must be positive.")
                paid_at = _parse_datetime_flexible(row["paid_at"], tz_name)
                if not row_has_error:
                    seen_keys.add(pay_id)
                    if pay_id in existing_credit_ext:
                        would_skip += 1
                    else:
                        would_create += 1
                    staged_rows.append({**row, "amount": str(amt), "paid_at": paid_at.isoformat()})

            elif dataset_type == "expenses":
                eid = row["expense_id"]
                if not eid:
                    fail("expense_id", eid, "required", "expense_id cannot be blank.")
                elif eid in seen_keys:
                    fail("expense_id", eid, "duplicate_in_file", f"Duplicate expense_id '{eid}'.")
                if not row["category"]:
                    fail("category", row["category"], "required", "category cannot be blank.")
                amt = to_money(row["amount"])
                if amt <= 0:
                    fail("amount", row["amount"], "range", "Expense amount must be positive.")
                occ = _parse_datetime_flexible(row["occurred_at"], tz_name)
                if not row_has_error:
                    seen_keys.add(eid)
                    if eid in existing_expenses:
                        would_skip += 1
                    else:
                        would_create += 1
                    staged_rows.append({**row, "amount": str(amt), "occurred_at": occ.isoformat()})

            elif dataset_type == "business_events":
                ev_id = row["event_id"]
                if not ev_id:
                    fail("event_id", ev_id, "required", "event_id cannot be blank.")
                elif ev_id in seen_keys:
                    fail("event_id", ev_id, "duplicate_in_file", f"Duplicate event_id '{ev_id}'.")
                if not row["name"]:
                    fail("name", row["name"], "required", "Event name cannot be blank.")
                sd = _parse_date_strict(row["start_date"])
                ed = _parse_date_strict(row["end_date"])
                if ed < sd:
                    fail("end_date", row["end_date"], "date_order", "end_date cannot be before start_date.")
                uplift = to_rate(row["uplift_assumption"])
                etype = (row.get("event_type") or "festival").lower()
                if etype not in VALID_EVENT_TYPES:
                    etype = "festival"
                if not row_has_error:
                    seen_keys.add(ev_id)
                    if ev_id in existing_events:
                        if import_mode == "update":
                            would_update += 1
                        else:
                            would_skip += 1
                    else:
                        would_create += 1
                    staged_rows.append(
                        {
                            **row,
                            "start_date": sd.isoformat(),
                            "end_date": ed.isoformat(),
                            "uplift_assumption": str(uplift),
                            "event_type": etype,
                        }
                    )
        except Exception as exc:
            fail("row", None, "parse_error", f"Row validation error: {exc}")

    batch = ImportBatch(
        business_id=business_id,
        dataset_type=dataset_type,
        import_mode=import_mode,
        filename=filename,
        content_hash=content_hash,
        status="previewed",
        total_rows=len(raw_rows),
        valid_rows=len(staged_rows),
        error_rows=len(error_row_nums),
        warnings_json=warnings,
        staged_rows_json=staged_rows,
        created_by=actor_user_id,
    )
    db.add(batch)
    db.flush()
    for e in errors:
        db.add(ImportRowError(batch_id=batch.id, **e))
    db.flush()

    return _format_preview(
        batch,
        detected,
        missing_cols,
        raw_rows[:20],
        errors,
        warnings,
        would_create,
        would_update,
        would_skip,
        file_format=fmt,
        sheet_name=chosen_sheet,
        available_sheets=available_sheets,
        applied_mapping=effective_mapping,
    )


def _format_preview(
    batch: ImportBatch,
    detected: list[str],
    missing_cols: list[str],
    preview_rows: list[dict[str, Any]],
    errors: list[dict[str, Any]],
    warnings: list[str],
    would_create: int,
    would_update: int,
    would_skip: int,
    *,
    file_format: str = "csv",
    sheet_name: Optional[str] = None,
    available_sheets: Optional[list[str]] = None,
    applied_mapping: Optional[dict[str, str]] = None,
) -> dict[str, Any]:
    err_models = [
        {
            "id": str(i),
            "row_number": e["row_number"],
            "column_name": e["column_name"],
            "invalid_value": e["invalid_value"],
            "error_code": e["error_code"],
            "message": e["message"],
            "severity": e["severity"],
        }
        for i, e in enumerate(errors, start=1)
    ]
    return {
        "batch_id": batch.id,
        "dataset_type": batch.dataset_type,
        "import_mode": batch.import_mode,
        "filename": batch.filename,
        "file_format": file_format,
        "sheet_name": sheet_name,
        "available_sheets": available_sheets or [],
        "applied_mapping": applied_mapping or {},
        "status": batch.status,
        "detected_columns": detected,
        "missing_required_columns": missing_cols,
        "total_rows": batch.total_rows,
        "valid_rows": batch.valid_rows,
        "error_rows": batch.error_rows,
        "warning_count": sum(1 for e in errors if e["severity"] == "warning"),
        "would_create": would_create,
        "would_update": would_update,
        "would_skip": would_skip,
        "preview_rows": preview_rows,
        "errors": err_models,
        "warnings": warnings,
    }


def commit_import_batch(
    db: Session,
    *,
    business_id: str,
    batch_id: str,
    actor_user_id: Optional[str] = None,
) -> dict[str, Any]:
    """Commit validated staged rows atomically into normal business tables."""
    batch = db.scalars(
        select(ImportBatch).where(
            ImportBatch.id == batch_id,
            ImportBatch.business_id == business_id,
        )
    ).first()
    if batch is None:
        raise NotFoundError(f"Import batch '{batch_id}' not found.")
    if batch.status in {"committed", "committed_with_warnings"}:
        raise ConflictError(f"Import batch '{batch_id}' has already been committed.")
    if batch.status == "failed":
        raise ValidationAppError("Cannot commit a failed preview batch with structural errors.")

    rows: list[dict[str, Any]] = batch.staged_rows_json or []
    ds = batch.dataset_type
    mode = batch.import_mode
    business = db.get(Business, business_id)
    if business is None:
        raise NotFoundError("Business not found.")

    created = 0
    updated = 0
    skipped = 0

    try:
        if ds == "business":
            for r in rows:
                requested_code = (r.get("business_code") or "").strip()
                if requested_code:
                    taken = db.scalars(
                        select(Business).where(Business.code == requested_code, Business.id != business_id)
                    ).first()
                    if taken is None:
                        business.code = requested_code
                    elif not business.code:
                        business.code = f"{requested_code}-{business_id[:6]}"
                business.name = r["business_name"]
                business.sector = r.get("sector") or business.sector
                business.location = r.get("location") or business.location
                business.region = r.get("region") or business.region
                business.timezone = r.get("timezone") or business.timezone
                business.currency = r.get("currency") or business.currency
                business.opening_days = r.get("opening_days") or business.opening_days
                if r.get("opening_hours"):
                    business.opening_hours = r["opening_hours"]
                updated += 1

        elif ds == "suppliers":
            for r in rows:
                existing = db.scalars(
                    select(Supplier).where(Supplier.business_id == business_id, Supplier.code == r["supplier_code"])
                ).first()
                if existing:
                    if mode == "update":
                        existing.name = r["name"]
                        existing.phone = r.get("phone") or existing.phone
                        existing.email = r.get("email") or existing.email
                        existing.lead_time_days = int(r.get("lead_time_days") or existing.lead_time_days)
                        existing.payment_terms = r.get("payment_terms") or existing.payment_terms
                        updated += 1
                    else:
                        skipped += 1
                else:
                    db.add(
                        Supplier(
                            business_id=business_id,
                            code=r["supplier_code"],
                            name=r["name"],
                            phone=r.get("phone") or None,
                            email=r.get("email") or None,
                            lead_time_days=int(r.get("lead_time_days") or 3),
                            payment_terms=r.get("payment_terms") or None,
                        )
                    )
                    created += 1

        elif ds == "products":
            cats = {
                c.name.lower(): c
                for c in db.scalars(select(Category).where(Category.business_id == business_id)).all()
            }
            for r in rows:
                cat_name = r["category"]
                cat = cats.get(cat_name.lower())
                if cat is None:
                    cat = Category(business_id=business_id, name=cat_name)
                    db.add(cat)
                    db.flush()
                    cats[cat_name.lower()] = cat
                existing = db.scalars(
                    select(Product).where(Product.business_id == business_id, Product.sku == r["sku"])
                ).first()
                if existing:
                    if mode == "update":
                        existing.name = r["name"]
                        existing.category_id = cat.id
                        existing.unit = r["unit"]
                        existing.cost_price = to_money(r["cost_price"])
                        existing.selling_price = to_money(r["selling_price"])
                        existing.reorder_level = to_qty(r["reorder_level"])
                        existing.safety_stock = to_qty(r.get("safety_stock") or "0")
                        existing.lead_time_days = int(r["lead_time_days"])
                        existing.expiry_tracked = bool(r["expiry_tracked"])
                        existing.updated_by = actor_user_id
                        updated += 1
                    else:
                        skipped += 1
                else:
                    db.add(
                        Product(
                            business_id=business_id,
                            category_id=cat.id,
                            sku=r["sku"],
                            name=r["name"],
                            brand=r.get("brand") or None,
                            barcode=r.get("barcode") or None,
                            unit=r["unit"],
                            cost_price=to_money(r["cost_price"]),
                            selling_price=to_money(r["selling_price"]),
                            reorder_level=to_qty(r["reorder_level"]),
                            safety_stock=to_qty(r.get("safety_stock") or "0"),
                            lead_time_days=int(r["lead_time_days"]),
                            shelf_life_days=int(r["shelf_life_days"]) if r.get("shelf_life_days") else None,
                            expiry_tracked=bool(r["expiry_tracked"]),
                            created_by=actor_user_id,
                            updated_by=actor_user_id,
                        )
                    )
                    created += 1

        elif ds == "customers":
            for r in rows:
                existing = db.scalars(
                    select(Customer).where(Customer.business_id == business_id, Customer.code == r["customer_code"])
                ).first()
                if existing:
                    if mode == "update":
                        existing.display_name = r["display_name"]
                        existing.segment = r.get("segment") or existing.segment
                        existing.phone = r.get("phone") or existing.phone
                        existing.email = r.get("email") or existing.email
                        updated += 1
                    else:
                        skipped += 1
                else:
                    db.add(
                        Customer(
                            business_id=business_id,
                            code=r["customer_code"],
                            display_name=r["display_name"],
                            segment=r.get("segment") or "regular",
                            phone=r.get("phone") or None,
                            email=r.get("email") or None,
                            contact_preference=r.get("contact_preference") or "whatsapp",
                            registered_at=datetime.fromisoformat(r["created_at"]),
                        )
                    )
                    created += 1

        elif ds == "inventory_opening":
            pmap = {p.sku: p for p in db.scalars(select(Product).where(Product.business_id == business_id)).all()}
            for r in rows:
                p = pmap[r["sku"]]
                qty = to_qty(r["opening_quantity"])
                cost = to_money(r["unit_cost"])
                ts = datetime.fromisoformat(r["as_of_date"])
                db.add(
                    InventoryMovement(
                        business_id=business_id,
                        product_id=p.id,
                        movement_type="opening",
                        quantity_delta=qty,
                        unit_cost=cost,
                        reference_type="csv_opening",
                        reference_id=f"{batch.id}:{p.sku}",
                        reason="Opening stock CSV import",
                        occurred_at=ts,
                        created_by=actor_user_id,
                    )
                )
                if (r.get("batch_code") or r.get("expiry_date")) and qty > 0:
                    bcode = r.get("batch_code") or f"OPEN-{p.sku}"
                    exp = date.fromisoformat(r["expiry_date"]) if r.get("expiry_date") else None
                    db.add(
                        StockBatch(
                            business_id=business_id,
                            product_id=p.id,
                            batch_code=bcode,
                            quantity_received=qty,
                            quantity_remaining=qty,
                            received_at=ts,
                            expiry_date=exp,
                            unit_cost=cost,
                        )
                    )
                created += 1

        elif ds == "purchases":
            smap = {
                s.code: s
                for s in db.scalars(select(Supplier).where(Supplier.business_id == business_id)).all()
                if s.code
            }
            for r in rows:
                existing = db.scalars(
                    select(Purchase).where(
                        Purchase.business_id == business_id, Purchase.external_id == r["purchase_id"]
                    )
                ).first()
                if existing:
                    skipped += 1
                    continue
                sup_id = None
                if r.get("supplier_code"):
                    sup = smap.get(r["supplier_code"])
                    if sup is None:
                        sup = Supplier(business_id=business_id, code=r["supplier_code"], name=r["supplier_code"])
                        db.add(sup)
                        db.flush()
                        smap[r["supplier_code"]] = sup
                    sup_id = sup.id
                purchased_at = datetime.fromisoformat(r["purchased_at"])
                db.add(
                    Purchase(
                        business_id=business_id,
                        external_id=r["purchase_id"],
                        supplier_id=sup_id,
                        invoice_no=r.get("invoice_no") or r["purchase_id"],
                        purchased_at=purchased_at,
                        received_at=purchased_at if r["status"] == "received" else None,
                        status=r["status"],
                        total=ZERO,
                        notes=r.get("notes") or None,
                        created_by=actor_user_id,
                    )
                )
                created += 1

        elif ds == "purchase_items":
            pmap = {p.sku: p for p in db.scalars(select(Product).where(Product.business_id == business_id)).all()}
            purmap = {
                (p.external_id or p.invoice_no): p
                for p in db.scalars(select(Purchase).where(Purchase.business_id == business_id)).all()
            }
            for r in rows:
                pur = purmap[r["purchase_id"]]
                prod = pmap[r["sku"]]
                qty = to_qty(r["quantity_received"])
                cost = to_money(r["unit_cost"])
                exp = date.fromisoformat(r["expiry_date"]) if r.get("expiry_date") else None
                db.add(
                    PurchaseItem(
                        purchase_id=pur.id,
                        business_id=business_id,
                        product_id=prod.id,
                        quantity=qty,
                        quantity_received=qty if pur.status == "received" else ZERO_QTY,
                        unit_cost=cost,
                        batch_code=r.get("batch_code") or None,
                        expiry_date=exp,
                    )
                )
                pur.total = to_money(pur.total + (qty * cost))
                if pur.status == "received":
                    db.add(
                        InventoryMovement(
                            business_id=business_id,
                            product_id=prod.id,
                            movement_type="purchase",
                            quantity_delta=qty,
                            unit_cost=cost,
                            reference_type="purchase",
                            reference_id=pur.id,
                            reason=f"Purchase CSV import {pur.invoice_no}",
                            occurred_at=pur.received_at or pur.purchased_at,
                            created_by=actor_user_id,
                        )
                    )
                    if r.get("batch_code") or exp:
                        bcode = r.get("batch_code") or f"PO-{pur.invoice_no}-{prod.sku}"
                        db.add(
                            StockBatch(
                                business_id=business_id,
                                product_id=prod.id,
                                batch_code=bcode,
                                quantity_received=qty,
                                quantity_remaining=qty,
                                received_at=pur.received_at or pur.purchased_at,
                                expiry_date=exp,
                                unit_cost=cost,
                            )
                        )
                created += 1

        elif ds == "sales":
            cmap = {
                c.code: c
                for c in db.scalars(select(Customer).where(Customer.business_id == business_id)).all()
                if c.code
            }
            for r in rows:
                existing = db.scalars(
                    select(Sale).where(Sale.business_id == business_id, Sale.external_id == r["sale_id"])
                ).first()
                if existing:
                    skipped += 1
                    continue
                cust = cmap.get(r["customer_code"]) if r.get("customer_code") else None
                sold_at = datetime.fromisoformat(r["sold_at"])
                due = date.fromisoformat(r["due_date"]) if r.get("due_date") else (
                    (sold_at + timedelta(days=15)).date() if r["payment_mode"] == "credit" else None
                )
                db.add(
                    Sale(
                        business_id=business_id,
                        external_id=r["sale_id"],
                        invoice_no=r.get("invoice_no") or r["sale_id"],
                        customer_id=cust.id if cust else None,
                        sold_at=sold_at,
                        payment_mode=r["payment_mode"],
                        status=r["status"],
                        subtotal=ZERO,
                        discount_total=to_money(r["discount_total"]),
                        tax_total=to_money(r["tax_total"]),
                        total=ZERO,
                        paid_amount=ZERO,
                        due_date=due,
                        notes=r.get("notes") or None,
                        created_by=actor_user_id,
                    )
                )
                created += 1

        elif ds == "sale_items":
            pmap = {p.sku: p for p in db.scalars(select(Product).where(Product.business_id == business_id)).all()}
            smap = {
                (s.external_id or s.invoice_no): s
                for s in db.scalars(select(Sale).where(Sale.business_id == business_id)).all()
            }
            touched_sales: dict[str, Sale] = {}
            for r in rows:
                sale = smap[r["sale_id"]]
                prod = pmap[r["sku"]]
                qty = to_qty(r["quantity"])
                unit_price = to_money(r["unit_price"])
                disc = to_money(r["discount_amount"])
                tax = to_money(r.get("tax_amount") or "0")
                cost_snap = to_money(r["unit_cost_snapshot"])
                gross = to_money(qty * unit_price)
                line_net = to_money(gross - disc)
                db.add(
                    SaleItem(
                        sale_id=sale.id,
                        business_id=business_id,
                        product_id=prod.id,
                        quantity=qty,
                        returned_quantity=ZERO_QTY,
                        unit_price=unit_price,
                        discount_amount=disc,
                        tax_amount=tax,
                        unit_cost_snapshot=cost_snap,
                        line_net_amount=line_net,
                    )
                )
                sale.subtotal = to_money(sale.subtotal + gross)
                touched_sales[sale.id] = sale
                if sale.status in {"completed", "partially_returned"}:
                    db.add(
                        InventoryMovement(
                            business_id=business_id,
                            product_id=prod.id,
                            movement_type="sale",
                            quantity_delta=to_qty(-qty),
                            unit_cost=cost_snap,
                            reference_type="sale",
                            reference_id=sale.id,
                            reason=f"Sale CSV import {sale.invoice_no}",
                            occurred_at=sale.sold_at,
                            created_by=actor_user_id,
                        )
                    )
                created += 1

            # Recompute sale totals & create receivable charges for credit sales
            db.flush()
            for sale in touched_sales.values():
                items = db.scalars(select(SaleItem).where(SaleItem.sale_id == sale.id)).all()
                sum_disc = sum((i.discount_amount for i in items), ZERO)
                effective_disc = max(to_money(sum_disc), to_money(sale.discount_total))
                sale.discount_total = effective_disc
                sale.total = to_money(sale.subtotal - effective_disc + sale.tax_total)
                if sale.payment_mode != "credit":
                    sale.paid_amount = sale.total
                elif sale.customer_id and sale.status == "completed":
                    existing_charge = db.scalars(
                        select(CreditEntry).where(
                            CreditEntry.business_id == business_id,
                            CreditEntry.sale_id == sale.id,
                            CreditEntry.entry_type == "charge",
                        )
                    ).first()
                    if existing_charge:
                        existing_charge.amount = sale.total
                    else:
                        db.add(
                            CreditEntry(
                                business_id=business_id,
                                customer_id=sale.customer_id,
                                sale_id=sale.id,
                                entry_type="charge",
                                amount=sale.total,
                                payment_mode="credit",
                                due_date=sale.due_date,
                                occurred_at=sale.sold_at,
                                status="open",
                                notes=f"Credit invoice {sale.invoice_no} (CSV import)",
                                created_by=actor_user_id,
                            )
                        )

        elif ds == "inventory_adjustments":
            pmap = {p.sku: p for p in db.scalars(select(Product).where(Product.business_id == business_id)).all()}
            existing_refs = {
                m.reference_id
                for m in db.scalars(
                    select(InventoryMovement).where(
                        InventoryMovement.business_id == business_id,
                        InventoryMovement.reference_type == "csv_adjustment",
                    )
                ).all()
            }
            for r in rows:
                if r["adjustment_id"] in existing_refs:
                    skipped += 1
                    continue
                prod = pmap[r["sku"]]
                mtype = r.get("movement_type") or "adjustment"
                db.add(
                    InventoryMovement(
                        business_id=business_id,
                        product_id=prod.id,
                        movement_type=mtype,
                        quantity_delta=to_qty(r["quantity_delta"]),
                        unit_cost=to_money(r.get("unit_cost") or prod.cost_price),
                        reference_type="csv_adjustment",
                        reference_id=r["adjustment_id"],
                        reason=r["reason"],
                        occurred_at=datetime.fromisoformat(r["occurred_at"]),
                        created_by=actor_user_id,
                    )
                )
                created += 1

        elif ds == "stock_batches":
            pmap = {p.sku: p for p in db.scalars(select(Product).where(Product.business_id == business_id)).all()}
            for r in rows:
                prod = pmap[r["sku"]]
                existing = db.scalars(
                    select(StockBatch).where(
                        StockBatch.business_id == business_id,
                        StockBatch.product_id == prod.id,
                        StockBatch.batch_code == r["batch_code"],
                    )
                ).first()
                exp = date.fromisoformat(r["expiry_date"]) if r.get("expiry_date") else None
                if existing:
                    existing.quantity_remaining = to_qty(r["quantity_remaining"])
                    existing.unit_cost = to_money(r["unit_cost"])
                    existing.expiry_date = exp
                    updated += 1
                else:
                    db.add(
                        StockBatch(
                            business_id=business_id,
                            product_id=prod.id,
                            batch_code=r["batch_code"],
                            quantity_received=to_qty(r["quantity_received"]),
                            quantity_remaining=to_qty(r["quantity_remaining"]),
                            received_at=datetime.fromisoformat(r["received_at"]),
                            expiry_date=exp,
                            unit_cost=to_money(r["unit_cost"]),
                        )
                    )
                    created += 1

        elif ds == "credit_payments":
            cmap = {
                c.code: c
                for c in db.scalars(select(Customer).where(Customer.business_id == business_id)).all()
                if c.code
            }
            smap = {
                (s.external_id or s.invoice_no): s
                for s in db.scalars(select(Sale).where(Sale.business_id == business_id)).all()
            }
            for r in rows:
                existing = db.scalars(
                    select(CreditEntry).where(
                        CreditEntry.business_id == business_id,
                        CreditEntry.external_id == r["payment_id"],
                    )
                ).first()
                if existing:
                    skipped += 1
                    continue
                cust = cmap[r["customer_code"]]
                sale = smap.get(r["sale_id"]) if r.get("sale_id") else None
                amt = to_money(r["amount"])
                db.add(
                    CreditEntry(
                        business_id=business_id,
                        external_id=r["payment_id"],
                        customer_id=cust.id,
                        sale_id=sale.id if sale else None,
                        entry_type="payment",
                        amount=amt,
                        payment_mode=r.get("payment_mode") or "cash",
                        occurred_at=datetime.fromisoformat(r["paid_at"]),
                        status="settled",
                        notes=r.get("notes") or f"Payment {r['payment_id']} (CSV import)",
                        created_by=actor_user_id,
                    )
                )
                if sale:
                    sale.paid_amount = to_money(sale.paid_amount + amt)
                created += 1

        elif ds == "expenses":
            for r in rows:
                existing = db.scalars(
                    select(Expense).where(
                        Expense.business_id == business_id, Expense.external_id == r["expense_id"]
                    )
                ).first()
                if existing:
                    skipped += 1
                    continue
                db.add(
                    Expense(
                        business_id=business_id,
                        external_id=r["expense_id"],
                        category=r["category"],
                        amount=to_money(r["amount"]),
                        occurred_at=datetime.fromisoformat(r["occurred_at"]),
                        note=r.get("note") or None,
                        created_by=actor_user_id,
                    )
                )
                created += 1

        elif ds == "business_events":
            for r in rows:
                existing = db.scalars(
                    select(BusinessEvent).where(
                        BusinessEvent.business_id == business_id,
                        BusinessEvent.external_id == r["event_id"],
                    )
                ).first()
                if existing:
                    if mode == "update":
                        existing.name = r["name"]
                        existing.start_date = date.fromisoformat(r["start_date"])
                        existing.end_date = date.fromisoformat(r["end_date"])
                        existing.target_category = r.get("category") or None
                        existing.expected_uplift = to_rate(r["uplift_assumption"])
                        updated += 1
                    else:
                        skipped += 1
                else:
                    db.add(
                        BusinessEvent(
                            business_id=business_id,
                            external_id=r["event_id"],
                            name=r["name"],
                            event_type=r.get("event_type") or "festival",
                            region=r.get("region") or business.region,
                            target_category=r.get("category") or None,
                            start_date=date.fromisoformat(r["start_date"]),
                            end_date=date.fromisoformat(r["end_date"]),
                            expected_uplift=to_rate(r["uplift_assumption"]),
                            notes=r.get("notes") or None,
                        )
                    )
                    created += 1

        warning_count = sum(1 for e in batch.errors if e.severity == "warning")
        batch.created_count = created
        batch.updated_count = updated
        batch.skipped_count = skipped
        batch.status = "committed_with_warnings" if (warning_count > 0 or batch.error_rows > 0) else "committed"
        batch.committed_at = utc_now()
        batch.staged_rows_json = None  # free staged payload after commit
        batch.summary_json = {
            "created": created,
            "updated": updated,
            "skipped": skipped,
            "error_rows": batch.error_rows,
            "warning_count": warning_count,
        }
        business.forecasts_stale = True

        record_audit_event(
            db,
            business_id=business_id,
            actor_user_id=actor_user_id,
            action="import_batch_committed",
            entity_type="import_batch",
            entity_id=batch.id,
            summary=f"Committed {ds}: {created} created, {updated} updated, {skipped} skipped",
        )
        db.flush()

    except Exception as exc:
        db.rollback()
        raise ValidationAppError(f"Import commit failed and was rolled back atomically: {exc}") from exc

    msg = (
        f"Import completed — {created} created, {updated} updated, {skipped} skipped. "
        f"{batch.error_rows} error rows skipped. {warning_count} warnings need review."
    )
    return {
        "batch_id": batch.id,
        "dataset_type": batch.dataset_type,
        "status": batch.status,
        "total_rows": batch.total_rows,
        "created_count": created,
        "updated_count": updated,
        "skipped_count": skipped,
        "error_rows": batch.error_rows,
        "warning_count": warning_count,
        "message": msg,
        "forecasts_marked_stale": True,
        "dashboard_link": "/dashboard",
        "errors_link": f"/api/v1/import/batches/{batch.id}/errors",
    }


def export_batch_errors_csv(db: Session, *, business_id: str, batch_id: str) -> str:
    batch = db.scalars(
        select(ImportBatch).where(
            ImportBatch.id == batch_id,
            ImportBatch.business_id == business_id,
        )
    ).first()
    if batch is None:
        raise NotFoundError(f"Import batch '{batch_id}' not found.")
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(["row_number", "column_name", "invalid_value", "error_code", "severity", "message"])
    for err in sorted(batch.errors, key=lambda e: e.row_number):
        writer.writerow(
            [err.row_number, err.column_name or "", err.invalid_value or "", err.error_code, err.severity, err.message]
        )
    return buf.getvalue()
