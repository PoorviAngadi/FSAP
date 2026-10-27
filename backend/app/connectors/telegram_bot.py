"""Telegram Bot API source (Tier A) — push mode.

Messages from groups and channels arrive in real time through the bot
(app/bots/telegram.py: webhook in production, `python -m app.bots.run telegram` locally).
Adding the bot to a group/channel creates its Source automatically; a Source can also be
created by hand with identifier = chat id. This connector only validates access; fetch()
returns nothing because there is nothing to poll.
"""

import httpx

from app.connectors.base import Connector, ConnectorError, NotEnabled
from app.core.config import get_settings
from app.services.intake import CollectedPost

API = "https://api.telegram.org/bot{token}/{method}"


class TelegramBotConnector(Connector):
    tier = "A"
    push = True

    def __init__(self, source, client: httpx.Client | None = None):
        super().__init__(source)
        self.token = (source.config or {}).get("token") or get_settings().telegram_bot_token
        if not self.token:
            raise NotEnabled("TELEGRAM_BOT_TOKEN is not set")
        self.http = client or httpx.Client(timeout=30)

    def _call(self, method: str, **params):
        try:
            data = self.http.post(API.format(token=self.token, method=method), json=params).json()
        except (httpx.HTTPError, ValueError) as exc:
            raise ConnectorError(f"Telegram {method} failed: {exc}") from exc
        if not data.get("ok"):
            raise ConnectorError(f"Telegram {method}: {data.get('description', 'error')}")
        return data["result"]

    def validate(self) -> str:
        me = self._call("getMe")
        chat = self._call("getChat", chat_id=self.source.identifier)
        member = self._call("getChatMember", chat_id=self.source.identifier, user_id=me["id"])
        return (f"@{me['username']} is {member['status']} in '{chat.get('title', self.source.identifier)}'. "
                "Messages arrive in real time while the bot is running.")

    def fetch(self) -> list[CollectedPost]:
        return []
