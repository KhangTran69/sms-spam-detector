"""Paired synthetic-only formatting robustness diagnostic at a frozen threshold."""

from __future__ import annotations

import argparse
import csv
import json
import math
import re
import sys
import unicodedata
from collections import defaultdict
from collections.abc import Callable, Collection
from pathlib import Path
from typing import Any, NamedTuple

from src.corpus_audit import Corpus, load_corpus
from src.dataset_schema import DEFAULT_HOLDOUT, FROZEN_HOLDOUT_SHA256, HARD_NEGATIVES_FIXTURE, HARD_NEGATIVES_SHA256
from src.language_vocab import PLAN_LANGUAGES, canonical_language
from src.predict import ModelArtifactError, load_model, spam_probabilities

# Letter-to-digit leetspeak: a->4, e->3, i->1, o->0, s->5 (upper and lower).
_LEETSPEAK_TABLE = str.maketrans(
    {"a": "4", "e": "3", "i": "1", "o": "0", "s": "5", "A": "4", "E": "3", "I": "1", "O": "0", "S": "5"}
)

# Latin lookalikes mapped to Cyrillic homoglyphs (upper and lower).
_MIXED_SCRIPT_TABLE = str.maketrans(
    {
        "a": "а",
        "e": "е",
        "o": "о",
        "p": "р",
        "c": "с",
        "x": "х",
        "y": "у",
        "A": "А",
        "E": "Е",
        "O": "О",
        "P": "Р",
        "C": "С",
        "X": "Х",
        "Y": "У",
    }
)


def _insert_zero_width(text: str) -> str:
    """Insert a zero-width space (U+200B) between every character."""
    return "\u200b".join(text)


def _to_leetspeak(text: str) -> str:
    """Map letters to digit lookalikes for both cases (a/A->4, e/E->3, i/I->1, o/O->0, s/S->5)."""
    return text.translate(_LEETSPEAK_TABLE)


def _to_mixed_script(text: str) -> str:
    """Replace Latin lookalikes with Cyrillic homoglyphs, preserving case."""
    return text.translate(_MIXED_SCRIPT_TABLE)


def _mask_trailing_digits(text: str) -> str:
    """Replace all but the first four digits of every 6+ digit run with 'x'."""
    return re.sub(r"\d{6,}", lambda match: match.group(0)[:4] + "x" * (len(match.group(0)) - 4), text)


FORMATS: dict[str, Callable[[str], str]] = {
    "uppercase": str.upper,
    "decomposed_unicode": lambda text: unicodedata.normalize("NFD", text),
    "whitespace": lambda text: "  ".join(text.split()),
    "fullwidth_ascii": lambda text: "".join(chr(ord(ch) + 0xFEE0) if "!" <= ch <= "~" else ch for ch in text),
    "zero_width": _insert_zero_width,
    "leetspeak": _to_leetspeak,
    "mixed_script": _to_mixed_script,
    "masked_numbers": _mask_trailing_digits,
}

# Codes in the two pinned fictional datasets. Never publish free-form metadata.
FIXTURE_CATEGORIES = frozenset(
    {
        "appointment",
        "bank",
        "bank_alert",
        "bank_phishing",
        "bill",
        "bills",
        "community",
        "delivery",
        "delivery_scam",
        "ewallet_phishing",
        "ewallet_receipt",
        "government",
        "government_impersonation",
        "government_subsidy_scam",
        "impersonation_scam",
        "investment_scam",
        "job_scam",
        "legit_link",
        "load_scam",
        "loan_scam",
        "otp",
        "otp_social_engineering",
        "otp_theft",
        "parcel_scam",
        "personal",
        "personal_taglish",
        "prize_scam",
        "promo",
        "relative_scam",
        "romance_scam",
        "school",
        "sim_registration_scam",
        "work",
    }
)

EXPECTED_LABELS = {"synthetic_holdout": {"ham", "spam"}, "synthetic_hard_negatives": {"ham"}}


class _PairedVariant(NamedTuple):
    changed: list[bool]
    decisions: list[bool]


def _decisions(score: Callable[[list[str]], list[float]], messages: list[str], threshold: float) -> list[bool]:
    values = score(messages)
    if len(values) != len(messages) or any(not math.isfinite(value) or not 0 <= value <= 1 for value in values):
        raise ValueError("Invalid score vector.")
    return [value >= threshold for value in values]


def _errors(labels: tuple[str, ...], decisions: list[bool]) -> dict[str, int]:
    return {
        "fp": sum(label == "ham" and decision for label, decision in zip(labels, decisions)),
        "fn": sum(label == "spam" and not decision for label, decision in zip(labels, decisions)),
    }


