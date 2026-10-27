"""Fixed-window rate limiting (SRS Section 12: API abuse).

Uses Redis when PROCESS_INLINE=false (multi-process deployments share counters);
falls back to an in-process counter for single-process development.
"""

import threading
import time

from fastapi import HTTPException, Request

from app.core.config import get_settings


class _Memory:
    def __init__(self):
        self._lock = threading.Lock()
        self._hits: dict[str, tuple[int, float]] = {}

    def hit(self, key: str, window: int) -> int:
        now = time.time()
        with self._lock:
            count, reset = self._hits.get(key, (0, now + window))
            if now >= reset:
                count, reset = 0, now + window
            count += 1
            self._hits[key] = (count, reset)
            if len(self._hits) > 50_000:  # bound memory
                self._hits = {k: v for k, v in self._hits.items() if v[1] > now}
            return count

    def reset(self):
        with self._lock:
            self._hits.clear()


class _Redis:
    def __init__(self, url: str):
        import redis

        self.r = redis.Redis.from_url(url, socket_timeout=1)

    def hit(self, key: str, window: int) -> int:
        k = f"rl:{key}:{int(time.time() // window)}"
        pipe = self.r.pipeline()
        pipe.incr(k)
        pipe.expire(k, window + 5)
        return int(pipe.execute()[0])


_backend = None
memory = _Memory()


def _get_backend():
    global _backend
    if _backend is None:
        s = get_settings()
        if not s.process_inline:
            try:
                _backend = _Redis(s.redis_url)
                _backend.r.ping()
            except Exception:  # noqa: BLE001 - Redis down: degrade to per-process limits
                _backend = memory
        else:
            _backend = memory
    return _backend


def check(key: str, limit: int, window_seconds: int) -> bool:
    """True if allowed. Counts the attempt."""
    if not get_settings().rate_limit_enabled:
        return True
    return _get_backend().hit(key, window_seconds) <= limit


def client_ip(request: Request) -> str:
    if get_settings().trust_proxy:
        fwd = request.headers.get("x-forwarded-for")
        if fwd:
            return fwd.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def limit(name: str, max_calls: int, window_seconds: int):
    """FastAPI dependency: limit calls per client IP."""

    def dep(request: Request):
        if not check(f"{name}:{client_ip(request)}", max_calls, window_seconds):
            raise HTTPException(429, "Too many requests. Please wait a little and try again.",
                                headers={"Retry-After": str(window_seconds)})

    return dep
