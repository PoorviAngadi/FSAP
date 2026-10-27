"""Public endpoints: verification, reporting, awareness, alerts, resources, search (SRS 4.4, 4.9, 4.15–4.18)."""

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api import serialize as ser
from app.api.schemas import AnalyzeIn
from app.core import ratelimit
from app.core.config import get_settings
from app.core.security import optional_user
from app.db import get_db
from app.models import AwarenessContent, Entity, Item, ItemEntity, LocalAlert, Report, TrustedResource
from app.services import entities as ent_svc
from app.services import pipeline
from app.services.intake import UploadedFile, create_report_item, new_reference

router = APIRouter(tags=["public"])
ALLOWED_UPLOADS = {"image/png", "image/jpeg", "image/jpg", "image/webp", "application/pdf"}


@router.post("/analyze", dependencies=[Depends(ratelimit.limit("analyze", 30, 60))])
def analyze(body: AnalyzeIn, db: Session = Depends(get_db)):
    """Quick verification: analyse text without storing it (FR-VER-01..08, FR-RISK-*)."""
    return ser.analysis(pipeline.analyze_text(db, body.text))


def _split(value: str | None) -> list[str]:
    if not value:
        return []
    return [v.strip() for v in value.replace("\n", ",").split(",") if v.strip()]


@router.post("/reports", status_code=201, dependencies=[Depends(ratelimit.limit("report", 10, 3600))])
async def submit_report(
    message: str = Form(""),
    description: str = Form(""),
    platform: str | None = Form(None),
    scam_type: str | None = Form(None),
    company_name: str | None = Form(None),
    account_handle: str | None = Form(None),
    urls: str | None = Form(None, description="Comma or newline separated"),
    phones: str | None = Form(None, description="Comma or newline separated"),
    approx_date: str | None = Form(None),
    location: str | None = Form(None),
    contact: str | None = Form(None),
    consent: bool = Form(..., description="Reporter accepts the privacy notice (LER-05)"),
    files: list[UploadFile] = File(default=[]),
    db: Session = Depends(get_db),
    user=Depends(optional_user),
):
    s = get_settings()
    if not consent:
        raise HTTPException(422, "Consent to the privacy notice is required")
    url_list, phone_list = _split(urls), _split(phones)
    if not any([message.strip(), description.strip(), url_list, phone_list, company_name, account_handle, files]):
        raise HTTPException(422, "Please provide the message, a link, a phone number or a screenshot")
    for u in url_list:
        if not ent_svc.extract(u) and "." not in u:
            raise HTTPException(422, f"Invalid URL: {u}")
    if len(files) > s.max_files_per_report:
        raise HTTPException(422, f"At most {s.max_files_per_report} files per report")
    uploads = []
    for f in files:
        if f.content_type not in ALLOWED_UPLOADS:
            raise HTTPException(415, f"Unsupported file type {f.content_type}. Use PNG, JPG, WEBP or PDF.")
        data = await f.read()
        if len(data) > s.max_file_mb * 1024 * 1024:
            raise HTTPException(413, f"{f.filename} is larger than {s.max_file_mb} MB")
        uploads.append(UploadedFile(f.filename or "upload", f.content_type, data))

    report = Report(reference_code=new_reference(), reporter_id=getattr(user, "id", None), contact=contact,
                    platform=platform, scam_type=scam_type, company_name=company_name, account_handle=account_handle,
                    approx_date=approx_date, description=description, location=location)
    db.add(report)
    db.flush()
    item = create_report_item(db, report, message, url_list, phone_list, uploads)

    # Analysis runs in the request so the citizen sees the result at once (typically < 1 s, a few s with OCR);
    # alert delivery goes to the worker when PROCESS_INLINE=false.
    result = pipeline.process_item(db, item)
    db.commit()
    pipeline.schedule_alerts(result.alert_ids)
    body = ser.analysis(result)
    dup = item.duplicate_of_id is not None
    return {"reference_code": report.reference_code, "status": report.status, "duplicate_of_earlier_report": dup,
            "result": body}


@router.get("/reports/{reference_code}", dependencies=[Depends(ratelimit.limit("status", 30, 60))])
def report_status(reference_code: str, db: Session = Depends(get_db)):
    r = db.scalar(select(Report).where(Report.reference_code == reference_code.upper()))
    if not r:
        raise HTTPException(404, "Report not found")
    item = db.scalar(select(Item).where(Item.report_id == r.id))
    return {"reference_code": r.reference_code, "status": r.status, "submitted_at": r.submitted_at,
            "risk_level": item.risk_level if item else None, "explanation": item.explanation if item else []}


@router.get("/awareness")
def awareness(category: str | None = None, db: Session = Depends(get_db)):
    q = select(AwarenessContent).where(AwarenessContent.published.is_(True))
    if category:
        q = q.where(AwarenessContent.category == category)
    return [{k: getattr(a, k) for k in ("id", "category", "title", "body", "warning_signs", "safety_tips")}
            for a in db.scalars(q).all()]


@router.get("/local-alerts")
def local_alerts(category: str | None = None, db: Session = Depends(get_db)):
    q = select(LocalAlert).order_by(LocalAlert.published_at.desc()).limit(100)
    if category:
        q = q.where(LocalAlert.category == category)
    return [{k: getattr(a, k) for k in ("id", "category", "location", "title", "description", "verified", "published_at")}
            for a in db.scalars(q).all()]


@router.get("/resources")
def resources(db: Session = Depends(get_db)):
    return [{k: getattr(r, k) for k in ("id", "organization", "category", "description", "link")}
            for r in db.scalars(select(TrustedResource)).all()]


@router.get("/search", dependencies=[Depends(ratelimit.limit("search", 30, 60))])
def public_search(q: str, db: Session = Depends(get_db)):
    """Search by identifier/keyword. Returns counts and awareness, never other people's report text (FR-SEARCH-*)."""
    q = q.strip()
    if len(q) < 3:
        raise HTTPException(422, "Query too short")
    ents = ent_svc.extract(q)
    norm_vals = [e["normalized"] for e in ents] or [q.lower()]
    rows = db.execute(
        select(Entity.type, Entity.value, func.count(ItemEntity.item_id))
        .join(ItemEntity, ItemEntity.entity_id == Entity.id)
        .join(Item, Item.id == ItemEntity.item_id)
        .where(or_(Entity.normalized_value.in_(norm_vals), Entity.normalized_value.like(f"%{q.lower()}%")))
        .where(Item.risk_level.in_(["Medium", "High", "Critical"]))
        .group_by(Entity.type, Entity.value).limit(20)
    ).all()
    aw = db.scalars(select(AwarenessContent).where(or_(AwarenessContent.title.ilike(f"%{q}%"),
                                                       AwarenessContent.category.ilike(f"%{q}%")))).all()
    return {
        "matches": [{"type": t, "value": ser.mask(v), "suspicious_reports": n} for t, v, n in rows],
        "awareness": [{"id": a.id, "title": a.title, "category": a.category} for a in aw],
        "note": "Counts are of reports flagged by the system; they are not verified findings.",
    }
