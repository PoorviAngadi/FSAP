# Scam Detection, Investigation and Awareness Platform (FSAP)

Scam detection, investigation and awareness platform for Belagavi — implements SRS v2.0.

Two workflows share one pipeline, database and dashboard:

- **Workflow 1 – Continuous monitoring:** authorized source → collection → preprocessing → detection → evidence → alert → review
- **Workflow 2 – User reports:** submission → OCR → detection → entities → similarity → case → evidence → continued monitoring

Risk results are assessments for human review, never legal findings.

## What works now

| Area | Status |
| --- | --- |
| Web portal (check, report, status, learn, search) + staff console (dashboard, queue, items, cases, evidence, alerts, reports, sources, rules, users, audit) | Done |
| **Bots:** Telegram private check + Report button + `/status`; Telegram group guard (warns on scam posts, `/check`, `/guard on/off`) | Done — see [docs/BOTS.md](docs/BOTS.md) |
| **Bots:** WhatsApp and Instagram DM (same logic, signed webhooks) | Code ready — switch on after Meta approval |
| Detection: normalization, de-obfuscation, entities, 27 configurable rules, SimHash similarity, entity reputation, risk score + reasons | Done |
| Cases, evidence (SHA-256 + chain of custody), watchlists, alerts (in-app, email, Telegram) | Done |
| Connectors: Telegram (push via bot), Telethon public channels, websites (robots.txt); Instagram/Facebook Tier B | Done |
| **Security:** TOTP 2FA (enforceable for staff), account lockout, password policy, token revocation on password change, rate limits, security headers/CSP, unsafe-production-config refusal, audit log | Done |
| **Reliability:** request IDs, JSON logs, `/health/ready`, Prometheus `/metrics`, Alembic migrations, retries in workers | Done |
| **Deployment:** production Docker stack, Caddy auto-HTTPS, daily DB backups, GitHub Actions CI | Done — see [docs/DEPLOY.md](docs/DEPLOY.md) |
| Baseline ML training script | Done — needs real labelled data |
| Trend charts, PDF case export, Kannada/Hindi, entity graph | Drop 2 |

## Web interface

Start the server, then open **http://127.0.0.1:8000** (redirects to `/app/`).

`/app/` is the React console (design adapted from the "Belagavi ScamShield" prototype, all screens wired to this API):

- Citizens: Verify a message · Report a scam · Track a report · Scam awareness · Belagavi alerts · Trusted resources · Search
- Staff (sign in): Dashboard (30-day trend, risk mix, categories, top indicators, repeated identifiers) · Review queue ·
  Item detail · Investigations + case detail (items, evidence, timeline, identifiers, notes) · Evidence vault (SHA-256
  verify, download) · Alerts · Citizen reports · Monitored sources · Watchlist · Detection rules (test, toggle, add) ·
  ML model (train from labels, held-out metrics, confusion matrix) · Users · Audit log · Security (2FA, password)

The built files live in `backend/app/web_dist/` and are committed, so **Node is not needed to run the app**.
The older plain-HTML UI is still at `/classic/`.

To change the UI: `cd frontend && npm install && npm run dev` (http://localhost:5173/app/, proxies `/api` to
port 8000), then `npm run build` to refresh `backend/app/web_dist/`. See `frontend/README.md`.

## Telegram bot (quick start)

```powershell
# backend\.env : TELEGRAM_BOT_TOKEN=...   then, in a second terminal:
python -m app.bots.run telegram
```

Message your bot on Telegram, or add it to a group as admin. Full guide: [docs/BOTS.md](docs/BOTS.md).

## Telegram workflow (sources)

```text
1  @BotFather → /newbot → token            → backend\.env  TELEGRAM_BOT_TOKEN=
2  python -m app.bots.run telegram           (keep running)
3  Add the bot as ADMIN to your test channel/group → a Source is created automatically
4  Post a scam-like message → it appears in the Review queue within seconds
5  Open it → label → add to case
7  Alerts to Telegram: TELEGRAM_ALERT_CHAT_ID=<chat ID>, then
   python -m app.tools.telegram_setup alert-test

Public scam channels (Client API):
8  my.telegram.org → API development tools → api_id + api_hash → .env
9  python -m app.tools.telegram_setup client-login     (phone + code, once)
10 Join the public channel with that research account
11 python -m app.tools.telegram_setup client-check <channel_username>
12 Sources → Add: type telegram_client, identifier = channel username
```

Telegram groups/channels arrive in real time through the bot. Website and Telethon sources are polled by the
Celery beat worker (Docker), or collected when you press **Collect now**.

## Run with Docker (recommended)

```bash
cp .env.example .env          # then edit SECRET_KEY and the admin password
docker compose up --build
```

- API docs: http://localhost:8000/docs
- MinIO console: http://localhost:9001
- Log in on `/docs` → **Authorize** with `BOOTSTRAP_ADMIN_EMAIL` / `BOOTSTRAP_ADMIN_PASSWORD`.

## Run without Docker (quick dev, SQLite)

```bash
cd backend
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

With no `.env`, it uses `fsap_dev.db` (SQLite), local evidence files and inline processing — no Redis needed.
Install [Tesseract](https://github.com/tesseract-ocr/tesseract) for screenshot OCR; without it OCR is skipped.

## Tests

```bash
cd backend
pytest -q                                                  # SQLite
TEST_DATABASE_URL=postgresql+psycopg://fsap:fsap@localhost:5432/fsap pytest -q   # PostgreSQL + pgvector
```

## Try the pipeline

```bash
curl -X POST localhost:8000/api/v1/analyze -H 'Content-Type: application/json' \
  -d '{"text":"Earn guaranteed 5% daily returns. Risk free. Join VIP group t.me/xyzprofit"}'
```

## Train the model

Easiest: label items in the review queue (Scam / Not scam), then open **ML model** in the console and press
**Train from labels** (needs 20+ labels, 5+ per class). Or from a CSV:

```bash
cd backend
python -m app.ml.train_baseline --data ml_data/messages.csv --version v0.1
```

CSV columns `text,label`; labels `scam_investment`, `scam_job`, `scam_other`, `legitimate`.
The model is picked up automatically on restart. `ml_data/sample_messages.csv` is synthetic and only proves
the pipeline runs — do not report its metrics.

## Risk scoring

Signals (rules, ML probability, similarity to flagged items, entity history) are combined with a noisy-OR:

`Risk = 100 × (1 − Π (1 − wₖ·sₖ))`, defaults w = rule 0.9, ml 0.9, similarity 0.8, entity 0.8.

Bands: Low < 40 ≤ Medium < 65 ≤ High < 85 ≤ Critical. Weights, bands and review/alert thresholds are editable
via `PUT /api/v1/settings`. Messages that read like warnings ("never trust guaranteed returns") have rule
evidence halved.

## Layout

```
backend/app
  api/v1/        auth, public (analyze, reports, awareness, search), items, config (rules, settings, sources),
                 cases (cases, evidence, watchlists), admin (alerts, moderation, stats, audit)
  connectors/    telegram_bot, telegram_client, web, meta  — one interface, add a platform = add a class
  services/      normalize, entities, rules_engine, risk, pipeline, intake, collector, alerts, notify,
                 storage, ocr, audit, seed
  workers/       Celery app + tasks (poll sources, process items, dispatch alerts)
  ml/            classifier loader, training (from labels or CSV)
  web_dist/      built React console (from ../frontend)
  web/           classic plain-HTML UI (/classic)
frontend/        React + Vite + Tailwind source for the console
  models/        SQLAlchemy schema v1 (SRS Section 9.3)
```
