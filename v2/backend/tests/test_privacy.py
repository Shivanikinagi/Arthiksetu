from app.db import SessionLocal
from app.models import AuditLog, ConsentRecord, LedgerEntry, User
from tests.conftest import dev_auth
from tests.test_sms import SWIGGY_NEFT


def _consents(client, subject="worker-1"):
    return {c["purpose"]: c["granted"] for c in client.get("/api/v1/privacy/consents", headers=dev_auth(subject)).json()}


def test_all_consents_default_off(client):
    states = _consents(client)
    assert set(states) == {
        "sms_parsing", "statement_upload", "document_processing", "ai_processing", "passport_sharing",
    }
    assert not any(states.values())


def test_grant_and_revoke_keeps_history(client):
    client.put("/api/v1/privacy/consents", json={"consents": {"sms_parsing": True}}, headers=dev_auth())
    assert _consents(client)["sms_parsing"] is True

    # Re-sending the same state doesn't add a history row.
    client.put("/api/v1/privacy/consents", json={"consents": {"sms_parsing": True}}, headers=dev_auth())
    client.put("/api/v1/privacy/consents", json={"consents": {"sms_parsing": False}}, headers=dev_auth())
    assert _consents(client)["sms_parsing"] is False

    history = client.get("/api/v1/privacy/consents/history", headers=dev_auth()).json()
    assert [h["granted"] for h in history if h["purpose"] == "sms_parsing"] == [False, True]


def test_revoking_consent_blocks_sms_ingest(client):
    client.put("/api/v1/privacy/consents", json={"consents": {"sms_parsing": True}}, headers=dev_auth())
    body = {"messages": [{"body": SWIGGY_NEFT}]}
    assert client.post("/api/v1/ingest/sms", json=body, headers=dev_auth()).status_code == 200
    client.put("/api/v1/privacy/consents", json={"consents": {"sms_parsing": False}}, headers=dev_auth())
    assert client.post("/api/v1/ingest/sms", json=body, headers=dev_auth()).status_code == 403


def test_rejects_unknown_consent_purpose(client):
    r = client.put("/api/v1/privacy/consents", json={"consents": {"sell_my_data": True}}, headers=dev_auth())
    assert r.status_code == 422


def test_export_contains_only_my_data(client):
    client.post(
        "/api/v1/ledger/entries",
        json={"entry_type": "payout", "platform": "Swiggy", "amount": "500", "occurred_on": "2026-10-01"},
        headers=dev_auth(),
    )
    client.post(
        "/api/v1/ledger/entries",
        json={"entry_type": "payout", "platform": "Zomato", "amount": "999", "occurred_on": "2026-10-01"},
        headers=dev_auth("other"),
    )
    r = client.get("/api/v1/privacy/export", headers=dev_auth())
    assert r.status_code == 200
    assert "attachment" in r.headers["content-disposition"]
    data = r.json()
    assert [e["amount"] for e in data["ledger_entries"]] == ["500.00"]
    assert "profile" in data and "consent_history" in data


def test_delete_requires_confirmation(client):
    client.get("/api/v1/me", headers=dev_auth())
    assert client.delete("/api/v1/privacy/data?confirm=yes", headers=dev_auth()).status_code == 400
    assert client.delete("/api/v1/privacy/data", headers=dev_auth()).status_code == 422


def test_delete_removes_everything_for_that_user_only(client):
    client.put("/api/v1/privacy/consents", json={"consents": {"sms_parsing": True}}, headers=dev_auth())
    client.post("/api/v1/ingest/sms", json={"messages": [{"body": SWIGGY_NEFT}]}, headers=dev_auth())
    client.post(
        "/api/v1/ledger/entries",
        json={"entry_type": "payout", "platform": "Zomato", "amount": "999", "occurred_on": "2026-10-01"},
        headers=dev_auth("other"),
    )

    assert client.delete("/api/v1/privacy/data?confirm=DELETE", headers=dev_auth()).status_code == 204

    with SessionLocal() as db:
        assert db.query(User).filter_by(auth_subject="worker-1").count() == 0
        assert db.query(User).filter_by(auth_subject="other").count() == 1
        assert db.query(LedgerEntry).count() == 1        # only the other user's entry
        assert db.query(ConsentRecord).count() == 0
        assert db.query(AuditLog).filter_by(action="user.deleted").count() == 1

    # Signing in again starts a fresh, empty account.
    assert client.get("/api/v1/ledger/entries", headers=dev_auth()).json()["total"] == 0
