"""Development experiments are isolated from frozen evidence and production artifacts."""

from __future__ import annotations

import csv
import hashlib
import json

import pytest

from src.corpus_audit import Corpus, load_corpus
from src.development_study import FROZEN_INPUTS, canonical_message, main, study

ROWS = [
    ("Please bring the blue folder tomorrow", "ham"),
    ("Dinner is ready in the kitchen", "ham"),
    ("Our garden needs watering this morning", "ham"),
    ("The library closes early on Friday", "ham"),
    ("Your appointment moved to Thursday", "ham"),
    ("We can walk home after school", "ham"),
    ("Congratulations on the fictional prize", "spam"),
    ("Exclusive imaginary cash reward", "spam"),
    ("Unsolicited promotional offer awaits", "spam"),
    ("Fictional urgent account warning", "spam"),
    ("Pretend advertisement for a giveaway", "spam"),
    ("Claim the imaginary bonus today", "spam"),
]


def _fixture(tmp_path):
    path = tmp_path / "development.csv"
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["message", "label", "data_kind"])
        writer.writerows([message, label, "synthetic"] for message, label in ROWS)
    return path, hashlib.sha256(path.read_bytes()).hexdigest()


def test_development_study_real_fit_and_paired_formatting(tmp_path, capsys):
    path, digest = _fixture(tmp_path)
    argv = ["--role", "synthetic_training", "--development", str(path), "--approved-sha256", digest, "--folds", "2"]
    assert main(argv) == 0
    raw = capsys.readouterr().out
    report = json.loads(raw)
    assert report["purpose"] == "development_comparison_only"
    assert report["source_sha256"] == digest
    assert len(report["folds"]) == 2
    assert sum(fold["validation_rows"] for fold in report["folds"]) == len(ROWS)
    assert len({fold["sha256"] for fold in report["folds"]}) == 2
    assert len(report["recipes"]) == 4
    for recipe in report["recipes"]:
        assert recipe["metrics"]["support"] == len(ROWS)
        assert recipe["subgroups"]["field_acceptance_established"] is False
        assert recipe["subgroups"]["language"]["other_or_unknown"]["rows"] == len(ROWS)
        if recipe["canonical_input"]:
            assert all(recipe["formatting"][name]["prediction_flips"] == 0 for name in ("uppercase", "whitespace"))
    assert not any(message in raw for message, _ in ROWS)
    assert list(tmp_path.iterdir()) == [path]


def test_canonical_input_is_case_and_whitespace_invariant():
    assert canonical_message("  HÉLLO  WORLD\t") == canonical_message("héllo world")


def test_snapshot_hash_and_frozen_inputs_fail_closed(tmp_path, capsys):
    path, digest = _fixture(tmp_path)
    corpus = load_corpus("synthetic_training", [path])
    with pytest.raises(ValueError, match="fingerprint"):
        study(corpus, "0" * 64)
    frozen = next(iter(FROZEN_INPUTS))
    assert main(["--role", "tagalog", "--development", str(path), "--approved-sha256", frozen]) == 2
    assert capsys.readouterr().out == ""
    assert digest not in capsys.readouterr().err


def test_duplicate_and_conflicting_labels_refused():
    digest = "1" * 64
    corpus = Corpus(
        "synthetic_training",
        ("Test one", "TEST ONE", "Test two", "Test three"),
        ("ham", "spam", "ham", "spam"),
        (digest,),
    )
    with pytest.raises(ValueError, match="duplicates"):
        study(corpus, digest, folds=2)


def test_cross_fold_overlap_prevents_fit(tmp_path, monkeypatch):
    path, digest = _fixture(tmp_path)
    corpus = load_corpus("synthetic_training", [path])
    monkeypatch.setattr(
        "src.development_study.compare_corpora",
        lambda *args: {
            "normalized": {"row_pairs": 0},
            "category_independent_template": {"row_pairs": 0},
            "near_duplicate_pairs_excluding_normalized": 1,
        },
    )
    with pytest.raises(ValueError, match="near-duplicate"):
        study(corpus, digest, folds=2)


def test_declared_campaign_and_template_components_are_transitive():
    from src.development_study import development_groups

    corpus = Corpus(
        "synthetic_training",
        (
            "Fictional routine appointment notice for tomorrow morning only.",
            "Fictional separate delivery information for the parcel.",
            "Fictional routine appointment notice for tomorrow morning only!",
            "Unrelated fictional promotion for a prize.",
        ),
        ("ham", "ham", "ham", "spam"),
        ("fixture",),
        ("campaign-alpha", "campaign-alpha", "campaign-beta", "campaign-gamma"),
    )
    groups = development_groups(corpus)
    assert groups[0] == groups[1] == groups[2]
    assert groups[3] != groups[0]


