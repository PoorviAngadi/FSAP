import hmac
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from sqlalchemy import text

from app.api.v1 import admin, auth, bots, cases, config, items, ml, public
from app.core.config import check_production, get_settings
from app.core.observability import RequestMiddleware, setup_logging
from app.db import SessionLocal, engine, init_db
from app.services.seed import seed

log = logging.getLogger("fsap")
settings = get_settings()


@asynccontextmanager
async def lifespan(_: FastAPI):
    setup_logging()
    if settings.production and (problems := check_production(settings)):
        for p in problems:
            log.critical("Unsafe production setting: %s", p)
        raise RuntimeError("Refusing to start in production with unsafe settings: " + "; ".join(problems))
    init_db()
    with SessionLocal() as db:
        seed(db)
    log.info("FSAP started (env=%s)", settings.app_env)
    yield


app = FastAPI(
    title="Scam Detection, Investigation and Awareness Platform",
    version="0.2.0",
    description="Backend API — SRS v2.0. Risk results are assessments, not legal findings.",
    lifespan=lifespan,
    docs_url="/docs" if settings.api_docs else None,
    redoc_url=None,
    openapi_url="/openapi.json" if settings.api_docs else None,
)
app.add_middleware(RequestMiddleware)
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_credentials=True,
                   allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"], allow_headers=["Authorization", "Content-Type"])


@app.exception_handler(Exception)
async def unhandled(_: Request, exc: Exception):
    # Never expose stack traces or DB details to users (SRS Section 19)
    log.exception("Unhandled error: %s", exc)
    return JSONResponse(status_code=500, content={"detail": "Something went wrong. Please try again."})


@app.get("/health", tags=["system"])
def health():
    """Liveness: the process is up."""
    return {"status": "ok"}


@app.get("/health/ready", tags=["system"])
def ready():
    """Readiness: database (and Redis, when workers are used) reachable."""
    checks = {}
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        checks["database"] = "ok"
    except Exception as exc:  # noqa: BLE001
        checks["database"] = f"error: {type(exc).__name__}"
    if not settings.process_inline:
        try:
            import redis

            redis.Redis.from_url(settings.redis_url, socket_timeout=1).ping()
            checks["redis"] = "ok"
        except Exception as exc:  # noqa: BLE001
            checks["redis"] = f"error: {type(exc).__name__}"
    ok = all(v == "ok" for v in checks.values())
    return JSONResponse({"status": "ok" if ok else "degraded", "checks": checks}, status_code=200 if ok else 503)


@app.get("/metrics", include_in_schema=False)
def metrics(request: Request):
    if settings.metrics_token:
        got = request.headers.get("authorization", "").removeprefix("Bearer ").strip()
        if not hmac.compare_digest(got, settings.metrics_token):
            raise HTTPException(401, "Metrics token required")
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


for r in (public.router, auth.router, items.router, items.entities_router, config.router, cases.router,
          admin.router, bots.router, ml.router):
    app.include_router(r, prefix="/api/v1")


@app.get("/", include_in_schema=False)
def root():
    return RedirectResponse("/app/")


# Web interface. /app = the React console (built into app/web_dist, see frontend/README.md);
# /classic = the original no-build HTML interface, kept as a fallback.
_WEB = Path(__file__).parent
_REACT = _WEB / "web_dist"
if (_REACT / "index.html").exists():
    app.mount("/app", StaticFiles(directory=_REACT, html=True), name="web")
    app.mount("/classic", StaticFiles(directory=_WEB / "web", html=True), name="classic")
else:
    app.mount("/app", StaticFiles(directory=_WEB / "web", html=True), name="web")
