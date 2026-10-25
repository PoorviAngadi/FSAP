"""Meta Graph API connectors (Tier B — require App Review; see SRS 3.5).

instagram_hashtag : identifier = hashtag without '#'. Uses ig_hashtag_search + recent_media.
                    Limit: 30 unique hashtags per rolling 7 days per IG Business/Creator account.
facebook_page     : identifier = Page id or username. Needs Page Public Content Access (PPCA)
                    for Pages you do not manage.

Both stay disabled until META_APPROVED=true and a token is configured. In development mode,
Meta only returns data for Pages/accounts whose admins hold a role on the app, which is enough
for the project demo with team-owned test accounts.
"""

from datetime import datetime

import httpx

from app.connectors.base import Connector, ConnectorError, NotEnabled
from app.core.config import get_settings
from app.services.intake import CollectedPost


class _MetaBase(Connector):
    tier = "B"

    def __init__(self, source, client: httpx.Client | None = None):
        super().__init__(source)
        s = get_settings()
        if not s.meta_approved or not s.meta_access_token:
            raise NotEnabled("Meta connector requires META_APPROVED=true and META_ACCESS_TOKEN (Tier B)")
        self.base = f"https://graph.facebook.com/{s.meta_graph_version}"
        self.token, self.ig_user = s.meta_access_token, s.meta_ig_user_id
        self.http = client or httpx.Client(timeout=30)

    def _get(self, path: str, **params):
        params["access_token"] = self.token
        try:
            r = self.http.get(f"{self.base}/{path}", params=params)
            data = r.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise ConnectorError(str(exc)) from exc
        if "error" in data:
            raise ConnectorError(data["error"].get("message", "Graph API error"))
        return data


def _ts(value: str | None):
    return datetime.fromisoformat(value.replace("+0000", "+00:00")) if value else None


class InstagramHashtagConnector(_MetaBase):
    def _hashtag_id(self) -> str:
        cfg = dict(self.source.config or {})
        if not cfg.get("hashtag_id"):
            res = self._get("ig_hashtag_search", user_id=self.ig_user, q=self.source.identifier.lstrip("#"))
            if not res.get("data"):
                raise ConnectorError("hashtag not found")
            cfg["hashtag_id"] = res["data"][0]["id"]
            self.source.config = cfg
        return cfg["hashtag_id"]

    def validate(self) -> str:
        return f"Hashtag id {self._hashtag_id()}"

    def fetch(self) -> list[CollectedPost]:
        res = self._get(f"{self._hashtag_id()}/recent_media", user_id=self.ig_user,
                        fields="id,caption,permalink,timestamp,like_count,comments_count,media_type")
        return [CollectedPost(external_id=m["id"], text=m.get("caption", ""), url=m.get("permalink"),
                              posted_at=_ts(m.get("timestamp")),
                              engagement={"likes": m.get("like_count"), "comments": m.get("comments_count")})
                for m in res.get("data", [])]


class FacebookPageConnector(_MetaBase):
    def validate(self) -> str:
        page = self._get(self.source.identifier, fields="name")
        return f"Page '{page.get('name')}' reachable"

    def fetch(self) -> list[CollectedPost]:
        res = self._get(f"{self.source.identifier}/posts",
                        fields="id,message,permalink_url,created_time,comments.summary(true).limit(0),"
                               "reactions.summary(true).limit(0)", limit=25)
        out = []
        for p in res.get("data", []):
            out.append(CollectedPost(
                external_id=p["id"], text=p.get("message", ""), url=p.get("permalink_url"),
                posted_at=_ts(p.get("created_time")),
                engagement={"likes": p.get("reactions", {}).get("summary", {}).get("total_count"),
                            "comments": p.get("comments", {}).get("summary", {}).get("total_count")},
            ))
        return out
