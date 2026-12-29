from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from sqlalchemy import (
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.money import utc_now
from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.db.types import UTCDateTime


class ImportBatch(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "import_batches"
    __table_args__ = (
        Index("ix_import_batches_business_created", "business_id", "created_at"),
    )

    business_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True
    )
    dataset_type: Mapped[str] = mapped_column(String(64), nullable=False)
    import_mode: Mapped[str] = mapped_column(String(32), nullable=False, default="append")  # initial | append | update
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    content_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="previewed"
    )  # previewed | committed | failed | committed_with_warnings
    total_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    valid_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    updated_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    skipped_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    warnings_json: Mapped[Optional[Any]] = mapped_column(JSON, nullable=True)
    summary_json: Mapped[Optional[Any]] = mapped_column(JSON, nullable=True)
    staged_rows_json: Mapped[Optional[Any]] = mapped_column(JSON, nullable=True)
    committed_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime(), nullable=True)
    created_by: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)

    errors: Mapped[list["ImportRowError"]] = relationship(
        back_populates="batch", cascade="all, delete-orphan"
    )


class ImportRowError(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "import_row_errors"
    __table_args__ = (
        Index("ix_import_row_errors_batch_row", "batch_id", "row_number"),
    )

    batch_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("import_batches.id", ondelete="CASCADE"), nullable=False
    )
    row_number: Mapped[int] = mapped_column(Integer, nullable=False)
    column_name: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    invalid_value: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    error_code: Mapped[str] = mapped_column(String(64), nullable=False, default="invalid_value")
    message: Mapped[str] = mapped_column(Text, nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False, default="error")  # error | warning
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now, nullable=False)

    batch: Mapped["ImportBatch"] = relationship(back_populates="errors")
