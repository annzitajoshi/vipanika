from __future__ import annotations

from typing import Any, Optional

from sqlalchemy.orm import Session

from app.core.money import utc_now
from app.models.core import AuditEvent


def record_audit_event(
    db: Session,
    *,
    business_id: str,
    actor_user_id: Optional[str],
    action: str,
    entity_type: str,
    entity_id: Optional[str] = None,
    summary: Optional[str] = None,
    metadata: Optional[dict[str, Any]] = None,
) -> AuditEvent:
    event = AuditEvent(
        business_id=business_id,
        actor_user_id=actor_user_id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        summary=summary,
        metadata_json=metadata,
        occurred_at=utc_now(),
    )
    db.add(event)
    return event
