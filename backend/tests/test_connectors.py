import httpx

from app.connectors.telegram_bot import TelegramBotConnector
from app.connectors.web import WebConnector, page_text
from app.models import Source
from app.services.collector import collect


def _tg_transport(updates):
    def handler(request: httpx.Request):
        method = request.url.path.rsplit("/", 1)[-1]
        if method == "getUpdates":
            return httpx.Response(200, json={"ok": True, "result": updates})
        if method == "getMe":
            return httpx.Response(200, json={"ok": True, "result": {"id": 1, "username": "fsap_bot"}})
        return httpx.Response(200, json={"ok": True, "result": {}})

    return httpx.MockTransport(handler)


UPDATES = [
    {"update_id": 10, "channel_post": {"message_id": 5, "date": 1761400000, "views": 120,
                                       "chat": {"id": -100123, "username": "jobsbelagavi", "type": "channel"},
                                       "text": "Work from home, earn 3000 per day by liking YouTube videos. "
                                               "Registration fee Rs 499 only. DM @hr_recruit_now"}},
    {"update_id": 11, "channel_post": {"message_id": 6, "date": 1761400100,
                                       "chat": {"id": -100999, "username": "other", "type": "channel"},
                                       "text": "different chat"}},
]


def test_telegram_bot_fetch_filters_chat_and_tracks_offset():
    src = Source(name="t", type="telegram_bot", identifier="-100123", config={"token": "x"})
    conn = TelegramBotConnector(src, client=httpx.Client(transport=_tg_transport(UPDATES)))
    posts = conn.fetch()
    assert len(posts) == 1
    p = posts[0]
    assert p.external_id == "-100123:5"
    assert p.url == "https://t.me/jobsbelagavi/5"
    assert p.engagement == {"views": 120}
    assert src.config["offset"] == 12


def test_collect_end_to_end(db, monkeypatch, client):
    import app.connectors as conns

    src = Source(name="Belagavi jobs channel", type="telegram_bot", identifier="-100123",
                 config={"token": "x"}, authorization_note="Bot added as admin to team test channel")
    db.add(src)
    db.commit()
    monkeypatch.setattr(conns, "connector_for", lambda s: TelegramBotConnector(
        s, client=httpx.Client(transport=_tg_transport(UPDATES))))
    import app.services.collector as col

    monkeypatch.setattr(col, "connector_for", conns.connector_for)
    res = collect(db, src)
    assert res["new"] == 1
    again = collect(db, src)  # same update replayed -> no duplicate item
    assert again["new"] == 0
    from app.models import Item

    item = db.query(Item).filter(Item.source_id == src.id).one()
    assert item.category == "job"
    assert item.risk_level in {"Medium", "High", "Critical"}


def test_web_page_text_strips_scripts():
    text, links = page_text("<html><head><title>x</title></head><body><script>var a=1</script>"
                            "<h1>Jobs</h1><a href='/jobs/1'>Data entry</a></body></html>")
    assert text == "Jobs Data entry"
    assert links == ["/jobs/1"]


def test_web_connector_respects_robots():
    def handler(req):
        if req.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nDisallow: /private")
        return httpx.Response(200, text="<p>Earn guaranteed returns</p>")

    src = Source(name="w", type="web", identifier="https://example.org/private/page", config={})
    conn = WebConnector(src, client=httpx.Client(transport=httpx.MockTransport(handler)))
    import pytest

    from app.connectors import ConnectorError

    with pytest.raises(ConnectorError):
        conn.fetch()
    src.identifier = "https://example.org/offers"
    posts = conn.fetch()
    assert posts and "guaranteed" in posts[0].text
    assert conn.fetch() == []  # unchanged page is not re-collected
