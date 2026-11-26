# ArthikSetu — AI-Powered Financial Platform for India's Gig Workers

ArthikSetu empowers delivery partners, drivers, and freelancers with AI-driven tools for earnings tracking, tax management, document verification, and access to government benefits — all with a privacy-first architecture.

## Features

### Unified Earnings Dashboard
Aggregates income across Swiggy, Zomato, Uber, Ola, UrbanCompany with visual analytics, platform-wise breakdowns, and diversification scoring.

### Smart SMS Parsing (AI)
Google Gemini-powered NLP extracts earnings from bank and platform SMS messages — detects amount, merchant, date, and transaction type automatically.

### AI Earnings Assistant
Conversational chatbot for income queries, financial advice, and government scheme recommendations, with per-session chat history.

### Income Risk Prediction
Predicts low-earning periods with risk classification (Low/Medium/High), trend analysis, and actionable suggestions.

### Financial Message Decoder
Explains confusing bank/platform messages in simple language (Hinglish) and demystifies financial terms.

### Government Scheme Recommender
Personalized scheme recommendations with simplified eligibility criteria, plain-language explanations, and direct application links.

### Document Verification (Privacy-First)
AI-powered document verification using Gemini Vision with a **live privacy pipeline**:
- Only the **last 4 digits + name** are extracted — never the full ID
- Uploaded images are **deleted from memory** immediately after processing
- Live step-by-step feedback shows exactly what's happening
- Supports Aadhaar, PAN, Driving License, Voter ID, Passport

### Privacy Dashboard
Full user control over data:
- **Permission toggles** — enable/disable SMS parsing, document upload, location access
- **Export data** — download all earnings as JSON
- **Delete all data** — one-click permanent deletion of all server-side data
- Clear summary of what is and isn't stored

## Tech Stack

| Layer | Technology |
|-------|-----------|
| Frontend | React 18, TypeScript, Vite, Tailwind CSS, Shadcn/UI, Recharts |
| Backend | FastAPI (Python), async |
| AI Engine | Google Gemini 2.5 Flash (Vision + NLP) |
| Mobile | React Native + Expo (Android) |
| Data | PostgreSQL (Supabase) in production, SQLite locally; SQLAlchemy + Alembic |
| Auth | Supabase Auth (Google sign-in), JWT verified by the backend |

## Quick Start

### Backend

```bash
cd Backend
python -m venv .venv
.venv/Scripts/activate          # Windows  (macOS/Linux: source .venv/bin/activate)
pip install -r requirements.txt
cp .env.example .env            # set AUTH_DEV_MODE=1 for local testing
alembic upgrade head            # create / migrate the database
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

Backend runs at `http://localhost:8000` — API docs at `http://localhost:8000/docs`

With `AUTH_DEV_MODE=1`, call the API with `Authorization: Bearer dev:<any-id>`.
In production, set `SUPABASE_URL` and `DATABASE_URL` and keep dev mode off.

### Frontend

```bash
cd Frontend
npm install
npm run dev
```

Frontend runs at `http://localhost:5173`

## API Endpoints

### v1: per-user, authenticated (`Authorization: Bearer <Supabase token>`)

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
`platform_screenshot`, `user_entered`) and a `review_status`. Imported
entries are read-only evidence: they can be rejected, not edited.

### Legacy, stateless (no user data stored; being trimmed)

`/api/chat`, `/api/predict_risk`, `/api/decode_message`, `/api/unified_dashboard`,
`/api/recommend_schemes`, `/api/simplify_scheme`, `/api/all_schemes`, `/api/verify_document`

Removed in favour of v1: `/api/dashboard`, `/api/add_income`, `/api/parse_sms`,
`/api/loans`, `/api/tax_calculation`, reports, OTP, `/api/export_earnings`,
`/api/delete_all_data`. The web and mobile screens that used them still need
migrating to v1.

Full interactive docs: `http://localhost:8000/docs`

## Project Structure

```
ArthikSetu/
├── Backend/
│   ├── main.py                 # Entry point: mounts /api/v1 + legacy stateless routes
│   ├── app/
│   │   ├── config.py           # Settings from environment
│   │   ├── db.py               # Engine and sessions
│   │   ├── models.py           # Users, ledger, consents, audit log
│   │   ├── auth.py             # Supabase JWT verification
│   │   ├── platforms.py        # Known gig platforms (incl. legal names)
│   │   ├── routers/            # me, ledger, ingest, privacy
│   │   └── services/           # ledger maths, SMS parser, consent
│   ├── alembic/                # Database migrations
│   ├── tests/                  # pytest suite
│   ├── gemini_service.py       # Legacy Gemini integration
│   ├── schemes.py              # Government schemes data
│   ├── requirements.txt
│   └── .env.example
├── Frontend/
│   ├── src/
│   │   ├── App.tsx             # Root — state-based routing
│   │   ├── config.ts           # API base URL
│   │   └── components/
│   │       ├── DashboardPage.tsx
│   │       ├── UnifiedDashboard.tsx
│   │       ├── SMSAnalyzer.tsx
│   │       ├── AIAssistantPage.tsx
│   │       ├── DocumentVerification.tsx
│   │       ├── PrivacyDashboard.tsx
│   │       ├── PrivacyBadge.tsx
│   │       ├── MessageDecoder.tsx
│   │       ├── SchemesPage.tsx
│   │       ├── TaxPage.tsx
│   │       ├── Loans.tsx
│   │       ├── ReportsPage.tsx
│   │       ├── ProfilePage.tsx
│   │       └── Navigation.tsx
│   ├── package.json
│   └── vite.config.ts
├── Mobile/                     # React Native / Expo app
├── FEATURES_GUIDE.md
├── TESTING_GUIDE.md
└── README.md
```

## Security & Privacy

- **Per-user isolation** — every v1 query is scoped to the signed-in user
- **No passwords, OTPs or UPI PINs** — sign-in is delegated to Supabase/Google
- **SMS text is never stored** — only a hash, to skip duplicates
- **Honest labels** — nothing is called "verified" just because software read it
- **Consent per purpose** — off by default, append-only history, enforced server-side
- **Export and erasure** — download everything, or delete the account and all its records
- **Audit log** — security-relevant events, with no personal data in the log
- **Money as decimals** — never floating point
- **CORS** restricted to configured origins; secrets only in environment variables

Built with India's DPDP Act in mind; get a legal review before launch.

## Testing

```bash
cd Backend
pytest
```

Covers auth (invalid/expired/wrong-key tokens), user isolation, ledger maths,
SMS parsing edge cases (OTPs, balances, debits, cashback, family transfers),
consent enforcement, export and deletion.

## Mobile

```bash
cd Frontend
npm run build
npx cap sync
npx cap open android
```

## License

MIT

---

**Made with care for India's gig workers.**
