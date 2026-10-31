"""Case management, evidence, watchlists (SRS 4.10–4.12)."""

import secrets

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api import serialize as ser
from app.api.schemas import CaseIn, CaseItemsIn, CasePatch, WatchIn
from app.core.config import get_settings
from app.core.security import require
from app.db import get_db
from app.models import Case, CaseItem, CustodyLog, Entity, Evidence, Item, ItemEntity, Report, Watchlist
from app.models.core import utcnow
from app.services import alerts as alert_svc
from app.services.audit import audit, snapshot
from app.services.storage import StorageError, get_storage, sha256_bytes, verify

router = APIRouter(tags=["cases"])
inv = require("investigator")
CASE_FIELDS = ["status", "priority", "assignee_id", "summary"]


def _get_case(db, case_id) -> Case:
    c = db.get(Case, case_id)
    if not c:
        raise HTTPException(404, "Case not found")
    return c


def _link_items(db: Session, case: Case, item_ids: list[int], user, reason: str) -> int:
    n = 0
    for iid in item_ids:
        item = db.get(Item, iid)
        if not item:
            raise HTTPException(404, f"Item {iid} not found")
        if db.get(CaseItem, (case.id, iid)):
            continue
        db.add(CaseItem(case_id=case.id, item_id=iid, added_by=user.id, reason=reason))
        if item.report_id and (r := db.get(Report, item.report_id)) and r.status in {"Submitted", "Under Review"}:
            r.status = "Linked to Case"
        # snapshot the item as evidence at link time (FR-EVD-01)
        content = f"{item.text}\n{item.ocr_text}".strip()
        db.add(Evidence(case_id=case.id, item_id=iid, type="text", content=content,
                        sha256=sha256_bytes(content.encode()), captured_by=user.id))
        for m in item.media:
            db.add(Evidence(case_id=case.id, item_id=iid, type="screenshot", storage_key=m.storage_key,
                            filename=m.filename, sha256=m.sha256, captured_by=user.id))
        n += 1
    return n


@router.post("/cases", status_code=201)
def create_case(body: CaseIn, db: Session = Depends(get_db), user=Depends(inv)):
    c = Case(code=f"CASE-{utcnow():%y%m}-{secrets.token_hex(2).upper()}", title=body.title,
             priority=body.priority, summary=body.summary, assignee_id=user.id)
    db.add(c)
    db.flush()
    _link_items(db, c, body.item_ids, user, "case created")
    db.flush()
    for ev in db.scalars(select(Evidence).where(Evidence.case_id == c.id)).all():
        db.add(CustodyLog(evidence_id=ev.id, user_id=user.id, action="capture"))
    if body.item_ids:
        cats = [db.get(Item, i).category for i in body.item_ids]
        c.category = next((x for x in cats if x), None)
    audit(db, user, "create_case", "case", c.id, after=snapshot(c, CASE_FIELDS) | {"items": body.item_ids})
    db.commit()
    return ser.case(c)


@router.get("/cases")
def list_cases(status: str | None = None, db: Session = Depends(get_db), _=Depends(inv)):
    q = select(Case).order_by(Case.created_at.desc())
    if status:
        q = q.where(Case.status == status)
    return [ser.case(c) for c in db.scalars(q).all()]


@router.get("/cases/{case_id}")
def case_detail(case_id: int, db: Session = Depends(get_db), _=Depends(inv)):
    c = _get_case(db, case_id)
    items = db.scalars(select(Item).join(CaseItem, CaseItem.item_id == Item.id).where(CaseItem.case_id == case_id)
                       .order_by(Item.posted_at, Item.collected_at)).all()
    ents = db.execute(select(Entity.type, Entity.value, Entity.id).join(ItemEntity)
                      .where(ItemEntity.item_id.in_([i.id for i in items])).distinct()).all()
    ev = db.scalars(select(Evidence).where(Evidence.case_id == case_id).order_by(Evidence.id)).all()
    watch = db.scalars(select(Watchlist).where(Watchlist.case_id == case_id)).all()
    timeline = sorted(({"at": i.posted_at or i.collected_at, "item_id": i.id, "platform": i.platform,
                        "risk_level": i.risk_level} for i in items), key=lambda x: x["at"])
    return ser.case(c) | {
        "items": [ser.item(i) for i in items],
        "entities": [{"type": t, "value": v, "id": i} for t, v, i in ents],
        "evidence": [ser.evidence(e) for e in ev],
        "watchlist": [{"id": w.id, "type": w.type, "value": w.value, "ends_at": w.ends_at, "active": w.active}
                      for w in watch],
        "timeline": timeline,
    }


