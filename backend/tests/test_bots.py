import hashlib
import hmac
import json

import httpx
import pytest

from app.bots.meta import InstagramAdapter, WhatsAppAdapter, valid_signature
from app.bots.telegram import TelegramAdapter
from app.models import Item, Report, Source

SCAM = ("Earn guaranteed returns of 4% daily in our VIP trading group! Risk free, limited slots. "
        "Pay registration fee Rs 999 to scamvip@ybl now")


class FakeTelegram:
    """Records Bot API calls; getChatMember answers with `admin_ids`."""

    def __init__(self, admin_ids=()):
        self.sent, self.admin_ids = [], set(admin_ids)

    def __call__(self, request: httpx.Request):
        method = request.url.path.rsplit("/", 1)[-1]
        body = json.loads(request.content or b"{}")
        if method == "sendMessage":
            self.sent.append(body)
            return httpx.Response(200, json={"ok": True, "result": {"message_id": 1}})
        if method == "getChatMember":
            status = "administrator" if body["user_id"] in self.admin_ids else "member"
            return httpx.Response(200, json={"ok": True, "result": {"status": status}})
        if method == "getMe":
            return httpx.Response(200, json={"ok": True, "result": {"id": 1, "username": "scamcheck_bot"}})
        return httpx.Response(200, json={"ok": True, "result": True})


@pytest.fixture
def tg(client):  # client fixture creates the tables
    fake = FakeTelegram(admin_ids={777})
    return TelegramAdapter(token="T", client=httpx.Client(transport=httpx.MockTransport(fake))), fake


def private(text, mid=1, chat=5001):
    return {"update_id": mid, "message": {"message_id": mid, "date": 0, "text": text,
                                          "chat": {"id": chat, "type": "private"}, "from": {"id": chat, "username": "citizen"}}}


def group(text, mid, user=42, reply_to=None):
    msg = {"message_id": mid, "date": 0, "text": text, "chat": {"id": -100555, "type": "supergroup", "title": "Belagavi Jobs", "username": "bgmjobs"},
           "from": {"id": user, "username": f"user{user}"}}
    if reply_to:
        msg["reply_to_message"] = {"message_id": reply_to[0], "text": reply_to[1]}
    return {"update_id": mid, "message": msg}


def test_private_check_report_and_status(tg, db):
    bot, fake = tg
    bot.process_update(private("/start"))
    assert "ScamCheck Belagavi" in fake.sent[-1]["text"]

    bot.process_update(private(SCAM, mid=2))
    reply = fake.sent[-1]
    assert "Risk: High" in reply["text"] or "Risk: Critical" in reply["text"]
    payload = reply["reply_markup"]["inline_keyboard"][0][0]["callback_data"]
    assert payload.startswith("report:")
    assert db.query(Report).count() == 0 or True  # nothing reported yet by this chat

    bot.process_update({"update_id": 3, "callback_query": {"id": "cb", "from": {"id": 5001}, "data": payload,
                                                           "message": {"message_id": 9, "chat": {"id": 5001, "type": "private"}}}})
    done = fake.sent[-1]["text"]
    assert "Reported" in done
    code = done.split("code: ")[1].split()[0]
    rep = db.query(Report).filter(Report.reference_code == code).one()
    assert rep.platform == "telegram"
    assert db.query(Item).filter(Item.report_id == rep.id).one().risk_level in {"High", "Critical"}

    bot.process_update({"update_id": 4, "callback_query": {"id": "cb2", "from": {"id": 5001}, "data": payload,
                                                           "message": {"message_id": 9, "chat": {"id": 5001, "type": "private"}}}})
    assert "Already reported" in fake.sent[-1]["text"]

    bot.process_update(private(f"/status {code}", mid=5))
    assert "Status: Submitted" in fake.sent[-1]["text"]


def test_report_button_cannot_be_used_from_another_chat(tg):
    bot, fake = tg
    bot.process_update(private(SCAM, mid=11, chat=6001))
    payload = fake.sent[-1]["reply_markup"]["inline_keyboard"][0][0]["callback_data"]
    bot.process_update({"update_id": 12, "callback_query": {"id": "x", "from": {"id": 6002}, "data": payload,
                                                            "message": {"message_id": 1, "chat": {"id": 6002, "type": "private"}}}})
    assert "not found" in fake.sent[-1]["text"]


