"""Message-free error analysis for model evaluation.

Produces aggregate misclassification counts (by category, language, and error
type) plus a small number of redacted example previews. Message text is never
written in full: examples pass through :func:`src.preprocess.redact_message`,
which strips URLs, amounts, and phone numbers before truncating.

Privacy contract: the returned dict and any JSON serialization of it must never
contain a raw message body or a personal identifier.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import pandas as pd

from src.preprocess import redact_message


def analyze_errors(
    frame: pd.DataFrame,
    probabilities: list[float],
    threshold: float,
    *,
    group_columns: tuple[str, ...] = ("category", "language"),
    max_examples_per_group: int = 3,
) -> dict[str, Any]:
    if len(frame) != len(probabilities):
        raise ValueError("frame and probabilities must have equal length")
    labels = [str(label) for label in frame["label"]]
    predictions = ["spam" if probability >= threshold else "ham" for probability in probabilities]

    false_positives: list[dict[str, Any]] = []
    false_negatives: list[dict[str, Any]] = []
    for index, (label, prediction) in enumerate(zip(labels, predictions)):
        if label == prediction:
            continue
        record: dict[str, Any] = {
            "index": int(index),
            "score": round(float(probabilities[index]), 4),
            "category": _cell(frame, index, "category"),
            "language": _cell(frame, index, "language"),
        }
        if label == "ham" and prediction == "spam":
            record["error_type"] = "false_positive"
            false_positives.append(record)
        else:
            record["error_type"] = "false_negative"
            false_negatives.append(record)

    by_category: dict[str, dict[str, int]] = {}
    by_language: dict[str, dict[str, int]] = {}
    by_type: dict[str, int] = {"false_positive": 0, "false_negative": 0}
    for record in false_positives + false_negatives:
        by_type[record["error_type"]] += 1
        _bump(by_category, record["category"], record["error_type"])
        _bump(by_language, record["language"], record["error_type"])

    return {
        "false_positives": len(false_positives),
        "false_negatives": len(false_negatives),
        "total_errors": len(false_positives) + len(false_negatives),
        "by_category": by_category,
        "by_language": by_language,
        "by_type": by_type,
        "examples": {
            "false_positive": _examples(frame, false_positives, max_examples_per_group),
            "false_negative": _examples(frame, false_negatives, max_examples_per_group),
        },
    }


def _cell(frame: pd.DataFrame, index: int, column: str) -> str:
    value = frame.iloc[index].get(column)
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return "unknown"
    return str(value)


def _bump(counts: dict[str, dict[str, int]], group: str, error_type: str) -> None:
    entry = counts.setdefault(group, {"false_positive": 0, "false_negative": 0})
    entry[error_type] += 1


def _examples(frame: pd.DataFrame, records: list[dict[str, Any]], limit: int) -> list[dict[str, Any]]:
    previews: list[dict[str, Any]] = []
    for record in records[:limit]:
        message = str(frame.iloc[record["index"]]["message"])
        previews.append(
            {
                "score": record["score"],
                "category": record["category"],
                "language": record["language"],
                "preview": redact_message(message),
            }
        )
    return previews


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", required=True, help="CSV with label,message, and optional category/language")
    parser.add_argument("--probabilities-json", required=True, help="JSON list of spam scores aligned with --data rows")
    parser.add_argument("--threshold", type=float, default=0.5)
    parser.add_argument("--output", required=True, help="Path for the JSON report")
    args = parser.parse_args(argv)

    frame = pd.read_csv(args.data)
    with Path(args.probabilities_json).open(encoding="utf-8") as handle:
        probabilities = json.load(handle)
    result = analyze_errors(frame, probabilities, args.threshold)
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
