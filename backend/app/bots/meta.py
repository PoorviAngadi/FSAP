"""WhatsApp Cloud API and Instagram Messaging adapters (private chats only).

Both need a Meta app. WhatsApp also needs a verified business and a dedicated phone number;
Instagram needs an Instagram professional account and App Review for instagram_manage_messages
(before review, only accounts with a role on the app can message the bot — enough for the demo).

Webhooks (register in the Meta developer dashboard):
    https://<domain>/api/v1/bots/whatsapp/webhook
    https://<domain>/api/v1/bots/instagram/webhook
Verify token = META_VERIFY_TOKEN. Every POST is checked against META_APP_SECRET (X-Hub-Signature-256).
"""

import hashlib
import hmac
import logging

import httpx

from app.bots.core import BotService, Incoming, MediaRef, Outgoing
from app.core.config import get_settings
from app.db import SessionLocal
from app.services.intake import UploadedFile

log = logging.getLogger(__name__)


def valid_signature(raw: bytes, header: str | None, app_secret: str) -> bool:
    if not app_secret or not header or not header.startswith("sha256="):
        return False
    expected = hmac.new(app_secret.encode(), raw, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header[7:])


def _run(adapter, events: list) -> None:
    """events: ("message", Incoming) | ("button", chat_id, payload)"""
    with SessionLocal() as db:
        svc = BotService(db, adapter)
        for ev in events:
            try:
                outs = svc.handle_message(ev[1]) if ev[0] == "message" else svc.handle_button(ev[1], ev[2])
            except Exception:  # noqa: BLE001
                log.exception("%s event failed", adapter.platform)
                db.rollback()
                continue
            for o in outs:
                adapter.send(o)


# ====================================================================== WhatsApp
class WhatsAppAdapter:
    platform = "whatsapp"

    def __init__(self, client: httpx.Client | None = None):
        s = get_settings()
        if not (s.whatsapp_token and s.whatsapp_phone_number_id):
            raise RuntimeError("WHATSAPP_TOKEN and WHATSAPP_PHONE_NUMBER_ID are not set")
        self.base = f"https://graph.facebook.com/{s.meta_graph_version}"
        self.phone_id = s.whatsapp_phone_number_id
        self.http = client or httpx.Client(timeout=30, headers={"Authorization": f"Bearer {s.whatsapp_token}"})

    def download(self, media_id: str) -> UploadedFile | None:
        meta = self.http.get(f"{self.base}/{media_id}").json()
        if "url" not in meta:
            return None
        r = self.http.get(meta["url"])
        r.raise_for_status()
        return UploadedFile(f"{media_id}.jpg", meta.get("mime_type", "image/jpeg"), r.content)

    def _post(self, body: dict) -> None:
        body = {"messaging_product": "whatsapp", **body}
        r = self.http.post(f"{self.base}/{self.phone_id}/messages", json=body)
        if r.status_code >= 400:
            log.warning("WhatsApp send failed %s: %s", r.status_code, r.text[:300])

    def send(self, out: Outgoing) -> None:
        self._post({"to": out.chat_id, "type": "text", "text": {"body": out.text[:4096], "preview_url": False}})
        if out.buttons:  # interactive bodies are limited to 1024 chars, so the prompt is a separate message
            self._post({"to": out.chat_id, "type": "interactive", "interactive": {
                "type": "button", "body": {"text": "Want to warn others about this message?"},
                "action": {"buttons": [{"type": "reply", "reply": {"id": b.payload[:256], "title": b.title.lstrip("🚩 ")[:20]}}
                                       for b in out.buttons[:3]]}}})

    @staticmethod
    def parse(payload: dict) -> list:
        events = []
        for entry in payload.get("entry", []):
            for change in entry.get("changes", []):
                for msg in change.get("value", {}).get("messages", []):
                    chat_id, mid, kind = msg.get("from"), msg.get("id"), msg.get("type")
                    if not chat_id:
                        continue
                    if kind == "interactive":
                        reply = msg["interactive"].get("button_reply") or msg["interactive"].get("list_reply") or {}
                        events.append(("button", chat_id, reply.get("id", "")))
                    elif kind == "button":
                        events.append(("button", chat_id, msg["button"].get("payload", "")))
                    elif kind == "text":
                        events.append(("message", Incoming("whatsapp", chat_id, "private", mid, text=msg["text"]["body"])))
                    elif kind == "image":
                        img = msg["image"]
                        events.append(("message", Incoming("whatsapp", chat_id, "private", mid, text=img.get("caption", ""),
                                                           media=[MediaRef(img["id"], img.get("mime_type", "image/jpeg"))])))
                    else:
                        events.append(("message", Incoming("whatsapp", chat_id, "private", mid, text="")))
        return events

    def process(self, payload: dict) -> None:
        _run(self, self.parse(payload))


# ====================================================================== Instagram
class InstagramAdapter:
    platform = "instagram"

    def __init__(self, client: httpx.Client | None = None):
        s = get_settings()
        if not (s.instagram_token and s.instagram_user_id):
            raise RuntimeError("INSTAGRAM_TOKEN and INSTAGRAM_USER_ID are not set")
        self.url = f"{s.instagram_graph_base.rstrip('/')}/{s.meta_graph_version}/{s.instagram_user_id}/messages"
        self.ig_user_id = s.instagram_user_id
        self.http = client or httpx.Client(timeout=30, headers={"Authorization": f"Bearer {s.instagram_token}"})

    def download(self, url: str) -> UploadedFile | None:
        r = self.http.get(url)
        r.raise_for_status()
        return UploadedFile("instagram.jpg", r.headers.get("content-type", "image/jpeg").split(";")[0], r.content)

    def send(self, out: Outgoing) -> None:
        message: dict = {"text": out.text[:1000]}
        if out.buttons:
            message["quick_replies"] = [{"content_type": "text", "title": b.title.lstrip("🚩 ")[:20], "payload": b.payload}
                                        for b in out.buttons[:13]]
        r = self.http.post(self.url, json={"recipient": {"id": out.chat_id}, "message": message})
        if r.status_code >= 400:
            log.warning("Instagram send failed %s: %s", r.status_code, r.text[:300])

    def parse(self, payload: dict) -> list:
        events = []
        if payload.get("object") != "instagram":
            return events
        for entry in payload.get("entry", []):
            for ev in entry.get("messaging", []):
                sender = (ev.get("sender") or {}).get("id")
                if not sender or sender == self.ig_user_id:
                    continue
                if pb := ev.get("postback"):
                    events.append(("button", sender, pb.get("payload", "")))
                    continue
                msg = ev.get("message") or {}
                if msg.get("is_echo") or msg.get("is_deleted"):
                    continue
                if qr := msg.get("quick_reply"):
                    events.append(("button", sender, qr.get("payload", "")))
                    continue
                media = [MediaRef(a["payload"]["url"]) for a in msg.get("attachments", [])
                         if a.get("type") == "image" and a.get("payload", {}).get("url")]
                events.append(("message", Incoming("instagram", sender, "private", msg.get("mid", ""),
                                                   text=msg.get("text", ""), media=media)))
        return events

    def process(self, payload: dict) -> None:
        _run(self, self.parse(payload))
