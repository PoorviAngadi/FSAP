"""Public website connector (Tier A). Respects robots.txt; no login-protected pages.

Source type "web", identifier = page URL (for example a job-listing page).
config: {"link_selector_contains": "/jobs/"} optionally follows same-site links containing that text.
"""

import hashlib
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

import httpx

from app.connectors.base import Connector, ConnectorError
from app.services.intake import CollectedPost

UA = "FSAP-Research-Bot/0.1 (+academic scam-awareness project)"
MAX_LINKS = 20


class _Text(HTMLParser):
    SKIP = {"script", "style", "noscript", "svg", "head"}

    def __init__(self):
        super().__init__()
        self.parts, self.links, self._skip = [], [], 0

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self._skip += 1
        if tag == "a":
            href = dict(attrs).get("href")
            if href:
                self.links.append(href)

    def handle_endtag(self, tag):
        if tag in self.SKIP and self._skip:
            self._skip -= 1

    def handle_data(self, data):
        if not self._skip and data.strip():
            self.parts.append(data.strip())


def page_text(html: str) -> tuple[str, list[str]]:
    p = _Text()
    p.feed(html)
    return " ".join(p.parts), p.links


class WebConnector(Connector):
    tier = "A"

    def __init__(self, source, client: httpx.Client | None = None):
        super().__init__(source)
        self.http = client or httpx.Client(timeout=20, headers={"User-Agent": UA}, follow_redirects=True)

    def _allowed(self, url: str) -> bool:
        parts = urlparse(url)
        rp = RobotFileParser()
        try:
            r = self.http.get(f"{parts.scheme}://{parts.netloc}/robots.txt")
            rp.parse(r.text.splitlines() if r.status_code == 200 else [])
        except httpx.HTTPError:
            rp.parse([])
        return rp.can_fetch(UA, url)

    def _get(self, url: str) -> str:
        if not self._allowed(url):
            raise ConnectorError(f"robots.txt disallows {url}")
        try:
            r = self.http.get(url)
            r.raise_for_status()
            return r.text
        except httpx.HTTPError as exc:
            raise ConnectorError(f"GET {url} failed: {exc}") from exc

    def validate(self) -> str:
        if not self._allowed(self.source.identifier):
            raise ConnectorError("robots.txt disallows this URL")
        self._get(self.source.identifier)
        return "Page reachable and allowed by robots.txt"

    def fetch(self) -> list[CollectedPost]:
        cfg = dict(self.source.config or {})
        seen = dict(cfg.get("seen", {}))  # url -> content hash
        urls = [self.source.identifier]
        html = self._get(self.source.identifier)
        text, links = page_text(html)
        follow = cfg.get("link_selector_contains")
        if follow:
            host = urlparse(self.source.identifier).netloc
            for href in links:
                full = urljoin(self.source.identifier, href)
                if urlparse(full).netloc == host and follow in full and full not in urls:
                    urls.append(full)
                if len(urls) > MAX_LINKS:
                    break
        posts = []
        for url in urls:
            body = text if url == self.source.identifier else page_text(self._get(url))[0]
            h = hashlib.sha256(body.encode()).hexdigest()
            if seen.get(url) == h:
                continue  # unchanged since last poll
            seen[url] = h
            posts.append(CollectedPost(external_id=f"{url}#{h[:12]}", text=body[:20000], url=url))
        cfg["seen"] = seen
        self.source.config = cfg
        return posts
