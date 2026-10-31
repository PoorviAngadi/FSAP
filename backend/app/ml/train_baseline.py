"""Train the baseline model from a CSV (SRS 10.4, 10.8, 10.9).

Usage (inside backend/):
    python -m app.ml.train_baseline --data ml_data/messages.csv --version v0.1

CSV columns: text,label
Labels: scam_investment, scam_job, scam_other, legitimate
The staff console can also train from investigator labels: ML Evaluation → Train.
"""

import argparse
import csv
import json
from pathlib import Path

from app.ml.training import train_model


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--version", required=True)
    ap.add_argument("--test-size", type=float, default=0.2)
    args = ap.parse_args()
    with open(args.data, newline="", encoding="utf-8") as fh:
        rows = [r for r in csv.DictReader(fh) if r.get("text") and r.get("label")]
    meta = train_model([r["text"] for r in rows], [r["label"].strip() for r in rows], args.version,
                       Path(args.data).name, args.test_size)
    print(json.dumps({"version": meta["version"], "n_train": meta["n_train"], "n_test": meta["n_test"],
                      "accuracy": meta["metrics"]["accuracy"], "macro_f1": meta["metrics"]["macro_f1"]}, indent=2))


if __name__ == "__main__":
    main()
