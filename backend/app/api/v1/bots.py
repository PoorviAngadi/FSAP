"""Bot webhooks. Each returns 200 immediately and processes in the background, so platforms do not retry."""

import hmac
import json

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query, Request
from fastapi.responses import PlainTextResponse

from app.core import ratelimit
from app.core.config import get_settings

router = APIRouter(prefix="/bots", tags=["bots"])


def _rate(request: Request, name: str) -> None:
    if not ratelimit.check(f"hook:{name}:{ratelimit.client_ip(request)}", 600, 60):
        raise HTTPException(429, "Too many requests")


# ---------------------------------------------------------------- Telegram
@router.post("/telegram/webhook", include_in_schema=False)
async def telegram_webhook(request: Request, background: BackgroundTasks):
    s = get_settings()
    secret = request.headers.get("x-telegram-bot-api-secret-token", "")
    if not s.telegram_bot_token or not s.telegram_webhook_secret:
        raise HTTPException(503, "Telegram bot is not configured")
    if not hmac.compare_digest(secret, s.telegram_webhook_secret):
        raise HTTPException(403, "Bad secret")
    _rate(request, "telegram")
    update = await request.json()
    from app.bots.telegram import TelegramAdapter

    background.add_task(TelegramAdapter().process_update, update)
    return {"ok": True}


# ---------------------------------------------------------------- Meta (WhatsApp + Instagram)
def _verify(mode: str | None, token: str | None, challenge: str | None):
    s = get_settings()
    if mode == "subscribe" and s.meta_verify_token and token and hmac.compare_digest(token, s.meta_verify_token):
        return PlainTextResponse(challenge or "")
    raise HTTPException(403, "Verification failed")


async def _meta_payload(request: Request) -> dict:
    from app.bots.meta import valid_signature

    raw = await request.body()
    if not valid_signature(raw, request.headers.get("x-hub-signature-256"), get_settings().meta_app_secret):
        raise HTTPException(403, "Bad signature")
    return json.loads(raw or b"{}")


@router.get("/whatsapp/webhook", include_in_schema=False)
def whatsapp_verify(mode: str = Query(None, alias="hub.mode"), token: str = Query(None, alias="hub.verify_token"),
                    challenge: str = Query(None, alias="hub.challenge")):
    return _verify(mode, token, challenge)


@router.post("/whatsapp/webhook", include_in_schema=False)
async def whatsapp_webhook(request: Request, background: BackgroundTasks):
    if not get_settings().whatsapp_token:
        raise HTTPException(503, "WhatsApp bot is not configured")
    payload = await _meta_payload(request)
    _rate(request, "whatsapp")
    from app.bots.meta import WhatsAppAdapter

    background.add_task(WhatsAppAdapter().process, payload)
    return {"ok": True}


@router.get("/instagram/webhook", include_in_schema=False)
def instagram_verify(mode: str = Query(None, alias="hub.mode"), token: str = Query(None, alias="hub.verify_token"),
                     challenge: str = Query(None, alias="hub.challenge")):
    return _verify(mode, token, challenge)


@router.post("/instagram/webhook", include_in_schema=False)
async def instagram_webhook(request: Request, background: BackgroundTasks):
    if not get_settings().instagram_token:
        raise HTTPException(503, "Instagram bot is not configured")
    payload = await _meta_payload(request)
    _rate(request, "instagram")
    from app.bots.meta import InstagramAdapter

    background.add_task(InstagramAdapter().process, payload)
    return {"ok": True}
