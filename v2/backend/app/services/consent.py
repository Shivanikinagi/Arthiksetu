"""Consent lookups. Consent history is append-only; the newest row wins."""

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ConsentPurpose, ConsentRecord, User


def current_consents(db: Session, user: User) -> dict[ConsentPurpose, ConsentRecord]:
    rows = db.scalars(
        select(ConsentRecord)
        .where(ConsentRecord.user_id == user.id)
        .order_by(ConsentRecord.created_at, ConsentRecord.id)
    ).all()
    latest: dict[ConsentPurpose, ConsentRecord] = {}
    for row in rows:
        latest[row.purpose] = row
    return latest


def has_consent(db: Session, user: User, purpose: ConsentPurpose) -> bool:
    record = current_consents(db, user).get(purpose)
    return bool(record and record.granted)


def require_consent(db: Session, user: User, purpose: ConsentPurpose) -> None:
    if not has_consent(db, user, purpose):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Consent required for '{purpose.value}'. Grant it in privacy settings first.",
        )
