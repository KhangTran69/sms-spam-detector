"""Failure-path tests for artifact-bound monitoring baselines."""

from __future__ import annotations

from pathlib import Path

import pytest

from src.monitor import (
    MAX_BASELINE_BYTES,
    ArtifactBaseline,
    PredictionMonitor,
    prepare_artifact_baseline,
)


def test_prepare_baseline_without_path_is_explicitly_not_configured():
    baseline = prepare_artifact_baseline(
        None,
        model_version="fixture-v1",
        artifact_sha256="a" * 64,
        calibrated=True,
        ensemble_configured=False,
    )

    assert baseline == ArtifactBaseline("fixture-v1", (), "not_configured", None)


def test_prepare_baseline_rejects_malformed_json_without_raising(tmp_path: Path):
    path = tmp_path / "baseline.json"
    path.write_text("{not-json", encoding="utf-8")

    baseline = prepare_artifact_baseline(
        path,
        model_version="fixture-v1",
        artifact_sha256="a" * 64,
        calibrated=True,
        ensemble_configured=False,
    )

    assert baseline.status == "invalid_baseline"
    assert baseline.scores == ()
    assert baseline.source_kind is None


def test_prepare_baseline_rejects_oversized_file_before_json_parse(tmp_path: Path):
    path = tmp_path / "baseline.json"
    path.write_bytes(b" " * (MAX_BASELINE_BYTES + 1))

    baseline = prepare_artifact_baseline(
        path,
        model_version="fixture-v1",
        artifact_sha256="a" * 64,
        calibrated=True,
        ensemble_configured=False,
    )

    assert baseline.status == "invalid_baseline"
    assert baseline.scores == ()


@pytest.mark.parametrize(
    ("calibrated", "ensemble_configured", "artifact_sha256"),
    [
        (False, False, "a" * 64),
        (True, True, "a" * 64),
        (True, False, None),
    ],
)
def test_prepare_baseline_refuses_incompatible_serving_configuration(
    tmp_path: Path, calibrated: bool, ensemble_configured: bool, artifact_sha256: str | None
):
    path = tmp_path / "baseline.json"
    path.write_text('{"scores": [0.5]}', encoding="utf-8")

    baseline = prepare_artifact_baseline(
        path,
        model_version="fixture-v1",
        artifact_sha256=artifact_sha256,
        calibrated=calibrated,
        ensemble_configured=ensemble_configured,
    )

    assert baseline.status == "incompatible_baseline"
    assert baseline.scores == ()


def test_activating_new_baseline_clears_previous_monitor_window():
    monitor = PredictionMonitor(window_size=10, baseline_scores=[0.1] * 50)
    for score in (0.1, 0.2, 0.3):
        monitor.record(score, "ham")
    monitor.record(float("nan"), "spam")

    monitor.activate_artifact_baseline(
        ArtifactBaseline("fixture-v2", (0.8,) * 50, "configured", "synthetic_diagnostic")
    )
    metrics = monitor.get_metrics()

    assert metrics["samples_in_window"] == 0
    assert metrics["rejected_scores"] == 0
    assert metrics["baseline_model_version"] == "fixture-v2"
    assert metrics["baseline_status"] == "configured"
    assert metrics["baseline_source_kind"] == "synthetic_diagnostic"
    assert metrics["drift"]["drift_status"] == "insufficient_data"
