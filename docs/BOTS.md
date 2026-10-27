# ScamCheck bots

One bot brain (`backend/app/bots/core.py`), three platform adapters.

| Platform | Private chat check + Report button | Group guard | Needs approval? | Status |
| --- | --- | --- | --- | --- |
| Telegram | Yes | Yes (groups); channels are monitored silently | No | Ready |
| WhatsApp | Yes (text + images, reply buttons) | No — the Cloud API has no group access | Meta Business verification, phone number, templates for messages after 24 h | Code ready, switch on after approval |
| Instagram DM | Yes (text + images, quick replies) | No — DMs only | Instagram professional account, App Review for `instagram_manage_messages` | Code ready, testable with app-role accounts before review |

## What users see

**Private chat:** user forwards a message or screenshot → bot replies:

```
🟠 Risk: High (77/100)
Looks like: job scam

Why:
• Job or offer requires paying a fee
• Paid for liking, rating or reviewing (task scam)

What to do:
• Do not pay any fee or deposit.
...
[🚩 Report this scam]
```

Tapping **Report** creates a normal report (reference code `FSAP-XXXXXXXX`) in the review queue.
`/status FSAP-XXXXXXXX` shows its status. Unreported checks are deleted after 24 hours.

**Group (Telegram):** add the bot as admin. It posts a short intro, then:
- scans every message; messages below `BOT_STORE_MIN_SCORE` (default 40) are **not stored**;
- suspicious messages are stored as monitored items with evidence and appear in the review queue;
- messages at or above `BOT_GUARD_MIN_LEVEL` (default High) get a warning reply in the group;
- `/check` as a reply to any message checks it; group admins use `/guard off` and `/guard on`.

## Telegram

### Local (no public URL) — polling

```powershell
cd D:\SDP\fsap\backend
.venv\Scripts\activate          # or ..\.venv\Scripts\activate if the venv is in fsap\
python -m app.bots.run telegram
```

Keep it running in a second terminal next to `uvicorn`. Message your bot on Telegram.

### Production — webhook

1. Set `TELEGRAM_WEBHOOK_SECRET` (random letters/digits) in `.env.prod` and restart.
2. `docker compose -f docker-compose.prod.yml exec api python -m app.bots.run telegram-webhook https://YOUR-DOMAIN`
3. `... python -m app.bots.run telegram-info` shows delivery status and the last error.

Use **either** polling **or** the webhook, not both: Telegram refuses polling while a webhook is set.

### BotFather settings

- `/setprivacy` → **Disable** so the bot sees all group messages (or make it admin). Re-add the bot to groups afterwards.
- `/setjoingroups` → Enable.
- `/setdescription` → "Forward me a suspicious message and I'll tell you if it looks like a scam."

## WhatsApp (Cloud API)

1. developers.facebook.com → Create app → type **Business** → add **WhatsApp**.
2. WhatsApp → API Setup: note the **Phone number ID**; create a permanent token (System User in Business Settings with
   `whatsapp_business_messaging`). Put them in `WHATSAPP_PHONE_NUMBER_ID` and `WHATSAPP_TOKEN`.
3. App settings → Basic → **App secret** → `META_APP_SECRET`. Choose any `META_VERIFY_TOKEN`.
4. WhatsApp → Configuration → Webhook: URL `https://YOUR-DOMAIN/api/v1/bots/whatsapp/webhook`, verify token as above,
   subscribe to **messages**.
5. Test with the free test number and up to 5 verified recipient numbers. Going live needs business verification and
   your own phone number. Replies within 24 h of the user's message are free-form; later messages need templates.

## Instagram DM

1. Convert the Instagram account to a **professional** (Business/Creator) account.
2. In the same Meta app add **Instagram** → API setup with Instagram login → generate a token for the account →
   `INSTAGRAM_TOKEN`; the account's Instagram user ID → `INSTAGRAM_USER_ID`.
3. Webhook: `https://YOUR-DOMAIN/api/v1/bots/instagram/webhook`, same verify token, subscribe to **messages**.
4. Before App Review only people with a role on the app (admins/testers) can message the bot — enough for a demo.
   Public use needs App Review for `instagram_business_manage_messages`.

## Privacy rules built in

- Private checks are not stored unless the user taps Report; unreported checks are purged after 24 h.
- Group messages are stored only if they score at least `BOT_STORE_MIN_SCORE`.
- Each group/channel becomes a Source whose authorization note records who added the bot and when.
- Removing the bot from a group pauses its Source.
- Per-user limit: `BOT_CHECKS_PER_HOUR` (default 20).
