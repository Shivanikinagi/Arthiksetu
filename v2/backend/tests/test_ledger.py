from datetime import date, timedelta
from decimal import Decimal

from app.db import SessionLocal
from app.models import EntryType, LedgerEntry, ReviewStatus, SourceType, User
from tests.conftest import dev_auth


def _add(client, headers=None, **overrides):
    body = {
        "entry_type": "payout",
        "platform": "swiggy",
        "amount": "1250.50",
        "occurred_on": "2026-10-05",
        **overrides,
    }
    return client.post("/api/v1/ledger/entries", json=body, headers=headers or dev_auth())


def _imported_entry(subject: str, **fields) -> str:
    """Insert an entry as an importer would (not user_entered)."""
    with SessionLocal() as db:
        user = db.query(User).filter_by(auth_subject=subject).one()
        values = {
            "entry_type": EntryType.payout,
            "platform": "Zomato",
            "amount": Decimal("900.00"),
            "occurred_on": date(2026, 10, 6),
            "source_type": SourceType.bank_sms,
            "review_status": ReviewStatus.auto_accepted,
            **fields,
        }
        entry = LedgerEntry(user_id=user.id, **values)
        db.add(entry)
        db.commit()
        return entry.id


def test_create_entry_is_labelled_user_entered(client):
    r = _add(client)
    assert r.status_code == 201
    body = r.json()
    assert body["platform"] == "Swiggy"           # normalised
    assert body["amount"] == "1250.50"            # exact decimal string
    assert body["source_type"] == "user_entered"  # never "verified"
    assert body["review_status"] == "confirmed"


def test_rejects_bad_amounts_dates_and_platforms(client):
    assert _add(client, amount="-5").status_code == 422
    assert _add(client, amount="0").status_code == 422
    assert _add(client, amount="10.555").status_code == 422
    future = (date.today() + timedelta(days=10)).isoformat()
    assert _add(client, occurred_on=future).status_code == 422
    assert _add(client, platform="NotAnApp").status_code == 422


def test_client_cannot_choose_source_type(client):
    r = _add(client, source_type="bank_statement")
    assert r.status_code == 201
    assert r.json()["source_type"] == "user_entered"


def test_list_is_scoped_to_user_and_filterable(client):
    _add(client)
    _add(client, platform="zomato", occurred_on="2026-09-01")
    _add(client, headers=dev_auth("someone-else"))

    mine = client.get("/api/v1/ledger/entries", headers=dev_auth()).json()
    assert mine["total"] == 2
    assert mine["items"][0]["occurred_on"] == "2026-10-05"  # newest first

    zomato = client.get("/api/v1/ledger/entries?platform=Zomato", headers=dev_auth()).json()
    assert zomato["total"] == 1

    october = client.get("/api/v1/ledger/entries?from=2026-10-01&to=2026-10-31", headers=dev_auth()).json()
    assert october["total"] == 1


def test_cannot_touch_another_users_entry(client):
    entry_id = _add(client).json()["id"]
    other = dev_auth("intruder")
    assert client.patch(f"/api/v1/ledger/entries/{entry_id}", json={"amount": "1"}, headers=other).status_code == 404
    assert client.delete(f"/api/v1/ledger/entries/{entry_id}", headers=other).status_code == 404


def test_user_entered_entry_can_be_corrected_and_deleted(client):
    entry_id = _add(client).json()["id"]
    r = client.patch(f"/api/v1/ledger/entries/{entry_id}", json={"amount": "1300.00"}, headers=dev_auth())
    assert r.status_code == 200 and r.json()["amount"] == "1300.00"
    assert client.delete(f"/api/v1/ledger/entries/{entry_id}", headers=dev_auth()).status_code == 204


def test_imported_entry_is_read_only_but_can_be_rejected(client):
    client.get("/api/v1/me", headers=dev_auth())  # create user
    entry_id = _imported_entry("worker-1")

    edit = client.patch(f"/api/v1/ledger/entries/{entry_id}", json={"amount": "5000"}, headers=dev_auth())
    assert edit.status_code == 409
    assert client.delete(f"/api/v1/ledger/entries/{entry_id}", headers=dev_auth()).status_code == 409

    reject = client.patch(
        f"/api/v1/ledger/entries/{entry_id}", json={"review_status": "rejected"}, headers=dev_auth()
    )
    assert reject.status_code == 200 and reject.json()["review_status"] == "rejected"


def test_summary_math(client):
    _add(client, amount="1000.10", occurred_on="2026-10-01")
    _add(client, amount="2000.20", platform="zomato", occurred_on="2026-10-01")
    _add(client, entry_type="incentive", amount="300", occurred_on="2026-10-02")
    _add(client, entry_type="expense", platform=None, amount="450.30", occurred_on="2026-10-02")
    _add(client, entry_type="deduction", amount="50", occurred_on="2026-10-03")
    _add(client, entry_type="refund", amount="99", occurred_on="2026-10-03")
    _add(client, amount="700", occurred_on="2026-09-15")

    # An imported entry needing review must not count yet; a rejected one never counts.
    _imported_entry("worker-1", review_status=ReviewStatus.needs_review)
    _imported_entry("worker-1", review_status=ReviewStatus.rejected)

    months = client.get("/api/v1/ledger/summary", headers=dev_auth()).json()["months"]
    assert [m["month"] for m in months] == ["2026-10", "2026-09"]

    oct_ = months[0]
    assert oct_["gross_income"] == "3300.30"
    assert oct_["expenses"] == "450.30"
    assert oct_["deductions"] == "50.00"
    assert oct_["net_work_income"] == "2800.00"
    assert oct_["other_credits"] == "99.00"
    assert oct_["by_platform"] == {"Swiggy": "1300.10", "Zomato": "2000.20"}
    assert oct_["by_source"] == {"user_entered": "3300.30"}
    assert oct_["income_days"] == 2
    assert oct_["pending_review_count"] == 1
    assert oct_["pending_review_amount"] == "900.00"

    assert months[1]["gross_income"] == "700.00"


def test_summary_is_empty_for_new_user(client):
    assert client.get("/api/v1/ledger/summary", headers=dev_auth()).json() == {"months": []}
