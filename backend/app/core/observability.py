"""Request IDs, structured logs, security headers and Prometheus metrics (SRS 7.1, 18)."""

import json
import logging
import sys
import time
import uuid
from contextvars import ContextVar

from fastapi import Request
from prometheus_client import Counter, Histogram
from starlette.middleware.base import BaseHTTPMiddleware

from app.core.config import get_settings

request_id: ContextVar[str] = ContextVar("request_id", default="-")

HTTP_REQUESTS = Counter("fsap_http_requests_total", "HTTP requests", ["method", "route", "status"])
HTTP_LATENCY = Histogram("fsap_http_request_seconds", "HTTP request latency", ["method", "route"],
                         buckets=(0.05, 0.1, 0.25, 0.5, 1, 2, 3, 5, 10))
ITEMS_ANALYSED = Counter("fsap_items_analysed_total", "Items analysed by the pipeline", ["origin", "level"])
ALERTS_RAISED = Counter("fsap_alerts_total", "Alerts raised", ["severity"])

# Pages under /app are our own; Swagger at /docs loads assets from a CDN, so it gets no CSP.
APP_CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
           "font-src 'self' https://fonts.gstatic.com; img-src 'self' data: blob:; "
           "connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'")


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        out = {"ts": self.formatTime(record, "%Y-%m-%dT%H:%M:%S"), "level": record.levelname,
               "logger": record.name, "msg": record.getMessage(), "request_id": request_id.get()}
        if record.exc_info:
            out["exc"] = self.formatException(record.exc_info)
        return json.dumps(out, ensure_ascii=False)


def setup_logging() -> None:
    s = get_settings()
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter() if s.log_json else
                         logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(logging.INFO)
    logging.getLogger("httpx").setLevel(logging.WARNING)  # request URLs contain bot tokens


def _route(request: Request) -> str:
    r = request.scope.get("route")
    return getattr(r, "path", None) or ("/app" if request.url.path.startswith("/app") else "unmatched")


class RequestMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        rid = request.headers.get("x-request-id") or uuid.uuid4().hex[:16]
        token = request_id.set(rid)
        start = time.perf_counter()
        try:
            response = await call_next(request)
        finally:
            request_id.reset(token)
        elapsed = time.perf_counter() - start
        route = _route(request)
        HTTP_REQUESTS.labels(request.method, route, response.status_code).inc()
        HTTP_LATENCY.labels(request.method, route).observe(elapsed)

        h = response.headers
        h["X-Request-ID"] = rid
        h["X-Content-Type-Options"] = "nosniff"
        h["Referrer-Policy"] = "strict-origin-when-cross-origin"
        h["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        if request.url.path.startswith("/app") or request.url.path.startswith("/api"):
            h["X-Frame-Options"] = "DENY"
        if request.url.path.startswith(("/app", "/classic")):
            h["Content-Security-Policy"] = APP_CSP
        if get_settings().production:
            h["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        if request.url.path.startswith("/api"):
            h.setdefault("Cache-Control", "no-store")
        return response
