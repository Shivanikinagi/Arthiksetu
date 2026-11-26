"""Database models.

Design rules (from the Income Passport plan):
- Money is stored as Numeric(12, 2), never float.
- Every ledger entry records where it came from (`source_type`). Nothing is
  labelled "verified" just because software read it.
- Raw SMS text is not stored; only a hash used to skip duplicates.
- All user-owned rows cascade-delete with the user (right to erasure).
"""

import enum
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


def _uuid() -> str:
    return str(uuid.uuid4())


def _now() -> datetime:
    return datetime.now(timezone.utc)


class SourceType(str, enum.Enum):
    """Where a ledger entry came from, in descending order of trust."""

    bank_statement = "bank_statement"          # parsed from a bank statement PDF
    bank_sms = "bank_sms"                      # parsed from a bank credit SMS
    platform_screenshot = "platform_screenshot"  # read from a platform app screenshot
    user_entered = "user_entered"              # typed in by the worker


class EntryType(str, enum.Enum):
    payout = "payout"          # money a platform transferred to the worker's bank
    earning = "earning"        # earnings shown on a platform statement
    incentive = "incentive"
    tip = "tip"
    deduction = "deduction"
    refund = "refund"
    expense = "expense"        # work expense (fuel, maintenance, data...)
    other = "other"


class ReviewStatus(str, enum.Enum):
    auto_accepted = "auto_accepted"  # deterministic parser was confident
    needs_review = "needs_review"    # worker should confirm before it counts
    confirmed = "confirmed"          # worker confirmed it
    rejected = "rejected"            # worker said it's wrong; excluded from totals


class ConsentPurpose(str, enum.Enum):
    sms_parsing = "sms_parsing"
    statement_upload = "statement_upload"
    document_processing = "document_processing"
    ai_processing = "ai_processing"
    passport_sharing = "passport_sharing"


def _enum(e: type[enum.Enum]) -> Enum:
    # Store enum values as plain strings so migrations stay portable.
    return Enum(e, native_enum=False, length=32, values_callable=lambda x: [m.value for m in x])


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    # Subject claim from the identity provider (Supabase user id).
    auth_subject: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    email: Mapped[str | None] = mapped_column(String(320))
    display_name: Mapped[str | None] = mapped_column(String(120))
    preferred_language: Mapped[str] = mapped_column(String(8), default="hi")
    city: Mapped[str | None] = mapped_column(String(80))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)

    entries: Mapped[list["LedgerEntry"]] = relationship(
        back_populates="user", cascade="all, delete-orphan", passive_deletes=True
    )
    consents: Mapped[list["ConsentRecord"]] = relationship(
        back_populates="user", cascade="all, delete-orphan", passive_deletes=True
    )


class LedgerEntry(Base):
    __tablename__ = "ledger_entries"
    __table_args__ = (
        UniqueConstraint("user_id", "dedupe_key", name="uq_ledger_user_dedupe"),
        Index("ix_ledger_user_date", "user_id", "occurred_on"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)

    entry_type: Mapped[EntryType] = mapped_column(_enum(EntryType))
    platform: Mapped[str | None] = mapped_column(String(40))
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    currency: Mapped[str] = mapped_column(String(3), default="INR")
    occurred_on: Mapped[date] = mapped_column(Date)
    description: Mapped[str | None] = mapped_column(String(255))

    source_type: Mapped[SourceType] = mapped_column(_enum(SourceType))
    # Optional pointer to the source (e.g. an import job or document id).
    source_ref: Mapped[str | None] = mapped_column(String(64))
    # Hash of the normalised source record, so re-importing the same SMS/row is a no-op.
    dedupe_key: Mapped[str | None] = mapped_column(String(64))
    confidence: Mapped[Decimal | None] = mapped_column(Numeric(3, 2))
    review_status: Mapped[ReviewStatus] = mapped_column(_enum(ReviewStatus))

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)

    user: Mapped[User] = relationship(back_populates="entries")


class ConsentRecord(Base):
    """Append-only consent history. The latest row per purpose is the current state."""

    __tablename__ = "consent_records"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    purpose: Mapped[ConsentPurpose] = mapped_column(_enum(ConsentPurpose))
    granted: Mapped[bool] = mapped_column(Boolean)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    user: Mapped[User] = relationship(back_populates="consents")


class AuditLog(Base):
    """Security and change history.

    `actor_id` is deliberately not a foreign key so that the record of an
    account deletion survives the deletion itself (it holds no personal data).
    """

    __tablename__ = "audit_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    actor_id: Mapped[str | None] = mapped_column(String(36), index=True)
    action: Mapped[str] = mapped_column(String(64))
    entity: Mapped[str | None] = mapped_column(String(40))
    entity_id: Mapped[str | None] = mapped_column(String(36))
    details: Mapped[dict | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
