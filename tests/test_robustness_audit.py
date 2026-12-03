"""Regression checks for paired, message-free formatting diagnostics."""

from __future__ import annotations

import json
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from src.corpus_audit import Corpus, load_corpus
from src.robustness_audit import FORMATS, _mask_trailing_digits, audit, main

FIXTURE = Corpus("synthetic_holdout", ("first private marker", "second private marker"), ("ham", "spam"), ("digest",))

OBFUSCATED = Corpus(
    "synthetic_holdout",
    ("Call 09171234567 now", "Win 100000 pesos at http://bit.ly/x"),
    ("ham", "spam"),
    ("digest",),
)


def test_paired_errors_distinguish_new_and_corrected_errors():
    def score(messages):
        if messages[0].isupper():
            return [0.9, 0.1]
        return [0.1, 0.9]

    result = audit(FIXTURE, score, 0.5)
    assert result["baseline_errors"] == {"fp": 0, "fn": 0}
    uppercase = result["variants"]["uppercase"]
    assert uppercase["changed_rows"] == 2
    assert uppercase["prediction_flips"] == 2
    assert uppercase["error_delta"] == {"fp": 1, "fn": 1}
    assert uppercase["new_errors"] == 2
    assert uppercase["corrected_errors"] == 0
    assert result["variants"]["decomposed_unicode"]["changed_rows"] == 0
    assert "private marker" not in json.dumps(result)


def test_corrections_are_counted_separately():
    result = audit(FIXTURE, lambda rows: [0.1, 0.9] if rows[0].isupper() else [0.9, 0.1], 0.5)
    assert result["variants"]["uppercase"]["corrected_errors"] == 2
    assert result["variants"]["uppercase"]["error_delta"] == {"fp": -1, "fn": -1}


def test_paired_subgroups_reconcile_to_pooled_counts_and_fold_language_aliases():
    corpus = Corpus(
        "synthetic_holdout",
        tuple(f"fictional pairing marker {index}" for index in range(6)),
        ("ham", "spam", "ham", "spam", "ham", "spam"),
        ("digest",),
        languages=("english", "en", "fil", "tl", "taglish", "tl-en"),
        categories=("otp", "bank_phishing", "government", "bank_phishing", "otp", "government_impersonation"),
    )

    def score(rows):
        return [0.9, 0.1, 0.1, 0.9, 0.1, 0.9] if rows[0].isupper() else [0.1, 0.9, 0.9, 0.1, 0.1, 0.9]

    result = audit(corpus, score, 0.5)
    assert set(result["by_language"]) == {"en", "tl", "tl-en"}
    assert result["by_language"]["tl"]["class_counts"] == {"ham": 1, "spam": 1}
    assert result["by_language"]["tl"]["baseline_errors"] == {"fp": 1, "fn": 1}
    assert result["by_language"]["tl"]["variants"]["uppercase"]["corrected_errors"] == 2
    assert result["by_category"]["otp"]["class_counts"] == {"ham": 2, "spam": 0}
    assert result["by_category"]["otp"]["variants"]["uppercase"]["new_errors"] == 1
    for dimension in ("by_language", "by_category"):
        segments = result[dimension].values()
        for label in ("ham", "spam"):
            assert sum(segment["class_counts"][label] for segment in segments) == result["class_counts"][label]
        for name in FORMATS:
            for metric in ("changed_rows", "new_errors", "corrected_errors", "prediction_flips"):
                assert (
                    sum(segment["variants"][name][metric] for segment in segments) == result["variants"][name][metric]
                )
    assert "fictional pairing marker" not in json.dumps(result)


def test_unrecognized_metadata_does_not_echo_and_misalignment_refuses_scoring():
    marker = "private_metadata_marker"
    corpus = replace(FIXTURE, languages=(marker, "en"), categories=(marker, "bank_phishing"))
    score = Mock(return_value=[0.1, 0.9])
    result = audit(corpus, score, 0.5)
    assert result["by_category"]["other_or_unknown"]["class_counts"] == {"ham": 1, "spam": 0}
    assert result["by_language"]["other_or_unknown"]["class_counts"] == {"ham": 1, "spam": 0}
    assert marker not in json.dumps(result)
    score.reset_mock()
    with pytest.raises(ValueError, match="metadata is not aligned"):
        audit(replace(corpus, categories=(marker,)), score, 0.5)
    score.assert_not_called()


@pytest.mark.parametrize("values", [[0.1], [float("nan"), 0.1], [-0.1, 0.5], [0.1, 1.1]])
def test_invalid_predictions_refused(values):
    with pytest.raises(ValueError, match="Invalid score vector"):
        audit(FIXTURE, lambda _: values, 0.5)


@pytest.mark.parametrize("threshold", [0, 1, float("nan")])
def test_invalid_threshold_refused(threshold):
    with pytest.raises(ValueError, match="fixed threshold"):
        audit(FIXTURE, lambda _: [0.1, 0.9], threshold)


