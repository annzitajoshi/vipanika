from __future__ import annotations

import json
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile, status
from fastapi.responses import PlainTextResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.deps import AuthContext, get_current_auth
from app.core.exceptions import NotFoundError, ValidationAppError
from app.db.session import get_db
from app.models.imports import ImportBatch
from app.schemas.imports import (
    ImportBatchCreateRequest,
    ImportBatchResponse,
    ImportCommitResponse,
    ImportInspectResponse,
    ImportPreviewResponse,
    ImportRowErrorResponse,
    ImportTemplateInfo,
)
from app.services.import_pipeline import (
    commit_import_batch,
    export_batch_errors_csv,
    get_template_csv,
    inspect_import_file,
    list_templates,
    preview_csv_import,
)


router = APIRouter(prefix="/import", tags=["Excel & CSV Data Import"])


@router.get("/templates", response_model=list[ImportTemplateInfo])
def get_import_templates() -> list[ImportTemplateInfo]:
    return [ImportTemplateInfo.model_validate(t) for t in list_templates()]


@router.get("/templates/{dataset_type}/download")
def download_import_template(dataset_type: str) -> PlainTextResponse:
    filename, csv_text = get_template_csv(dataset_type)
    return PlainTextResponse(
        content=csv_text,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/inspect", response_model=ImportInspectResponse)
async def inspect_import(
    file: UploadFile = File(...),
    _auth: AuthContext = Depends(get_current_auth),
) -> ImportInspectResponse:
    content = await file.read()
    info = inspect_import_file(content, file.filename or "upload.csv")
    return ImportInspectResponse.model_validate(info)


@router.post("/preview", response_model=ImportPreviewResponse)
async def preview_import(
    dataset_type: str = Form("auto"),
    import_mode: str = Form("append"),
    sheet_name: Optional[str] = Form(None),
    column_mapping: Optional[str] = Form(None),
    file: UploadFile = File(...),
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> ImportPreviewResponse:
    content = await file.read()
    parsed_mapping: Optional[dict[str, str]] = None
    if column_mapping:
        try:
            raw_map = json.loads(column_mapping)
            if not isinstance(raw_map, dict):
                raise ValueError("column_mapping must be a JSON object")
            parsed_mapping = {str(k): str(v) for k, v in raw_map.items() if v}
        except Exception as exc:
            raise ValidationAppError(f"Invalid column_mapping JSON: {exc}") from exc

    preview = preview_csv_import(
        db,
        business_id=auth.business_id,
        dataset_type=dataset_type.strip().lower(),
        filename=file.filename or f"{dataset_type}.csv",
        content=content,
        import_mode=import_mode.strip().lower(),
        sheet_name=sheet_name.strip() if sheet_name else None,
        column_mapping=parsed_mapping,
        actor_user_id=auth.user_id,
    )
    db.commit()
    return ImportPreviewResponse.model_validate(preview)


@router.get("/batches", response_model=list[ImportBatchResponse])
def list_import_batches(
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> list[ImportBatchResponse]:
    rows = db.scalars(
        select(ImportBatch)
        .where(ImportBatch.business_id == auth.business_id)
        .order_by(ImportBatch.created_at.desc())
    ).all()
    return [ImportBatchResponse.model_validate(b) for b in rows]


@router.post("/batches", response_model=ImportBatchResponse, status_code=status.HTTP_201_CREATED)
def confirm_or_fetch_batch(
    payload: ImportBatchCreateRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> ImportBatchResponse:
    if payload.batch_id:
        batch = db.scalars(
            select(ImportBatch).where(
                ImportBatch.id == payload.batch_id,
                ImportBatch.business_id == auth.business_id,
            )
        ).first()
        if batch is None:
            raise NotFoundError(f"Import batch '{payload.batch_id}' not found.")
        return ImportBatchResponse.model_validate(batch)
    batch = ImportBatch(
        business_id=auth.business_id,
        dataset_type=payload.dataset_type,
        import_mode=payload.import_mode,
        filename=f"{payload.dataset_type}.csv",
        status="previewed",
        created_by=auth.user_id,
    )
    db.add(batch)
    db.commit()
    db.refresh(batch)
    return ImportBatchResponse.model_validate(batch)


@router.get("/batches/{batch_id}", response_model=ImportBatchResponse)
def get_import_batch(
    batch_id: str,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> ImportBatchResponse:
    batch = db.scalars(
        select(ImportBatch).where(
            ImportBatch.id == batch_id,
            ImportBatch.business_id == auth.business_id,
        )
    ).first()
    if batch is None:
        raise NotFoundError(f"Import batch '{batch_id}' not found.")
    return ImportBatchResponse.model_validate(batch)


@router.post("/batches/{batch_id}/commit", response_model=ImportCommitResponse)
def commit_batch(
    batch_id: str,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> ImportCommitResponse:
    res = commit_import_batch(
        db,
        business_id=auth.business_id,
        batch_id=batch_id,
        actor_user_id=auth.user_id,
    )
    db.commit()
    return ImportCommitResponse.model_validate(res)


@router.get("/batches/{batch_id}/errors")
def get_batch_errors(
    batch_id: str,
    format: str = Query(default="json", pattern="^(json|csv)$"),
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    if format == "csv":
        csv_text = export_batch_errors_csv(db, business_id=auth.business_id, batch_id=batch_id)
        return PlainTextResponse(
            content=csv_text,
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="import_errors_{batch_id[:8]}.csv"'},
        )
    batch = db.scalars(
        select(ImportBatch).where(
            ImportBatch.id == batch_id,
            ImportBatch.business_id == auth.business_id,
        )
    ).first()
    if batch is None:
        raise NotFoundError(f"Import batch '{batch_id}' not found.")
    return [
        ImportRowErrorResponse.model_validate(e).model_dump(mode="json")
        for e in sorted(batch.errors, key=lambda x: x.row_number)
    ]
