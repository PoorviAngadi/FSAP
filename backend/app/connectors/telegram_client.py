"""Telegram Client API (MTProto) connector via Telethon (Tier A, public channels only).

Reads public channels that the research account has joined. Follow Telegram's terms:
read-only, low request rate, no private chats.

Setup:
  1. Get api_id / api_hash at https://my.telegram.org -> TELEGRAM_API_ID / TELEGRAM_API_HASH.
  2. Run once interactively to create the session file:
        python -m app.connectors.telegram_client login
  3. Source type "telegram_client", identifier = channel username (e.g. "somechannel").
"""

import asyncio
import sys

from app.connectors.base import Connector, ConnectorError, NotEnabled
from app.core.config import get_settings
from app.services.intake import CollectedPost

BATCH = 50  # messages per poll, keeps request rate low


def _client():
    s = get_settings()
    if not (s.telegram_api_id and s.telegram_api_hash):
        raise NotEnabled("TELEGRAM_API_ID / TELEGRAM_API_HASH are not set")
    try:
        from telethon import TelegramClient
    except ImportError as exc:
        raise NotEnabled("telethon is not installed") from exc
    return TelegramClient(s.telegram_session, int(s.telegram_api_id), s.telegram_api_hash)


class TelegramClientConnector(Connector):
    tier = "A"

    def validate(self) -> str:
        async def run():
            async with _client() as c:
                ent = await c.get_entity(self.source.identifier)
                return f"Channel '{getattr(ent, 'title', self.source.identifier)}' reachable"

        try:
            return asyncio.run(run())
        except NotEnabled:
            raise
        except Exception as exc:  # noqa: BLE001
            raise ConnectorError(str(exc)) from exc

    def fetch(self) -> list[CollectedPost]:
        cfg = dict(self.source.config or {})
        min_id = int(cfg.get("last_id", 0))

        async def run():
            out = []
            async with _client() as c:
                ent = await c.get_entity(self.source.identifier)
                async for m in c.iter_messages(ent, min_id=min_id, limit=BATCH, reverse=True):
                    text = m.message or ""
                    if not text:
                        continue
                    out.append((m.id, CollectedPost(
                        external_id=f"{self.source.identifier}:{m.id}",
                        text=text,
                        url=f"https://t.me/{self.source.identifier}/{m.id}",
                        author_handle=f"@{self.source.identifier}",
                        posted_at=m.date,
                        engagement={"views": m.views, "forwards": m.forwards,
                                    "replies": getattr(m.replies, "replies", None) if m.replies else None},
                    )))
            return out

        try:
            rows = asyncio.run(run())
        except NotEnabled:
            raise
        except Exception as exc:  # noqa: BLE001
            raise ConnectorError(str(exc)) from exc
        if rows:
            cfg["last_id"] = max(i for i, _ in rows)
            self.source.config = cfg
        return [p for _, p in rows]


if __name__ == "__main__" and sys.argv[-1] == "login":
    async def _login():
        async with _client() as c:
            me = await c.get_me()
            print(f"Logged in as {me.username or me.first_name}; session saved.")

    asyncio.run(_login())
