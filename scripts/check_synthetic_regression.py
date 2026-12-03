"""Check synthetic bank phishing recall and optionally count legitimate notices flagged."""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from pathlib import Path

from src.corpus_audit import load_corpus
from src.dataset_schema import DEFAULT_HOLDOUT as FIXTURE
from src.dataset_schema import FROZEN_HOLDOUT_SHA256 as FIXTURE_SHA256
from src.dataset_schema import HARD_NEGATIVES_FIXTURE, HARD_NEGATIVES_SHA256
from src.predict import ModelArtifactError, load_model, spam_probabilities

HARD_NEGATIVE_CATEGORIES = ("otp", "government")
THRESHOLD = 0.50
INCUMBENT_FALSE_NEGATIVES = 0


def check_regression(model: Path, *, include_hard_negatives: bool = False) -> dict[str, object]:
    holdout = load_corpus("synthetic_holdout", [FIXTURE], expected_sha256=FIXTURE_SHA256)
    messages = [
        message
        for message, label, category in zip(holdout.messages, holdout.labels, holdout.categories, strict=True)
        if label == "spam" and category == "bank_phishing"
    ]
    hard_negatives = (
        load_corpus("synthetic_hard_negatives", [HARD_NEGATIVES_FIXTURE], expected_sha256=HARD_NEGATIVES_SHA256)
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
                message
                for message, label, category_code in zip(
                    hard_negatives.messages, hard_negatives.labels, hard_negatives.categories, strict=True
                )
                if label == "ham" and category_code == category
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
    except (OSError, ValueError, csv.Error, ModelArtifactError):
        print(json.dumps({"status": "synthetic_regression_check_refused"}), file=sys.stderr)
        return 2
    print(json.dumps(report, sort_keys=True))
    return int(report["status"] == "regression")


if __name__ == "__main__":
    raise SystemExit(main())
