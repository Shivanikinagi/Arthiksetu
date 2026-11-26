# ArthikSetu v2: Income Passport

This folder holds the rebuild of ArthikSetu as a verified **Income Passport** for
gig workers. The original app in `Backend/`, `Frontend/` and `Mobile/` is left
unchanged and keeps working while v2 is built here.

```
v2/
└── backend/        FastAPI + PostgreSQL, per-user /api/v1 API
```

## Backend

### Run locally

```bash
cd v2/backend
python -m venv .venv
.venv/Scripts/activate          # Windows  (macOS/Linux: source .venv/bin/activate)
pip install -r requirements.txt
cp .env.example .env            # set AUTH_DEV_MODE=1 for local testing
alembic upgrade head            # create / migrate the database
uvicorn main:app --reload --port 8000
```

API docs: `http://localhost:8000/docs`

With `AUTH_DEV_MODE=1`, call the API with `Authorization: Bearer dev:<any-id>`.
In production, set `SUPABASE_URL` and `DATABASE_URL` and keep dev mode off.

### Endpoints (all need `Authorization: Bearer <Supabase token>`)

| Endpoint | Method | Purpose |
|----------|--------|---------|
| `/api/v1/me` | GET, PATCH | Signed-in worker's profile |
| `/api/v1/ledger/entries` | GET, POST | List (filterable) / add a hand-entered entry |
| `/api/v1/ledger/entries/{id}` | PATCH, DELETE | Correct, confirm or reject an entry |
| `/api/v1/ledger/summary` | GET | Monthly gross, deductions, expenses, net work income, by platform and source |
| `/api/v1/ingest/sms` | POST | Import bank credit SMS (needs `sms_parsing` consent) |
| `/api/v1/privacy/consents` | GET, PUT | Consent per purpose (all off by default) |
| `/api/v1/privacy/consents/history` | GET | Full consent history |
| `/api/v1/privacy/export` | GET | Download all my data as JSON |
| `/api/v1/privacy/data?confirm=DELETE` | DELETE | Permanently delete my account and data |

Every ledger entry carries a `source_type` (`bank_statement`, `bank_sms`,
`platform_screenshot`, `user_entered`) and a `review_status`. Imported entries
are read-only evidence: they can be rejected, not edited.

### Structure

```
backend/
├── main.py            Entry point
├── app/
│   ├── config.py      Settings from environment
│   ├── db.py          Engine and sessions
│   ├── models.py      Users, ledger, consents, audit log
│   ├── auth.py        Supabase JWT verification
│   ├── platforms.py   Known gig platforms (incl. legal names in bank SMS)
│   ├── routers/       me, ledger, ingest, privacy
│   └── services/      ledger maths, SMS parser, consent
├── alembic/           Database migrations
└── tests/             pytest suite
```

### Privacy design

- Every query is scoped to the signed-in user
- No passwords, OTPs or UPI PINs: sign-in is delegated to Supabase/Google
- SMS text is never stored, only a hash to skip duplicates
- Nothing is labelled "verified" just because software read it
- Consent per purpose: off by default, append-only history, enforced server-side
- Export everything, or delete the account and all its records
- Audit log with no personal data in it
- Money as decimals, never floating point

Built with India's DPDP Act in mind; get a legal review before launch.

### Tests

```bash
cd v2/backend
pytest
```
