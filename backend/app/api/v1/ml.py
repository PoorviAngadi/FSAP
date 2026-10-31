"""ML status and training from investigator labels (SRS 4.7, 10.8, 10.9)."""

from collections import Counter

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import require
from app.db import get_db
from app.ml import training
from app.models import Item, MLModel
from app.models.core import utcnow
from app.services.audit import audit

router = APIRouter(prefix="/ml", tags=["ml"])


def label_for(item: Item) -> str | None:
    if item.label == "not_scam":
        return "legitimate"
    if item.label == "scam":
        return {"investment": "scam_investment", "job": "scam_job"}.get(item.category or "", "scam_other")
    return None  # "unsure" and unlabelled items are not used


def _dataset(db: Session) -> tuple[list[str], list[str]]:
    texts, labels = [], []
    for item in db.scalars(select(Item).where(Item.label.in_(["scam", "not_scam"]), Item.duplicate_of_id.is_(None))).all():
        text = "\n".join(t for t in (item.text, item.ocr_text) if t).strip()
        lab = label_for(item)
        if text and lab:
            texts.append(text)
            labels.append(lab)
    return texts, labels


@router.get("/status")
def status(db: Session = Depends(get_db), _=Depends(require("investigator", "ml_admin"))):
    _, labels = _dataset(db)
    counts = Counter(labels)
    history = db.scalars(select(MLModel).order_by(MLModel.trained_at.desc()).limit(10)).all()
    return {
        "model": training.current_model_meta(),
        "labelled": dict(counts),
        "labelled_total": sum(counts.values()),
        "requirements": {"min_total": training.MIN_TOTAL, "min_per_class": training.MIN_PER_CLASS},
        "history": [{"version": m.version, "trained_at": m.trained_at, "metrics": {k: v for k, v in m.metrics.items()
                                                                                    if k != "per_class"},
                     "dataset_version": m.dataset_version, "status": m.status} for m in history],
    }


class TrainIn(BaseModel):
    version: str | None = Field(default=None, max_length=50)


@router.post("/train")
def train(body: TrainIn, db: Session = Depends(get_db), user=Depends(require("ml_admin"))):
    texts, labels = _dataset(db)
    version = body.version or f"v{utcnow():%Y%m%d-%H%M}"
    try:
        meta = training.train_model(texts, labels, version, f"investigator labels ({len(texts)} items)")
    except training.TrainingError as exc:
        raise HTTPException(422, str(exc)) from exc
    for old in db.scalars(select(MLModel).where(MLModel.status == "deployed")).all():
        old.status = "retired"
    db.add(MLModel(name=meta["name"], version=version, algorithm=meta["algorithm"], dataset_version=meta["dataset"],
                   metrics={k: v for k, v in meta["metrics"].items() if k != "per_class"}, status="deployed",
                   artifact_path="app/ml/artifacts/model.joblib"))
    audit(db, user, "train_model", "ml_model", version, after={"accuracy": meta["metrics"]["accuracy"],
                                                               "macro_f1": meta["metrics"]["macro_f1"]})
    db.commit()
    return meta
