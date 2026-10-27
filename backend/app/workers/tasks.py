from sqlalchemy import update

from app.db import SessionLocal
from app.models import Alert, Item, Source, Watchlist
from app.models.core import utcnow
from app.services import alerts as alert_svc
from app.services import collector, pipeline
from app.workers.celery_app import celery


@celery.task
def poll_sources() -> int:
    with SessionLocal() as db:
        ids = [s.id for s in collector.due_sources(db)]
    for sid in ids:
        collect_source.delay(sid)
    return len(ids)


@celery.task(autoretry_for=(ConnectionError,), retry_backoff=True, max_retries=5)
def collect_source(source_id: int) -> dict:
    with SessionLocal() as db:
        src = db.get(Source, source_id)
        if not src or src.status != "active":
            return {"skipped": True}
        result = collector.collect(db, src)
    for aid in result.get("alert_ids", []):
        dispatch_alert.delay(aid)
    return result


@celery.task(autoretry_for=(Exception,), retry_backoff=True, max_retries=5)
def process_item(item_id: int) -> str:
    with SessionLocal() as db:
        item = db.get(Item, item_id)
        if not item:
            return "missing"
        result = pipeline.process_item(db, item)
        db.commit()
    for aid in result.alert_ids:
        dispatch_alert.delay(aid)
    return result.risk_level


@celery.task(autoretry_for=(Exception,), retry_backoff=True, max_retries=5)
def dispatch_alert(alert_id: int) -> list:
    with SessionLocal() as db:
        alert = db.get(Alert, alert_id)
        if not alert:
            return []
        alert_svc.dispatch(db, alert)
        db.commit()
        return alert.sent_channels


@celery.task
def expire_watchlists() -> None:
    with SessionLocal() as db:
        db.execute(update(Watchlist).where(Watchlist.active.is_(True), Watchlist.ends_at < utcnow())
                   .values(active=False))
        db.commit()


@celery.task
def purge_bot_checks() -> int:
    from app.bots.core import purge_expired_checks

    with SessionLocal() as db:
        return purge_expired_checks(db)
