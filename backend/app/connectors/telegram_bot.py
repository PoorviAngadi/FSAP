"""Telegram Bot API connector (Tier A).

Setup:
  1. Create a bot with @BotFather, put the token in TELEGRAM_BOT_TOKEN.
  2. Add the bot to the channel/group you are authorized to monitor.
     Channels: add as admin. Groups: add as admin, or disable privacy mode with /setprivacy
     (then remove and re-add the bot so Telegram applies it).
  3. Create a Source with type "telegram_bot" and identifier = the chat id (e.g. -1001234567890)
     or "*" to accept every chat the bot is in.

One bot token serves all telegram_bot sources: updates for other chats are skipped by each
source, so with several sources use a single "*" source or distinct bots.
"""

from datetime import datetime, timezone

import httpx

from app.connectors.base import Connector, ConnectorError, NotEnabled
from app.core.config import get_settings
from app.services.intake import CollectedPost

API = "https://api.telegram.org/bot{token}/{method}"


class TelegramBotConnector(Connector):
    tier = "A"

    def __init__(self, source, client: httpx.Client | None = None):
        super().__init__(source)
        self.token = source.config.get("token") or get_settings().telegram_bot_token
        if not self.token:
            raise NotEnabled("TELEGRAM_BOT_TOKEN is not set")
        self.http = client or httpx.Client(timeout=30)

    def _call(self, method: str, **params):
        try:
            r = self.http.post(API.format(token=self.token, method=method), json=params)
            data = r.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise ConnectorError(f"Telegram {method} failed: {exc}") from exc
        if not data.get("ok"):
            raise ConnectorError(f"Telegram {method}: {data.get('description', 'error')}")
        return data["result"]

    def validate(self) -> str:
        me = self._call("getMe")
        ident = self.source.identifier
        if ident != "*":
            chat = self._call("getChat", chat_id=ident)
            member = self._call("getChatMember", chat_id=ident, user_id=me["id"])
            return f"@{me['username']} is {member['status']} in '{chat.get('title', ident)}'"
        return f"@{me['username']} ready (all chats)"

    def fetch(self) -> list[CollectedPost]:
        cfg = dict(self.source.config or {})
        offset = cfg.get("offset", 0)
        updates = self._call("getUpdates", offset=offset, timeout=0, limit=100,
                             allowed_updates=["message", "channel_post", "edited_channel_post"])
        posts = []
        for u in updates:
            offset = max(offset, u["update_id"] + 1)
            msg = u.get("channel_post") or u.get("message") or u.get("edited_channel_post")
            if not msg:
                continue
            chat = msg.get("chat", {})
            if self.source.identifier != "*" and str(chat.get("id")) != str(self.source.identifier):
                continue
            text = msg.get("text") or msg.get("caption") or ""
            if not text and not msg.get("photo"):
                continue
            username = chat.get("username")
            link = f"https://t.me/{username}/{msg['message_id']}" if username else None
            sender = (msg.get("from") or {}).get("username") or msg.get("author_signature") or username
            posts.append(CollectedPost(
                external_id=f"{chat.get('id')}:{msg['message_id']}",
                text=text,
                url=link,
                author_handle=f"@{sender}" if sender else None,
                posted_at=datetime.fromtimestamp(msg.get("date", 0), tz=timezone.utc),
                media=self._photos(msg),
                engagement={"views": msg.get("views")} if msg.get("views") is not None else None,
            ))
        cfg["offset"] = offset
        self.source.config = cfg
        return posts

    def _photos(self, msg) -> list | None:
        """Download the largest photo so OCR can read promotional graphics."""
        from app.services.intake import UploadedFile

        photos = msg.get("photo")
        if not photos:
            return None
        best = max(photos, key=lambda p: p.get("file_size", 0))
        try:
            info = self._call("getFile", file_id=best["file_id"])
            r = self.http.get(f"https://api.telegram.org/file/bot{self.token}/{info['file_path']}")
            r.raise_for_status()
            return [UploadedFile(filename=info["file_path"].split("/")[-1], content_type="image/jpeg", data=r.content)]
        except (ConnectorError, httpx.HTTPError):
            return None
