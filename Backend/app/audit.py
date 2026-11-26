"""Audit log helper. Callers commit the surrounding transaction."""

from sqlalchemy.orm import Session

from app.models import AuditLog


def record_event(
    db: Session,
    actor_id: str | None,
    action: str,
    entity: str | None = None,
    entity_id: str | None = None,
    details: dict | None = None,
) -> None:
    """Append an audit event. Never put personal data (names, amounts, SMS text) in details."""
    db.add(
        AuditLog(
            actor_id=actor_id,
            action=action,
            entity=entity,
            entity_id=entity_id,
            details=details,
        )
    )
