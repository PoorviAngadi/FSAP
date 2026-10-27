"""Alert evaluation, grouping and dispatch (SRS 4.13, 11.5)."""

from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Alert, AlertRule, Item, Source
from app.models.core import utcnow
from app.services import notify

LEVEL_RANK = {"Low": 0, "Medium": 1, "High": 2, "Critical": 3}


def _matches(cond: dict, *, item: Item | None, event: str) -> bool:
    if event == "item" and item is not None:
        if "min_level" in cond and LEVEL_RANK[item.risk_level] < LEVEL_RANK.get(cond["min_level"], 9):
            return False
        if "category" in cond and item.category != cond["category"]:
            return False
        return "min_level" in cond or "category" in cond
    return bool(cond.get(event))


def _create(db: Session, rule: AlertRule, severity: str, message: str, group_key: str, **links) -> Alert | None:
    if rule.cooldown_minutes:
        since = utcnow() - timedelta(minutes=rule.cooldown_minutes)
        dup = db.scalar(select(Alert).where(Alert.group_key == group_key, Alert.created_at >= since).limit(1))
        if dup:
            return None  # grouped into the earlier alert (FR-NOT-06)
    alert = Alert(alert_rule_id=rule.id, severity=severity, message=message, group_key=group_key, **links)
    db.add(alert)
    from app.core.observability import ALERTS_RAISED

    ALERTS_RAISED.labels(severity).inc()
    db.flush()
    return alert


def for_item(db: Session, item: Item, watchlist_case_ids: list[int]) -> list[Alert]:
    out = []
    rules = db.scalars(select(AlertRule).where(AlertRule.active.is_(True))).all()
    for r in rules:
        if _matches(r.condition, item=item, event="item"):
            msg = (f"[{item.risk_level}] risk {item.risk_score:.0f} — {item.category or 'suspicious'} content "
                   f"from {item.platform or item.origin}: {(item.text or item.ocr_text)[:160]}")
            key = f"r{r.id}:{item.category}:{item.source_id or 'report'}:{item.content_hash[:12]}"
            a = _create(db, r, item.risk_level, msg, key, item_id=item.id, source_id=item.source_id)
            if a:
                out.append(a)
        if watchlist_case_ids and r.condition.get("watchlist_hit"):
            for cid in watchlist_case_ids:
                a = _create(db, r, "High", f"Watched entity seen again (case #{cid}): {item.text[:160]}",
                            f"r{r.id}:watch:{cid}:{item.id}", item_id=item.id, case_id=cid)
                if a:
                    out.append(a)
    return out


def for_source_failure(db: Session, source: Source, error: str) -> list[Alert]:
    out = []
    for r in db.scalars(select(AlertRule).where(AlertRule.active.is_(True))).all():
        if r.condition.get("source_failure"):
            a = _create(db, r, "Medium", f"Source '{source.name}' failed: {error[:300]}",
                        f"r{r.id}:srcfail:{source.id}", source_id=source.id)
            if a:
                out.append(a)
    return out


def for_new_evidence(db: Session, case_id: int, note: str) -> list[Alert]:
    out = []
    for r in db.scalars(select(AlertRule).where(AlertRule.active.is_(True))).all():
        if r.condition.get("new_evidence"):
            a = _create(db, r, "Medium", f"New evidence on case #{case_id}: {note}", f"r{r.id}:evd:{case_id}:{note[:40]}",
                        case_id=case_id)
            if a:
                out.append(a)
    return out


def dispatch(db: Session, alert: Alert) -> None:
    rule = db.get(AlertRule, alert.alert_rule_id) if alert.alert_rule_id else None
    channels = rule.channels if rule else ["in_app"]
    sent = ["in_app"]
    text = f"FSAP alert #{alert.id}\n{alert.message}"
    if "email" in channels and notify.send_email(rule.recipients, f"FSAP {alert.severity} alert #{alert.id}", text):
        sent.append("email")
    if "telegram" in channels and notify.send_telegram(text):
        sent.append("telegram")
    if "whatsapp" in channels and notify.send_whatsapp(text, rule.recipients):
        sent.append("whatsapp")
    alert.sent_channels = sent
