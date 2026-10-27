"""Telegram adapter: webhook handling, long polling for local development, sending replies.

    python -m app.bots.run telegram                 # local: long polling, no public URL needed
    python -m app.bots.run telegram-webhook URL     # production: register https://your-domain
"""

import logging
import time

import httpx

from app.bots.core import BotService, Button, Incoming, MediaRef, Outgoing
from app.core.config import get_settings
from app.db import SessionLocal
from app.services.intake import UploadedFile

log = logging.getLogger(__name__)
ALLOWED_UPDATES = ["message", "channel_post", "callback_query", "my_chat_member"]


class TelegramError(RuntimeError):
    pass


class TelegramAdapter:
    platform = "telegram"

    def __init__(self, token: str | None = None, client: httpx.Client | None = None):
        self.token = token or get_settings().telegram_bot_token
        if not self.token:
            raise TelegramError("TELEGRAM_BOT_TOKEN is not set")
        self.http = client or httpx.Client(timeout=40)
        self._me = None

    # ------------------------------------------------------------------ API
    def api(self, method: str, **params):
        r = self.http.post(f"https://api.telegram.org/bot{self.token}/{method}", json=params)
        data = r.json()
        if not data.get("ok"):
            raise TelegramError(f"{method}: {data.get('description')}")
        return data["result"]

    @property
    def me(self) -> dict:
        if self._me is None:
            self._me = self.api("getMe")
        return self._me

    def download(self, file_id: str) -> UploadedFile | None:
        info = self.api("getFile", file_id=file_id)
        path = info.get("file_path")
        if not path:
            return None
        r = self.http.get(f"https://api.telegram.org/file/bot{self.token}/{path}")
        r.raise_for_status()
        return UploadedFile(path.rsplit("/", 1)[-1], "image/jpeg", r.content)

    def send(self, out: Outgoing) -> None:
        params = {"chat_id": out.chat_id, "text": out.text[:4096], "link_preview_options": {"is_disabled": True}}
        if out.reply_to:
            params["reply_parameters"] = {"message_id": int(out.reply_to), "allow_sending_without_reply": True}
        if out.buttons:
            params["reply_markup"] = {"inline_keyboard": [[{"text": b.title, "callback_data": b.payload[:64]}] for b in out.buttons]}
        try:
            self.api("sendMessage", **params)
        except TelegramError as exc:
            log.warning("send failed: %s", exc)

    def is_admin(self, chat_id, user_id) -> bool:
        try:
            m = self.api("getChatMember", chat_id=chat_id, user_id=int(user_id))
            return m.get("status") in {"creator", "administrator"}
        except TelegramError:
            return False

    # ------------------------------------------------------------------ parsing
    def _incoming(self, msg: dict) -> Incoming | None:
        chat = msg.get("chat", {})
        sender = msg.get("from") or {}
        if sender.get("is_bot"):
            return None
        ctype = {"private": "private", "group": "group", "supergroup": "group", "channel": "channel"}.get(chat.get("type"))
        if not ctype:
            return None
        media = []
        if msg.get("photo"):
            best = max(msg["photo"], key=lambda p: p.get("file_size", 0))
            media.append(MediaRef(best["file_id"]))
        doc = msg.get("document") or {}
        if str(doc.get("mime_type", "")).startswith("image/"):
            media.append(MediaRef(doc["file_id"], doc["mime_type"]))
        reply = msg.get("reply_to_message") or {}
        return Incoming(
            platform="telegram", chat_id=str(chat["id"]), chat_type=ctype, message_id=str(msg["message_id"]),
            text=msg.get("text") or msg.get("caption") or "", media=media,
            user_id=str(sender["id"]) if sender.get("id") else None, user_name=sender.get("username"),
            chat_title=chat.get("title"), chat_username=chat.get("username"),
            reply_to_text=(reply.get("text") or reply.get("caption")) if reply else None,
            reply_to_message_id=str(reply["message_id"]) if reply else None,
        )

    def process_update(self, update: dict) -> None:
        """Handle one Telegram update end to end. Opens its own DB session."""
        with SessionLocal() as db:
            svc = BotService(db, self)
            outs: list[Outgoing] = []
            if cb := update.get("callback_query"):
                try:
                    self.api("answerCallbackQuery", callback_query_id=cb["id"])
                except TelegramError:
                    pass
                chat_id = str((cb.get("message") or {}).get("chat", {}).get("id", cb["from"]["id"]))
                outs = svc.handle_button(chat_id, cb.get("data", ""))
            elif mcm := update.get("my_chat_member"):
                chat = mcm["chat"]
                status = mcm["new_chat_member"]["status"]
                ctype = "channel" if chat["type"] == "channel" else "group"
                if chat["type"] == "private":
                    return
                who = (mcm.get("from") or {}).get("username")
                if status in {"member", "administrator"}:
                    outs = svc.added_to_chat(str(chat["id"]), ctype, chat.get("title"), f"@{who}" if who else None)
                elif status in {"left", "kicked"}:
                    svc.removed_from_chat(str(chat["id"]))
            else:
                msg = update.get("message") or update.get("channel_post")
                inc = self._incoming(msg) if msg else None
                if not inc:
                    return
                guard = self._guard_command(inc)
                if guard is not None:
                    if inc.user_id and self.is_admin(inc.chat_id, inc.user_id):
                        outs = svc.set_guard(inc.chat_id, guard)
                    else:
                        outs = [Outgoing(inc.chat_id, "Only group admins can change this.", reply_to=inc.message_id)]
                else:
                    outs = svc.handle_message(inc)
            for o in outs:
                self.send(o)

    @staticmethod
    def _guard_command(inc: Incoming) -> bool | None:
        if inc.chat_type != "group":
            return None
        parts = (inc.text or "").strip().lower().split()
        if len(parts) == 2 and parts[0].split("@")[0] == "/guard" and parts[1] in {"on", "off"}:
            return parts[1] == "on"
        return None

    # ------------------------------------------------------------------ running
    def run_polling(self) -> None:
        self.api("deleteWebhook", drop_pending_updates=False)
        log.info("Polling as @%s", self.me["username"])
        print(f"Bot @{self.me['username']} is running. Press Ctrl+C to stop.")
        offset = 0
        while True:
            try:
                updates = self.api("getUpdates", offset=offset, timeout=30, allowed_updates=ALLOWED_UPDATES)
            except (TelegramError, httpx.HTTPError) as exc:
                log.warning("getUpdates failed: %s", exc)
                time.sleep(5)
                continue
            for u in updates:
                offset = u["update_id"] + 1
                try:
                    self.process_update(u)
                except Exception:  # noqa: BLE001 - one bad update must not stop the bot
                    log.exception("update %s failed", u.get("update_id"))

    def set_webhook(self, base_url: str) -> dict:
        secret = get_settings().telegram_webhook_secret
        if not secret:
            raise TelegramError("Set TELEGRAM_WEBHOOK_SECRET first")
        url = f"{base_url.rstrip('/')}/api/v1/bots/telegram/webhook"
        self.api("setWebhook", url=url, secret_token=secret, allowed_updates=ALLOWED_UPDATES, drop_pending_updates=False)
        self.api("setMyCommands", commands=[
            {"command": "start", "description": "How to use ScamCheck"},
            {"command": "status", "description": "Check a report: /status FSAP-XXXXXXXX"},
            {"command": "check", "description": "Reply to a message with /check (groups)"},
        ])
        return self.api("getWebhookInfo")


__all__ = ["TelegramAdapter", "TelegramError", "Button"]
