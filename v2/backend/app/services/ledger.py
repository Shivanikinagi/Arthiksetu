"""Deterministic ledger calculations. No AI is involved in any number here.

Totals only include entries the worker hasn't rejected and that don't need
review. Entries waiting for review are reported separately so the worker can
see what's pending without it silently inflating their income.
"""

from collections import defaultdict
from collections.abc import Iterable
from decimal import Decimal

from app.models import EntryType, LedgerEntry, ReviewStatus

INCOME_TYPES = {EntryType.payout, EntryType.earning, EntryType.incentive, EntryType.tip}
OUTFLOW_TYPES = {EntryType.deduction, EntryType.expense}
COUNTED_STATUSES = {ReviewStatus.auto_accepted, ReviewStatus.confirmed}

ZERO = Decimal("0.00")


def _month(entry: LedgerEntry) -> str:
    return entry.occurred_on.strftime("%Y-%m")


def _money(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"))


def summarise(entries: Iterable[LedgerEntry]) -> dict:
    """Monthly totals, newest month first."""
    months: dict[str, dict] = defaultdict(
        lambda: {
            "gross_income": ZERO,
            "deductions": ZERO,
            "expenses": ZERO,
            "other_credits": ZERO,
            "by_platform": defaultdict(lambda: ZERO),
            "by_source": defaultdict(lambda: ZERO),
            "income_days": set(),
            "pending_review_count": 0,
            "pending_review_amount": ZERO,
        }
    )

    for e in entries:
        if e.review_status == ReviewStatus.rejected:
            continue
        m = months[_month(e)]
        if e.review_status not in COUNTED_STATUSES:
            m["pending_review_count"] += 1
            m["pending_review_amount"] += e.amount
            continue

        if e.entry_type in INCOME_TYPES:
            m["gross_income"] += e.amount
            m["by_platform"][e.platform or "Unknown"] += e.amount
            m["by_source"][e.source_type.value] += e.amount
            m["income_days"].add(e.occurred_on)
        elif e.entry_type == EntryType.deduction:
            m["deductions"] += e.amount
        elif e.entry_type == EntryType.expense:
            m["expenses"] += e.amount
        else:  # refund / other: shown, but not counted as work income
            m["other_credits"] += e.amount

    result = []
    for month in sorted(months, reverse=True):
        m = months[month]
        result.append(
            {
                "month": month,
                "gross_income": _money(m["gross_income"]),
                "deductions": _money(m["deductions"]),
                "expenses": _money(m["expenses"]),
                "net_work_income": _money(m["gross_income"] - m["deductions"] - m["expenses"]),
                "other_credits": _money(m["other_credits"]),
                "by_platform": {k: _money(v) for k, v in sorted(m["by_platform"].items())},
                "by_source": {k: _money(v) for k, v in sorted(m["by_source"].items())},
                "income_days": len(m["income_days"]),
                "pending_review_count": m["pending_review_count"],
                "pending_review_amount": _money(m["pending_review_amount"]),
            }
        )
    return {"months": result}
