"""Importing records into the ledger from worker-provided sources."""

from collections import Counter

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit import record_event
from app.auth import get_current_user
from app.db import get_db
from app.models import ConsentPurpose, EntryType, LedgerEntry, ReviewStatus, SourceType, User
from app.schemas import SmsIngestRequest, SmsIngestResult
from app.services.consent import require_consent
from app.services.sms import AUTO_ACCEPT_THRESHOLD, dedupe_key, parse_sms

router = APIRouter(prefix="/ingest", tags=["ingest"])


@router.post("/sms", response_model=SmsIngestResult)
def ingest_sms(
    body: SmsIngestRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Parse bank credit SMS into payout entries.

    The SMS text itself is never stored or echoed back; only a hash is kept
    so the same message can't be imported twice.
    """
    require_consent(db, user, ConsentPurpose.sms_parsing)

    keys = [dedupe_key(m.body) for m in body.messages]
    existing = set(
        db.scalars(
            select(LedgerEntry.dedupe_key).where(
                LedgerEntry.user_id == user.id, LedgerEntry.dedupe_key.in_(keys)
            )
        )
    )

    reasons: Counter[str] = Counter()
    created: list[LedgerEntry] = []
    duplicates = 0
    seen: set[str] = set()

    for message, key in zip(body.messages, keys):
        if key in existing or key in seen:
            duplicates += 1
            continue
        seen.add(key)

        result = parse_sms(message.body, message.received_at)
        if result.credit is None:
            reasons[result.skip_reason or "unknown"] += 1
            continue

        c = result.credit
        entry = LedgerEntry(
            user_id=user.id,
            entry_type=EntryType.payout,
            platform=c.platform,
            amount=c.amount,
            occurred_on=c.occurred_on,
            description=f"{c.platform} payout (bank SMS)",
            source_type=SourceType.bank_sms,
            dedupe_key=key,
            confidence=c.confidence,
            review_status=(
                ReviewStatus.auto_accepted
                if c.confidence >= AUTO_ACCEPT_THRESHOLD
                else ReviewStatus.needs_review
            ),
        )
        db.add(entry)
        created.append(entry)

    db.flush()
    record_event(
        db,
        user.id,
        "ingest.sms",
        details={"imported": len(created), "duplicates": duplicates, "skipped": sum(reasons.values())},
    )
    db.commit()

    return {
        "imported": len(created),
        "duplicates": duplicates,
        "skipped": sum(reasons.values()),
        "skipped_reasons": dict(reasons),
        "entries": created,
    }
