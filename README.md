# Scam Detection, Investigation and Awareness Platform (FSAP)

Backend for the Belagavi scam-awareness project — implements SRS v2.0, Phase 1–3 core.

Two workflows share one pipeline, database and dashboard:

- **Workflow 1 – Continuous monitoring:** authorized source → collection → preprocessing → detection → evidence → alert → review
- **Workflow 2 – User reports:** submission → OCR → detection → entities → similarity → case → evidence → continued monitoring

Risk results are assessments for human review, never legal findings.

## What works now

| Area | Status |
| --- | --- |
| Auth, roles (reporter / investigator / admin / ml_admin / superadmin), audit log | Done |
| Public verification (`/analyze`) and report submission with screenshots + OCR | Done |
| Text normalization, de-obfuscation, entity extraction (phone, UPI, URL, domain, email, Telegram handle, company, amounts, % claims) | Done |
| Configurable rule engine (keyword, phrase list, regex, entity, numeric) with 27 starter rules, versioning, rule test endpoint | Done |
| Risk score + level + plain-language explanation + safety actions | Done |
| Near-duplicate similarity (SimHash), repeated-entity reputation, case suggestion | Done |
| Cases, evidence with SHA-256 + chain of custody, watchlists (post-submission monitoring) | Done |
| Alerts with grouping/cooldown — in-app, email, Telegram (WhatsApp stub) | Done |
| Connectors: Telegram Bot API, Telegram client (Telethon), websites (robots.txt) | Done (Tier A) |
| Connectors: Instagram hashtag, Facebook Page | Built, disabled until Meta approval (Tier B) |
| Baseline ML (TF-IDF + Logistic Regression) training script | Done — needs real labelled data |
| Awareness content, Belagavi local alerts, trusted resources, public search | Done (API) |
| Frontend (report portal + staff console) | Next phase |
| Alembic migrations, transformer model, embedding similarity | Next phase |

## Web interface

Start the server, then open **http://127.0.0.1:8000** (redirects to `/app/`).

- Public: Check a message · Report a scam · Report status · Learn & alerts · Search
- Staff (log in via "Staff login"): Dashboard · Review queue · Item detail (label, add to case) · Cases (status, notes,
  evidence upload, SHA-256 verify, download, watch identifiers) · Alerts · Reports (moderation, publish Belagavi alerts)
  · Sources (add, test, collect now, pause) · Rules (test a message, toggle, add) · Audit

Plain HTML/JS in `backend/app/web/` — no Node or build step.

## Telegram workflow

```text
1  @BotFather → /newbot → token            → backend\.env  TELEGRAM_BOT_TOKEN=
2  Create a team test channel, add the bot as ADMIN, post one message
3  python -m app.tools.telegram_setup bot   → prints chat IDs (-100…)
4  Staff console → Sources → Add: type telegram_bot, identifier = chat ID
5  Post a scam-like message in the channel → Sources → "Collect now"
6  Review queue shows the post with risk + reasons → label → add to case
7  Alerts to Telegram: TELEGRAM_ALERT_CHAT_ID=<chat ID>, then
   python -m app.tools.telegram_setup alert-test

Public scam channels (Client API):
8  my.telegram.org → API development tools → api_id + api_hash → .env
9  python -m app.tools.telegram_setup client-login     (phone + code, once)
10 Join the public channel with that research account
11 python -m app.tools.telegram_setup client-check <channel_username>
12 Sources → Add: type telegram_client, identifier = channel username
```

Without Docker/Celery, sources are collected only when you press **Collect now**. With Docker, the beat
worker polls every source on its interval.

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

## Connect your first Telegram source

1. In Telegram, open **@BotFather** → `/newbot` → copy the token into `TELEGRAM_BOT_TOKEN`.
2. Create a team-owned test channel. Add the bot as **admin**.
   For groups: add as admin, or `/setprivacy` → Disable, then remove and re-add the bot.
3. Post a message in the channel, then find the chat id: `https://api.telegram.org/bot<TOKEN>/getUpdates` → `chat.id` (looks like `-100…`).
4. `POST /api/v1/sources`:

```json
{
  "name": "Team test channel",
  "type": "telegram_bot",
  "identifier": "-1001234567890",
  "poll_interval_sec": 60,
  "authorization_note": "Team-owned channel; bot added as admin on 26 Oct 2026"
}
```

5. Run `POST /api/v1/sources/{id}/collect`, or let the Celery beat worker poll every minute.
6. Open `GET /api/v1/items?review_status=pending` to see flagged posts.

Telegram alerts: set `TELEGRAM_ALERT_CHAT_ID` to the chat that should receive alerts.

## Try the pipeline

```bash
curl -X POST localhost:8000/api/v1/analyze -H 'Content-Type: application/json' \
  -d '{"text":"Earn guaranteed 5% daily returns. Risk free. Join VIP group t.me/xyzprofit"}'
```

## Train the baseline model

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
  ml/            classifier loader, baseline training
  models/        SQLAlchemy schema v1 (SRS Section 9.3)
```