@router.patch("/cases/{case_id}")
def update_case(case_id: int, body: CasePatch, db: Session = Depends(get_db), user=Depends(inv)):
    c = _get_case(db, case_id)
    before = snapshot(c, CASE_FIELDS)
    data = body.model_dump(exclude_none=True)
    note = data.pop("note", None)
    for k, v in data.items():
        setattr(c, k, v)
    if note:
        c.notes = [*c.notes, {"by": user.id, "at": utcnow().isoformat(), "text": note}]
    if body.status and body.status.startswith("Closed"):
        c.closed_at = utcnow()
        for w in db.scalars(select(Watchlist).where(Watchlist.case_id == c.id)).all():
            w.active = False  # FR-MON-03
        if body.status == "Closed - Confirmed":
            # entities in a confirmed case get full reputation for future scoring
            for ent in db.scalars(select(Entity).join(ItemEntity).join(CaseItem, CaseItem.item_id == ItemEntity.item_id)
                                  .where(CaseItem.case_id == c.id)).all():
                if ent.type in {"phone", "upi", "domain", "email", "handle", "company"}:
                    ent.reputation = 1.0
    audit(db, user, "update_case", "case", c.id, before=before, after=snapshot(c, CASE_FIELDS) | {"note": note})
    db.commit()
    return ser.case(c)


@router.post("/cases/{case_id}/items")
def add_items(case_id: int, body: CaseItemsIn, db: Session = Depends(get_db), user=Depends(inv)):
    c = _get_case(db, case_id)
    n = _link_items(db, c, body.item_ids, user, body.reason)
    db.flush()
    for ev in db.scalars(select(Evidence).where(Evidence.case_id == c.id, Evidence.item_id.in_(body.item_ids))).all():
        db.add(CustodyLog(evidence_id=ev.id, user_id=user.id, action="capture"))
    audit(db, user, "link_items", "case", c.id, after={"items": body.item_ids})
    db.commit()
    return {"linked": n}


@router.post("/cases/{case_id}/evidence", status_code=201)
async def add_evidence(case_id: int, file: UploadFile | None = File(None), note: str = Form(""),
                       item_id: int | None = Form(None), db: Session = Depends(get_db), user=Depends(inv)):
    c = _get_case(db, case_id)
    if file is None and not note.strip():
        raise HTTPException(422, "Upload a file or provide text evidence")
    if file is not None:
        data = await file.read()
        if len(data) > get_settings().max_file_mb * 1024 * 1024:
            raise HTTPException(413, "File too large")
        key = get_storage().put(data, file.filename or "evidence")
        ev = Evidence(case_id=c.id, item_id=item_id, type="file", storage_key=key, filename=file.filename,
                      content=note or None, sha256=sha256_bytes(data), captured_by=user.id)
    else:
        ev = Evidence(case_id=c.id, item_id=item_id, type="text", content=note, sha256=sha256_bytes(note.encode()),
                      captured_by=user.id)
    db.add(ev)
    db.flush()
    db.add(CustodyLog(evidence_id=ev.id, user_id=user.id, action="capture"))
    audit(db, user, "add_evidence", "evidence", ev.id, after={"case_id": c.id, "sha256": ev.sha256})
    for a in alert_svc.for_new_evidence(db, c.id, ev.filename or "text note"):
        alert_svc.dispatch(db, a)
    db.commit()
    return ser.evidence(ev)


@router.get("/evidence")
def list_evidence(case_id: int | None = None, limit: int = 200, db: Session = Depends(get_db), _=Depends(inv)):
    """Evidence vault: every preserved item, newest first."""
    q = select(Evidence, Case.code, Case.title).join(Case, Case.id == Evidence.case_id).order_by(Evidence.id.desc())
    if case_id:
        q = q.where(Evidence.case_id == case_id)
    return [ser.evidence(e) | {"case_code": code, "case_title": title} for e, code, title in db.execute(q.limit(min(limit, 1000)))]


@router.get("/evidence/{evidence_id}/verify")
def verify_evidence(evidence_id: int, db: Session = Depends(get_db), user=Depends(inv)):
    """Recompute the SHA-256 and compare with the hash recorded at capture (FR-EVD-02)."""
    ev = db.get(Evidence, evidence_id)
    if not ev:
        raise HTTPException(404, "Evidence not found")
    try:
        ok = verify(ev.storage_key, ev.sha256) if ev.storage_key else sha256_bytes((ev.content or "").encode()) == ev.sha256
    except StorageError as exc:
        ok, detail = False, str(exc)
    else:
        detail = "hash matches" if ok else "HASH MISMATCH"
    db.add(CustodyLog(evidence_id=ev.id, user_id=user.id, action="verify"))
    db.commit()
    return {"evidence_id": ev.id, "sha256": ev.sha256, "intact": ok, "detail": detail}


