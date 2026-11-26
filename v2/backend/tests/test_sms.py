from datetime import date, datetime
from decimal import Decimal

import pytest

from app.db import SessionLocal
from app.models import ConsentPurpose, ConsentRecord, User
from app.services.sms import dedupe_key, parse_sms
from tests.conftest import dev_auth

# Synthetic messages modelled on common Indian bank SMS formats.
SWIGGY_NEFT = (
    "Rs.1,250.00 credited to A/c XX4821 on 05-10-26 by NEFT from BUNDL TECHNOLOGIES "
    "PVT LTD. Avl Bal Rs.8,430.55 -HDFC Bank"
)
ZOMATO_IMPS = "INR 2,310.50 credited to your account XX1234 on 07-Oct-2026 via IMPS from ZOMATO LIMITED. Ref 612345678901"
BLINKIT_NO_DATE = "Dear Customer, Rs 980 has been credited to a/c **7712 from BLINK COMMERCE PVT LTD payout."
OTP = "123456 is your OTP to verify credit of Rs 500 to Swiggy wallet. Do not share."
DEBIT = "Rs 450.00 debited from A/c XX4821 on 05-10-26 to SWIGGY for UPI order. Avl Bal Rs 7,980.55"
CASHBACK = "Congrats! Rs 50 cashback credited to your Zomato wallet. Offer valid till 31 Oct."
FAMILY = "Rs 5,000.00 credited to A/c XX4821 on 06-10-26 by UPI from RAMESH KUMAR. Avl Bal Rs 13,430"
NO_CURRENCY = "Your A/c XX4821 is credited with 1250 from Swiggy on 05-10-26"


def test_parses_swiggy_neft_using_legal_name_and_ignores_balance():
    r = parse_sms(SWIGGY_NEFT)
    assert r.credit is not None
    assert r.credit.platform == "Swiggy"
    assert r.credit.amount == Decimal("1250.00")   # not the 8,430.55 balance
    assert r.credit.occurred_on == date(2026, 10, 5)
    assert r.credit.confidence >= Decimal("0.90")


def test_parses_named_month_dates():
    r = parse_sms(ZOMATO_IMPS)
    assert r.credit.platform == "Zomato"
    assert r.credit.amount == Decimal("2310.50")
    assert r.credit.occurred_on == date(2026, 10, 7)


def test_missing_date_falls_back_to_received_time_with_lower_confidence():
    r = parse_sms(BLINKIT_NO_DATE, received_at=datetime(2026, 10, 9, 18, 30))
    assert r.credit.platform == "Blinkit"
    assert r.credit.occurred_on == date(2026, 10, 9)
    assert r.credit.confidence < Decimal("0.90")


def test_missing_date_without_received_time_is_skipped():
    assert parse_sms(BLINKIT_NO_DATE).skip_reason == "no_date"


@pytest.mark.parametrize(
    "text, reason",
    [
        (OTP, "otp"),
        (DEBIT, "debit"),
        (CASHBACK, "promotional"),
        (FAMILY, "unknown_platform"),   # money from family is not work income
        (NO_CURRENCY, "no_amount"),     # never guess a bare number
        ("", "empty"),
    ],
)
def test_skips_non_income(text, reason):
    r = parse_sms(text)
    assert r.credit is None
    assert r.skip_reason == reason


def test_ola_does_not_match_inside_other_words():
    text = "Rs 300 credited to A/c XX1 on 01-10-26 from COCA COLA DISTRIBUTORS"
    assert parse_sms(text).skip_reason == "unknown_platform"


def test_dedupe_key_ignores_whitespace_and_case():
    assert dedupe_key("Rs 10  credited") == dedupe_key("rs 10 credited ")


# ---- endpoint ---------------------------------------------------------------

def _grant_sms_consent(client, subject="worker-1"):
    client.get("/api/v1/me", headers=dev_auth(subject))
    with SessionLocal() as db:
        user = db.query(User).filter_by(auth_subject=subject).one()
        db.add(ConsentRecord(user_id=user.id, purpose=ConsentPurpose.sms_parsing, granted=True))
        db.commit()


def _ingest(client, messages, subject="worker-1"):
    return client.post(
        "/api/v1/ingest/sms",
        json={"messages": [{"body": m} if isinstance(m, str) else m for m in messages]},
        headers=dev_auth(subject),
    )


def test_ingest_requires_consent(client):
    r = _ingest(client, [SWIGGY_NEFT])
    assert r.status_code == 403


def test_ingest_imports_skips_and_dedupes(client):
    _grant_sms_consent(client)
    r = _ingest(
        client,
        [
            SWIGGY_NEFT,
            ZOMATO_IMPS,
            {"body": BLINKIT_NO_DATE, "received_at": "2026-10-09T18:30:00"},
            OTP,
            DEBIT,
            FAMILY,
            SWIGGY_NEFT,  # duplicate within the same batch
        ],
    )
    assert r.status_code == 200
    body = r.json()
    assert body["imported"] == 3
    assert body["duplicates"] == 1
    assert body["skipped"] == 3
    assert body["skipped_reasons"] == {"otp": 1, "debit": 1, "unknown_platform": 1}
    assert all(e["source_type"] == "bank_sms" for e in body["entries"])
    statuses = sorted(e["review_status"] for e in body["entries"])
    assert statuses == ["auto_accepted", "auto_accepted", "needs_review"]
    assert "BUNDL" not in r.text  # SMS text is never echoed back

    # Re-sending the same messages later imports nothing new.
    again = _ingest(client, [SWIGGY_NEFT, ZOMATO_IMPS]).json()
    assert again["imported"] == 0 and again["duplicates"] == 2

    # Imported payouts show up in the summary; the needs-review one is pending.
    oct_ = client.get("/api/v1/ledger/summary", headers=dev_auth()).json()["months"][0]
    assert oct_["gross_income"] == "3560.50"
    assert oct_["by_source"] == {"bank_sms": "3560.50"}
    assert oct_["pending_review_count"] == 1


def test_same_sms_can_be_imported_by_different_users(client):
    _grant_sms_consent(client, "a")
    _grant_sms_consent(client, "b")
    assert _ingest(client, [SWIGGY_NEFT], "a").json()["imported"] == 1
    assert _ingest(client, [SWIGGY_NEFT], "b").json()["imported"] == 1
