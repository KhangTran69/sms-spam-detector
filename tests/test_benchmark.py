from __future__ import annotations

import os
import subprocess
import time
from argparse import Namespace

import pandas as pd
import pytest

from src.benchmark import _commands, main
from src.data import Dataset
from src.evaluate import _baseline_report
from src.predict import ModelBundle, _score_message, analyze_message, spam_probabilities


def test_benchmark_commands_are_explicit_and_do_not_default_to_hidden_supplements(tmp_path) -> None:
    args = Namespace(
        data=tmp_path / "approved.csv",
        supplement=None,
        holdout=None,
        model_version="candidate-v1",
        seed=17,
        split_by="group",
        text_features="combined",
        threshold_policy="cv-robust",
        val_size=0.15,
        test_size=0.15,
        target_precision=0.95,
        min_recall=0.8,
    )
    train, evaluate = _commands(args, tmp_path / "candidate.pkl", tmp_path / "benchmark.json")

    assert "--no-supplements" in train and "--no-supplements" in evaluate
    assert "--data" in train and str(args.data) in train
    assert "--holdout" in train and "none" in train
    assert "--seed" in train and "17" in train
    assert "--threshold-policy" in train and "cv-robust" in train
    assert "--json-out" in evaluate and str(tmp_path / "benchmark.json") in evaluate
    assert not any("message" in arg.lower() for arg in train + evaluate)


def test_benchmark_rejects_missing_input_before_creating_outputs(tmp_path, capsys) -> None:
    output = tmp_path / "result"
    assert main(["--data", str(tmp_path / "missing.csv"), "--output-dir", str(output)]) == 2
    assert "input file(s) not found" in capsys.readouterr().err
    assert not output.exists()


def test_benchmark_rejects_existing_outputs_without_overwriting(tmp_path, capsys) -> None:
    output = tmp_path / "result"
    output.mkdir()
    (output / "benchmark.json").write_text("protected", encoding="utf-8")
    data = tmp_path / "data.csv"
    data.write_text("label,message\nham,hello\nspam,prize\n", encoding="utf-8")
    assert main(["--data", str(data), "--output-dir", str(output)]) == 2
    assert (output / "benchmark.json").read_text(encoding="utf-8") == "protected"
    assert "already exist" in capsys.readouterr().err


def test_report_includes_same_split_multinomial_baseline_without_message_text() -> None:
    train = Dataset(
        pd.DataFrame(
            {
                "message": ["meeting at noon", "cheap prize offer", "project notes", "claim free gift"],
                "label": ["ham", "spam", "ham", "spam"],
                "group": ["a", "b", "c", "d"],
                "data_kind": ["public"] * 4,
            }
        )
    )
    test = Dataset(
        pd.DataFrame(
            {
                "message": ["ordinary meeting", "claim your prize"],
                "label": ["ham", "spam"],
                "group": ["e", "f"],
                "data_kind": ["synthetic", "synthetic"],
            }
        )
    )

    report = _baseline_report(train, test, text_features="word", seed=42)

    assert report["name"] == "MultinomialNB"
    assert report["fit_split"] == "train"
    assert report["at_threshold"]["support"] == 2
    assert report["by_data_kind"][0]["data_kind"] == "synthetic"
    assert report["by_data_kind"][0]["support"] == 2
    assert "ordinary meeting" not in str(report)


def test_linear_only_p95_latency_stays_within_baseline_noise():
    """Relative headroom check for the linear-only default path.

    Absolute millisecond headroom is noise-dominated: on a loaded runner either
    call can stall for tens of milliseconds and the assertion flips without the
    code changing. The authoritative latency contract is the committed budget
    step in CI - ``scripts/benchmark_performance.py`` followed by
    ``scripts/check_performance_budget.py`` - which measures real inference over
    many iterations deliberately.

    This test therefore owns only the comparative claim (the default path does
    not do materially more work than the legacy path) and is opt-in through
    ``SMSD_TIMING_TESTS=1``. Running it unconditionally in the suite makes it
    fail under parallel load while passing in isolation, which trains readers
    to ignore a failure that could one day be real.
    """
    if os.environ.get("SMSD_TIMING_TESTS") != "1":
        pytest.skip("timed comparison; set SMSD_TIMING_TESTS=1 to run")

    class FixedPipeline:
        classes_ = ["ham", "spam"]

        def predict_proba(self, frame):
            return [[0.6, 0.4] for _ in range(len(frame))]

    bundle = ModelBundle(
        pipeline=FixedPipeline(),
        threshold=0.5,
        metadata={"model_version": "synthetic-latency-fixture", "probability_calibrated": True},
    )
    message = "Synthetic latency fixture https://example.test/inert"

    def legacy_linear_path():
        probability = spam_probabilities(bundle, [message])[0]
        return _score_message(message, probability, bundle)

    for _ in range(5):
        legacy_linear_path()
        analyze_message(message, model=bundle)

    baseline_ms: list[float] = []
    default_ms: list[float] = []
    for _ in range(100):
        started = time.perf_counter()
        legacy_linear_path()
        baseline_ms.append((time.perf_counter() - started) * 1000)

        started = time.perf_counter()
        result = analyze_message(message, model=bundle)
        default_ms.append((time.perf_counter() - started) * 1000)
        assert result["model_path"] == "linear"

    baseline_p95 = sorted(baseline_ms)[94]
    default_p95 = sorted(default_ms)[94]
    assert default_p95 <= baseline_p95 + 5.0


