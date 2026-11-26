"""Consent, data export and account deletion: the worker controls their data."""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit import record_event
from app.auth import get_current_user
from app.db import get_db
from app.models import ConsentPurpose, ConsentRecord, LedgerEntry, User
from app.schemas import (
    ConsentHistoryItem,
    ConsentState,
    ConsentUpdate,
    LedgerEntryOut,
    UserOut,
)
from app.services.consent import current_consents

router = APIRouter(prefix="/privacy", tags=["privacy"])


def _consent_states(db: Session, user: User) -> list[dict]:
    latest = current_consents(db, user)
    return [
        {
            "purpose": purpose,
            "granted": bool(latest.get(purpose) and latest[purpose].granted),
            "updated_at": latest[purpose].created_at if purpose in latest else None,
        }
        for purpose in ConsentPurpose
    ]


@router.get("/consents", response_model=list[ConsentState])
def get_consents(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[dict]:
    """Every purpose is listed; anything never granted is off by default."""
    return _consent_states(db, user)


@router.put("/consents", response_model=list[ConsentState])
def update_consents(
    body: ConsentUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    latest = current_consents(db, user)
    changed = []
    for purpose, granted in body.consents.items():
        current = latest.get(purpose)
        if current is None or current.granted != granted:
            db.add(ConsentRecord(user_id=user.id, purpose=purpose, granted=granted))
            changed.append(f"{purpose.value}={'on' if granted else 'off'}")
    if changed:
        record_event(db, user.id, "consent.updated", details={"changes": changed})
        db.commit()
    return _consent_states(db, user)


@router.get("/consents/history", response_model=list[ConsentHistoryItem])
def consent_history(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list:
    return db.scalars(
        select(ConsentRecord)
        .where(ConsentRecord.user_id == user.id)
        .order_by(ConsentRecord.created_at.desc())
    ).all()


@router.get("/export")
def export_my_data(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> JSONResponse:
    """Everything we hold about the worker, as a downloadable JSON file."""
    entries = db.scalars(
        select(LedgerEntry).where(LedgerEntry.user_id == user.id).order_by(LedgerEntry.occurred_on)
    ).all()
    consents = db.scalars(
        select(ConsentRecord).where(ConsentRecord.user_id == user.id).order_by(ConsentRecord.created_at)
    ).all()

    payload = {
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "profile": UserOut.model_validate(user).model_dump(mode="json"),
        "ledger_entries": [LedgerEntryOut.model_validate(e).model_dump(mode="json") for e in entries],
        "consent_history": [ConsentHistoryItem.model_validate(c).model_dump(mode="json") for c in consents],
        "note": "SMS text is never stored by ArthikSetu, so it is not part of this export.",
    }
    record_event(db, user.id, "privacy.exported")
    db.commit()
    return JSONResponse(
        payload,
        headers={"Content-Disposition": 'attachment; filename="arthiksetu-my-data.json"'},
    )


@router.delete("/data", status_code=status.HTTP_204_NO_CONTENT)
def delete_my_data(
    confirm: str = Query(description="Must be the word DELETE"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    """Permanently delete the account and every record that belongs to it."""
    if confirm != "DELETE":
        raise HTTPException(status_code=400, detail="Pass confirm=DELETE to permanently delete your data")
    user_id = user.id
    db.delete(user)  # ledger entries and consents cascade
    record_event(db, user_id, "user.deleted", "user", user_id)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