def _summary(
    labels: tuple[str, ...], baseline: list[bool], paired: dict[str, _PairedVariant], indices: list[int]
) -> dict[str, Any]:
    selected_labels = tuple(labels[index] for index in indices)
    selected_baseline = [baseline[index] for index in indices]
    baseline_errors = _errors(selected_labels, selected_baseline)
    variants: dict[str, Any] = {}
    for name, variant in paired.items():
        decisions = [variant.decisions[index] for index in indices]
        errors = _errors(selected_labels, decisions)
        variants[name] = {
            "changed_rows": sum(variant.changed[index] for index in indices),
            "prediction_flips": sum(before != after for before, after in zip(selected_baseline, decisions)),
            "errors": errors,
            "error_delta": {key: errors[key] - baseline_errors[key] for key in baseline_errors},
            "new_errors": sum(
                before == (label == "spam") and after != before
                for label, before, after in zip(selected_labels, selected_baseline, decisions)
            ),
            "corrected_errors": sum(
                before != (label == "spam") and after != before
                for label, before, after in zip(selected_labels, selected_baseline, decisions)
            ),
        }
    return {
        "class_counts": {label: selected_labels.count(label) for label in ("ham", "spam")},
        "baseline_errors": baseline_errors,
        "variants": variants,
    }


def _group_indices(codes: tuple[str, ...], allowed: Collection[str], row_count: int) -> dict[str, list[int]]:
    groups: defaultdict[str, list[int]] = defaultdict(list)
    for index, code in enumerate(codes or ("",) * row_count):
        groups[code if code in allowed else "other_or_unknown"].append(index)
    return dict(groups)


def audit(corpus: Corpus, score: Callable[[list[str]], list[float]], threshold: float) -> dict[str, Any]:
    row_count = len(corpus.messages)
    if (
        set(corpus.labels) != EXPECTED_LABELS.get(corpus.role)
        or row_count != len(corpus.labels)
        or not math.isfinite(threshold)
        or not 0 < threshold < 1
    ):
        raise ValueError(
            "Expected a labeled synthetic holdout or legitimate challenge fixture and a valid fixed threshold."
        )
    if any(codes and len(codes) != row_count for codes in (corpus.languages, corpus.categories)):
        raise ValueError("Synthetic subgroup metadata is not aligned.")

    messages = list(corpus.messages)
    baseline = _decisions(score, messages, threshold)
    paired: dict[str, _PairedVariant] = {}
    for name, transform in FORMATS.items():
        altered = [transform(message) for message in messages]
        paired[name] = _PairedVariant(
            changed=[before != after for before, after in zip(messages, altered)],
            decisions=_decisions(score, altered, threshold),
        )
    languages = _group_indices(tuple(map(canonical_language, corpus.languages)), PLAN_LANGUAGES, row_count)
    categories = _group_indices(corpus.categories, FIXTURE_CATEGORIES, row_count)
    return {
        "schema_version": 1,
        "purpose": "synthetic_formatting_diagnostic_only",
        "source_sha256": list(corpus.source_hashes),
        "threshold": threshold,
        **_summary(corpus.labels, baseline, paired, list(range(row_count))),
        "by_language": {
            code: _summary(corpus.labels, baseline, paired, indices) for code, indices in languages.items()
        },
        "by_category": {
            code: _summary(corpus.labels, baseline, paired, indices) for code, indices in categories.items()
        },
        "limitations": [
            "All rows are synthetic; formatting changes do not constitute independent observations.",
            "Category and language counts have uneven support and do not estimate population error rates.",
            "No threshold selection, calibration, field evaluation, or release decision is performed.",
        ],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", required=True, type=Path, help="Trusted local model artifact")
    parser.add_argument(
        "--include-hard-negatives",
        action="store_true",
        help="Also audit the separate, pinned legitimate challenge set.",
    )
    args = parser.parse_args(argv)
    try:
        corpus = load_corpus("synthetic_holdout", [DEFAULT_HOLDOUT], expected_sha256=FROZEN_HOLDOUT_SHA256)
        challenge = (
            load_corpus("synthetic_hard_negatives", [HARD_NEGATIVES_FIXTURE], expected_sha256=HARD_NEGATIVES_SHA256)
            if args.include_hard_negatives
            else None
        )
        bundle = load_model(args.model, identify_artifact=True)

        def score(messages: list[str]) -> list[float]:
            return spam_probabilities(bundle, messages)

        report = audit(corpus, score, bundle.threshold)
        report["model_sha256"] = bundle.artifact_sha256
        if challenge is not None:
            report["hard_negatives"] = audit(challenge, score, bundle.threshold)
    except (OSError, ValueError, csv.Error, ModelArtifactError):
        print("Synthetic robustness audit refused: check the local fixture and trusted model.", file=sys.stderr)
        return 2
    print(json.dumps(report, sort_keys=True, indent=2, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