def test_paired_error_transitions_are_class_specific():
    from src.development_study import error_transitions

    assert error_transitions(
        ["ham", "ham", "spam", "spam"],
        [0.1, 0.9, 0.9, 0.1],
        [0.9, 0.1, 0.1, 0.9],
    ) == {
        "new_false_positives": 1,
        "corrected_false_positives": 1,
        "new_false_negatives": 1,
        "corrected_false_negatives": 1,
    }


def test_development_input_preserves_declared_campaigns(tmp_path):
    path = tmp_path / "development.csv"
    path.write_text(
        "message,label,data_kind,group\nFictional notice,ham,synthetic,Campaign_A\n",
        encoding="utf-8",
    )
    assert load_corpus("synthetic_training", [path]).groups == ("campaign_a",)


@pytest.mark.parametrize(
    ("labels", "first", "second"),
    [
        (["unknown"], [0.2], [0.8]),
        (["ham"], [float("nan")], [0.8]),
        (["spam"], [0.8], [float("inf")]),
        (["ham"], [0.2], [-0.1]),
        (["spam"], [1.1], [0.8]),
    ],
)
def test_paired_error_transitions_refuse_invalid_scores_or_labels(labels, first, second):
    from src.development_study import error_transitions

    with pytest.raises(ValueError, match="invalid"):
        error_transitions(labels, first, second)


@pytest.mark.parametrize("column", ["donation_record_digest", "Consent Version", "consent_active"])
def test_public_or_synthetic_audit_rejects_reclassified_consent_metadata(tmp_path, column):
    path = tmp_path / "development.csv"
    path.write_text(f"message,label,data_kind,{column}\nFictional notice,ham,synthetic,fixture\n", encoding="utf-8")
    with pytest.raises(ValueError, match="normalized public or synthetic"):
        load_corpus("synthetic_training", [path])


@pytest.mark.parametrize(
    ("column", "value"),
    [
        ("source", "donation_intake"),
        ("dataset_id", "local-consented-donation"),
        ("license", "consented-private"),
        ("record_id", "donation_" + "a" * 64),
    ],
)
def test_audit_refuses_remaining_private_derivative_values(tmp_path, column, value):
    path = tmp_path / "relabeled.csv"
    path.write_text(f"message,label,data_kind,{column}\nFictional notice,ham,synthetic,{value}\n")
    with pytest.raises(ValueError, match="Private derivative provenance"):
        load_corpus("synthetic_training", [path])


def test_fixed_subgroup_diagnostics_suppress_sparse_and_use_ham_denominators():
    from src.development_study import subgroup_diagnostics

    labels = ["ham"] * 10 + ["spam"] * 10
    reference = [0.2] * 10 + [0.9] * 10
    scores = [0.8] + [0.2] * 9 + [0.9] * 10
    result = subgroup_diagnostics(
        labels,
        scores,
        reference,
        ["en"] * 20,
        ["otp"] * 10 + ["private_fictional_category"] * 10,
        list(range(20)),
    )
    pooled = result["critical_legitimate_categories"]["otp"]["pooled"]
    assert pooled["rows"] == 10
    assert pooled["false_positives"] == 1
    assert pooled["false_positive_rate"] == 0.1
    assert pooled["versus_unweighted_original"]["new_false_positives"] == 1
    assert result["critical_legitimate_categories"]["delivery"]["pooled"] == {"status": "insufficient_support"}
    assert result["language"]["en"]["support_spam"] == 10
    assert result["language"]["fil"] == {"status": "insufficient_support"}
    assert result["field_acceptance_established"] is False
    assert "private_fictional_category" not in json.dumps(result)


def test_subgroup_diagnostics_do_not_treat_one_campaign_as_independent_support():
    from src.development_study import subgroup_diagnostics

    result = subgroup_diagnostics(
        ["ham"] * 10,
        [0.2] * 10,
        [0.2] * 10,
        ["tl-en"] * 10,
        ["bank_alert"] * 10,
        [0] * 10,
    )
    assert result["critical_legitimate_categories"]["bank_alert"]["pooled"] == {"status": "insufficient_support"}


def test_development_study_refuses_misaligned_metadata(tmp_path):
    from dataclasses import replace

    path, digest = _fixture(tmp_path)
    corpus = load_corpus("synthetic_training", [path])
    with pytest.raises(ValueError, match="subgroup metadata"):
        study(replace(corpus, languages=("en",)), digest, folds=2)
