"""Shared processing pipeline for both workflows (SRS 8.2, 8.3, FR-COL-06).

normalize → dedupe → entities → rules → ML → similarity → entity reputation
→ risk score + explanation → review queue → case suggestion / watchlist → alerts
"""

import logging
import re
from dataclasses import dataclass, field

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.ml.classifier import get_classifier
from app.models import (
    AppSetting,
    Case,
    CaseItem,
    Detection,
    Entity,
    Item,
    ItemEntity,
    Rule,
    SimilarLink,
    Watchlist,
)
from app.models.core import utcnow
from app.services import alerts as alert_svc
from app.services import entities as ent_svc
from app.services import normalize as norm
from app.services import risk as risk_svc
from app.services.rules_engine import RuleSpec, evaluate, rule_score, top_category

log = logging.getLogger(__name__)

LINKABLE = {"phone", "upi", "domain", "email", "handle", "company"}
COMMON_DOMAINS = {
    "google.com", "youtube.com", "youtu.be", "instagram.com", "facebook.com", "fb.com", "t.me", "telegram.me",
    "wa.me", "whatsapp.com", "twitter.com", "x.com", "linkedin.com", "gov.in", "nic.in", "amazon.in", "flipkart.com",
}
SIMHASH_MAX_DISTANCE = 10
SIMILAR_LOOKBACK = 5000
CLOSED_CONFIRMED = "Closed - Confirmed"
# Awareness posts quote scam phrases ("never trust guaranteed returns"). Halve rule evidence for them;
# the ML model learns this distinction properly once trained on labelled data.
WARNING_CONTEXT = re.compile(
    r"\b(beware|be aware|be careful|warns?|warning|alert:|fraud alert|never (trust|pay|share)|do not (trust|pay|share)|"
    r"don't (trust|pay|share)|report (it|such|fraud)|awareness|stay safe|cyber ?crime cell)\b", re.I)
OPEN_STATES = {"Open", "Investigating", "Escalated"}


@dataclass
class AnalysisResult:
    risk_score: float
    risk_level: str
    category: str | None
    explanation: list[str]
    components: dict
    entities: list[dict] = field(default_factory=list)
    rule_matches: list[dict] = field(default_factory=list)
    ml: dict | None = None
    similar: list[dict] = field(default_factory=list)
    suggested_case_id: int | None = None
    insufficient_information: bool = False
    alert_ids: list[int] = field(default_factory=list)


def _setting(db: Session, key: str, default: dict) -> dict:
    row = db.get(AppSetting, key)
    return {**default, **(row.value if row else {})}


def load_rules(db: Session) -> list[RuleSpec]:
    rows = db.scalars(select(Rule).where(Rule.active.is_(True))).all()
    return [RuleSpec(r.id, r.name, r.type, r.pattern, r.category, r.weight, r.explanation, r.scope or []) for r in rows]


def _linkable(e: dict) -> bool:
    if e["type"] not in LINKABLE:
        return False
    if e["type"] == "domain":
        return not any(e["normalized"] == d or e["normalized"].endswith("." + d) for d in COMMON_DOMAINS)
    return True


