"""Investigator review queue and item detail (SRS 4.5, 4.8, UI-09)."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.api import serialize as ser
from app.api.schemas import LabelIn
from app.core.security import require
from app.db import get_db
from app.models import CaseItem, Detection, EngagementSnapshot, Entity, Item, ItemEntity, SimilarLink
from app.services.audit import audit

router = APIRouter(prefix="/items", tags=["investigation"])
entities_router = APIRouter(prefix="/entities", tags=["investigation"])
staff = require("investigator", "ml_admin")


@router.get("")
def list_items(level: str | None = None, review_status: str | None = None, source_id: int | None = None,
               origin: str | None = None, category: str | None = None, q: str | None = None,
               limit: int = 50, offset: int = 0, db: Session = Depends(get_db), _=Depends(staff)):
    query = select(Item)
    if level:
        query = query.where(Item.risk_level.in_(level.split(",")))
    if review_status:
        query = query.where(Item.review_status == review_status)
    if source_id:
        query = query.where(Item.source_id == source_id)
    if origin:
        query = query.where(Item.origin == origin)
    if category:
        query = query.where(Item.category == category)
    if q:
        query = query.where(or_(Item.normalized_text.like(f"%{q.lower()}%"), Item.url.like(f"%{q}%")))
    rows = db.scalars(query.order_by(Item.risk_score.desc(), Item.id.desc()).limit(min(limit, 200)).offset(offset)).all()
    return [ser.item(i) for i in rows]


@router.get("/{item_id}")
def item_detail(item_id: int, db: Session = Depends(get_db), _=Depends(staff)):
    i = db.get(Item, item_id)
    if not i:
        raise HTTPException(404, "Item not found")
    ents = db.scalars(select(Entity).join(ItemEntity).where(ItemEntity.item_id == item_id)).all()
    dets = db.scalars(select(Detection).where(Detection.item_id == item_id)).all()
    sims = db.scalars(select(SimilarLink).where(SimilarLink.item_id == item_id)).all()
    eng = db.scalars(select(EngagementSnapshot).where(EngagementSnapshot.item_id == item_id)
                     .order_by(EngagementSnapshot.captured_at)).all()
    cases = db.scalars(select(CaseItem.case_id).where(CaseItem.item_id == item_id)).all()
    return ser.item(i) | {
        "entities": [{"id": e.id, "type": e.type, "value": e.value, "occurrences": e.occurrence_count} for e in ents],
        "detections": [{"signal": d.signal_type, "rule_id": d.rule_id, "model_version": d.model_version,
                        "score": d.score, "details": d.details} for d in dets],
        "similar": [{"item_id": s.related_item_id, "method": s.method, "score": s.score} for s in sims],
        "engagement": [{k: getattr(e, k) for k in ("likes", "comments", "replies", "views", "forwards", "captured_at")}
                       for e in eng],
        "media": [{"id": m.id, "filename": m.filename, "sha256": m.sha256, "ocr_text": m.ocr_text} for m in i.media],
        "case_ids": cases,
    }


@router.post("/{item_id}/label")
def label_item(item_id: int, body: LabelIn, db: Session = Depends(get_db), user=Depends(staff)):
    """Investigator label, stored for model retraining (FR-ML-07)."""
    i = db.get(Item, item_id)
    if not i:
        raise HTTPException(404, "Item not found")
    before = {"label": i.label, "review_status": i.review_status}
    i.label, i.review_status = body.label, "reviewed"
    audit(db, user, "label_item", "item", item_id, before=before, after={"label": i.label})
    db.commit()
    return ser.item(i)


@entities_router.get("")
def entity_search(q: str, db: Session = Depends(get_db), _=Depends(staff)):
    rows = db.scalars(select(Entity).where(or_(Entity.normalized_value.like(f"%{q.lower()}%"),
                                               Entity.value.like(f"%{q}%")))
                      .order_by(Entity.occurrence_count.desc()).limit(50)).all()
    return [{"id": e.id, "type": e.type, "value": e.value, "occurrences": e.occurrence_count,
             "first_seen": e.first_seen, "last_seen": e.last_seen} for e in rows]
