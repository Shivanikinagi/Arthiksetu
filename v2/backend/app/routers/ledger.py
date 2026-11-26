"""The worker's earnings and expense ledger."""

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.audit import record_event
from app.auth import get_current_user
from app.db import get_db
from app.models import EntryType, LedgerEntry, ReviewStatus, SourceType, User
from app.schemas import (
    LedgerEntryCreate,
    LedgerEntryOut,
    LedgerEntryUpdate,
    LedgerPage,
    LedgerSummary,
)
from app.services.ledger import summarise

router = APIRouter(prefix="/ledger", tags=["ledger"])


def _owned_entry(db: Session, user: User, entry_id: str) -> LedgerEntry:
    entry = db.get(LedgerEntry, entry_id)
    # Same 404 whether it doesn't exist or belongs to someone else.
    if entry is None or entry.user_id != user.id:
        raise HTTPException(status_code=404, detail="Entry not found")
    return entry


@router.post("/entries", response_model=LedgerEntryOut, status_code=status.HTTP_201_CREATED)
def create_entry(
    body: LedgerEntryCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> LedgerEntry:
    entry = LedgerEntry(
        user_id=user.id,
        **body.model_dump(),
        source_type=SourceType.user_entered,
        review_status=ReviewStatus.confirmed,
    )
    db.add(entry)
    db.flush()
    record_event(db, user.id, "ledger.entry_created", "ledger_entry", entry.id, {"source": "user_entered"})
    db.commit()
    return entry


@router.get("/entries", response_model=LedgerPage)
def list_entries(
    date_from: date | None = Query(default=None, alias="from"),
    date_to: date | None = Query(default=None, alias="to"),
    platform: str | None = None,
    entry_type: EntryType | None = None,
    source_type: SourceType | None = None,
    review_status: ReviewStatus | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    query = select(LedgerEntry).where(LedgerEntry.user_id == user.id)
    if date_from:
        query = query.where(LedgerEntry.occurred_on >= date_from)
    if date_to:
        query = query.where(LedgerEntry.occurred_on <= date_to)
    if platform:
        query = query.where(LedgerEntry.platform == platform)
    if entry_type:
        query = query.where(LedgerEntry.entry_type == entry_type)
    if source_type:
        query = query.where(LedgerEntry.source_type == source_type)
    if review_status:
        query = query.where(LedgerEntry.review_status == review_status)

    total = db.scalar(select(func.count()).select_from(query.subquery()))
    items = db.scalars(
        query.order_by(LedgerEntry.occurred_on.desc(), LedgerEntry.created_at.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    return {"items": items, "total": total}


@router.get("/summary", response_model=LedgerSummary)
def ledger_summary(
    date_from: date | None = Query(default=None, alias="from"),
    date_to: date | None = Query(default=None, alias="to"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    query = select(LedgerEntry).where(LedgerEntry.user_id == user.id)
    if date_from:
        query = query.where(LedgerEntry.occurred_on >= date_from)
    if date_to:
        query = query.where(LedgerEntry.occurred_on <= date_to)
    return summarise(db.scalars(query).all())


@router.patch("/entries/{entry_id}", response_model=LedgerEntryOut)
def update_entry(
    entry_id: str,
    body: LedgerEntryUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> LedgerEntry:
    entry = _owned_entry(db, user, entry_id)
    changes = body.model_dump(exclude_unset=True)

    content_fields = set(changes) - {"review_status"}
    if content_fields and entry.source_type != SourceType.user_entered:
        # Imported records are evidence: keep them as read. The worker can
        # reject a wrong one and add a corrected entry by hand instead.
        raise HTTPException(
            status_code=409,
            detail="Imported entries can't be edited. Reject it and add a corrected entry instead.",
        )

    for field, value in changes.items():
        setattr(entry, field, ReviewStatus(value) if field == "review_status" else value)

    record_event(db, user.id, "ledger.entry_updated", "ledger_entry", entry.id, {"fields": sorted(changes)})
    db.commit()
    return entry


@router.delete("/entries/{entry_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_entry(
    entry_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    entry = _owned_entry(db, user, entry_id)
    if entry.source_type != SourceType.user_entered:
        raise HTTPException(
            status_code=409,
            detail="Imported entries can't be deleted. Mark it as rejected instead.",
        )
    db.delete(entry)
    record_event(db, user.id, "ledger.entry_deleted", "ledger_entry", entry_id)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
