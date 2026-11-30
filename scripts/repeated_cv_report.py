#!/usr/bin/env python3
"""Repeated group-aware cross-validation report (message-free JSON).

Runs the model-selection search over several fixed seeds, then re-scores the
winning estimator on the same group-disjoint folds. The report is a JSON
document of aggregate F1 numbers only: no message text is ever written.
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import numpy as np
from sklearn.base import clone
from sklearn.metrics import f1_score

from src.features import make_feature_transformer, messages_to_frame
from src.model_selection import cv_splits, select_classifier


def run_report(
    frame: Any,
    labels: Sequence[str],
    groups: Sequence[Any] | None,
    *,
    seeds: Sequence[int] = (11, 23, 41),
    text_features: str = "combined",
    n_splits: int = 5,
) -> dict[str, Any]:
    """Return deterministic repeated-CV F1 aggregates for the given seeds.

    The best estimator is chosen per seed with select_classifier; the same
    cv_splits folds are then re-scored so every fold contributes a per-seed F1
    to fold_scores.
    """
    fold_scores: list[float] = []
    per_seed: list[dict[str, Any]] = []
    y = np.asarray(labels)
    for seed in seeds:
        result = select_classifier(
            frame,
            labels,
            groups,
            text_features=text_features,
            seed=seed,
            n_splits=n_splits,
        )
        seed_scores: list[float] = []
        for train_idx, test_idx in cv_splits(
            labels,
            groups,
            n_splits=n_splits,
            seed=seed,
            require_group_isolation=groups is not None,
        ):
            transformer = make_feature_transformer(text_features)
            x_train = transformer.fit_transform(frame.iloc[train_idx])
            x_test = transformer.transform(frame.iloc[test_idx])
            fitted = clone(result.estimator).fit(x_train, y[train_idx])
            seed_scores.append(float(f1_score(y[test_idx], fitted.predict(x_test), pos_label="spam")))
        fold_scores.extend(seed_scores)
        per_seed.append(
            {
                "seed": int(seed),
                "selected": result.name,
                "f1_mean": round(float(np.mean(seed_scores)), 4),
                "f1_std": round(float(np.std(seed_scores)), 4),
            }
        )
    return {
        "seeds": [int(seed) for seed in seeds],
        "f1_mean": round(float(np.mean(fold_scores)), 4),
        "f1_std": round(float(np.std(fold_scores)), 4),
        "fold_scores": [round(float(score), 4) for score in fold_scores],
        "per_seed": per_seed,
    }


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", required=True, help="CSV with message,label,group columns")
    parser.add_argument("--output", required=True, help="Path for the JSON report")
    parser.add_argument("--text-features", default="combined", choices=("word", "combined"))
    parser.add_argument("--n-splits", type=int, default=5)
    parser.add_argument("--seeds", default="11,23,41", help="Comma-separated fixed seeds")
    args = parser.parse_args(argv)

    import pandas as pd

    raw = pd.read_csv(args.data, dtype=str, keep_default_na=False)
    if "group" not in raw.columns:
        raise SystemExit("error: --data must contain a group column")
    frame = messages_to_frame(raw["message"].tolist())
    labels = raw["label"].tolist()
    groups = raw["group"].tolist()
    seeds = [int(part) for part in args.seeds.split(",") if part.strip()]
    report = run_report(
        frame,
        labels,
        groups,
        seeds=seeds,
        text_features=args.text_features,
        n_splits=args.n_splits,
    )
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
