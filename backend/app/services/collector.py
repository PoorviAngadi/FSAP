"""Run a source's connector once (SRS FR-COL-01, FR-SRC-04, Section 19 source failures)."""

import logging
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.connectors import ConnectorError, NotEnabled, connector_for
from app.models import Source
from app.models.core import utcnow
from app.services import alerts as alert_svc
from app.services.intake import ingest_post

log = logging.getLogger(__name__)
FAIL_AFTER = 3  # consecutive errors before a source is marked failed


def collect(db: Session, source: Source) -> dict:
    """Fetch + ingest. Commits. Returns {"new": n, "alert_ids": [...]} or {"error": msg}."""
    try:
        conn = connector_for(source)
        posts = conn.fetch()
    except (ConnectorError, NotEnabled) as exc:
        cfg = dict(source.config or {})
        cfg["errors"] = int(cfg.get("errors", 0)) + 1
        source.config, source.last_error = cfg, str(exc)
        alert_ids = []
        if isinstance(exc, NotEnabled) or cfg["errors"] >= FAIL_AFTER:
            source.status = "failed"
            alert_ids = [a.id for a in alert_svc.for_source_failure(db, source, str(exc))]
        db.commit()
        log.warning("Source %s failed: %s", source.id, exc)
        return {"error": str(exc), "alert_ids": alert_ids}

    new, alert_ids = 0, []
    for post in posts:
        item, ids = ingest_post(db, source, post)
        if item:
            new += 1
            alert_ids += ids
    cfg = dict(source.config or {})
    cfg["errors"] = 0
    source.config, source.last_error, source.last_fetch_at = cfg, None, utcnow()
    db.commit()
    return {"new": new, "alert_ids": alert_ids}


def due_sources(db: Session) -> list[Source]:
    now = utcnow()
    out = []
    for s in db.scalars(select(Source).where(Source.status == "active")).all():
        if (s.config or {}).get("push") or s.type == "telegram_bot":
            continue  # real-time sources: nothing to poll
        last = s.last_fetch_at
        if last is not None and last.tzinfo is None:
            last = last.replace(tzinfo=now.tzinfo)
        if last is None or now - last >= timedelta(seconds=s.poll_interval_sec):
            out.append(s)
    return out
