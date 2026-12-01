"""Check synthetic bank phishing recall and optionally count legitimate notices flagged."""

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
HARD_NEGATIVES_FIXTURE = FIXTURE.with_name("ph_hard_negatives.csv")
HARD_NEGATIVES_SHA256 = "6568bca9c2e076f8834ecee4cde1316b9302c19e68b3ff4f85b7032feefede9a"
HARD_NEGATIVE_CATEGORIES = ("otp", "government")
THRESHOLD = 0.50
INCUMBENT_FALSE_NEGATIVES = 0


def _read_verified_fixture(path: Path, expected_sha256: str, description: str) -> list[dict[str, str]]:
    fixture_bytes = path.read_bytes()
    if hashlib.sha256(fixture_bytes).hexdigest() != expected_sha256:
        raise ValueError(f"{description} differs from the recorded baseline.")
    return list(csv.DictReader(io.StringIO(fixture_bytes.decode("utf-8"), newline="")))


def check_regression(model: Path, *, include_hard_negatives: bool = False) -> dict[str, object]:
    holdout = _read_verified_fixture(FIXTURE, FIXTURE_SHA256, "Synthetic holdout")
    messages = [row["message"] for row in holdout if row["label"] == "spam" and row["category"] == "bank_phishing"]
    hard_negatives = (
        _read_verified_fixture(HARD_NEGATIVES_FIXTURE, HARD_NEGATIVES_SHA256, "Synthetic hard negatives")
        if include_hard_negatives
        else None
    )
    if not os.environ.get("SMSD_MODEL_SHA256", "").strip():
        raise ValueError("A trusted local model artifact pin is required.")
    bundle = load_model(model, identify_artifact=True)
    if bundle.threshold != THRESHOLD:
        raise ValueError("Model decision threshold differs from the recorded baseline.")
    scores = spam_probabilities(bundle, messages)
    false_negatives = sum(score < THRESHOLD for score in scores)
    report: dict[str, object] = {
        "report_kind": "synthetic_bank_phishing_regression",
        "status": "regression" if false_negatives > INCUMBENT_FALSE_NEGATIVES else "baseline_matched",
        "fixture_sha256": FIXTURE_SHA256,
        "model_sha256": bundle.artifact_sha256,
        "threshold": THRESHOLD,
        "support": len(messages),
        "incumbent_false_negatives": INCUMBENT_FALSE_NEGATIVES,
        "candidate_false_negatives": false_negatives,
    }
    if hard_negatives is not None:
        by_category = {}
        for category in HARD_NEGATIVE_CATEGORIES:
            negatives = [
                row["message"] for row in hard_negatives if row["label"] == "ham" and row["category"] == category
            ]
            scores = spam_probabilities(bundle, negatives)
            by_category[category] = {
                "support": len(negatives),
                "false_positives": sum(score >= THRESHOLD for score in scores),
            }
        report["hard_negatives"] = {"fixture_sha256": HARD_NEGATIVES_SHA256, "by_category": by_category}
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", type=Path, required=True, help="Trusted local bundle pinned by SMSD_MODEL_SHA256.")
    parser.add_argument(
        "--include-hard-negatives",
        action="store_true",
        help="Also count false positives on the pinned synthetic OTP and government notices.",
    )
    args = parser.parse_args(argv)
    try:
        report = check_regression(args.model, include_hard_negatives=args.include_hard_negatives)
    except (OSError, ValueError, ModelArtifactError):
        print(json.dumps({"status": "synthetic_regression_check_refused"}), file=sys.stderr)
        return 2
    print(json.dumps(report, sort_keys=True))
    return int(report["status"] == "regression")


if __name__ == "__main__":
    raise SystemExit(main())