def analyze_text(db: Session, raw_text: str, source_id: int | None = None, exclude_item_id: int | None = None,
                 simhash_value: int | None = None) -> AnalysisResult:
    """Pure analysis — reads the database, writes nothing. Used by /analyze and the pipeline."""
    normalized = norm.normalize(raw_text)
    deob = norm.deobfuscate(normalized)
    ents = ent_svc.extract(raw_text)
    # Match on both views: deobfuscated catches "g u a r a n t e e d", plain keeps tokens like "trc20".
    match_text = normalized if deob == normalized else f"{normalized}\n{deob}"
    matches = evaluate(load_rules(db), match_text, raw_text, ents, source_id)
    r_score = rule_score(matches)
    warning_context = bool(matches) and WARNING_CONTEXT.search(normalized) is not None
    if warning_context:
        r_score *= 0.5

    ml_out, m_score = None, None
    clf = get_classifier()
    if clf and normalized:
        label, prob, version = clf.predict(normalized)
        ml_out, m_score = {"label": label, "scam_probability": round(prob, 3), "model_version": version}, prob

    # ---- similarity (simhash against recent items)
    sh = simhash_value if simhash_value is not None else (norm.simhash(normalized) if normalized else None)
    similar, s_score = [], 0.0
    if sh is not None and len(normalized.split()) >= 6:
        q = select(Item.id, Item.simhash, Item.risk_level, Item.label).where(Item.simhash.is_not(None))
        if exclude_item_id:
            q = q.where(Item.id != exclude_item_id)
        for iid, other, lvl, label in db.execute(q.order_by(Item.id.desc()).limit(SIMILAR_LOOKBACK)):
            d = norm.hamming(sh, other)
            if d <= SIMHASH_MAX_DISTANCE:
                sim = 1 - d / 64
                in_case = db.scalar(select(func.count()).select_from(CaseItem).where(CaseItem.item_id == iid)) > 0
                flagged = lvl in {"High", "Critical"} or label == "scam" or in_case
                weight = sim if flagged else sim * 0.5
                similar.append({"item_id": iid, "similarity": round(sim, 3), "risk_level": lvl, "in_case": in_case})
                s_score = max(s_score, weight)
        similar.sort(key=lambda x: -x["similarity"])
        similar = similar[:10]

    # ---- entity reputation + case suggestion
    e_score, suggested_case, entity_notes = 0.0, None, []
    for e in ents:
        if not _linkable(e):
            continue
        row = db.scalar(select(Entity).where(Entity.type == e["type"], Entity.normalized_value == e["normalized"]))
        if not row:
            continue
        prior = db.execute(
            select(Item.id, Item.risk_level).join(ItemEntity, ItemEntity.item_id == Item.id)
            .where(ItemEntity.entity_id == row.id, Item.id != (exclude_item_id or -1))
        ).all()
        flagged_prior = sum(1 for _, lvl in prior if lvl in {"Medium", "High", "Critical"})
        rep = max(row.reputation, min(0.8, flagged_prior / 3))
        if rep > 0:
            entity_notes.append(f"{e['type']} {e['value']} seen in {len(prior)} earlier item(s)")
        e_score = max(e_score, rep)
        if suggested_case is None and prior:
            suggested_case = db.scalar(
                select(Case.id).join(CaseItem, CaseItem.case_id == Case.id)
                .where(CaseItem.item_id.in_([p[0] for p in prior]), Case.status.in_(OPEN_STATES | {CLOSED_CONFIRMED}))
                .limit(1)
            )

    weights = _setting(db, "risk_weights", risk_svc.DEFAULT_WEIGHTS)
    bands = _setting(db, "risk_bands", risk_svc.DEFAULT_BANDS)
    risk = risk_svc.combine(r_score, m_score, s_score, e_score, weights, bands)

    explanation = [m.explanation for m in sorted(matches, key=lambda m: -m.weight)]
    if warning_context:
        explanation.append("Text reads like a warning or awareness message, so indicators were down-weighted")
    if ml_out and ml_out["label"] != "legitimate" and ml_out["scam_probability"] >= 0.5:
        explanation.append(f"ML model rates it {ml_out['scam_probability']:.0%} likely scam ({ml_out['label']})")
    if similar and s_score >= 0.5:
        explanation.append(f"Very similar to {len(similar)} earlier item(s)")
    explanation += entity_notes

    category = top_category(matches)
    if not category and ml_out and ml_out["label"].startswith("scam_"):
        category = ml_out["label"].removeprefix("scam_")

    return AnalysisResult(
        risk_score=risk.score, risk_level=risk.level, category=category, explanation=explanation,
        components=risk.components, entities=ents,
        rule_matches=[{"rule_id": m.rule_id, "name": m.name, "category": m.category, "weight": m.weight,
                       "evidence": m.evidence} for m in matches],
        ml=ml_out, similar=similar, suggested_case_id=suggested_case,
        insufficient_information=len(normalized.split()) < 4 and not ents,
    )


