"""Admin configuration: detection rules, thresholds, sources (SRS 4.2, 4.6)."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api import serialize as ser
from app.api.schemas import RuleIn, RuleTestIn, SettingsIn, SourceIn, SourcePatch
from app.connectors import SOURCE_TYPES, ConnectorError, NotEnabled, connector_for
from app.core.security import require, require_admin
from app.db import get_db
from app.models import AppSetting, Item, Rule, Source
from app.services import entities as ent_svc
from app.services import normalize as norm
from app.services.audit import audit, snapshot
from app.services.collector import collect
from app.services.pipeline import schedule_alerts
from app.services.rules_engine import RuleError, RuleSpec, evaluate_rule, validate_pattern

router = APIRouter(tags=["configuration"])
RULE_FIELDS = ["name", "type", "pattern", "category", "weight", "scope", "explanation", "active", "version"]
SOURCE_FIELDS = ["name", "type", "identifier", "poll_interval_sec", "status", "authorization_note"]


# ---------------------------------------------------------------- rules
@router.get("/rules")
def list_rules(db: Session = Depends(get_db), _=Depends(require("investigator", "ml_admin"))):
    return [ser.rule(r) for r in db.scalars(select(Rule).order_by(Rule.category, Rule.id)).all()]


@router.post("/rules", status_code=201)
def create_rule(body: RuleIn, db: Session = Depends(get_db), user=Depends(require("ml_admin"))):
    try:
        validate_pattern(body.type, body.pattern)
    except (RuleError, TypeError, ValueError) as exc:
        raise HTTPException(422, str(exc)) from exc
    r = Rule(**body.model_dump(), created_by=user.id)
    db.add(r)
    db.flush()
    audit(db, user, "create_rule", "rule", r.id, after=snapshot(r, RULE_FIELDS))
    db.commit()
    return ser.rule(r)


@router.put("/rules/{rule_id}")
def update_rule(rule_id: int, body: RuleIn, db: Session = Depends(get_db), user=Depends(require("ml_admin"))):
    r = db.get(Rule, rule_id)
    if not r:
        raise HTTPException(404, "Rule not found")
    try:
        validate_pattern(body.type, body.pattern)
    except (RuleError, TypeError, ValueError) as exc:
        raise HTTPException(422, str(exc)) from exc
    before = snapshot(r, RULE_FIELDS)
    for k, v in body.model_dump().items():
        setattr(r, k, v)
    r.version += 1  # versioned (FR-RULE-05)
    audit(db, user, "update_rule", "rule", r.id, before=before, after=snapshot(r, RULE_FIELDS))
    db.commit()
    return ser.rule(r)


@router.post("/rules/test")
def test_rule(body: RuleTestIn, db: Session = Depends(get_db), _=Depends(require("investigator", "ml_admin"))):
    """Try a rule on sample text and/or recent items before activating it (FR-RULE-04)."""
    if body.rule:
        try:
            validate_pattern(body.rule.type, body.rule.pattern)
        except (RuleError, TypeError, ValueError) as exc:
            raise HTTPException(422, str(exc)) from exc
        spec = RuleSpec(None, body.rule.name, body.rule.type, body.rule.pattern, body.rule.category,
                        body.rule.weight, body.rule.explanation)
    elif body.rule_id and (r := db.get(Rule, body.rule_id)):
        spec = RuleSpec(r.id, r.name, r.type, r.pattern, r.category, r.weight, r.explanation)
    else:
        raise HTTPException(422, "Provide 'rule' or a valid 'rule_id'")

    def run(text: str):
        n = norm.normalize(text)
        return evaluate_rule(spec, f"{n}\n{norm.deobfuscate(n)}", text, ent_svc.extract(text))

    out = {}
    if body.text:
        m = run(body.text)
        out["sample"] = {"matched": bool(m), "evidence": m.evidence if m else []}
    if body.recent_items:
        items = db.scalars(select(Item).order_by(Item.id.desc()).limit(body.recent_items)).all()
        hits = [(i, run(i.text + "\n" + i.ocr_text)) for i in items]
        hits = [(i, m) for i, m in hits if m]
        out["recent"] = {"checked": len(items), "matched": len(hits),
                         "examples": [{"item_id": i.id, "risk_level": i.risk_level, "label": i.label,
                                       "evidence": m.evidence} for i, m in hits[:20]]}
    return out


@router.get("/settings")
def get_config(db: Session = Depends(get_db), _=Depends(require("investigator", "ml_admin"))):
    return {s.key: s.value for s in db.scalars(select(AppSetting)).all()}


@router.put("/settings")
def put_config(body: SettingsIn, db: Session = Depends(get_db), user=Depends(require_admin)):
    for key, val in body.model_dump(exclude_none=True).items():
        row = db.get(AppSetting, key)
        before = dict(row.value) if row else None
        if row:
            row.value = {**row.value, **val}
        else:
            row = AppSetting(key=key, value=val)
            db.add(row)
        audit(db, user, "update_setting", "setting", key, before=before, after=row.value)
    db.commit()
    return {s.key: s.value for s in db.scalars(select(AppSetting)).all()}


# ---------------------------------------------------------------- sources
@router.get("/sources/types")
def source_types(_=Depends(require_admin)):
    return [{"type": t, "tier": tier} for t, tier in SOURCE_TYPES.items()]


@router.get("/sources")
def list_sources(db: Session = Depends(get_db), _=Depends(require("investigator"))):
    return [ser.source(s) for s in db.scalars(select(Source).order_by(Source.id)).all()]


@router.post("/sources", status_code=201)
def create_source(body: SourceIn, db: Session = Depends(get_db), user=Depends(require_admin)):
    if body.type not in SOURCE_TYPES:
        raise HTTPException(422, f"Unknown type. Use one of {sorted(SOURCE_TYPES)}")
    s = Source(**body.model_dump())
    db.add(s)
    db.flush()
    status = _validate(s)
    audit(db, user, "create_source", "source", s.id, after=snapshot(s, SOURCE_FIELDS))
    db.commit()
    return ser.source(s) | {"validation": status}


def _validate(s: Source) -> dict:
    try:
        msg = connector_for(s).validate()
        s.last_error = None
        if s.status == "failed":
            s.status = "active"
        return {"ok": True, "message": msg}
    except NotEnabled as exc:
        s.status, s.last_error = "failed", str(exc)
        return {"ok": False, "message": str(exc), "tier": SOURCE_TYPES.get(s.type)}
    except ConnectorError as exc:
        s.last_error = str(exc)
        return {"ok": False, "message": str(exc)}


@router.post("/sources/{source_id}/validate")
def validate_source(source_id: int, db: Session = Depends(get_db), _=Depends(require_admin)):
    s = db.get(Source, source_id)
    if not s:
        raise HTTPException(404, "Source not found")
    res = _validate(s)
    db.commit()
    return res


@router.patch("/sources/{source_id}")
def patch_source(source_id: int, body: SourcePatch, db: Session = Depends(get_db), user=Depends(require_admin)):
    s = db.get(Source, source_id)
    if not s:
        raise HTTPException(404, "Source not found")
    before = snapshot(s, SOURCE_FIELDS)
    for k, v in body.model_dump(exclude_none=True).items():
        setattr(s, k, v)
    audit(db, user, "update_source", "source", s.id, before=before, after=snapshot(s, SOURCE_FIELDS))
    db.commit()
    return ser.source(s)


@router.delete("/sources/{source_id}", status_code=204)
def delete_source(source_id: int, db: Session = Depends(get_db), user=Depends(require_admin)):
    """Sources with collected items are paused, not deleted, so evidence keeps its provenance."""
    s = db.get(Source, source_id)
    if not s:
        raise HTTPException(404, "Source not found")
    has_items = db.scalar(select(Item.id).where(Item.source_id == s.id).limit(1))
    before = snapshot(s, SOURCE_FIELDS)
    if has_items:
        s.status = "paused"
        audit(db, user, "pause_source", "source", s.id, before=before, after=snapshot(s, SOURCE_FIELDS))
    else:
        audit(db, user, "delete_source", "source", s.id, before=before)
        db.delete(s)
    db.commit()


@router.post("/sources/{source_id}/collect")
def collect_now(source_id: int, db: Session = Depends(get_db), user=Depends(require_admin)):
    """Run the connector immediately (useful for demos and debugging)."""
    s = db.get(Source, source_id)
    if not s:
        raise HTTPException(404, "Source not found")
    if s.status == "paused":
        raise HTTPException(409, "Source is paused")
    res = collect(db, s)
    schedule_alerts(res.get("alert_ids", []))
    return res
