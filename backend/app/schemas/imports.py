from __future__ import annotations

from datetime import datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field

from app.schemas.common import ORMModel


class ImportTemplateInfo(BaseModel):
    dataset_type: str
    filename: str
    description: str
    required_columns: list[str]
    optional_columns: list[str]
    all_columns: list[str]
    dependency_order: int


class ImportRowErrorResponse(ORMModel):
    id: str
    row_number: int
    column_name: Optional[str] = None
    invalid_value: Optional[str] = None
    error_code: str
    message: str
    severity: str


class ImportPreviewResponse(BaseModel):
    batch_id: str
    dataset_type: str
    import_mode: str
    filename: str
    status: str
    detected_columns: list[str]
    missing_required_columns: list[str]
    total_rows: int
    valid_rows: int
    error_rows: int
    warning_count: int
    would_create: int
    would_update: int
    would_skip: int
    preview_rows: list[dict[str, Any]]
    errors: list[ImportRowErrorResponse]
    warnings: list[str]


class ImportBatchCreateRequest(BaseModel):
    dataset_type: str
    import_mode: Literal["initial", "append", "update"] = "append"
    batch_id: Optional[str] = None


class ImportBatchResponse(ORMModel):
    id: str
    business_id: str
    dataset_type: str
    import_mode: str
    filename: str
    status: str
    total_rows: int
    valid_rows: int
    error_rows: int
    created_count: int
    updated_count: int
    skipped_count: int
    warnings_json: Optional[list[str]] = None
    summary_json: Optional[dict[str, Any]] = None
    committed_at: Optional[datetime] = None
    created_at: datetime


class ImportCommitResponse(BaseModel):
    batch_id: str
    dataset_type: str
    status: str
    created_count: int
    updated_count: int
    skipped_count: int
    warning_count: int
    message: str
    forecasts_marked_stale: bool
    dashboard_link: str = "/dashboard"
    errors_link: str