def _upsert_entities(db: Session, item: Item, ents: list[dict]) -> list[Entity]:
    rows = []
    for e in ents:
        row = db.scalar(select(Entity).where(Entity.type == e["type"], Entity.normalized_value == e["normalized"]))
        if not row:
            row = Entity(type=e["type"], value=e["value"][:500], normalized_value=e["normalized"][:500])
            db.add(row)
            db.flush()
        row.occurrence_count = (row.occurrence_count or 0) + 1
        row.last_seen = utcnow()
        db.add(ItemEntity(item_id=item.id, entity_id=row.id))
        rows.append(row)
    return rows


def _watchlist_cases(db: Session, item: Item, ents: list[dict]) -> list[int]:
    now = utcnow()
    active = db.scalars(select(Watchlist).where(Watchlist.active.is_(True))).all()
    hits = set()
    text = item.normalized_text
    for w in active:
        ends = w.ends_at
        if ends is not None and ends.tzinfo is None:
            ends = ends.replace(tzinfo=now.tzinfo)
        if ends and ends < now:
            w.active = False
            continue
        val = w.value.lower()
        if w.type == "keyword":
            hit = val in text
        else:
            hit = any(e["type"] == w.type and e["normalized"] == val for e in ents)
        if hit and w.case_id:
            hits.add(w.case_id)
    for cid in hits:
        if not db.get(CaseItem, (cid, item.id)):
            db.add(CaseItem(case_id=cid, item_id=item.id, reason="watchlist match"))
    return sorted(hits)


def process_item(db: Session, item: Item) -> AnalysisResult:
    """Run the full pipeline on a stored item and persist every result. Caller commits."""
    full_text = "\n".join(t for t in [item.text, item.ocr_text] if t)
    item.normalized_text = norm.normalize(full_text)
    item.content_hash = norm.content_hash(item.normalized_text)
    item.simhash = norm.simhash(item.normalized_text) if item.normalized_text else None

    dup = db.scalar(select(Item.id).where(Item.content_hash == item.content_hash, Item.id != item.id)
                    .order_by(Item.id).limit(1))
    if dup and item.normalized_text:
        item.duplicate_of_id = dup

    result = analyze_text(db, full_text, item.source_id, exclude_item_id=item.id, simhash_value=item.simhash)
    _upsert_entities(db, item, result.entities)

    for m in result.rule_matches:
        db.add(Detection(item_id=item.id, rule_id=m["rule_id"], signal_type="rule", score=m["weight"],
                         details={"name": m["name"], "evidence": m["evidence"]}))
    if result.ml:
        db.add(Detection(item_id=item.id, model_version=result.ml["model_version"], signal_type="ml",
                         score=result.ml["scam_probability"], details=result.ml))
    for s in result.similar:
        db.add(SimilarLink(item_id=item.id, related_item_id=s["item_id"], method="simhash", score=s["similarity"]))

    item.risk_score, item.risk_level = result.risk_score, result.risk_level
    item.category, item.explanation = result.category, result.explanation
    item.suggested_case_id = result.suggested_case_id

    thresholds = _setting(db, "thresholds", risk_svc.DEFAULT_THRESHOLDS)
    if item.risk_score >= thresholds["review"] and item.review_status == "none":
        item.review_status = "pending"

    from app.core.observability import ITEMS_ANALYSED

    ITEMS_ANALYSED.labels(item.origin, item.risk_level).inc()
    watched = _watchlist_cases(db, item, result.entities)
    db.flush()
    new_alerts = alert_svc.for_item(db, item, watched)
    result.alert_ids = [a.id for a in new_alerts]
    if get_settings().process_inline:
        for a in new_alerts:
            alert_svc.dispatch(db, a)
    return result


def schedule_alerts(alert_ids: list[int]) -> None:
    """Queue alert delivery after the caller has committed (async mode only)."""
    if get_settings().process_inline or not alert_ids:
        return
    from app.workers.tasks import dispatch_alert

    for aid in alert_ids:
        dispatch_alert.delay(aid)
