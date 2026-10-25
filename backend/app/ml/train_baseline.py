"""Train the baseline TF-IDF + Logistic Regression model (SRS 10.4, 10.8, 10.9).

Usage (inside backend/):
    python -m app.ml.train_baseline --data ml_data/messages.csv --version v0.1

CSV columns: text,label
Labels: scam_investment, scam_job, scam_other, legitimate
Writes app/ml/artifacts/model.joblib + model.json (version, metrics, dataset).
"""

import argparse
import csv
import json
from datetime import datetime, timezone
from pathlib import Path

from app.ml.classifier import ARTIFACTS
from app.services.normalize import normalize


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--version", required=True)
    ap.add_argument("--test-size", type=float, default=0.2)
    args = ap.parse_args()

    import joblib
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import classification_report, confusion_matrix
    from sklearn.model_selection import train_test_split
    from sklearn.pipeline import FeatureUnion, Pipeline

    with open(args.data, newline="", encoding="utf-8") as fh:
        rows = [r for r in csv.DictReader(fh) if r.get("text") and r.get("label")]
    texts = [normalize(r["text"]) for r in rows]
    labels = [r["label"].strip() for r in rows]

    x_tr, x_te, y_tr, y_te = train_test_split(texts, labels, test_size=args.test_size, random_state=42, stratify=labels)
    pipe = Pipeline([
        ("features", FeatureUnion([
            ("word", TfidfVectorizer(ngram_range=(1, 2), min_df=1, sublinear_tf=True)),
            ("char", TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), min_df=1, sublinear_tf=True)),
        ])),
        ("clf", LogisticRegression(max_iter=2000, class_weight="balanced")),
    ])
    pipe.fit(x_tr, y_tr)
    pred = pipe.predict(x_te)
    report = classification_report(y_te, pred, output_dict=True, zero_division=0)
    classes = sorted(set(labels))
    cm = confusion_matrix(y_te, pred, labels=classes).tolist()

    ARTIFACTS.mkdir(parents=True, exist_ok=True)
    joblib.dump(pipe, ARTIFACTS / "model.joblib")
    meta = {
        "name": "tfidf_logreg",
        "version": args.version,
        "algorithm": "TF-IDF (word 1-2 + char 3-5) + LogisticRegression",
        "dataset": str(Path(args.data).name),
        "n_train": len(x_tr),
        "n_test": len(x_te),
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "metrics": {
            "accuracy": report["accuracy"],
            "macro_f1": report["macro avg"]["f1-score"],
            "per_class": {c: report[c] for c in classes if c in report},
            "confusion_matrix": {"labels": classes, "matrix": cm},
        },
    }
    (ARTIFACTS / "model.json").write_text(json.dumps(meta, indent=2))
    print(json.dumps({"version": args.version, "accuracy": meta["metrics"]["accuracy"],
                      "macro_f1": meta["metrics"]["macro_f1"]}, indent=2))


if __name__ == "__main__":
    main()
