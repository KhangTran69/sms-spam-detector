"""Validation tests for monitor-reference exports during training."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

import src.train as train_module
from src.data import Dataset, DatasetError
from src.train import train


def _dataset(data_kind: str = "synthetic", rows: int = 2) -> Dataset:
    labels = ["ham", "spam"] * (rows // 2)
    frame = pd.DataFrame(
        {
            "label": labels,
            "message": [f"fictional {label} {index}" for index, label in enumerate(labels)],
            "category": ["personal" if label == "ham" else "prize" for label in labels],
            "language": ["en"] * rows,
            "group": [f"{label}-{index}" for index, label in enumerate(labels)],
            "source_file": ["synthetic"] * rows,
            "data_kind": [data_kind] * rows,
        }
    )
    return Dataset(frame=frame, records=[], warnings=[])


def _patch_training_inputs(monkeypatch, dataset: Dataset) -> None:
    monkeypatch.setattr(train_module, "load_training_dataset", lambda *args, **kwargs: dataset)
    monkeypatch.setattr(train_module, "grouped_splits", lambda *args, **kwargs: object())
    monkeypatch.setattr(train_module, "split_dataset", lambda *args, **kwargs: (dataset, dataset, dataset))


def test_monitor_baseline_requires_output_and_source_together(tmp_path: Path, monkeypatch):
    _patch_training_inputs(monkeypatch, _dataset())

    with pytest.raises(DatasetError, match="Specify both monitor baseline output and source kind"):
        train(
            data_path=tmp_path / "unused.csv",
            model_path=tmp_path / "model.pkl",
            monitor_baseline_output=tmp_path / "baseline.json",
            monitor_baseline_source=None,
        )


@pytest.mark.parametrize("collision", ["model", "metadata", "manifest", "custom_metadata", "existing"])
def test_monitor_baseline_output_must_be_a_new_separate_file(tmp_path: Path, monkeypatch, collision: str):
    _patch_training_inputs(monkeypatch, _dataset())
    model_path = tmp_path / "model.pkl"
    output = {
        "model": model_path,
        "metadata": model_path.with_suffix(".metadata.json"),
        "manifest": model_path.with_suffix(".manifest.json"),
        "custom_metadata": tmp_path / "custom.json",
        "existing": tmp_path / "baseline.json",
    }[collision]
    if collision == "existing":
        output.write_text("existing", encoding="utf-8")

    with pytest.raises(DatasetError, match="separate from the model|new file"):
        train(
            data_path=tmp_path / "unused.csv",
            model_path=model_path,
            metadata_output=tmp_path / "custom.json" if collision == "custom_metadata" else None,
            monitor_baseline_output=output,
            monitor_baseline_source="synthetic_diagnostic",
        )


def test_monitor_baseline_parent_must_already_exist(tmp_path: Path, monkeypatch):
    _patch_training_inputs(monkeypatch, _dataset())

    with pytest.raises(DatasetError, match="parent must be an existing private directory"):
        train(
            data_path=tmp_path / "unused.csv",
            model_path=tmp_path / "model.pkl",
            monitor_baseline_output=tmp_path / "missing" / "baseline.json",
            monitor_baseline_source="synthetic_diagnostic",
        )


def test_monitor_baseline_source_must_match_dataset_provenance(tmp_path: Path, monkeypatch):
    _patch_training_inputs(monkeypatch, _dataset(data_kind="unknown"))

    with pytest.raises(DatasetError, match="requires only synthetic development data"):
        train(
            data_path=tmp_path / "unused.csv",
            model_path=tmp_path / "model.pkl",
            monitor_baseline_output=tmp_path / "baseline.json",
            monitor_baseline_source="synthetic_diagnostic",
        )


def test_approved_development_baseline_requires_one_real_provenance_kind(tmp_path: Path, monkeypatch):
    _patch_training_inputs(monkeypatch, _dataset(data_kind="unknown"))

    with pytest.raises(DatasetError, match="single real-data provenance kind"):
        train(
            data_path=tmp_path / "unused.csv",
            model_path=tmp_path / "model.pkl",
            monitor_baseline_output=tmp_path / "baseline.json",
            monitor_baseline_source="approved_development",
        )


def test_monitor_baseline_rejects_unknown_source_kind(tmp_path: Path, monkeypatch):
    _patch_training_inputs(monkeypatch, _dataset())

    with pytest.raises(DatasetError, match="Unknown monitor baseline source kind"):
        train(
            data_path=tmp_path / "unused.csv",
            model_path=tmp_path / "model.pkl",
            monitor_baseline_output=tmp_path / "baseline.json",
            monitor_baseline_source="unknown",
        )


def test_monitor_baseline_requires_fifty_validation_scores(tmp_path: Path, monkeypatch):
    _patch_training_inputs(monkeypatch, _dataset())

    with pytest.raises(DatasetError, match="50"):
        train(
            data_path=tmp_path / "unused.csv",
            model_path=tmp_path / "model.pkl",
            monitor_baseline_output=tmp_path / "baseline.json",
            monitor_baseline_source="synthetic_diagnostic",
        )
