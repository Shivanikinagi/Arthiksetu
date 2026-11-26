"""Request/response schemas for the v1 API.

Money is serialised as a decimal string (e.g. "1250.50") to avoid float errors.
"""

from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models import ConsentPurpose, EntryType, ReviewStatus, SourceType
from app.platforms import canonical_platform

Language = Literal["hi", "mr", "en"]

Money = Annotated[Decimal, Field(gt=0, le=Decimal("10000000"), max_digits=12, decimal_places=2)]


def _validate_date(value: date) -> date:
    # Allow a day of slack for time-zone differences between phone and server.
    if value > date.today() + timedelta(days=1):
        raise ValueError("date cannot be in the future")
    if value < date(2015, 1, 1):
        raise ValueError("date is too far in the past")
    return value


class LedgerEntryCreate(BaseModel):
    """A worker typing in an entry by hand. Always recorded as `user_entered`."""

    entry_type: EntryType
    platform: str | None = None
    amount: Money
    occurred_on: date
    description: str | None = Field(default=None, max_length=255)

    @field_validator("occurred_on")
    @classmethod
    def _date(cls, v: date) -> date:
        return _validate_date(v)

    @field_validator("platform")
    @classmethod
    def _platform(cls, v: str | None) -> str | None:
        return canonical_platform(v)


class LedgerEntryUpdate(BaseModel):
    """Imported entries only accept `review_status`; hand-entered ones can be corrected."""

    review_status: Literal["confirmed", "rejected"] | None = None
    entry_type: EntryType | None = None
    platform: str | None = None
    amount: Money | None = None
    occurred_on: date | None = None
    description: str | None = Field(default=None, max_length=255)

    @field_validator("occurred_on")
    @classmethod
    def _date(cls, v: date | None) -> date | None:
        return None if v is None else _validate_date(v)

    @field_validator("platform")
    @classmethod
    def _platform(cls, v: str | None) -> str | None:
        return canonical_platform(v)


class LedgerEntryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    entry_type: EntryType
    platform: str | None
    amount: Decimal
    currency: str
    occurred_on: date
    description: str | None
    source_type: SourceType
    confidence: Decimal | None
    review_status: ReviewStatus
    created_at: datetime


class LedgerPage(BaseModel):
    items: list[LedgerEntryOut]
    total: int


class MonthSummary(BaseModel):
    month: str
    gross_income: Decimal
    deductions: Decimal
    expenses: Decimal
    net_work_income: Decimal
    other_credits: Decimal
    by_platform: dict[str, Decimal]
    by_source: dict[str, Decimal]
    income_days: int
    pending_review_count: int
    pending_review_amount: Decimal


class LedgerSummary(BaseModel):
    months: list[MonthSummary]


class ConsentState(BaseModel):
    purpose: ConsentPurpose
    granted: bool
    updated_at: datetime | None


class ConsentUpdate(BaseModel):
    consents: dict[ConsentPurpose, bool] = Field(min_length=1)


class ConsentHistoryItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    purpose: ConsentPurpose
    granted: bool
    created_at: datetime


class SmsMessage(BaseModel):
    body: str = Field(max_length=2000)
    # When the phone received it; used only if the text itself has no date.
    received_at: datetime | None = None


class SmsIngestRequest(BaseModel):
    messages: list[SmsMessage] = Field(max_length=500)


class SmsIngestResult(BaseModel):
    imported: int
    duplicates: int
    skipped: int
    skipped_reasons: dict[str, int]
    entries: list[LedgerEntryOut]


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    email: str | None
    display_name: str | None
    preferred_language: str
    city: str | None
    created_at: datetime


class UserUpdate(BaseModel):
    display_name: str | None = Field(default=None, max_length=120)
    preferred_language: Language | None = None
    city: str | None = Field(default=None, max_length=80)