def test_commands_include_multiple_supplements_and_holdout(tmp_path) -> None:
    args = Namespace(
        data=tmp_path / "approved.csv",
        supplement=[[tmp_path / "extra one.csv"], [tmp_path / "extra two.csv"]],
        holdout=tmp_path / "frozen.csv",
        model_version="candidate-v2",
        seed=7,
        split_by="time",
        text_features="word",
        threshold_policy="validation",
        val_size=0.2,
        test_size=0.1,
        target_precision=0.97,
        min_recall=0.75,
    )

    train, evaluate = _commands(args, tmp_path / "candidate.pkl", tmp_path / "benchmark.json")

    assert train[train.index("--supplement") + 1 :][:2] == [
        tmp_path / "extra one.csv",
        tmp_path / "extra two.csv",
    ]
    assert train[train.index("--holdout") + 1] == str(tmp_path / "frozen.csv")
    assert "--no-supplements" not in train
    assert evaluate[evaluate.index("--supplement") + 1 :][:2] == [
        tmp_path / "extra one.csv",
        tmp_path / "extra two.csv",
    ]
    assert evaluate[evaluate.index("--holdout") + 1] == str(tmp_path / "frozen.csv")


@pytest.mark.parametrize(
    ("artifact", "contents"),
    [
        ("candidate.pkl", "model"),
        ("candidate.metadata.json", "metadata"),
        ("candidate.manifest.json", "manifest"),
    ],
)
def test_benchmark_refuses_every_owned_output_path(tmp_path, capsys, artifact: str, contents: str) -> None:
    data = tmp_path / "approved.csv"
    data.write_text("message,label\nSynthetic fixture,ham\n", encoding="utf-8")
    output = tmp_path / "benchmark"
    output.mkdir()
    existing = output / artifact
    existing.write_text(contents, encoding="utf-8")

    result = main(["--data", str(data), "--output-dir", str(output)])

    assert result == 2
    assert existing.read_text(encoding="utf-8") == contents
    assert "choose a new or empty directory" in capsys.readouterr().err
    assert not (output / "benchmark.json").exists()


def test_missing_supplement_or_holdout_is_reported_before_output_creation(tmp_path, capsys) -> None:
    data = tmp_path / "approved.csv"
    data.write_text("message,label\nSynthetic fixture,ham\n", encoding="utf-8")
    missing_supplement = tmp_path / "missing-supplement.csv"
    missing_holdout = tmp_path / "missing-holdout.csv"
    output = tmp_path / "benchmark"

    result = main(
        [
            "--data",
            str(data),
            "--supplement",
            str(missing_supplement),
            "--holdout",
            str(missing_holdout),
            "--output-dir",
            str(output),
        ]
    )

    assert result == 2
    error = capsys.readouterr().err
    assert str(missing_supplement) in error
    assert str(missing_holdout) in error
    assert not output.exists()


def test_benchmark_runs_training_then_evaluation_in_resolved_output(tmp_path, monkeypatch, capsys) -> None:
    data = tmp_path / "approved.csv"
    data.write_text("message,label\nSynthetic fixture,ham\n", encoding="utf-8")
    supplement = tmp_path / "supplement.csv"
    supplement.write_text("message,label\nSynthetic fixture,spam\n", encoding="utf-8")
    output = tmp_path / "new" / "benchmark"
    commands = []

    def run(command, check):
        commands.append((command, check))
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(subprocess, "run", run)

    result = main(
        [
            "--data",
            str(data),
            "--supplement",
            str(supplement),
            "--output-dir",
            str(output),
            "--seed",
            "23",
        ]
    )

    assert result == 0
    assert [list(map(str, command[1:])) for command, _ in commands] == [
        [
            "-m",
            "src.train",
            "--data",
            str(data),
            "--supplement",
            str(supplement),
            "--holdout",
            "none",
            "--output",
            str(output / "candidate.pkl"),
            "--model-version",
            "benchmark-candidate",
            "--seed",
            "23",
            "--split-by",
            "group",
            "--text-features",
            "combined",
            "--threshold-policy",
            "cv-robust",
            "--val-size",
            "0.15",
            "--test-size",
            "0.15",
            "--target-precision",
            "0.95",
            "--min-recall",
            "0.8",
        ],
        [
            "-m",
            "src.evaluate",
            "--data",
            str(data),
            "--supplement",
            str(supplement),
            "--holdout",
            "none",
            "--model",
            str(output / "candidate.pkl"),
            "--plot",
            "none",
            "--json-out",
            str(output / "benchmark.json"),
        ],
    ]
    assert all(check is False for _, check in commands)
    captured = capsys.readouterr()
    assert f"Benchmark report: {output / 'benchmark.json'}" in captured.out
    assert f"Evaluated artifact: {output / 'candidate.pkl'}" in captured.out


def test_training_failure_stops_before_evaluation_and_returns_exit_code(tmp_path, monkeypatch, capsys) -> None:
    data = tmp_path / "approved.csv"
    data.write_text("message,label\nSynthetic fixture,ham\n", encoding="utf-8")
    output = tmp_path / "benchmark"
    commands = []

    def fail_training(command, check):
        commands.append(command)
        return subprocess.CompletedProcess(command, 17)

    monkeypatch.setattr(subprocess, "run", fail_training)

    result = main(["--data", str(data), "--output-dir", str(output)])

    assert result == 17
    assert len(commands) == 1
    assert "src.train" in commands[0]
    assert capsys.readouterr().out == ""


def test_evaluation_failure_returns_its_exit_code_after_training(tmp_path, monkeypatch) -> None:
    data = tmp_path / "approved.csv"
    data.write_text("message,label\nSynthetic fixture,ham\n", encoding="utf-8")
    output = tmp_path / "benchmark"
    return_codes = iter((0, 9))

    def run(command, check):
        return subprocess.CompletedProcess(command, next(return_codes))

    monkeypatch.setattr(subprocess, "run", run)

    assert main(["--data", str(data), "--output-dir", str(output)]) == 9
