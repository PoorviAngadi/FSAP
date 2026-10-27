"""ML classifier wrapper (SRS 4.7, 10.4).

Loads the latest trained model from ml/artifacts/model.joblib if present.
predict() returns (label, scam_probability, version) or None when no model is deployed,
in which case risk scoring falls back to rules + similarity.
"""

import json
import logging
from functools import lru_cache
from pathlib import Path

log = logging.getLogger(__name__)
ARTIFACTS = Path(__file__).parent / "artifacts"
LEGIT = "legitimate"


class Classifier:
    def __init__(self, pipeline, meta: dict):
        self.pipeline = pipeline
        self.version = meta.get("version", "unknown")
        self.meta = meta

    def predict(self, text: str) -> tuple[str, float, str]:
        probs = self.pipeline.predict_proba([text])[0]
        classes = list(self.pipeline.classes_)
        best = classes[int(probs.argmax())]
        scam_prob = float(sum(p for c, p in zip(classes, probs, strict=True) if c != LEGIT))
        return best, scam_prob, self.version


@lru_cache
def get_classifier() -> Classifier | None:
    model_path, meta_path = ARTIFACTS / "model.joblib", ARTIFACTS / "model.json"
    if not model_path.exists():
        log.info("No ML model deployed; using rule-based analysis only")
        return None
    import joblib

    meta = json.loads(meta_path.read_text()) if meta_path.exists() else {}
    return Classifier(joblib.load(model_path), meta)
