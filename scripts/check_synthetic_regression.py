"""Compare a trusted local model with the recorded synthetic bank phishing baseline."""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import os
import sys
from pathlib import Path

from src.predict import ModelArtifactError, load_model, spam_probabilities

FIXTURE = Path(__file__).resolve().parents[1] / "data" / "raw" / "ph_holdout.csv"
# docs/benchmarks/v2-1-0-gates-20261128.json, synthetic_holdout
FIXTURE_SHA256 = "ec5ff937c0e2b55e160fa45cb5639b8afd9b1d86c481c230dd3213608a16ac51"
THRESHOLD = 0.50
INCUMBENT_FALSE_NEGATIVES = 0


def check_regression(model: Path) -> dict[str, object]:
    fixture_bytes = FIXTURE.read_bytes()
    if hashlib.sha256(fixture_bytes).hexdigest() != FIXTURE_SHA256:
        raise ValueError("Synthetic holdout differs from the recorded baseline.")
    reader = csv.DictReader(io.StringIO(fixture_bytes.decode("utf-8"), newline=""))
    messages = [row["message"] for row in reader if row["label"] == "spam" and row["category"] == "bank_phishing"]
    if not os.environ.get("SMSD_MODEL_SHA256", "").strip():
        raise ValueError("A trusted local model artifact pin is required.")
    bundle = load_model(model, identify_artifact=True)
    if bundle.threshold != THRESHOLD:
        raise ValueError("Model decision threshold differs from the recorded baseline.")
    scores = spam_probabilities(bundle, messages)
    false_negatives = sum(score < THRESHOLD for score in scores)
    return {
        "report_kind": "synthetic_bank_phishing_regression",
        "status": "regression" if false_negatives > INCUMBENT_FALSE_NEGATIVES else "baseline_matched",
        "fixture_sha256": FIXTURE_SHA256,
        "model_sha256": bundle.artifact_sha256,
        "threshold": THRESHOLD,
        "support": len(messages),
        "incumbent_false_negatives": INCUMBENT_FALSE_NEGATIVES,
        "candidate_false_negatives": false_negatives,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", type=Path, required=True, help="Trusted local bundle pinned by SMSD_MODEL_SHA256.")
    args = parser.parse_args(argv)
    try:
        report = check_regression(args.model)
    except (OSError, ValueError, ModelArtifactError):
        print(json.dumps({"status": "synthetic_regression_check_refused"}), file=sys.stderr)
        return 2
    print(json.dumps(report, sort_keys=True))
    return int(report["status"] == "regression")


if __name__ == "__main__":
    raise SystemExit(main())
