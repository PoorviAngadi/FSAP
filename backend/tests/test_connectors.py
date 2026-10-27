import httpx
import pytest

from app.connectors import ConnectorError
from app.connectors.telegram_bot import TelegramBotConnector
from app.connectors.web import WebConnector, page_text
from app.models import Source


def test_telegram_source_is_push_only():
    src = Source(name="t", type="telegram_bot", identifier="-100123", config={"token": "x"})
    assert TelegramBotConnector(src).fetch() == []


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
    with pytest.raises(ConnectorError):
        conn.fetch()
    src.identifier = "https://example.org/offers"
    posts = conn.fetch()
    assert posts and "guaranteed" in posts[0].text
    assert conn.fetch() == []  # unchanged page is not re-collected
