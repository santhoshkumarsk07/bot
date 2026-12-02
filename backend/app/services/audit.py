"""Audit logging: record significant actions for traceability and compliance."""
from __future__ import annotations

from sqlalchemy.orm import Session

from ..models import AuditLog


def record(
    db: Session,
    *,
    owner_id: int | None,
    category: str,
    action: str,
    detail: dict | None = None,
) -> AuditLog:
    entry = AuditLog(
        owner_id=owner_id,
        category=category,
        action=action,
        detail=detail or {},
    )
    db.add(entry)
    db.commit()
    db.refresh(entry)
    return entry
