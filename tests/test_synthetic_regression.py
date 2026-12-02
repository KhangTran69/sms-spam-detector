from __future__ import annotations

import hashlib
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from scripts import check_synthetic_regression as regression
from src.train import train

ROOT = Path(__file__).resolve().parents[1]
SYNTHETIC_BASE = ROOT / "data" / "raw" / "ph_supplement.csv"
SYNTHETIC_SUPPLEMENTS = tuple(ROOT / "data" / "raw" / f"ph_supplement_{index}.csv" for index in range(2, 6))


@pytest.mark.parametrize(("misses", "exit_code", "status"), [(0, 0, "baseline_matched"), (13, 1, "regression")])
def test_synthetic_bank_phishing_comparison_uses_frozen_support(
    tmp_path, monkeypatch, capsys, misses, exit_code, status
):
    pin = "a" * 64
    model = tmp_path / "local-candidate.pkl"
    bundle = SimpleNamespace(threshold=0.50, artifact_sha256=pin)
    monkeypatch.setenv("SMSD_MODEL_SHA256", pin)
    load = Mock(return_value=bundle)
    monkeypatch.setattr(regression, "load_model", load)
    score = Mock(return_value=[0.49] * misses + [0.50] * (24 - misses))
    monkeypatch.setattr(regression, "spam_probabilities", score)

    assert regression.main(["--model", str(model)]) == exit_code
    load.assert_called_once_with(model, identify_artifact=True)
    scored_bundle, scored_messages = score.call_args.args
    assert scored_bundle is bundle
    assert len(scored_messages) == 24
    output = capsys.readouterr().out
    assert json.loads(output) == {
        "report_kind": "synthetic_bank_phishing_regression",
        "status": status,
        "fixture_sha256": regression.FIXTURE_SHA256,
        "model_sha256": pin,
        "threshold": 0.50,
        "support": 24,
        "incumbent_false_negatives": 0,
        "candidate_false_negatives": misses,
    }
    assert all(message not in output for message in scored_messages)
    assert str(model) not in output


def test_hard_negative_diagnostic_reports_only_aggregates_at_the_recorded_threshold(tmp_path, monkeypatch, capsys):
    pin = "a" * 64
    model = tmp_path / "local-candidate.pkl"
    bundle = SimpleNamespace(threshold=0.50, artifact_sha256=pin)
    monkeypatch.setenv("SMSD_MODEL_SHA256", pin)
    load = Mock(return_value=bundle)
    monkeypatch.setattr(regression, "load_model", load)
    score = Mock(side_effect=[[0.50] * 24, [0.49] * 4 + [0.50], [0.51] * 2 + [0.49] * 4])
    monkeypatch.setattr(regression, "spam_probabilities", score)

    assert regression.main(["--model", str(model), "--include-hard-negatives"]) == 0
    load.assert_called_once_with(model, identify_artifact=True)
    assert [len(call.args[1]) for call in score.call_args_list] == [24, 5, 6]
    output = capsys.readouterr().out
    report = json.loads(output)
    assert report["status"] == "baseline_matched"
    assert report["hard_negatives"] == {
        "fixture_sha256": regression.HARD_NEGATIVES_SHA256,
        "by_category": {
            "otp": {"support": 5, "false_positives": 1},
            "government": {"support": 6, "false_positives": 2},
        },
    }
    assert all(message not in output for call in score.call_args_list for message in call.args[1])
    assert str(model) not in output


def test_hard_negative_diagnostic_refuses_a_changed_fixture_before_loading(tmp_path, monkeypatch, capsys):
    changed = tmp_path / "changed.csv"
    changed.write_text("fictional substitute", encoding="utf-8")
    monkeypatch.setattr(regression, "HARD_NEGATIVES_FIXTURE", changed)
    monkeypatch.setenv("SMSD_MODEL_SHA256", "a" * 64)
    load = Mock()
    monkeypatch.setattr(regression, "load_model", load)

    assert regression.main(["--model", "local-candidate.pkl", "--include-hard-negatives"]) == 2
    captured = capsys.readouterr()
    assert not captured.out
    assert json.loads(captured.err) == {"status": "synthetic_regression_check_refused"}
    load.assert_not_called()


@pytest.mark.parametrize("fault", ["changed_fixture", "missing_pin", "changed_threshold"])
def test_synthetic_comparison_refuses_unverified_inputs_before_scoring(tmp_path, monkeypatch, capsys, fault):
    if fault == "missing_pin":
        monkeypatch.delenv("SMSD_MODEL_SHA256", raising=False)
    else:
        monkeypatch.setenv("SMSD_MODEL_SHA256", "a" * 64)
    if fault == "changed_fixture":
        other = tmp_path / "other.csv"
        other.write_text("fictional substitute", encoding="utf-8")
        monkeypatch.setattr(regression, "FIXTURE", other)
    load = Mock(return_value=SimpleNamespace(threshold=0.51))
    score = Mock()
    monkeypatch.setattr(regression, "load_model", load)
    monkeypatch.setattr(regression, "spam_probabilities", score)

    assert regression.main(["--model", "local-candidate.pkl"]) == 2
    captured = capsys.readouterr()
    assert not captured.out
    assert json.loads(captured.err) == {"status": "synthetic_regression_check_refused"}
    assert load.call_count == int(fault == "changed_threshold")
    score.assert_not_called()


def test_current_synthetic_training_pipeline_matches_the_recorded_bank_phishing_baseline(tmp_path, monkeypatch):
    """B1 regression: the current synthetic-trained pipeline must keep all 24 bank-phishing fixtures."""
    model_path = tmp_path / "synthetic-b1-model.pkl"
    train(
        data_path=SYNTHETIC_BASE,
        supplement_path=SYNTHETIC_SUPPLEMENTS,
        holdout_path=None,
        model_path=model_path,
        model_version="synthetic-b1-regression",
        write_metadata=False,
        verbose=False,
    )
    model_sha256 = hashlib.sha256(model_path.read_bytes()).hexdigest()
    monkeypatch.setenv("SMSD_MODEL_SHA256", model_sha256)

    report = regression.check_regression(model_path)

    assert report["fixture_sha256"] == regression.FIXTURE_SHA256
    assert report["model_sha256"] == model_sha256
    assert report["threshold"] == regression.THRESHOLD
    assert report["support"] == 24
    assert report["incumbent_false_negatives"] == 0
    assert report["candidate_false_negatives"] == 0
    assert report["status"] == "baseline_matched"
