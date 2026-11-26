"""Deterministic parser for bank credit SMS from gig platforms.

It is deliberately strict: a message only becomes a ledger entry when it is
clearly a credit, names a known platform, and has a currency-marked amount.
Anything ambiguous is skipped with a reason rather than guessed at. Account
balances, OTPs, debits and promotional cashback are never counted as income.
"""

import hashlib
import re
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from app.platforms import detect_platform

_AMOUNT = re.compile(
    r"(?:₹|\bRs\.?|\bINR)\s*([0-9][0-9,]*(?:\.[0-9]{1,2})?)"
    r"|([0-9][0-9,]*(?:\.[0-9]{1,2})?)\s*(?:₹|\bRs\b\.?|\bINR\b)",
    re.I,
)
# Words that, just before an amount, mean it is not the credited amount.
_NOT_THE_CREDIT = re.compile(r"(bal(ance)?|avl|available|limit|o/s|outstanding|due)\W{0,3}\s*(is\s*)?:?\s*$", re.I)

_CREDIT = re.compile(r"\b(credited|deposited|received|added\s+to)\b|\bcr\b", re.I)
_DEBIT = re.compile(r"\b(debited|withdrawn|spent|deducted|sent\s+to|paid\s+to|purchase)\b|\bdr\b", re.I)
_OTP = re.compile(r"\b(otp|one[\s-]*time\s+password|verification\s+code)\b", re.I)
_PROMO = re.compile(r"\b(cashback|offer|win|reward\s+points|coupon|discount)\b", re.I)
_ACCOUNT = re.compile(r"\b(a/?c|acct|account)\b", re.I)

_MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], start=1)}
_DATE_NUMERIC = re.compile(r"\b(\d{1,2})[-/.](\d{1,2})[-/.](\d{2}|\d{4})\b")
_DATE_NAMED = re.compile(r"\b(\d{1,2})[-\s/]?([A-Za-z]{3})[A-Za-z]*[-\s/,]*(\d{2}|\d{4})\b")
_DATE_ISO = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")

AUTO_ACCEPT_THRESHOLD = Decimal("0.90")


@dataclass(frozen=True)
class ParsedCredit:
    platform: str
    amount: Decimal
    occurred_on: date
    confidence: Decimal
    date_from_text: bool


@dataclass(frozen=True)
class ParseResult:
    credit: ParsedCredit | None
    skip_reason: str | None = None


def normalise(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().lower()


def dedupe_key(text: str) -> str:
    return hashlib.sha256(("sms:" + normalise(text)).encode()).hexdigest()


def _year(y: str) -> int:
    return 2000 + int(y) if len(y) == 2 else int(y)


def _extract_date(text: str) -> date | None:
    """Indian bank SMS use day-first dates."""
    if m := _DATE_ISO.search(text):
        candidates = [(int(m[1]), int(m[2]), int(m[3]))]
    else:
        candidates = []
        if m := _DATE_NUMERIC.search(text):
            candidates.append((_year(m[3]), int(m[2]), int(m[1])))
        if (m := _DATE_NAMED.search(text)) and m[2].lower() in _MONTHS:
            candidates.append((_year(m[3]), _MONTHS[m[2].lower()], int(m[1])))
    for y, mo, d in candidates:
        try:
            return date(y, mo, d)
        except ValueError:
            continue
    return None


def _extract_amount(text: str) -> Decimal | None:
    for m in _AMOUNT.finditer(text):
        if _NOT_THE_CREDIT.search(text[max(0, m.start() - 25):m.start()]):
            continue
        raw = (m[1] or m[2]).replace(",", "")
        try:
            value = Decimal(raw).quantize(Decimal("0.01"))
        except InvalidOperation:
            continue
        if value > 0:
            return value
    return None


def parse_sms(text: str, received_at: datetime | None = None) -> ParseResult:
    if not text or not text.strip():
        return ParseResult(None, "empty")
    if _OTP.search(text):
        return ParseResult(None, "otp")
    if _PROMO.search(text):
        return ParseResult(None, "promotional")

    credit, debit = _CREDIT.search(text), _DEBIT.search(text)
    if not credit:
        return ParseResult(None, "debit" if debit else "not_a_credit")
    if debit and debit.start() < credit.start():
        # e.g. "debited ... and credited to beneficiary" from the sender's side
        return ParseResult(None, "debit")

    platform = detect_platform(text)
    if platform is None:
        return ParseResult(None, "unknown_platform")

    amount = _extract_amount(text)
    if amount is None:
        return ParseResult(None, "no_amount")

    occurred_on = _extract_date(text)
    date_from_text = occurred_on is not None
    if occurred_on is None:
        if received_at is None:
            return ParseResult(None, "no_date")
        occurred_on = received_at.date()

    confidence = Decimal("0.80")
    if date_from_text:
        confidence += Decimal("0.10")
    if _ACCOUNT.search(text):
        confidence += Decimal("0.05")

    return ParseResult(ParsedCredit(platform, amount, occurred_on, confidence, date_from_text))