def test_non_synthetic_and_single_class_refused():
    for corpus in (
        Corpus("tagalog", FIXTURE.messages, FIXTURE.labels, ("digest",)),
        Corpus("synthetic_holdout", FIXTURE.messages, ("ham", "ham"), ("digest",)),
        Corpus("synthetic_holdout", FIXTURE.messages, ("ham",), ("digest",)),
    ):
        with pytest.raises(ValueError, match="synthetic holdout"):
            audit(corpus, lambda _: [0.1, 0.9], 0.5)


def test_cli_binds_artifact_and_uses_only_tracked_holdout(monkeypatch, capsys):
    fixture_loader = Mock(return_value=FIXTURE)
    monkeypatch.setattr("src.robustness_audit.load_corpus", fixture_loader)
    monkeypatch.setattr(
        "src.robustness_audit.load_model",
        lambda path, identify_artifact: SimpleNamespace(threshold=0.5, artifact_sha256="model-digest"),
    )
    monkeypatch.setattr("src.robustness_audit.spam_probabilities", lambda bundle, messages: [0.1, 0.9])
    assert main(["--model", "trusted.pkl"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["model_sha256"] == "model-digest"
    assert result["class_counts"] == {"ham": 1, "spam": 1}
    assert "hard_negatives" not in result
    assert fixture_loader.call_count == 1
    assert fixture_loader.call_args.args[0] == "synthetic_holdout"
    assert len(fixture_loader.call_args.kwargs["expected_sha256"]) == 64


def test_cli_reports_pinned_challenge_without_pooling_or_changing_holdout(monkeypatch, capsys):
    bundle = SimpleNamespace(threshold=0.5, artifact_sha256="model-digest")
    monkeypatch.setattr("src.robustness_audit.load_model", Mock(return_value=bundle))
    monkeypatch.setattr("src.robustness_audit.spam_probabilities", lambda bundle, rows: [0.1] * len(rows))
    assert main(["--model", "trusted.pkl"]) == 0
    base = json.loads(capsys.readouterr().out)
    assert main(["--model", "trusted.pkl", "--include-hard-negatives"]) == 0
    result = json.loads(capsys.readouterr().out)
    challenge = result.pop("hard_negatives")
    assert result == base
    assert result["class_counts"] == {"ham": 124, "spam": 140}
    assert challenge["source_sha256"] != result["source_sha256"]
    assert challenge["threshold"] == result["threshold"]
    assert challenge["class_counts"] == {"ham": 35, "spam": 0}
    assert challenge["by_category"]["otp"]["class_counts"] == {"ham": 5, "spam": 0}
    assert challenge["by_category"]["government"]["class_counts"] == {"ham": 6, "spam": 0}
    assert {code: item["class_counts"]["ham"] for code, item in challenge["by_language"].items()} == {
        "en": 22,
        "tl": 2,
        "tl-en": 11,
    }


@pytest.mark.parametrize("fixture_name", ["DEFAULT_HOLDOUT", "HARD_NEGATIVES_FIXTURE"])
def test_changed_fixture_is_refused_before_csv_decoding_or_model_loading(tmp_path, monkeypatch, capsys, fixture_name):
    changed = tmp_path / "private-filename.csv"
    changed.write_bytes(b"private parse marker\xff")
    monkeypatch.setattr(f"src.robustness_audit.{fixture_name}", changed)
    loader = Mock()
    monkeypatch.setattr("src.robustness_audit.load_model", loader)
    with pytest.raises(ValueError, match="digest differs"):
        load_corpus("synthetic_holdout", [changed], expected_sha256="0" * 64)
    assert main(["--model", "trusted.pkl", "--include-hard-negatives"]) == 2
    output = capsys.readouterr()
    assert not output.out
    assert "private" not in output.err
    loader.assert_not_called()


def test_cli_error_is_content_free(monkeypatch, capsys):
    def fail(*args, **kwargs):
        raise OSError("private path")

    monkeypatch.setattr("src.robustness_audit.load_corpus", fail)
    assert main(["--model", "trusted.pkl"]) == 2
    output = capsys.readouterr()
    assert output.out == ""
    assert "private path" not in output.err


def test_obfuscation_families_are_reported_with_paired_deltas():
    result = audit(OBFUSCATED, lambda rows: [0.1, 0.9], 0.5)
    families = {"zero_width", "leetspeak", "mixed_script", "masked_numbers"}
    assert families <= set(result["variants"])
    assert len(result["variants"]) >= len(FORMATS)
    for name in families:
        variant = result["variants"][name]
        assert variant["changed_rows"] == 2
        assert set(variant["errors"]) == {"fp", "fn"}
        assert set(variant["error_delta"]) == {"fp", "fn"}


def test_masked_number_family_only_masks_trailing_digits():
    assert _mask_trailing_digits("Call 09171234567 now") == "Call 0917xxxxxxx now"
    assert _mask_trailing_digits("Win 1000 pesos") == "Win 1000 pesos"


def test_obfuscation_audit_stays_content_free():
    payload = json.dumps(audit(OBFUSCATED, lambda rows: [0.1, 0.9], 0.5))
    assert "09171234567" not in payload
    assert "100000" not in payload
    assert "http://bit.ly/x" not in payload
