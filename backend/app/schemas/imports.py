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


class InspectedSheetInfo(BaseModel):
    sheet_name: str
    row_count: int
    headers: list[str]
    suggested_dataset_type: str
    suggested_mapping: dict[str, str]
    sample_rows: list[dict[str, str]]


class ImportInspectResponse(BaseModel):
    filename: str
    file_format: Literal["csv", "xlsx"]
    file_size_bytes: int
    sheets: list[InspectedSheetInfo]
    warnings: list[str] = Field(default_factory=list)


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
    file_format: str = "csv"
    sheet_name: Optional[str] = None
    available_sheets: list[str] = Field(default_factory=list)
    applied_mapping: dict[str, str] = Field(default_factory=dict)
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
    total_rows: int = 0
    created_count: int
    updated_count: int
    skipped_count: int
    error_rows: int = 0
    warning_count: int
    message: str
    forecasts_marked_stale: bool
    dashboard_link: str = "/dashboard"
    errors_link: str
