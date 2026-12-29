from __future__ import annotations

import math
from typing import Any, Optional, Sequence, Type, TypeVar

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session


ModelT = TypeVar("ModelT")


def paginate_query(
    db: Session,
    stmt: Select[tuple[ModelT]],
    *,
    page: int = 1,
    page_size: int = 50,
) -> tuple[Sequence[ModelT], int, int]:
    page = max(1, page)
    page_size = min(max(1, page_size), 500)
    count_stmt = select(func.count()).select_from(stmt.order_by(None).subquery())
    total = int(db.execute(count_stmt).scalar_one())
    pages = max(1, math.ceil(total / page_size)) if total > 0 else 1
    rows = db.scalars(stmt.offset((page - 1) * page_size).limit(page_size)).all()
    return rows, total, pages


def get_scoped_or_none(
    db: Session,
    model: Type[ModelT],
    *,
    business_id: str,
    entity_id: str,
) -> Optional[ModelT]:
    return db.scalars(
        select(model).where(
            getattr(model, "id") == entity_id,
            getattr(model, "business_id") == business_id,
        )
    ).first()
