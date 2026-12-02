"""Classification metrics, threshold tuning, and calibration diagnostics.

The product goal is precision-first (never make a legitimate OTP or bank alert
look like a scam), so the threshold is tuned on a validation split rather than
on the test split or the holdout set. All functions are pure/deterministic and
are shared by training and evaluation so the two cannot drift apart.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Sequence
from dataclasses import asdict, dataclass
from typing import Any

import numpy as np
from sklearn.metrics import brier_score_loss, log_loss

VALID_LABELS = ("ham", "spam")
WILSON_Z_95 = 1.959963984540054


def _wilson_interval(successes: int, trials: int, z: float = WILSON_Z_95) -> list[float] | None:
    """Two-sided Wilson score interval for one binomial proportion."""
    if trials <= 0:
        return None
    proportion = successes / trials
    z2 = z * z
    denominator = 1.0 + z2 / trials
    center = (proportion + z2 / (2.0 * trials)) / denominator
    radius = z * math.sqrt(proportion * (1.0 - proportion) / trials + z2 / (4.0 * trials**2)) / denominator
    lower = 0.0 if successes == 0 else max(0.0, center - radius)
    upper = 1.0 if successes == trials else min(1.0, center + radius)
    return [lower, upper]


def _positive_probabilities(probabilities: Iterable[float]) -> np.ndarray:
    probs = np.asarray(list(probabilities), dtype=float)
    if probs.ndim != 1:
        raise ValueError("probabilities must be a 1-D sequence")
    if not np.all(np.isfinite(probs)):
        raise ValueError("probabilities contain NaN/inf")
    if np.any(probs < 0) or np.any(probs > 1):
        raise ValueError("probabilities must be within [0, 1]")
    return probs


def _labels(labels: Sequence[str]) -> np.ndarray:
    array = np.asarray(list(labels), dtype=object)
    if array.ndim != 1:
        raise ValueError("labels must be a 1-D sequence")
    unknown = sorted({str(label) for label in array} - set(VALID_LABELS))
    if unknown:
        raise ValueError(f"labels must be one of {VALID_LABELS}; found {unknown}")
    return array


def binary_metrics(labels: Sequence[str], probabilities: Iterable[float], threshold: float) -> dict[str, Any]:
    """Precision/recall/confusion counts for spam at a given decision threshold."""
    y = _labels(labels)
    probs = _positive_probabilities(probabilities)
    if len(y) != len(probs):
        raise ValueError(f"labels and probabilities differ in length ({len(y)} != {len(probs)})")
    if not 0.0 <= float(threshold) <= 1.0:
        raise ValueError("threshold must be within [0, 1]")
    predicted = np.where(probs >= float(threshold), "spam", "ham")
    is_spam = y == "spam"
    is_pred_spam = predicted == "spam"
    tp = int(np.sum(is_spam & is_pred_spam))
    fp = int(np.sum(~is_spam & is_pred_spam))
    tn = int(np.sum(~is_spam & ~is_pred_spam))
    fn = int(np.sum(is_spam & ~is_pred_spam))
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    accuracy = (tp + tn) / len(y) if len(y) else 0.0
    false_positive_rate = fp / (fp + tn) if fp + tn else 0.0
    return {
        "threshold": float(threshold),
        "precision": float(precision),
        "recall": float(recall),
        "f1": float(f1),
        "accuracy": float(accuracy),
        "false_positive_rate": float(false_positive_rate),
        "predicted_spam_rate": float((tp + fp) / len(y)) if len(y) else 0.0,
        "tp": tp,
        "fp": fp,
        "tn": tn,
        "fn": fn,
        "support": int(len(y)),
        "support_spam": int(np.sum(is_spam)),
        "support_ham": int(np.sum(~is_spam)),
        "confidence_intervals_95": {
            "method": "Wilson score; binomial marginal intervals",
            "precision": _wilson_interval(tp, tp + fp),
            "recall": _wilson_interval(tp, tp + fn),
            "false_positive_rate": _wilson_interval(fp, fp + tn),
        },
    }


def fbeta(precision: float, recall: float, beta: float) -> float:
    if beta <= 0:
        raise ValueError("beta must be > 0")
    beta_sq = beta * beta
    denominator = beta_sq * precision + recall
    if denominator == 0:
        return 0.0
    return (1 + beta_sq) * precision * recall / denominator


def bootstrap_metrics(
    labels: Sequence[str],
    probabilities: Iterable[float],
    threshold: float,
    *,
    n_bootstraps: int = 1000,
    seed: int = 42,
    alpha: float = 0.05,
) -> dict[str, Any]:
    """Compute empirical percentile bootstrap confidence intervals for precision, recall, F1, and accuracy.

    Resamples indices with replacement to estimate sampling distributions without parametric assumptions.
    """
    y = _labels(labels)
    probs = _positive_probabilities(probabilities)
    n = len(y)
    if n == 0:
        raise ValueError("Cannot bootstrap empty labels/probabilities")

    rng = np.random.default_rng(seed)
    f1_list: list[float] = []
    prec_list: list[float] = []
    rec_list: list[float] = []
    acc_list: list[float] = []

    for _ in range(n_bootstraps):
        idx = rng.choice(n, size=n, replace=True)
        sample_y = y[idx]
        sample_probs = probs[idx]
        predicted = np.where(sample_probs >= float(threshold), "spam", "ham")
        is_spam = sample_y == "spam"
        is_pred = predicted == "spam"
        tp = int(np.sum(is_spam & is_pred))
        fp = int(np.sum(~is_spam & is_pred))
        tn = int(np.sum(~is_spam & ~is_pred))
        fn = int(np.sum(is_spam & ~is_pred))

        prec = tp / (tp + fp) if tp + fp else 0.0
        rec = tp / (tp + fn) if tp + fn else 0.0
        f1_val = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
        acc = (tp + tn) / n

        f1_list.append(f1_val)
        prec_list.append(prec)
        rec_list.append(rec)
        acc_list.append(acc)

    lower_p = (alpha / 2.0) * 100
    upper_p = (1.0 - alpha / 2.0) * 100

    return {
        "n_bootstraps": n_bootstraps,
        "alpha": alpha,
        "confidence_level": 1.0 - alpha,
        "precision": [float(np.percentile(prec_list, lower_p)), float(np.percentile(prec_list, upper_p))],
        "recall": [float(np.percentile(rec_list, lower_p)), float(np.percentile(rec_list, upper_p))],
        "f1": [float(np.percentile(f1_list, lower_p)), float(np.percentile(f1_list, upper_p))],
        "accuracy": [float(np.percentile(acc_list, lower_p)), float(np.percentile(acc_list, upper_p))],
    }


def threshold_sweep(
    labels: Sequence[str],
    probabilities: Iterable[float],
    thresholds: Iterable[float] | None = None,
    *,
    step: float = 0.01,
) -> list[dict[str, Any]]:
    """Evaluate every threshold in a deterministic grid (default 0.00..1.00)."""
    if thresholds is None:
        if not 0 < step <= 1:
            raise ValueError("step must be within (0, 1]")
        count = int(round(1 / step))
        thresholds = [round(index / count, 4) for index in range(count + 1)]
    return [binary_metrics(labels, probabilities, threshold) for threshold in thresholds]


@dataclass(frozen=True)
class ThresholdChoice:
    threshold: float
    precision: float
    recall: float
    f1: float
    fbeta: float
    target_precision: float
    min_recall: float
    achieved_target: bool
    strategy: str
    note: str

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def select_threshold(
    labels: Sequence[str],
    probabilities: Iterable[float],
    *,
    target_precision: float = 0.98,
    min_recall: float = 0.0,
    default_threshold: float = 0.5,
    false_positive_cost: float | None = None,
    false_negative_cost: float | None = None,
) -> ThresholdChoice:
    """Pick a spam threshold on validation data with a documented tradeoff.

    Strategy: among thresholds that reach ``target_precision`` (and optionally
    ``min_recall``), choose the best precision-weighted F0.5 — i.e. the
    threshold that keeps the precision promise while still catching as much
    spam as possible without inflating false positives. If no threshold reaches
    the target, fall back to the threshold maximising F0.5 (precision-weighted)
    and say so explicitly; never silently pretend the target was met.
    """
    if (false_positive_cost is None) != (false_negative_cost is None):
        raise ValueError("false_positive_cost and false_negative_cost must be provided together")
    if false_positive_cost is not None and (
        not math.isfinite(false_positive_cost)
        or false_positive_cost <= 0
        or false_negative_cost is None
        or not math.isfinite(false_negative_cost)
        or false_negative_cost <= 0
    ):
        raise ValueError("false-positive and false-negative costs must be positive")
    if not 0.0 <= target_precision <= 1.0:
        raise ValueError("target_precision must be within [0, 1]")
    if not 0.0 <= min_recall <= 1.0:
        raise ValueError("min_recall must be within [0, 1]")
    sweep = threshold_sweep(labels, probabilities)
    # Thresholds exactly 0/1 are not usable decision boundaries (they predict
    # everything as spam/nothing as spam) and are rejected by model loading.
    candidates = [row for row in sweep if 0.0 < row["threshold"] < 1.0]
    if not candidates:  # pragma: no cover - only possible for empty input
        candidates = [binary_metrics(labels, probabilities, default_threshold)]
    if false_positive_cost is not None and false_negative_cost is not None:
        best = min(
            candidates,
            key=lambda row: (
                row["fp"] * false_positive_cost + row["fn"] * false_negative_cost,
                -row["threshold"],
            ),
        )
        return ThresholdChoice(
            threshold=best["threshold"],
            precision=best["precision"],
            recall=best["recall"],
            f1=best["f1"],
            fbeta=fbeta(best["precision"], best["recall"], beta=0.5),
            target_precision=target_precision,
            min_recall=min_recall,
            achieved_target=best["precision"] >= target_precision and best["recall"] >= min_recall,
            strategy="minimum_validation_weighted_error_cost",
            note=(
                "Threshold minimizes user-supplied FP/FN error costs on validation data only; "
                "these costs are exploratory and are not an approved production policy."
            ),
        )
    qualifying = [row for row in candidates if row["precision"] >= target_precision and row["recall"] >= min_recall]
    if qualifying:
        # Among thresholds that satisfy the precision/recall contract, pick the
        # one with the best precision-weighted F0.5. This avoids selecting a
        # very low threshold that technically meets a precision floor on
        # validation but produces more false positives on unseen data.
        best = max(
            qualifying,
            key=lambda row: (fbeta(row["precision"], row["recall"], beta=0.5), -row["threshold"]),
        )
        choice = ThresholdChoice(
            threshold=best["threshold"],
            precision=best["precision"],
            recall=best["recall"],
            f1=best["f1"],
            fbeta=fbeta(best["precision"], best["recall"], beta=0.5),
            target_precision=target_precision,
            min_recall=min_recall,
            achieved_target=True,
            strategy="max_f0.5_subject_to_precision_recall",
            note=(
                f"Best precision-weighted F0.5 among validation thresholds with spam precision >= "
                f"{target_precision:.2f}"
                + (f" and recall >= {min_recall:.2f}" if min_recall else "")
                + "; precision is weighted twice as heavily as recall."
            ),
        )
        return choice

    fallback_candidates = [row for row in candidates if row["recall"] >= min_recall]
    if not fallback_candidates:
        fallback_candidates = candidates
    best = max(
        fallback_candidates,
        key=lambda row: (
            fbeta(row["precision"], row["recall"], beta=0.5),
            -row["threshold"],
        ),
    )
    choice = ThresholdChoice(
        threshold=best["threshold"],
        precision=best["precision"],
        recall=best["recall"],
        f1=best["f1"],
        fbeta=fbeta(best["precision"], best["recall"], beta=0.5),
        target_precision=target_precision,
        min_recall=min_recall,
        achieved_target=False,
        strategy="f0.5_fallback",
        note=(
            f"No validation threshold reached spam precision >= {target_precision:.2f}"
            + (f" with recall >= {min_recall:.2f}" if min_recall else "")
            + "; fell back to the F0.5-optimal threshold. Collect more legitimate examples "
            "and re-tune before deployment."
        ),
    )
    # The default threshold is reported for comparison even when not selected.
    _ = default_threshold
    return choice


def campaign_bootstrap_intervals(
    frame,
    probabilities: Iterable[float],
    threshold: float,
    *,
    group_column: str = "group",
    replicates: int = 1000,
    seed: int = 42,
    minimum_groups: int = 10,
) -> dict[str, Any]:
    """Percentile intervals from resampling whole campaign/template groups.

    This cluster bootstrap differs from Wilson's binomial marginal intervals:
    it keeps rows in each supplied group together. Groups are only as meaningful
    as the source metadata; a derived template family is not proof of a real
    campaign. Too few independent groups produce an explicit unavailable result.
    """
    if replicates < 1:
        raise ValueError("replicates must be positive")
    if group_column not in frame.columns:
        return {"available": False, "reason": f"missing group column {group_column!r}"}
    labels = _labels(frame["label"].astype(str).tolist())
    probs = _positive_probabilities(probabilities)
    if len(frame) != len(probs):
        raise ValueError(f"frame and probabilities differ in length ({len(frame)} != {len(probs)})")
    groups = frame[group_column].fillna("unknown").astype(str).to_numpy()
    group_values = np.unique(groups)
    if len(group_values) < minimum_groups:
        return {
            "available": False,
            "reason": f"requires at least {minimum_groups} distinct group IDs; found {len(group_values)}",
            "group_count": int(len(group_values)),
        }
    row_indices = [np.flatnonzero(groups == group) for group in group_values]
    rng = np.random.default_rng(seed)
    samples: dict[str, list[float]] = {
        name: [] for name in ("precision", "recall", "f1", "false_positive_rate", "false_negative_rate")
    }
    for _ in range(replicates):
        chosen = rng.integers(0, len(row_indices), size=len(row_indices))
        indices = np.concatenate([row_indices[index] for index in chosen])
        values = binary_metrics(labels[indices].tolist(), probs[indices], threshold)
        # Exclude undefined ratios rather than turning missing denominators
        # into artificial zeroes that can distort a confidence bound.
        if values["tp"] + values["fp"]:
            samples["precision"].append(float(values["precision"]))
        if values["support_spam"]:
            samples["recall"].append(float(values["recall"]))
            samples["false_negative_rate"].append(float(values["fn"] / values["support_spam"]))
        if 2 * values["tp"] + values["fp"] + values["fn"]:
            samples["f1"].append(float(values["f1"]))
        if values["support_ham"]:
            samples["false_positive_rate"].append(float(values["false_positive_rate"]))
    intervals = {
        name: None if not values else [float(np.quantile(values, 0.025)), float(np.quantile(values, 0.975))]
        for name, values in samples.items()
    }
    return {
        "available": True,
        "method": "percentile cluster bootstrap; resample whole group IDs with replacement",
        "group_column": group_column,
        "group_count": int(len(group_values)),
        "replicates": replicates,
        "seed": seed,
        "confidence_level": 0.95,
        "intervals": intervals,
        "valid_replicates": {name: len(values) for name, values in samples.items()},
        "note": "Group validity depends on source metadata; template families may not be independent real campaigns.",
    }


def expected_calibration_error(
    labels: Sequence[str],
    probabilities: Iterable[float],
    *,
    n_bins: int = 10,
) -> dict[str, Any]:
    """Binned expected/max calibration error and the reliability table."""
    if n_bins < 1:
        raise ValueError("n_bins must be >= 1")
    y = (_labels(labels) == "spam").astype(float)
    probs = _positive_probabilities(probabilities)
    if len(y) != len(probs):
        raise ValueError(f"labels and probabilities differ in length ({len(y)} != {len(probs)})")
    if len(y) == 0:
        raise ValueError("calibration requires at least one example")

    boundaries = np.linspace(0.0, 1.0, n_bins + 1)
    bins: list[dict[str, Any]] = []
    ece = 0.0
    mce = 0.0
    for index in range(n_bins):
        lower, upper = boundaries[index], boundaries[index + 1]
        # Include the final right edge in the last bin.
        if index == n_bins - 1:
            mask = (probs >= lower) & (probs <= upper)
        else:
            mask = (probs >= lower) & (probs < upper)
        count = int(np.sum(mask))
        if count == 0:
            bins.append(
                {
                    "bin_lower": float(lower),
                    "bin_upper": float(upper),
                    "count": 0,
                    "mean_probability": None,
                    "observed_rate": None,
                }
            )
            continue
        mean_probability = float(np.mean(probs[mask]))
        observed_rate = float(np.mean(y[mask]))
        gap = abs(mean_probability - observed_rate)
        ece += (count / len(y)) * gap
        mce = max(mce, gap)
        bins.append(
            {
                "bin_lower": float(lower),
                "bin_upper": float(upper),
                "count": count,
                "mean_probability": mean_probability,
                "observed_rate": observed_rate,
            }
        )
    return {
        "n": int(len(y)),
        "n_bins": n_bins,
        "expected_calibration_error": float(ece),
        "max_calibration_error": float(mce),
        "bins": bins,
    }


def calibration_metrics(
    labels: Sequence[str],
    probabilities: Iterable[float],
    *,
    n_bins: int = 10,
) -> dict[str, Any]:
    """Brier score, log loss, and calibration bins for the spam probability."""
    y = (_labels(labels) == "spam").astype(float)
    probs = _positive_probabilities(probabilities)
    if len(y) != len(probs):
        raise ValueError(f"labels and probabilities differ in length ({len(y)} != {len(probs)})")
    if len(y) == 0:
        raise ValueError("calibration requires at least one example")
    clipped = np.clip(probs, 1e-15, 1 - 1e-15)
    metrics: dict[str, Any] = {
        "n": int(len(y)),
        "brier_score": float(brier_score_loss(y, probs)),
        "log_loss": float(log_loss(y, clipped, labels=[0, 1])),
    }
    metrics.update(expected_calibration_error(labels, probs, n_bins=n_bins))
    return metrics


def normalize_group_metric_row(metrics: dict[str, Any]) -> dict[str, Any]:
    """Return a subgroup metric row with empty-denominator rates marked unavailable."""
    normalized = dict(metrics)
    if not {"tp", "fp", "tn", "fn"}.issubset(normalized):
        return normalized
    if normalized.get("tp", 0) + normalized.get("fp", 0) == 0:
        normalized["precision"] = None
    if normalized.get("tp", 0) + normalized.get("fn", 0) == 0:
        normalized["recall"] = None
    if 2 * normalized.get("tp", 0) + normalized.get("fp", 0) + normalized.get("fn", 0) == 0:
        normalized["f1"] = None
    if normalized.get("fp", 0) + normalized.get("tn", 0) == 0:
        normalized["false_positive_rate"] = None
    return normalized


def per_group_metrics(
    frame,
    probabilities: Iterable[float],
    threshold: float,
    *,
    group_columns: Sequence[str] = ("source_file", "category"),
    min_count: int = 1,
) -> list[dict[str, Any]]:
    """Metrics grouped by metadata columns (source file, message category, ...).

    ``frame`` must have a ``label`` column; missing/blank group values are
    reported as ``"unknown"`` rather than dropped, so coverage is visible.
    Rates with an empty denominator are ``None`` in subgroup output; pooled
    ``binary_metrics`` keeps its numeric zero-division convention for threshold
    selection.
    """
    probs = _positive_probabilities(probabilities)
    if len(frame) != len(probs):
        raise ValueError(f"frame and probabilities differ in length ({len(frame)} != {len(probs)})")
    missing = [column for column in ("label", *group_columns) if column not in frame.columns]
    if missing:
        raise ValueError(f"frame is missing columns: {missing}")
    labels = _labels(frame["label"].astype(str).tolist())
    results: list[dict[str, Any]] = []
    group_frame = frame.copy()
    group_frame["_probability"] = probs
    group_frame["_label"] = labels
    grouped = group_frame.groupby(list(group_columns), dropna=False, sort=True)
    for key, chunk in grouped:
        if len(chunk) < min_count:
            continue
        key_values = key if isinstance(key, tuple) else (key,)
        entry: dict[str, Any] = {
            column: (None if value is None or (isinstance(value, float) and math.isnan(value)) else str(value))
            for column, value in zip(group_columns, key_values)
        }
        metrics = normalize_group_metric_row(
            binary_metrics(chunk["_label"].tolist(), chunk["_probability"].tolist(), threshold)
        )
        entry.update(metrics)
        results.append(entry)
    return results


def false_positive_categories(
    frame,
    probabilities: Iterable[float],
    threshold: float,
    *,
    category_column: str = "category",
) -> dict[str, int]:
    """Count legitimate messages flagged as spam, grouped by message category.

    This is the product-facing error metric: how often does the model flag
    OTPs, bank alerts, delivery notices, or ordinary Taglish conversation?
    """
    probs = _positive_probabilities(probabilities)
    if len(frame) != len(probs):
        raise ValueError(f"frame and probabilities differ in length ({len(frame)} != {len(probs)})")
    if "label" not in frame.columns:
        raise ValueError("frame must have a label column")
    if category_column not in frame.columns:
        return {}
    counts: dict[str, int] = {}
    for label, probability, category in zip(frame["label"], probs, frame[category_column]):
        if str(label) != "ham":
            continue
        if float(probability) >= float(threshold):
            key = "unknown" if category is None or str(category).strip() == "" else str(category)
            counts[key] = counts.get(key, 0) + 1
    return dict(sorted(counts.items()))


def jsonable(value: Any) -> Any:
    """Recursively convert numpy/scikit-learn/pandas scalars into JSON-safe values."""
    if isinstance(value, dict):
        return {str(key): jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(item) for item in value]
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, np.ndarray):
        return [jsonable(item) for item in value.tolist()]
    
    # Handle pandas Series and DataFrame
    try:
        import pandas as pd
        if isinstance(value, pd.Series):
            return [jsonable(item) for item in value.tolist()]
        if isinstance(value, pd.DataFrame):
            return [jsonable(row) for row in value.to_dict(orient='records')]
    except ImportError:
        pass  # pandas not available, skip pandas-specific handling
    
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            return None
        return value
    return value
