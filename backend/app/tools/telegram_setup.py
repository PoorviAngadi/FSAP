"""Telegram setup helper.

Run from the backend folder (venv active):

    python -m app.tools.telegram_setup bot            # check token, list chats the bot can see + their IDs
    python -m app.tools.telegram_setup alert-test     # send a test alert to TELEGRAM_ALERT_CHAT_ID
    python -m app.tools.telegram_setup client-login   # one-time Telethon login (asks phone + code)
    python -m app.tools.telegram_setup client-check <channel_username>
"""

import asyncio
import sys

import httpx

from app.core.config import get_settings


def _bot(method: str, **params):
    token = get_settings().telegram_bot_token
    if not token:
        sys.exit("TELEGRAM_BOT_TOKEN is empty. Put it in backend\\.env and try again.")
    r = httpx.post(f"https://api.telegram.org/bot{token}/{method}", json=params, timeout=30)
    data = r.json()
    if not data.get("ok"):
        sys.exit(f"Telegram error: {data.get('description')}")
    return data["result"]


def cmd_bot() -> None:
    me = _bot("getMe")
    print(f"Bot OK: @{me['username']} (id {me['id']})")
    print(f"Reads all group messages (privacy off): {me.get('can_read_all_group_messages')}")
    updates = _bot("getUpdates", limit=100, timeout=0)
    chats = {}
    for u in updates:
        msg = u.get("channel_post") or u.get("message") or u.get("my_chat_member") or {}
        chat = msg.get("chat")
        if chat:
            chats[chat["id"]] = chat
    if not chats:
        print("\nNo chats seen yet. Add the bot to your channel/group as admin, post one message there,")
        print("then run this command again.")
        return
    print("\nChats the bot has seen (use the ID as the source identifier):")
    for cid, c in chats.items():
        name = c.get("title") or c.get("username") or c.get("first_name")
        print(f"  {cid:>16}  {c['type']:<10}  {name}")
    print("\nTip: to receive alerts in a chat, put its ID in TELEGRAM_ALERT_CHAT_ID.")


def cmd_alert_test() -> None:
    from app.services.notify import send_telegram

    if not get_settings().telegram_alert_chat_id:
        sys.exit("TELEGRAM_ALERT_CHAT_ID is empty. Run the 'bot' command to find a chat ID.")
    ok = send_telegram("FSAP test alert: Telegram alerts are working.")
    print("Sent." if ok else "Failed. Is the bot a member/admin of that chat?")


def cmd_client_login() -> None:
    from app.connectors.telegram_client import _client

    async def run():
        async with _client() as c:  # Telethon asks for phone number and login code
            me = await c.get_me()
            print(f"Logged in as {me.username or me.first_name}. Session saved; you won't be asked again.")

    asyncio.run(run())


def cmd_client_check(channel: str) -> None:
    from app.connectors.telegram_client import _client

    async def run():
        async with _client() as c:
            ent = await c.get_entity(channel)
            print(f"Reachable: {getattr(ent, 'title', channel)}")
            async for m in c.iter_messages(ent, limit=3):
                print(f"  #{m.id} {m.date:%Y-%m-%d}  {(m.message or '')[:80]!r}")

    asyncio.run(run())


def main() -> None:
    args = sys.argv[1:]
    if not args:
        sys.exit(__doc__)
    cmd = args[0]
    if cmd == "bot":
        cmd_bot()
    elif cmd == "alert-test":
        cmd_alert_test()
    elif cmd == "client-login":
        cmd_client_login()
    elif cmd == "client-check" and len(args) == 2:
        cmd_client_check(args[1].lstrip("@"))
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