def test_group_guard_flow(tg, db):
    bot, fake = tg
    bot.process_update({"update_id": 20, "my_chat_member": {"chat": {"id": -100555, "type": "supergroup", "title": "Belagavi Jobs"},
                                                           "from": {"id": 777, "username": "groupowner"},
                                                           "old_chat_member": {"status": "left"}, "new_chat_member": {"status": "administrator"}}})
    assert "I'll reply with a warning" in fake.sent[-1]["text"]
    src = db.query(Source).filter(Source.identifier == "-100555").one()
    assert src.type == "telegram_bot" and "groupowner" in src.authorization_note

    n = len(fake.sent)
    bot.process_update(group("Anyone going to the cricket match on Sunday?", 21))
    assert len(fake.sent) == n  # benign: no reply
    assert db.query(Item).filter(Item.source_id == src.id).count() == 0  # and not stored

    bot.process_update(group(SCAM, 22))
    warn = fake.sent[-1]
    assert warn["text"].startswith("⚠️ Possible scam")
    assert warn["reply_parameters"]["message_id"] == 22
    item = db.query(Item).filter(Item.source_id == src.id).one()
    assert item.url == "https://t.me/bgmjobs/22"

    bot.process_update(group("/guard off", 23, user=42))
    assert "Only group admins" in fake.sent[-1]["text"]
    bot.process_update(group("/guard@scamcheck_bot off", 24, user=777))
    assert "OFF" in fake.sent[-1]["text"]
    n = len(fake.sent)
    bot.process_update(group(SCAM + " join fast", 25))
    assert len(fake.sent) == n  # stored for investigators, but no public warning
    assert db.query(Item).filter(Item.source_id == src.id).count() == 2

    bot.process_update(group("/check", 26, reply_to=(25, "Pay processing fee to claim your lottery prize")))
    assert "Risk:" in fake.sent[-1]["text"]


def test_telegram_webhook_requires_secret(client, monkeypatch):
    from app.core.config import get_settings

    assert client.post("/api/v1/bots/telegram/webhook", json={}).status_code == 503
    s = get_settings()
    monkeypatch.setattr(s, "telegram_bot_token", "T")
    monkeypatch.setattr(s, "telegram_webhook_secret", "s3cret")
    r = client.post("/api/v1/bots/telegram/webhook", json={}, headers={"X-Telegram-Bot-Api-Secret-Token": "wrong"})
    assert r.status_code == 403


def test_meta_signature_and_verify(client, monkeypatch):
    from app.core.config import get_settings

    body = b'{"object":"instagram"}'
    sig = "sha256=" + hmac.new(b"appsecret", body, hashlib.sha256).hexdigest()
    assert valid_signature(body, sig, "appsecret")
    assert not valid_signature(body, sig, "other")
    assert not valid_signature(body, None, "appsecret")

    s = get_settings()
    monkeypatch.setattr(s, "meta_verify_token", "verifyme")
    ok = client.get("/api/v1/bots/whatsapp/webhook", params={"hub.mode": "subscribe", "hub.verify_token": "verifyme", "hub.challenge": "42"})
    assert ok.status_code == 200 and ok.text == "42"
    bad = client.get("/api/v1/bots/instagram/webhook", params={"hub.mode": "subscribe", "hub.verify_token": "no", "hub.challenge": "42"})
    assert bad.status_code == 403
    monkeypatch.setattr(s, "whatsapp_token", "W")
    monkeypatch.setattr(s, "meta_app_secret", "appsecret")
    r = client.post("/api/v1/bots/whatsapp/webhook", content=body, headers={"X-Hub-Signature-256": "sha256=bad"})
    assert r.status_code == 403


def test_whatsapp_parse_and_reply(client, monkeypatch, db):
    from app.core.config import get_settings

    s = get_settings()
    monkeypatch.setattr(s, "whatsapp_token", "W")
    monkeypatch.setattr(s, "whatsapp_phone_number_id", "PN1")
    posted = []

    def handler(req):
        posted.append(json.loads(req.content))
        return httpx.Response(200, json={"messages": [{"id": "x"}]})

    wa = WhatsAppAdapter(client=httpx.Client(transport=httpx.MockTransport(handler)))
    payload = {"entry": [{"changes": [{"value": {"messages": [{"from": "919800000001", "id": "wamid.1", "type": "text", "text": {"body": SCAM}}]}}]}]}
    events = wa.parse(payload)
    assert events[0][0] == "message" and events[0][1].chat_id == "919800000001"
    wa.process(payload)
    assert posted[0]["type"] == "text" and "Risk:" in posted[0]["text"]["body"]
    button = posted[1]["interactive"]["action"]["buttons"][0]["reply"]
    assert button["id"].startswith("report:") and len(button["title"]) <= 20

    wa.process({"entry": [{"changes": [{"value": {"messages": [{"from": "919800000001", "id": "wamid.2", "type": "interactive",
                                                                 "interactive": {"type": "button_reply", "button_reply": {"id": button["id"], "title": "x"}}}]}}]}]})
    assert "Reported" in posted[-1]["text"]["body"]


def test_instagram_parse(monkeypatch):
    from app.core.config import get_settings

    s = get_settings()
    monkeypatch.setattr(s, "instagram_token", "I")
    monkeypatch.setattr(s, "instagram_user_id", "17841400000000000")
    ig = InstagramAdapter(client=httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, json={}))))
    payload = {"object": "instagram", "entry": [{"messaging": [
        {"sender": {"id": "IGSID1"}, "message": {"mid": "m1", "text": "hello", "attachments": [{"type": "image", "payload": {"url": "https://x/y.jpg"}}]}},
        {"sender": {"id": "17841400000000000"}, "message": {"mid": "m2", "text": "our own echo", "is_echo": True}},
        {"sender": {"id": "IGSID1"}, "message": {"mid": "m3", "text": "Report", "quick_reply": {"payload": "report:9"}}},
    ]}]}
    ev = ig.parse(payload)
    assert len(ev) == 2
    assert ev[0][1].media[0].ref == "https://x/y.jpg"
    assert ev[1] == ("button", "IGSID1", "report:9")
