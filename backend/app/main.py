import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from pathlib import Path

from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from app.api.v1 import admin, auth, cases, config, items, public
from app.db import SessionLocal, init_db
from app.services.seed import seed

log = logging.getLogger("fsap")


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    with SessionLocal() as db:
        seed(db)
    yield


app = FastAPI(
    title="Scam Detection, Investigation and Awareness Platform",
    version="0.1.0",
    description="Backend API — SRS v2.0. Risk results are assessments, not legal findings.",
    lifespan=lifespan,
)
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://localhost:3000"],
                   allow_credentials=True, allow_methods=["*"], allow_headers=["*"])


@app.exception_handler(Exception)
async def unhandled(_: Request, exc: Exception):
    # Never expose stack traces or DB details to users (SRS Section 19)
    log.exception("Unhandled error: %s", exc)
    return JSONResponse(status_code=500, content={"detail": "Something went wrong. Please try again."})


@app.get("/health", tags=["system"])
def health():
    return {"status": "ok"}


for r in (public.router, auth.router, items.router, items.entities_router, config.router, cases.router, admin.router):
    app.include_router(r, prefix="/api/v1")


@app.get("/", include_in_schema=False)
def root():
    return RedirectResponse("/app/")


# Web interface (public portal + staff console), no build step needed
app.mount("/app", StaticFiles(directory=Path(__file__).parent / "web", html=True), name="web")