@router.get("/evidence/{evidence_id}/download")
def download_evidence(evidence_id: int, db: Session = Depends(get_db), user=Depends(inv)):
    ev = db.get(Evidence, evidence_id)
    if not ev or not ev.storage_key:
        raise HTTPException(404, "No file for this evidence")
    data = get_storage().get(ev.storage_key)
    if sha256_bytes(data) != ev.sha256:
        raise HTTPException(409, "Evidence integrity check failed")
    db.add(CustodyLog(evidence_id=ev.id, user_id=user.id, action="export"))
    db.commit()
    return Response(data, media_type="application/octet-stream",
                    headers={"Content-Disposition": f'attachment; filename="{ev.filename or ev.id}"',
                             "X-Evidence-SHA256": ev.sha256})


@router.get("/evidence/{evidence_id}/custody")
def custody(evidence_id: int, db: Session = Depends(get_db), _=Depends(inv)):
    rows = db.scalars(select(CustodyLog).where(CustodyLog.evidence_id == evidence_id).order_by(CustodyLog.at)).all()
    return [{"user_id": r.user_id, "action": r.action, "at": r.at} for r in rows]


# ---------------------------------------------------------------- watchlists
@router.post("/watchlists", status_code=201)
def add_watch(body: WatchIn, db: Session = Depends(get_db), user=Depends(inv)):
    if body.case_id:
        _get_case(db, body.case_id)
    from app.services.entities import extract

    value = body.value.strip().lower()
    if body.type not in {"keyword", "company"}:
        ents = [e for e in extract(body.value) if e["type"] == body.type]
        if ents:
            value = ents[0]["normalized"]  # store normalized so matches line up with the pipeline
    w = Watchlist(case_id=body.case_id, type=body.type, value=value, ends_at=body.ends_at)
    db.add(w)
    db.flush()
    audit(db, user, "add_watch", "watchlist", w.id, after={"type": w.type, "value": w.value, "case_id": w.case_id})
    db.commit()
    return {"id": w.id, "type": w.type, "value": w.value, "case_id": w.case_id, "ends_at": w.ends_at}


@router.post("/cases/{case_id}/watch-entities")
def watch_case_entities(case_id: int, days: int = 30, db: Session = Depends(get_db), user=Depends(inv)):
    """Add every linkable entity of a case to the watchlist (FR-MON-01)."""
    from datetime import timedelta

    c = _get_case(db, case_id)
    ends = utcnow() + timedelta(days=days)
    ents = db.scalars(select(Entity).join(ItemEntity).join(CaseItem, CaseItem.item_id == ItemEntity.item_id)
                      .where(CaseItem.case_id == c.id,
                             Entity.type.in_(["phone", "upi", "domain", "email", "handle", "company"]))).unique().all()
    added = 0
    for e in ents:
        exists = db.scalar(select(Watchlist).where(Watchlist.case_id == c.id, Watchlist.type == e.type,
                                                   Watchlist.value == e.normalized_value, Watchlist.active.is_(True)))
        if not exists:
            db.add(Watchlist(case_id=c.id, type=e.type, value=e.normalized_value, ends_at=ends))
            added += 1
    audit(db, user, "watch_case_entities", "case", c.id, after={"added": added, "days": days})
    db.commit()
    return {"added": added, "ends_at": ends}


class WatchPatch(BaseModel):
    active: bool


@router.patch("/watchlists/{watch_id}")
def patch_watch(watch_id: int, body: WatchPatch, db: Session = Depends(get_db), user=Depends(inv)):
    w = db.get(Watchlist, watch_id)
    if not w:
        raise HTTPException(404, "Watchlist entry not found")
    before = {"active": w.active}
    w.active = body.active
    audit(db, user, "update_watch", "watchlist", w.id, before=before, after={"active": w.active})
    db.commit()
    return {"id": w.id, "active": w.active}


@router.get("/watchlists")
def list_watch(db: Session = Depends(get_db), _=Depends(inv)):
    return [{"id": w.id, "case_id": w.case_id, "type": w.type, "value": w.value, "ends_at": w.ends_at,
             "active": w.active} for w in db.scalars(select(Watchlist).order_by(Watchlist.id.desc())).all()]
