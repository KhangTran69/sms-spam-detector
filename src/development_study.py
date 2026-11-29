"""Aggregate-only, development-only class weight and formatting study.

Never writes a model artifact or opens a sealed holdout. Public inputs must be
separately approved development snapshots; a matching hash alone is not consent
or proof that rows are independent of a frozen evaluation set.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import importlib.metadata
import json
import math
import platform
import re
import sys
import unicodedata
from pathlib import Path
from typing import Any

from sklearn.linear_model import LogisticRegression

from src.consented_data import MAX_INTAKE_ROWS, _norm_label, _read_intake_csv, normalize_intake_columns, validate_batch
from src.consented_split import _file_membership_hash
from src.corpus_audit import PUBLIC_IDS, Corpus, compare_corpora, load_corpus
from src.dataset_schema import _normalized_message_key, make_group_key
from src.features import make_model, messages_to_frame
from src.metrics import binary_metrics, calibration_metrics, normalize_group_metric_row
from src.model_selection import cv_splits
from src.review_reconciliation import _private_file, current_intake_rows, needs_current_intake
from src.robustness_audit import FORMATS

# Historical input hashes from docs/benchmarks/v2-1-0-gates-20261128.json.
# Reject whole frozen inputs, including the base/supplement containing held-out
# membership. Renaming/re-encoding does not prove independence: the custodian
# must approve and verify the separate development snapshot before use.
FROZEN_INPUTS = frozenset(
    {
        "ec218ffbb1dae2f3a4fca95e92cfe2cd38960c3219759a978f795636355784d8",
        "6cf7676c2216cc62a7e0ae0675b2a1849d242ffd2582ee93fa4e53d58c9ffe6e",
        "981f837ca8eb7f88848e8756e89321aee2a6b139e52b4c8828683afc712674e2",
        "ec5ff937c0e2b55e160fa45cb5639b8afd9b1d86c481c230dd3213608a16ac51",
    }
)
THRESHOLD = 0.5
MAX_DEVELOPMENT_ROWS = 4000
SEED = 42


def canonical_message(text: str) -> str:
    """Experimental feature input; never used by the production predictor."""
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def _subset(corpus: Corpus, indices: list[int], role: str) -> Corpus:
    return Corpus(
        role,
        tuple(corpus.messages[index] for index in indices),
        tuple(corpus.labels[index] for index in indices),
        corpus.source_hashes,
        tuple(corpus.groups[index] for index in indices) if corpus.groups else (),
        tuple(corpus.languages[index] for index in indices) if corpus.languages else (),
        tuple(corpus.categories[index] for index in indices) if corpus.categories else (),
    )


def _score(pipeline: Any, messages: list[str], *, canonical: bool) -> list[float]:
    values = [canonical_message(message) for message in messages] if canonical else messages
    probabilities = pipeline.predict_proba(messages_to_frame(values))
    return [float(row[list(pipeline.classes_).index("spam")]) for row in probabilities]


def error_transitions(labels: list[str], before: list[float], after: list[float]) -> dict[str, int]:
    """Paired error transitions, without individual probabilities or messages."""
    if not len(labels) == len(before) == len(after):
        raise ValueError("Paired score vectors must align.")
    if any(label not in {"ham", "spam"} for label in labels) or any(
        not math.isfinite(score) or not 0 <= score <= 1 for score in (*before, *after)
    ):
        raise ValueError("Paired scores or labels are invalid.")
    counts = {
        "new_false_positives": 0,
        "corrected_false_positives": 0,
        "new_false_negatives": 0,
        "corrected_false_negatives": 0,
    }
    for label, original, changed in zip(labels, before, after, strict=True):
        first, second = original >= THRESHOLD, changed >= THRESHOLD
        if first == second:
            continue
        if label == "ham":
            counts["new_false_positives" if second else "corrected_false_positives"] += 1
        else:
            counts["corrected_false_negatives" if second else "new_false_negatives"] += 1
    return counts


DIAGNOSTIC_LANGUAGES = ("en", "fil", "tl", "tl-en", "other_or_unknown")
CRITICAL_HAM_CATEGORIES = ("otp", "bank_alert", "delivery")
MIN_DIAGNOSTIC_ROWS = 10
MIN_DIAGNOSTIC_CAMPAIGNS = 5


def subgroup_diagnostics(
    labels: list[str],
    scores: list[float],
    reference: list[float],
    languages: list[str],
    categories: list[str],
    groups: list[int],
) -> dict[str, Any]:
    """Fixed vocabulary, aggregate-only development diagnostics.

    Small support is suppressed, not interpreted as a zero error rate. These
    minimums are reporting safeguards, not field-release acceptance criteria.
    """
    if not len(labels) == len(scores) == len(reference) == len(languages) == len(categories) == len(groups):
        raise ValueError("Development subgroup metadata is not aligned.")
    error_transitions(labels, reference, scores)
    normalized = [
        value if value in DIAGNOSTIC_LANGUAGES[:-1] else "other_or_unknown"
        for value in (language.strip().casefold() for language in languages)
    ]
    category_codes = [category.strip().casefold() for category in categories]

    def describe(indices: list[int], *, ham_only: bool = False) -> dict[str, Any]:
        subset_labels = [labels[i] for i in indices]
        campaigns = len({groups[i] for i in indices})
        if (
            len(indices) < MIN_DIAGNOSTIC_ROWS
            or campaigns < MIN_DIAGNOSTIC_CAMPAIGNS
            or (not ham_only and min(subset_labels.count("ham"), subset_labels.count("spam")) < 5)
        ):
            return {"status": "insufficient_support"}
        subset_scores = [scores[i] for i in indices]
        subset_reference = [reference[i] for i in indices]
        metrics = normalize_group_metric_row(binary_metrics(subset_labels, subset_scores, THRESHOLD))
        result = {
            "status": "development_diagnostic_only",
            "campaign_components": campaigns,
            "rows": len(indices),
            "false_positives": metrics["fp"],
            "false_positive_rate": metrics["false_positive_rate"],
            "false_positive_wilson_95": metrics["confidence_intervals_95"]["false_positive_rate"],
            "versus_unweighted_original": error_transitions(subset_labels, subset_reference, subset_scores),
        }
        if not ham_only:
            calibration = calibration_metrics(subset_labels, subset_scores)
            result.update(
                {
                    "support_ham": metrics["support_ham"],
                    "support_spam": metrics["support_spam"],
                    "f1": metrics["f1"],
                    "brier_score": calibration["brier_score"],
                    "ece": calibration["expected_calibration_error"],
                }
            )
        return result

    language_results = {
        code: describe([i for i, language in enumerate(normalized) if language == code])
        for code in DIAGNOSTIC_LANGUAGES
    }
    critical_results = {}
    for code in CRITICAL_HAM_CATEGORIES:
        indices = [i for i, category in enumerate(category_codes) if category == code and labels[i] == "ham"]
        critical_results[code] = {
            "pooled": describe(indices, ham_only=True),
            "by_language": {
                language: describe([i for i in indices if normalized[i] == language], ham_only=True)
                for language in DIAGNOSTIC_LANGUAGES
            },
        }
    return {
        "language": language_results,
        "critical_legitimate_categories": critical_results,
        "minimum_rows": MIN_DIAGNOSTIC_ROWS,
        "minimum_campaign_components": MIN_DIAGNOSTIC_CAMPAIGNS,
        "field_acceptance_established": False,
    }


def development_groups(corpus: Corpus) -> list[int]:
    """Union declared campaign and text-template families transitively."""
    size = len(corpus.messages)
    if corpus.groups and len(corpus.groups) != size:
        raise ValueError("Campaign group metadata is not aligned.")
    parents = list(range(size))
    seen: dict[tuple[str, str], int] = {}

    def root(index: int) -> int:
        while parents[index] != index:
            parents[index] = parents[parents[index]]
            index = parents[index]
        return index

    for index, message in enumerate(corpus.messages):
        keys = [("template", make_group_key(message))]
        if corpus.groups and corpus.groups[index]:
            keys.append(("campaign", corpus.groups[index].casefold()))
        for key in keys:
            other = seen.setdefault(key, index)
            parents[root(index)] = root(other)
    return [root(index) for index in range(size)]


def study(corpus: Corpus, expected_sha256: str, *, folds: int = 3) -> dict[str, Any]:
    """Fit fixed comparison recipes on disjoint development folds only."""
    if (
        corpus.role not in {*PUBLIC_IDS, "synthetic_training", "consented_development"}
        or not re.fullmatch(r"[0-9a-f]{64}", expected_sha256)
        or corpus.source_hashes != (expected_sha256,)
        or expected_sha256 in FROZEN_INPUTS
    ):
        raise ValueError("Development provenance or fingerprint refused.")
    if not 2 <= folds <= 5 or not 4 <= len(corpus.messages) <= MAX_DEVELOPMENT_ROWS:
        raise ValueError("Development row or fold budget exceeded.")
    if len(corpus.messages) != len(corpus.labels) or set(corpus.labels) != {"ham", "spam"}:
        raise ValueError("Both aligned classes are required.")
    keys = [_normalized_message_key(message) for message in corpus.messages]
    # Refuse rather than silently remove observations or resolve disagreements.
    if len(set(keys)) != len(keys):
        raise ValueError("Resolve normalized duplicates and label conflicts before the study.")
    for metadata in (corpus.languages, corpus.categories):
        if metadata and len(metadata) != len(corpus.messages):
            raise ValueError("Development subgroup metadata is not aligned.")
    groups = development_groups(corpus)
    splits = cv_splits(corpus.labels, groups, n_splits=folds, seed=SEED, require_group_isolation=True)
    if len(splits) != folds:
        raise ValueError("Requested fold count unavailable.")
    memberships = []
    prepared = []
    validation_membership: list[int] = []
    for train_idx, validation_idx in splits:
        train_set = set(train_idx.tolist())
        validation_set = set(validation_idx.tolist())
        if (
            train_set & validation_set
            or train_set | validation_set != set(range(len(groups)))
            or {groups[index] for index in train_set} & {groups[index] for index in validation_set}
        ):
            raise ValueError("Development fold membership is not disjoint and complete.")
        validation_membership.extend(validation_idx.tolist())
        train = _subset(corpus, train_idx.tolist(), "development_train")
        validation = _subset(corpus, validation_idx.tolist(), "development_validation")
        overlap = compare_corpora(train, validation)
        if (
            overlap["normalized"]["row_pairs"]
            or overlap["category_independent_template"]["row_pairs"]
            or overlap["near_duplicate_pairs_excluding_normalized"]
        ):
            raise ValueError("Cross-fold duplicate or near-duplicate candidates require private reconciliation.")
        membership = hashlib.sha256(
            json.dumps([expected_sha256, train_idx.tolist(), validation_idx.tolist()]).encode("ascii")
        ).hexdigest()
        memberships.append(
            {
                "sha256": membership,
                "train_rows": len(train.messages),
                "validation_rows": len(validation.messages),
                "validation_class_counts": {label: validation.labels.count(label) for label in ("ham", "spam")},
            }
        )
        prepared.append((train, validation))
    if sorted(validation_membership) != list(range(len(groups))):
        raise ValueError("Out-of-fold validation must score every row exactly once.")
    ordered_languages = [corpus.languages[i] if corpus.languages else "" for i in validation_membership]
    ordered_categories = [corpus.categories[i] if corpus.categories else "" for i in validation_membership]
    ordered_groups = [groups[i] for i in validation_membership]
    recipes = []
    reference_scores: list[float] = []
    for weight in (None, "balanced"):
        for canonical in (False, True):
            labels: list[str] = []
            original_scores: list[float] = []
            altered_scores: dict[str, list[float]] = {name: [] for name in FORMATS}
            for train, validation in prepared:
                pipeline = make_model(
                    LogisticRegression(
                        C=1.0, class_weight=weight, solver="liblinear", max_iter=5000, random_state=SEED
                    ),
                    text_features="combined",
                )
                training = [canonical_message(message) for message in train.messages] if canonical else train.messages
                pipeline.fit(messages_to_frame(training), train.labels)
                original_scores.extend(_score(pipeline, list(validation.messages), canonical=canonical))
                labels.extend(validation.labels)
                for name, transform in FORMATS.items():
                    altered_scores[name].extend(
                        _score(pipeline, [transform(message) for message in validation.messages], canonical=canonical)
                    )
            metrics = binary_metrics(labels, original_scores, THRESHOLD)
            if not reference_scores:
                reference_scores = original_scores.copy()
            paired = error_transitions(labels, reference_scores, original_scores)
            variants = {}
            for name, scores in altered_scores.items():
                altered = binary_metrics(labels, scores, THRESHOLD)
                variants[name] = {
                    "prediction_flips": sum(
                        (before >= THRESHOLD) != (after >= THRESHOLD) for before, after in zip(original_scores, scores)
                    ),
                    "fp": altered["fp"],
                    "fn": altered["fn"],
                    **error_transitions(labels, original_scores, scores),
                }
            recipes.append(
                {
                    "class_weight": weight or "none",
                    "canonical_input": canonical,
                    "metrics": metrics,
                    "versus_unweighted_original": paired,
                    "calibration": calibration_metrics(labels, original_scores),
                    "formatting": variants,
                    "subgroups": subgroup_diagnostics(
                        labels, original_scores, reference_scores, ordered_languages, ordered_categories, ordered_groups
                    ),
                }
            )
    return {
        "schema_version": 2,
        "purpose": "development_comparison_only",
        "role": corpus.role,
        "source_sha256": expected_sha256,
        "seed": SEED,
        "threshold": THRESHOLD,
        "class_counts": {label: corpus.labels.count(label) for label in ("ham", "spam")},
        "group_components": len(set(groups)),
        "declared_campaign_rows": sum(bool(group) for group in corpus.groups),
        "folds": memberships,
        "versions": {
            "python": platform.python_version(),
            "scikit-learn": importlib.metadata.version("scikit-learn"),
            "numpy": importlib.metadata.version("numpy"),
        },
        "recipes": recipes,
        "limitations": [
            "Out-of-fold development diagnostics are not independent field evidence or a release decision.",
            "No threshold optimization, calibration fitting, model selection, or model persistence occurs.",
            "Corpus custodians must independently verify approval, frozen-set separation, and representative sampling.",
        ],
    }


def _unique_manifest_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate split manifest key.")
        result[key] = value
    return result


def study_consented_development(
    development: Path,
    manifest: Path,
    expected_sha256: str,
    *,
    current_database: Path,
    review_export: Path,
    independent_development_confirmed: bool = False,
    expected_manifest_sha256: str | None = None,
    folds: int = 3,
) -> dict[str, Any]:
    """Use an independently approved development derivative, never a sealed input.

    The manifest and digest bind the selected bytes, not the custodian's
    approval or the independence of the underlying population.
    """
    if (
        independent_development_confirmed is not True
        or not re.fullmatch(r"[0-9a-f]{64}", expected_sha256)
        or expected_sha256 in FROZEN_INPUTS
    ):
        raise ValueError("Independent development approval or fingerprint refused.")
    manifest = _private_file(manifest)
    with manifest.open("rb") as handle:
        raw = handle.read(128 * 1024 + 1)
    if len(raw) > 128 * 1024:
        raise ValueError("Split manifest exceeds byte budget.")
    if (
        expected_manifest_sha256 is None
        or not re.fullmatch(r"[0-9a-f]{64}", expected_manifest_sha256)
        or hashlib.sha256(raw).hexdigest() != expected_manifest_sha256
    ):
        raise ValueError("Approved split manifest fingerprint refused.")
    record = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_manifest_keys)
    try:
        source_hash = record["source_dataset_sha256"]
        info = record["development"]
        sealed_info = record["sealed_evaluation"]
        suffix = source_hash[:12]
        if (
            type(record["schema_version"]) is not int
            or record["schema_version"] != 1
            or not re.fullmatch(r"[0-9a-f]{64}", source_hash)
            or manifest.name != f"consented-split-{suffix}.json"
            or info["filename"] != f"consented-development-{suffix}.csv"
            or sealed_info["filename"] != f"consented-evaluation-{suffix}.csv"
            or sealed_info["sealed"] is not True
            or info["sha256"] != expected_sha256
            or not re.fullmatch(r"[0-9a-f]{64}", sealed_info["sha256"])
            or sealed_info["sha256"] == expected_sha256
            or record["split"]["strict_row_chronology"] is not True
            or record["split"]["current_donation_reconciliation_required"] is not True
            or type(record["split"]["group_leakage"]) is not int
            or record["split"]["group_leakage"] != 0
            or record["split"]["method"] != "chronological_group_holdout"
            or record["split"]["cross_split_duplicate_preflight"] != "passed"
            or type(record["source_rows"]) is not int
            or type(sealed_info["rows"]) is not int
            or not 1 <= sealed_info["rows"] <= MAX_INTAKE_ROWS
            or type(info["rows"]) is not int
            or not 4 <= info["rows"] <= MAX_DEVELOPMENT_ROWS
            or not 1 <= record["source_rows"] <= MAX_INTAKE_ROWS
            or record["source_rows"] != info["rows"] + sealed_info["rows"]
            or sealed_info["membership_sha256"] != _file_membership_hash(sealed_info["sha256"], sealed_info["rows"])
            or info["membership_sha256"] != _file_membership_hash(expected_sha256, info["rows"])
        ):
            raise ValueError("Development split manifest evidence refused.")
    except (KeyError, TypeError, IndexError):
        raise ValueError("Development split manifest schema invalid.") from None
    development = _private_file(development)
    if development.name != info["filename"] or development.parent != manifest.parent:
        raise ValueError("Only the manifest's private development member is accepted.")
    content, raw_frame = _read_intake_csv(development)
    if hashlib.sha256(content).hexdigest() != expected_sha256 or len(raw_frame) != info["rows"]:
        raise ValueError("Approved development bytes or membership changed.")
    if not validate_batch(raw_frame, purpose="training").valid or not needs_current_intake(raw_frame):
        raise ValueError("Linked consented development preflight refused.")
    frame = normalize_intake_columns(raw_frame)
    with current_intake_rows(frame, current_database, review_export) as check:
        check()
    corpus = Corpus(
        "consented_development",
        tuple(frame["message"].astype(str)),
        tuple(str(_norm_label(value)) for value in frame["label"]),
        (expected_sha256,),
        tuple(frame["group"].astype(str).str.strip()),
        tuple(frame["language"].astype(str).str.strip()),
        tuple(frame["category"].astype(str).str.strip()),
    )
    report = study(corpus, expected_sha256, folds=folds)
    # Do not hold a SQLite write reservation during expensive model fitting.
    # Suppress the aggregate output if a withdrawal or expiry happened since
    # the first check. This cannot undo computations that already occurred.
    with current_intake_rows(frame, current_database, review_export) as check:
        check()
        with _private_file(manifest).open("rb") as handle:
            if handle.read(128 * 1024 + 1) != raw:
                raise ValueError("Approved split manifest changed during study.")
        final_content, _ = _read_intake_csv(_private_file(development))
        if final_content != content:
            raise ValueError("Approved development bytes changed during study.")
        check()
    report["consented_development"] = {
        "current_store_rechecked_before_and_after_fit": True,
        "sealed_input_read": False,
        "independent_approval_authenticated": False,
        "model_persisted": False,
        "split_manifest_sha256": hashlib.sha256(raw).hexdigest(),
    }
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--role", required=True, choices=[*PUBLIC_IDS, "synthetic_training", "consented_development"])
    parser.add_argument("--development", required=True, type=Path)
    parser.add_argument("--approved-sha256", required=True, help="Independently approved development snapshot digest.")
    parser.add_argument("--folds", type=int, default=3)
    parser.add_argument("--split-manifest", type=Path)
    parser.add_argument("--approved-manifest-sha256", help="Independently approved split manifest digest.")
    parser.add_argument("--current-database", type=Path)
    parser.add_argument("--review-export", type=Path)
    parser.add_argument("--confirm-independent-development", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.approved_sha256 in FROZEN_INPUTS:
            raise ValueError("Frozen input refused.")
        if args.role == "consented_development":
            if not (args.split_manifest and args.current_database and args.review_export):
                raise ValueError("Current consent and development split evidence required.")
            report = study_consented_development(
                args.development,
                args.split_manifest,
                args.approved_sha256,
                current_database=args.current_database,
                review_export=args.review_export,
                independent_development_confirmed=args.confirm_independent_development,
                expected_manifest_sha256=args.approved_manifest_sha256,
                folds=args.folds,
            )
        else:
            if (
                args.split_manifest
                or args.approved_manifest_sha256
                or args.current_database
                or args.review_export
                or args.confirm_independent_development
            ):
                raise ValueError("Consented development arguments are not applicable to this role.")
            corpus = load_corpus(args.role, [args.development])
            report = study(corpus, args.approved_sha256, folds=args.folds)
    except (OSError, ValueError, csv.Error, RuntimeError, RecursionError):
        print(
            "Development study refused: check provenance, class support, duplicates and fold separation.",
            file=sys.stderr,
        )
        return 2
    print(json.dumps(report, sort_keys=True, indent=2, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
