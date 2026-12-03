"""Regression tests for the inference performance benchmark entrypoint."""

from __future__ import annotations

import json
import sys

import pytest

from scripts import benchmark_performance


def test_performance_budget_rejects_slow_p95():
    from scripts.check_performance_budget import check_budget

    result = {"model_load": {"load_time_ms": 100.0}, "single_prediction_latency_ms": {"p95": 50.0}}

    failures = check_budget(result, max_p95_ms=25.0, max_load_ms=500.0)

    assert failures
    assert any("p95" in failure for failure in failures)


def test_performance_budget_accepts_within_budget():
    from scripts.check_performance_budget import check_budget

    result = {"model_load": {"load_time_ms": 100.0}, "single_prediction_latency_ms": {"p95": 10.0}}

    assert check_budget(result, max_p95_ms=25.0, max_load_ms=500.0) == []


def test_missing_model_does_not_train_or_create_artifacts(monkeypatch, tmp_path, capsys):
    model_path = tmp_path / "missing.pkl"
    output_dir = tmp_path / "benchmark-reports"
    monkeypatch.setattr(
        sys,
        "argv",
        ["benchmark_performance.py", "--model", str(model_path), "--output-dir", str(output_dir)],
    )

    assert benchmark_performance.main() == 1
    assert "Model artifact not found" in capsys.readouterr().err
    assert not model_path.exists()
    assert not output_dir.exists()


def test_benchmark_default_model_path_honors_environment(monkeypatch, tmp_path, capsys):
    model_path = tmp_path / "custom-model.pkl"
    monkeypatch.setenv("SMSD_MODEL_PATH", str(model_path))
    monkeypatch.setattr(sys, "argv", ["benchmark_performance.py"])

    assert benchmark_performance.main() == 1
    assert str(model_path) in capsys.readouterr().err
    assert not model_path.exists()


@pytest.mark.parametrize("value", [float("nan"), float("inf"), -1.0, True, "1", None, 10**400])
def test_budget_rejects_invalid_measurements(value):
    from scripts.check_performance_budget import check_budget

    result = {"model_load": {"load_time_ms": value}, "single_prediction_latency_ms": {"p95": value}}
    assert len(check_budget(result)) == 2


@pytest.mark.parametrize("value", [float("nan"), float("inf"), -1.0, 0.0])
def test_budget_rejects_invalid_limits(value):
    from scripts.check_performance_budget import check_budget

    result = {"model_load": {"load_time_ms": 1.0}, "single_prediction_latency_ms": {"p95": 1.0}}
    assert len(check_budget(result, max_p95_ms=value, max_load_ms=value)) == 2


def test_budget_cli_refuses_invalid_report_and_limits(tmp_path, capsys):
    from scripts.check_performance_budget import main

    path = tmp_path / "private-report.json"
    path.write_text(json.dumps({"model_load": {"load_time_ms": 1}, "single_prediction_latency_ms": {"p95": 1}}))
    assert main([str(path)]) == 0
    assert main([str(path), "--max-p95-ms=nan"]) == 2
    path.write_text('{"model_load": {"load_time_ms": NaN}, "single_prediction_latency_ms": {"p95": 1}}')
    assert main([str(path)]) == 1
    path.write_text('{"model_load": {}, "model_load": {"load_time_ms": 1}, "single_prediction_latency_ms": {"p95": 1}}')
    assert main([str(path)]) == 2
    path.write_text("{")
    assert main([str(path)]) == 2
    assert str(path) not in capsys.readouterr().err
