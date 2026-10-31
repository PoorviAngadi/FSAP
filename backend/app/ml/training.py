"""Model training shared by the CLI (train_baseline.py) and the staff console (POST /api/v1/ml/train).

TF-IDF (word 1–2-grams + character 3–5-grams) + class-balanced Logistic Regression.
Metrics come from a held-out split that the model never saw (SRS 10.8).
"""

import json
from collections import Counter
from datetime import datetime, timezone

from app.ml.classifier import ARTIFACTS, get_classifier
from app.services.normalize import normalize

MIN_TOTAL = 20
MIN_PER_CLASS = 5


class TrainingError(ValueError):
    pass


def check_dataset(labels: list[str]) -> Counter:
    counts = Counter(labels)
    if len(counts) < 2:
        raise TrainingError("Need at least two classes (for example scam and legitimate)")
    if sum(counts.values()) < MIN_TOTAL:
        raise TrainingError(f"Need at least {MIN_TOTAL} labelled messages; have {sum(counts.values())}")
    small = {k: v for k, v in counts.items() if v < MIN_PER_CLASS}
    if small:
        raise TrainingError(f"Each class needs at least {MIN_PER_CLASS} examples; too few: {small}")
    return counts


def train_model(texts: list[str], labels: list[str], version: str, dataset: str, test_size: float = 0.2) -> dict:
    import joblib
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import classification_report, confusion_matrix
    from sklearn.model_selection import train_test_split
    from sklearn.pipeline import FeatureUnion, Pipeline

    counts = check_dataset(labels)
    texts = [normalize(t) for t in texts]
    x_tr, x_te, y_tr, y_te = train_test_split(texts, labels, test_size=test_size, random_state=42, stratify=labels)
    pipe = Pipeline([
        ("features", FeatureUnion([
            ("word", TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True)),
            ("char", TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True)),
        ])),
        ("clf", LogisticRegression(max_iter=2000, class_weight="balanced")),
    ])
    pipe.fit(x_tr, y_tr)
    pred = pipe.predict(x_te)
    classes = sorted(counts)
    report = classification_report(y_te, pred, labels=classes, output_dict=True, zero_division=0)
    cm = confusion_matrix(y_te, pred, labels=classes).tolist()

    ARTIFACTS.mkdir(parents=True, exist_ok=True)
    joblib.dump(pipe, ARTIFACTS / "model.joblib")
    meta = {
        "name": "tfidf_logreg",
        "version": version,
        "algorithm": "TF-IDF (word 1-2 + char 3-5) + Logistic Regression (class-balanced)",
        "dataset": dataset,
        "class_counts": dict(counts),
        "n_train": len(x_tr),
        "n_test": len(x_te),
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "metrics": {
            "accuracy": report["accuracy"],
            "macro_precision": report["macro avg"]["precision"],
            "macro_recall": report["macro avg"]["recall"],
            "macro_f1": report["macro avg"]["f1-score"],
            "per_class": {c: report[c] for c in classes if c in report},
            "confusion_matrix": {"labels": classes, "matrix": cm},
        },
    }
    (ARTIFACTS / "model.json").write_text(json.dumps(meta, indent=2))
    get_classifier.cache_clear()  # the next analysis uses the new model
    return meta


def current_model_meta() -> dict | None:
    path = ARTIFACTS / "model.json"
    if not (ARTIFACTS / "model.joblib").exists() or not path.exists():
        return None
    return json.loads(path.read_text())
