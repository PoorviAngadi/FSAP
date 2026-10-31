"""Alerts, report moderation, local alerts, dashboard stats, audit log (SRS 4.13, 4.16, 4.19, 17)."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api import serialize as ser
from app.api.schemas import AlertPatch, AlertRuleIn, LocalAlertIn, ReportStatusIn
from app.core.security import require, require_admin
from app.db import get_db
from app.models import (
    Alert,
    AlertRule,
    AuditLog,
    Case,
    Detection,
    Entity,
    Item,
    ItemEntity,
    LocalAlert,
    Report,
    Rule,
    Source,
)
from datetime import timedelta

from app.models.core import utcnow
from app.services.audit import audit

router = APIRouter(tags=["admin"])
inv = require("investigator")


# ---------------------------------------------------------------- alerts
@router.get("/alerts")
def list_alerts(status: str | None = None, limit: int = 100, db: Session = Depends(get_db), _=Depends(inv)):
    q = select(Alert).order_by(Alert.created_at.desc()).limit(min(limit, 500))
    if status:
        q = q.where(Alert.status == status)
    return [ser.alert(a) for a in db.scalars(q).all()]


@router.patch("/alerts/{alert_id}")
def patch_alert(alert_id: int, body: AlertPatch, db: Session = Depends(get_db), user=Depends(inv)):
    a = db.get(Alert, alert_id)
    if not a:
        raise HTTPException(404, "Alert not found")
    before = {"status": a.status}
    a.status = body.status
    audit(db, user, "update_alert", "alert", a.id, before=before, after={"status": a.status})
    db.commit()
    return ser.alert(a)


@router.get("/alert-rules")
def list_alert_rules(db: Session = Depends(get_db), _=Depends(require_admin)):
    return [{k: getattr(r, k) for k in ("id", "name", "condition", "channels", "recipients", "cooldown_minutes", "active")}
            for r in db.scalars(select(AlertRule)).all()]


@router.post("/alert-rules", status_code=201)
def create_alert_rule(body: AlertRuleIn, db: Session = Depends(get_db), user=Depends(require_admin)):
    bad = set(body.channels) - {"in_app", "email", "telegram", "whatsapp"}
    if bad:
        raise HTTPException(422, f"Unknown channels {bad}")
    r = AlertRule(**body.model_dump())
    db.add(r)
    db.flush()
    audit(db, user, "create_alert_rule", "alert_rule", r.id, after=body.model_dump())
    db.commit()
    return {"id": r.id} | body.model_dump()


@router.put("/alert-rules/{rule_id}")
def update_alert_rule(rule_id: int, body: AlertRuleIn, db: Session = Depends(get_db), user=Depends(require_admin)):
    r = db.get(AlertRule, rule_id)
    if not r:
        raise HTTPException(404, "Alert rule not found")
    before = {k: getattr(r, k) for k in body.model_dump()}
    for k, v in body.model_dump().items():
        setattr(r, k, v)
    audit(db, user, "update_alert_rule", "alert_rule", r.id, before=before, after=body.model_dump())
    db.commit()
    return {"id": r.id} | body.model_dump()


# ---------------------------------------------------------------- reports moderation
@router.get("/reports")
def list_reports(status: str | None = None, db: Session = Depends(get_db), _=Depends(inv)):
    q = select(Report).order_by(Report.submitted_at.desc()).limit(200)
    if status:
        q = q.where(Report.status == status)
    out = []
    for r in db.scalars(q).all():
        item = db.scalar(select(Item).where(Item.report_id == r.id))
        out.append({k: getattr(r, k) for k in ("id", "reference_code", "platform", "scam_type", "company_name",
                                                "account_handle", "description", "location", "status", "submitted_at")}
                   | {"item_id": item.id if item else None, "risk_level": item.risk_level if item else None})
    return out


@router.patch("/reports/{report_id}")
def update_report(report_id: int, body: ReportStatusIn, db: Session = Depends(get_db), user=Depends(inv)):
    r = db.get(Report, report_id)
    if not r:
        raise HTTPException(404, "Report not found")
    before = {"status": r.status, "scam_type": r.scam_type}
    r.status = body.status
    if body.scam_type:
        r.scam_type = body.scam_type
    audit(db, user, "update_report", "report", r.id, before=before, after={"status": r.status, "scam_type": r.scam_type})
    db.commit()
    return {"id": r.id, "status": r.status, "scam_type": r.scam_type}


# ---------------------------------------------------------------- Belagavi alerts
@router.post("/local-alerts", status_code=201)
def publish_local_alert(body: LocalAlertIn, db: Session = Depends(get_db), user=Depends(require_admin)):
    a = LocalAlert(**body.model_dump())
    db.add(a)
    db.flush()
    audit(db, user, "publish_local_alert", "local_alert", a.id, after=body.model_dump())
    db.commit()
    return {"id": a.id} | body.model_dump()


# ---------------------------------------------------------------- dashboard
@router.get("/stats")
def stats(db: Session = Depends(get_db), _=Depends(inv)):
    def count(q):
        return db.scalar(select(func.count()).select_from(q.subquery()))

    by_level = dict(db.execute(select(Item.risk_level, func.count()).group_by(Item.risk_level)).all())
    by_cat = dict(db.execute(select(Item.category, func.count()).where(Item.category.is_not(None))
                             .group_by(Item.category)).all())
    by_source = [{"source_id": sid, "name": name, "items": n} for sid, name, n in db.execute(
        select(Source.id, Source.name, func.count(Item.id)).join(Item, Item.source_id == Source.id, isouter=True)
        .group_by(Source.id, Source.name)).all()]
    top_rules = [{"rule": name, "hits": n} for name, n in db.execute(
        select(Rule.name, func.count(Detection.id)).join(Detection, Detection.rule_id == Rule.id)
        .group_by(Rule.name).order_by(func.count(Detection.id).desc()).limit(10)).all()]
    top_entities = [{"type": t, "value": v, "items": n} for t, v, n in db.execute(
        select(Entity.type, Entity.value, func.count(ItemEntity.item_id)).join(ItemEntity)
        .where(Entity.type.in_(["phone", "upi", "domain", "company", "handle"]))
        .group_by(Entity.id, Entity.type, Entity.value).having(func.count(ItemEntity.item_id) > 1)
        .order_by(func.count(ItemEntity.item_id).desc()).limit(10)).all()]
    since = utcnow() - timedelta(days=29)
    daily: dict[str, dict] = {}
    for i in range(30):
        d = (since + timedelta(days=i)).date().isoformat()
        daily[d] = {"date": d, "Low": 0, "Medium": 0, "High": 0, "Critical": 0}
    for collected, level in db.execute(select(Item.collected_at, Item.risk_level).where(Item.collected_at >= since)).all():
        key = collected.date().isoformat()
        if key in daily:
            daily[key][level] = daily[key].get(level, 0) + 1
    by_origin = dict(db.execute(select(Item.origin, func.count()).group_by(Item.origin)).all())
    by_platform = dict(db.execute(select(Item.platform, func.count()).where(Item.platform.is_not(None))
                                  .group_by(Item.platform)).all())
    report_status = dict(db.execute(select(Report.status, func.count()).group_by(Report.status)).all())
    return {
        "daily": list(daily.values()),
        "by_origin": by_origin,
        "by_platform": by_platform,
        "report_status": report_status,
        "items_total": count(select(Item.id)),
        "reports_total": count(select(Report.id)),
        "review_queue": count(select(Item.id).where(Item.review_status == "pending")),
        "open_cases": count(select(Case.id).where(Case.status.in_(["Open", "Investigating", "Escalated"]))),
        "new_alerts": count(select(Alert.id).where(Alert.status == "New")),
        "risk_distribution": by_level,
        "categories": by_cat,
        "by_source": by_source,
        "top_indicators": top_rules,
        "repeated_entities": top_entities,
    }


@router.get("/audit")
def audit_log(limit: int = 200, object_type: str | None = None, db: Session = Depends(get_db),
              _=Depends(require_admin)):
    q = select(AuditLog).order_by(AuditLog.at.desc()).limit(min(limit, 1000))
    if object_type:
        q = q.where(AuditLog.object_type == object_type)
    return [{k: getattr(a, k) for k in ("id", "user_id", "action", "object_type", "object_id", "before", "after",
                                         "ip", "at")} for a in db.scalars(q).all()]
