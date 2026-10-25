"""Turning a user report or a collected post into a stored, analysed Item."""

import secrets
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.orm import Session

from app.models import EngagementSnapshot, Item, Media, Report, Source
from app.services import ocr, pipeline
from app.services.normalize import content_hash, normalize
from app.services.storage import get_storage, sha256_bytes


@dataclass
class UploadedFile:
    filename: str
    content_type: str
    data: bytes


def new_reference(prefix: str = "FSAP") -> str:
    return f"{prefix}-{secrets.token_hex(4).upper()}"


def store_media(item: Item, files: list[UploadedFile]) -> list[str]:
    """Persist files write-once, OCR images, return OCR texts."""
    texts = []
    storage = get_storage()
    for f in files:
        key = storage.put(f.data, f.filename)
        text = ocr.image_text(f.data) if f.content_type in ocr.SUPPORTED else ""
        item.media.append(Media(storage_key=key, filename=f.filename[:255], mime_type=f.content_type,
                                size_bytes=len(f.data), sha256=sha256_bytes(f.data),
                                phash=ocr.average_hash(f.data) if f.content_type in ocr.SUPPORTED else None,
                                ocr_text=text))
        if text:
            texts.append(text)
    return texts


def report_text(report: Report, message: str, urls: list[str], phones: list[str]) -> str:
    parts = [message or "", report.description or ""]
    if report.company_name:
        parts.append(f"Company: {report.company_name}")
    if report.account_handle:
        parts.append(f"Account: {report.account_handle}")
    parts += urls + phones
    return "\n".join(p for p in parts if p).strip()


def create_report_item(db: Session, report: Report, message: str, urls: list[str], phones: list[str],
                       files: list[UploadedFile]) -> Item:
    item = Item(origin="report", platform=report.platform, text=report_text(report, message, urls, phones),
                url=urls[0] if urls else None, author_handle=report.account_handle, content_hash="")
    item.report_id = report.id
    db.add(item)
    item.ocr_text = "\n".join(store_media(item, files))
    item.normalized_text = normalize(item.text + "\n" + item.ocr_text)
    item.content_hash = content_hash(item.normalized_text)
    db.flush()
    return item


@dataclass
class CollectedPost:
    """What every connector returns (common connector interface, SRS 3.5)."""

    external_id: str
    text: str
    url: str | None = None
    author_handle: str | None = None
    posted_at: datetime | None = None
    media: list[UploadedFile] | None = None
    engagement: dict | None = None  # likes, comments, replies, views, forwards


def ingest_post(db: Session, source: Source, post: CollectedPost) -> tuple[Item | None, list[int]]:
    """Store + analyse one collected post. Returns (item, alert_ids); item is None if already stored."""
    exists = db.query(Item.id).filter(Item.source_id == source.id, Item.external_id == post.external_id).first()
    if exists:
        if post.engagement:
            db.add(EngagementSnapshot(item_id=exists[0], **post.engagement))
        return None, []
    item = Item(origin="monitor", source_id=source.id, platform=source.type.split("_")[0], external_id=post.external_id,
                text=post.text or "", url=post.url, author_handle=post.author_handle, posted_at=post.posted_at,
                content_hash="")
    db.add(item)
    if post.media:
        item.ocr_text = "\n".join(store_media(item, post.media))
    db.flush()
    if post.engagement:
        db.add(EngagementSnapshot(item_id=item.id, **post.engagement))
    result = pipeline.process_item(db, item)
    source.items_collected = (source.items_collected or 0) + 1
    return item, result.alert_ids
