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

## Deploy

The API ships as a Docker image ([backend/Dockerfile](backend/Dockerfile)). On start it
runs `alembic upgrade head` and then serves on `$PORT` (default 8000).
Deploy in this order, because each step needs a URL from the one before.

### 1. Database: Supabase

1. Create a project in the **Mumbai (ap-south-1)** region.
2. **Project Settings > Database > Connection string > Session pooler**: copy the URI.
   This is `DATABASE_URL`.
3. Copy the project URL (`https://<ref>.supabase.co`). This is `SUPABASE_URL`.

### 2a. API on Render (quickest, free)

1. Render: **New > Blueprint**, pick this repo, set **Blueprint Path** to `v2/render.yaml`.
2. Enter `DATABASE_URL`, `SUPABASE_URL` and `CORS_ORIGINS` when asked.
   Use a placeholder for `CORS_ORIGINS` until the frontend URL exists.
3. Check `https://<service>.onrender.com/health` returns `{"status":"ok"}`.

The free plan sleeps after 15 minutes idle, so the first request after that takes ~30-50 s.

### 2b. API on an Oracle Cloud Always Free VM (no sleeping)

On an Ubuntu VM with Docker installed:

```bash
git clone <repo-url> arthiksetu && cd arthiksetu/v2/backend
cp .env.example .env              # fill DATABASE_URL, SUPABASE_URL, CORS_ORIGINS; AUTH_DEV_MODE=0
docker build -t arthiksetu-api .
docker run -d --name arthiksetu-api --restart unless-stopped \
  --env-file .env -p 127.0.0.1:8000:8000 arthiksetu-api
```

Put HTTPS in front with Caddy (it gets certificates automatically). Point a domain's
A record at the VM, then in `/etc/caddy/Caddyfile`:

```
api.example.com {
    reverse_proxy 127.0.0.1:8000
}
```

Open ports 80 and 443 in both the VCN security list and the VM firewall
(`sudo iptables -I INPUT -p tcp -m multiport --dports 80,443 -j ACCEPT`, then save the rules).
To update: `git pull`, rebuild, `docker rm -f arthiksetu-api`, run again.

### 3. Frontend: Vercel

Import the repo, set **Root Directory** to the frontend folder, framework **Vite**,
output `dist`, and set `VITE_API_URL` to the API URL from step 2. `VITE_*` values are
baked in at build time, so redeploy after changing them.

### 4. Connect

Set `CORS_ORIGINS` on the API to the exact Vercel URL (comma-separate several) and
restart it. Then open the site and confirm API calls return 200, not CORS errors.

### Production checklist

- `AUTH_DEV_MODE=0` (otherwise anyone can call the API as any user)
- `DATABASE_URL` set. Without it the API falls back to SQLite inside the container,
  and that data is lost on every redeploy.
- The frontend must sign in with **Supabase Auth**. The v2 API only accepts Supabase
  tokens, so the original `Frontend/` (Firebase login) will get 401s against it.
- No real `.env` in git; secrets live in the host's dashboard or the VM's `.env`.
