from __future__ import annotations

import hashlib
import json
import stat
import string
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest

import src.public_evaluation as public_evaluation
from src import evaluation_plan


def write_dataset(path: Path, rows: list[tuple[str, str, str]]) -> Path:
    path.write_text(
        "label,message,source,category,language,data_kind\n"
        + "".join(
            f'{label},"{message}",{source},{category},{language},{kind}\n'
            for label, message, kind in rows
            for source, category, language in [("fixture", "sms", "fil")]
        ),
        encoding="utf-8",
    )
    return path


def run_report(monkeypatch, tmp_path: Path, rows: list[tuple[str, str, str]]):
    dataset_path = write_dataset(tmp_path / "dataset.csv", rows)
    model_path = tmp_path / "private-model.pkl"
    model_path.write_bytes(b"fixture model bytes")
    bundle = SimpleNamespace(
        version="fixture-v1",
        threshold=0.5,
        metadata={"probability_calibrated": False},
    )
    monkeypatch.setattr(public_evaluation, "load_model", lambda path, identify_artifact=False: bundle)
    monkeypatch.setattr(
        public_evaluation,
        "spam_probabilities",
        lambda _bundle, messages: [0.91 if "spam" in message else 0.12 for message in messages],
    )
    report = public_evaluation.evaluate_public_dataset(
        dataset_path,
        model_path,
        tmp_path / "reports",
        operating_fpr=0.0,
    )
    return report, dataset_path, model_path


def _assert_absent(value: str, container: str) -> None:
    if value in container:
        raise AssertionError("message content unexpectedly appeared in a report")


def _assert_present(value: str, container: str) -> None:
    if value not in container:
        raise AssertionError("expected URL signal was not retained for diagnostic scoring")


def write_consent_dataset(path: Path, row_count: int = 12) -> Path:
    today = datetime.now(UTC).date()
    fields = {
        "data_kind": "consented",
        "source": "synthetic_fixture",
        "consent_verified": "true",
        "consent_active": "true",
        "review_consent": "true",
        "model_research_consent": "true",
        "authorized_to_share": "true",
        "consent_scope": "model_research",
        "consent_version": "test_v1",
        "consent_date": today.isoformat(),
        "retention_until": (today + timedelta(days=90)).isoformat(),
        "reviewer_a_id": "reviewer_a",
        "reviewer_b_id": "reviewer_b",
        "reviewer_a_label_confidence": "high",
        "reviewer_b_label_confidence": "high",
        "adjudicator_id": "",
        "adjudicated_label_confidence": "high",
        "review_status": "adjudicated",
    }
    rows = []
    for index in range(row_count):
        label = "ham" if index % 2 == 0 else "spam"
        scam = "not_suspected" if label == "ham" else "suspected"
        category = "otp_legit" if label == "ham" else "phishing"
        rows.append(
            {
                **fields,
                "label": label,
                "scam_assessment": scam,
                "message": (
                    f"Synthetic {string.ascii_lowercase[index // 26]}{string.ascii_lowercase[index % 26]} "
                    f"reviewed {label} fixture {index}"
                ),
                "source": "synthetic_fixture",
                "category": category,
                "language": "en" if index % 3 else "fil",
                "group": f"campaign_{index:03d}",
                "consent_record_id": f"consent_{index:03d}",
                "received_at": f"{(today - timedelta(days=row_count - index)).isoformat()}T12:00:00Z",
                "reviewer_a_label": label,
                "reviewer_a_scam_assessment": scam,
                "reviewer_b_label": label,
                "reviewer_b_scam_assessment": scam,
                "adjudicated_label": label,
                "adjudicated_scam_assessment": scam,
            }
        )
    pd.DataFrame(rows).to_csv(path, index=False)
    return path


def write_evaluation_plan(
    path: Path,
    dataset_path: Path,
    model_path: Path,
    *,
    training_path: Path | None = None,
    **overrides,
) -> Path:
    plan = {
        "schema_version": 2,
        "registered_at": datetime.now(UTC).isoformat(),
        "intended_use": "Synthetic test fixture only",
        "dataset_sha256": hashlib.sha256(dataset_path.read_bytes()).hexdigest(),
        "training_dataset_sha256": "",
        "training_membership_sha256": "",
        "test_membership_sha256": "",
        "model_sha256": hashlib.sha256(model_path.read_bytes()).hexdigest(),
        "model_version": "fixture-v1",
        "decision_threshold": 0.5,
        "split_method": "chronological_campaign_holdout",
        "campaign_overlap_checked": True,
        "test_split_sealed": True,
        "coverage_rationale": "Fixture-only coverage criteria exercise the readiness gate.",
        "uncertainty_rationale": "Fixture-only limits exercise the confidence interval gate.",
        "minimum_campaign_groups": 2,
        "minimum_coverage": {
            "language": {"en": 1, "fil": 1},
            "category": {"otp_legit": 1, "phishing": 1},
        },
        # Permissive fixture-only bounds exercise the evaluator, not release criteria.
        "performance_rationale": "Fictional fixtures only; no real study acceptance values are implied.",
        "subgroup_error_gates": [
            {
                "dimension": "language",
                "code": "en",
                "metric": "false_negative_rate",
                "minimum_groups": 2,
                "maximum_upper_bound": 1.0,
                "maximum_interval_width": 1.0,
            },
            {
                "dimension": "category",
                "code": "otp_legit",
                "metric": "false_positive_rate",
                "minimum_groups": 2,
                "maximum_upper_bound": 1.0,
                "maximum_interval_width": 1.0,
            },
        ],
        "annotation_quality_gates": {
            "spam_label": {
                "minimum_pairs": 2,
                "minimum_agreement": 0.0,
                "minimum_kappa": 0.0,
                "rationale": "Fictional rehearsal threshold, not a study criterion.",
            },
            "scam_assessment": {
                "minimum_pairs": 2,
                "minimum_agreement": 0.0,
                "minimum_kappa": None,
                "rationale": "Fictional rehearsal permits undefined kappa for a single assessment class.",
            },
        },
        "minimum_valid_cluster_fraction": 0.5,
        "minimum_cluster_lower_bound": {"precision": 0.0, "recall": 0.0, "f1": 0.0},
        "maximum_cluster_upper_bound": {"false_positive_rate": 1.0, "false_negative_rate": 1.0},
        "maximum_cluster_interval_width": {
            "precision": 0.99,
            "recall": 0.99,
            "f1": 0.99,
            "false_positive_rate": 0.99,
            "false_negative_rate": 0.99,
        },
    }
    if training_path is not None:
        training_sha256 = hashlib.sha256(training_path.read_bytes()).hexdigest()
        plan["training_dataset_sha256"] = training_sha256
        plan["training_membership_sha256"] = public_evaluation._membership_fingerprint(
            training_sha256, len(pd.read_csv(training_path))
        )
    plan["test_membership_sha256"] = public_evaluation._membership_fingerprint(
        plan["dataset_sha256"], len(pd.read_csv(dataset_path))
    )
    plan.update(overrides)
    path.write_text(json.dumps(plan), encoding="utf-8")
    return path


def write_consent_splits(tmp_path: Path) -> tuple[Path, Path]:
    complete = write_consent_dataset(tmp_path / "complete-consented.csv", row_count=60)
    frame = pd.read_csv(complete)
    training_path = tmp_path / "consented-training.csv"
    test_path = tmp_path / "consented-test.csv"
    frame.iloc[:40].to_csv(training_path, index=False)
    frame.iloc[40:].to_csv(test_path, index=False)
    return training_path, test_path


def test_report_records_exact_provenance_metrics_and_safe_breakdowns(monkeypatch, tmp_path):
    secret_message = "SECRET SMS TEXT spam transfer funds now"
    rows = [
        ("spam", secret_message, "public"),
        ("spam", "another spam campaign", "public"),
        ("ham", "family lunch", "public"),
        ("ham", "bank otp", "public"),
    ]

    report, dataset_path, model_path = run_report(monkeypatch, tmp_path, rows)

    assert report["dataset"]["kind"] == "public"
    assert report["dataset"]["sha256"] == hashlib.sha256(dataset_path.read_bytes()).hexdigest()
    assert len(report["dataset"]["evaluation_membership_sha256"]) == 64
    assert report["model"]["sha256"] == hashlib.sha256(model_path.read_bytes()).hexdigest()
    assert report["model"]["version"] == "fixture-v1"
    assert report["metrics"]["confusion_matrix"] == {"tp": 2, "fp": 0, "tn": 2, "fn": 0}
    assert report["metrics"]["false_negative_rate"] == 0.0
    assert report["metrics"]["roc_auc"] is not None
    assert report["metrics"]["pr_auc"] is not None
    assert report["calibration"]["bins"]
    assert report["operating_threshold"]["max_false_positive_rate"] == 0.0
    assert report["breakdowns"]["language"]
    assert report["breakdowns"]["source"]
    assert report["breakdowns"]["category"]
    assert "source_revision" in report["run"]
    assert "source_tree_dirty" in report["run"]
    assert report["run"]["configuration"]["decision_threshold"] == 0.5
    assert report["run"]["libraries"]

    json_path = tmp_path / "reports" / "dataset_fixture-v1.json"
    markdown_path = tmp_path / "reports" / "dataset.md"
    serialized = json_path.read_text(encoding="utf-8") + markdown_path.read_text(encoding="utf-8")
    assert json.loads(json_path.read_text(encoding="utf-8"))["model"]["sha256"] == report["model"]["sha256"]
    assert secret_message not in serialized
    assert str(dataset_path) not in serialized
    assert str(model_path) not in serialized


def test_public_diagnostic_can_redact_pii_without_echoing_messages(monkeypatch, tmp_path):
    message = "fixture contact 09171234567 email sample@example.com https://example.com/check"
    dataset_path = write_dataset(
        tmp_path / "dataset.csv",
        [("spam", message, "public"), ("ham", "ordinary fixture", "public")],
    )
    model_path = tmp_path / "fixture-model.pkl"
    model_path.write_bytes(b"synthetic fixture model")
    bundle = SimpleNamespace(version="fixture-v1", threshold=0.5, metadata={"probability_calibrated": False})
    captured_messages: list[str] = []
    monkeypatch.setattr(public_evaluation, "load_model", lambda *args, **kwargs: bundle)

    def score(_bundle, messages):
        captured_messages.extend(messages)
        return [0.9, 0.1]

    monkeypatch.setattr(public_evaluation, "spam_probabilities", score)
    report_dir = tmp_path / "reports"

    report = public_evaluation.evaluate_public_dataset(
        dataset_path,
        model_path,
        report_dir,
        redact_pii=True,
    )

    assert report["status"] == "evaluated"
    pii_report = report["privacy"]["pii_redaction"]
    assert pii_report["enabled"] is True
    assert pii_report["rows_with_findings"] == 1
    assert pii_report["rows_redacted"] == 1
    assert {"phone", "email", "url"} <= set(pii_report["findings_by_category"])
    assert report["dataset"]["sha256"] == hashlib.sha256(dataset_path.read_bytes()).hexdigest()
    assert len(captured_messages) == 2
    from src.privacy.scrub import detect_pii

    remaining_categories = {span.category for span in detect_pii(captured_messages[0])}
    assert remaining_categories <= {"url"}
    _assert_present("https://example.com/check", captured_messages[0])
    serialized = "".join(path.read_text(encoding="utf-8") for path in report_dir.iterdir())
    _assert_absent(message, serialized)


def test_public_pii_redaction_is_rejected_for_sealed_consented_evaluation(tmp_path):
    dataset_path = write_consent_dataset(tmp_path / "consented.csv")

    with pytest.raises(ValueError, match="not allowed for consented evaluation"):
        public_evaluation.evaluate_public_dataset(
            dataset_path,
            tmp_path / "missing-model.pkl",
            tmp_path / "private-reports",
            redact_pii=True,
        )


def test_single_class_dataset_marks_auc_and_fnr_unavailable(monkeypatch, tmp_path):
    rows = [("ham", "legitimate note one", "synthetic"), ("ham", "legitimate note two", "synthetic")]

    report, _, _ = run_report(monkeypatch, tmp_path, rows)

    assert report["metrics"]["roc_auc"] is None
    assert report["metrics"]["pr_auc"] is None
    assert report["metrics"]["false_negative_rate"] is None
    assert report["metrics"]["false_negative_rate_status"] == "unavailable_no_positive_examples"


def test_mixed_provenance_is_rejected_before_reporting(monkeypatch, tmp_path):
    dataset_path = write_dataset(
        tmp_path / "mixed.csv",
        [("spam", "public sample", "public"), ("ham", "synthetic sample", "synthetic")],
    )
    model_path = tmp_path / "model.pkl"
    model_path.write_bytes(b"model")
    monkeypatch.setattr(public_evaluation, "load_model", lambda *args, **kwargs: SimpleNamespace())

    with pytest.raises(ValueError, match="one provenance kind"):
        public_evaluation.evaluate_public_dataset(dataset_path, model_path, tmp_path / "reports")


def test_missing_model_writes_blocked_readiness_report_without_metrics(tmp_path):
    secret_message = "Synthetic fixture only: never include this in reports"
    dataset_path = write_dataset(
        tmp_path / "dataset.csv",
        [("ham", secret_message, "public"), ("spam", "synthetic spam fixture", "public")],
    )
    output_dir = tmp_path / "readiness"

    report = public_evaluation.evaluate_public_dataset(
        dataset_path,
        tmp_path / "missing-model.pkl",
        output_dir,
    )

    assert report["status"] == "blocked"
    assert report["readiness"]["blockers"] == ["model_artifact_missing"]
    assert report["readiness"]["metrics_generated"] is False
    assert report["metrics"] is None
    json_path = output_dir / "dataset_readiness.json"
    markdown_path = output_dir / "dataset_readiness.md"
    serialized = json_path.read_text(encoding="utf-8") + markdown_path.read_text(encoding="utf-8")
    assert secret_message not in serialized
    assert "no performance metrics were generated" in markdown_path.read_text(encoding="utf-8").lower()


def test_readiness_report_keeps_the_hash_of_the_loaded_dataset_snapshot(monkeypatch, tmp_path):
    dataset_path = write_dataset(
        tmp_path / "dataset.csv",
        [
            ("ham", "Synthetic fixture ham", "synthetic"),
            ("spam", "Synthetic fixture spam", "synthetic"),
        ],
    )
    loaded_hash = hashlib.sha256(dataset_path.read_bytes()).hexdigest()
    original_load_dataset = public_evaluation.load_dataset

    def load_then_change_file(path, **kwargs):
        dataset = original_load_dataset(path, **kwargs)
        Path(path).write_text(
            "label,message,source,category,language,data_kind\\nham,Synthetic changed fixture,fixture,sms,en,synthetic\\n",
            encoding="utf-8",
        )
        return dataset

    monkeypatch.setattr(public_evaluation, "load_dataset", load_then_change_file)
    report = public_evaluation.evaluate_public_dataset(
        dataset_path,
        tmp_path / "missing-model.pkl",
        tmp_path / "readiness",
    )

    assert report["dataset"]["sha256"] == loaded_hash
    assert report["dataset"]["rows"] == 2


def test_consented_readiness_report_is_written_with_private_permissions(tmp_path):
    dataset_path = write_consent_dataset(tmp_path / "consented.csv")
    output_dir = tmp_path / "private-reports"

    report = public_evaluation.evaluate_public_dataset(
        dataset_path,
        tmp_path / "missing-model.pkl",
        output_dir,
    )

    assert report["status"] == "blocked"
    assert report["dataset"]["kind"] == "consented"
    assert stat.S_IMODE(output_dir.stat().st_mode) == 0o700
    for path in output_dir.iterdir():
        assert stat.S_IMODE(path.stat().st_mode) == 0o600
    serialized = "".join(path.read_text(encoding="utf-8") for path in output_dir.iterdir())
    assert "Synthetic reviewed fixture message" not in serialized
    assert "campaign_000" not in serialized


def test_consent_evaluation_requires_plan_and_skips_threshold_search(monkeypatch, tmp_path):
    training_path, dataset_path = write_consent_splits(tmp_path)
    model_path = tmp_path / "fixture-model.pkl"
    model_path.write_bytes(b"synthetic fixture model")
    model_hash = hashlib.sha256(model_path.read_bytes()).hexdigest()
    bundle = SimpleNamespace(
        version="fixture-v1",
        threshold=0.5,
        artifact_sha256=model_hash,
        metadata={
            "probability_calibrated": False,
            "threshold_selection": {"decision": {"policy": "validation", "threshold": 0.5}},
            "training_config": {"threshold_policy": "validation", "split_by": "time"},
            "data_sources": [{"sha256": hashlib.sha256(training_path.read_bytes()).hexdigest()}],
            "split": {"method": "chronological_group_holdout", "group_leakage": 0},
        },
    )
    monkeypatch.setattr(public_evaluation, "load_model", lambda *args, **kwargs: bundle)
    monkeypatch.setattr(
        public_evaluation,
        "spam_probabilities",
        lambda _bundle, messages: [0.1 if "ham" in message else 0.9 for message in messages],
    )
    monkeypatch.setattr(
        public_evaluation,
        "_operating_threshold",
        lambda *args, **kwargs: pytest.fail("sealed consented evaluation must not search thresholds"),
    )
    plan_path = write_evaluation_plan(
        tmp_path / "plan.json",
        dataset_path,
        model_path,
        training_path=training_path,
    )

    report = public_evaluation.evaluate_public_dataset(
        dataset_path,
        model_path,
        tmp_path / "private-reports",
        training_data_path=training_path,
        evaluation_plan_path=plan_path,
    )

    assert report["status"] == "evaluated"
    assert report["evaluation_plan"]["sha256"] == hashlib.sha256(plan_path.read_bytes()).hexdigest()
    assert report["performance_acceptance"]["status"] == "met"
    assert report["subgroup_acceptance"]["status"] == "met"
    assert report["split_inputs"]["annotation_quality"]["spam_label"]["met"] is True
    assert report["operating_threshold"]["status"] == "not_run_sealed_consent_evaluation"
    assert report["metrics"]["campaign_bootstrap_95"]["available"] is True
    assert "false_negative_rate" in report["metrics"]["campaign_bootstrap_95"]["intervals"]
    serialized = "".join(path.read_text(encoding="utf-8") for path in (tmp_path / "private-reports").iterdir())
    assert "Synthetic reviewed fixture" not in serialized


def test_consent_evaluation_blocks_coverage_below_preregistered_plan(monkeypatch, tmp_path):
    training_path, dataset_path = write_consent_splits(tmp_path)
    model_path = tmp_path / "fixture-model.pkl"
    model_path.write_bytes(b"synthetic fixture model")
    model_hash = hashlib.sha256(model_path.read_bytes()).hexdigest()
    bundle = SimpleNamespace(
        version="fixture-v1",
        threshold=0.5,
        artifact_sha256=model_hash,
        metadata={
            "probability_calibrated": False,
            "threshold_selection": {"decision": {"policy": "validation", "threshold": 0.5}},
            "training_config": {"threshold_policy": "validation", "split_by": "time"},
            "data_sources": [{"sha256": hashlib.sha256(training_path.read_bytes()).hexdigest()}],
            "split": {"method": "chronological_group_holdout", "group_leakage": 0},
        },
    )
    monkeypatch.setattr(public_evaluation, "load_model", lambda *args, **kwargs: bundle)
    monkeypatch.setattr(
        public_evaluation,
        "spam_probabilities",
        lambda *args, **kwargs: pytest.fail("coverage must be checked before scoring"),
    )
    plan_path = write_evaluation_plan(
        tmp_path / "plan.json",
        dataset_path,
        model_path,
        training_path=training_path,
        minimum_coverage={"language": {"fil": 100}, "category": {"phishing": 1}},
    )

    report = public_evaluation.evaluate_public_dataset(
        dataset_path,
        model_path,
        tmp_path / "private-reports",
        training_data_path=training_path,
        evaluation_plan_path=plan_path,
    )

    assert report["status"] == "blocked"
    assert "language_coverage_below_plan" in report["readiness"]["blockers"]
    assert report["metrics"] is None


def test_consent_evaluation_blocks_cross_split_campaign_leakage(monkeypatch, tmp_path):
    training_path, dataset_path = write_consent_splits(tmp_path)
    training = pd.read_csv(training_path)
    training.loc[0, "group"] = "campaign_040"
    training.to_csv(training_path, index=False)
    model_path = tmp_path / "fixture-model.pkl"
    model_path.write_bytes(b"synthetic fixture model")
    model_hash = hashlib.sha256(model_path.read_bytes()).hexdigest()
    bundle = SimpleNamespace(
        version="fixture-v1",
        threshold=0.5,
        artifact_sha256=model_hash,
        metadata={
            "probability_calibrated": False,
            "threshold_selection": {"decision": {"policy": "validation", "threshold": 0.5}},
            "training_config": {"threshold_policy": "validation", "split_by": "time"},
            "data_sources": [{"sha256": hashlib.sha256(training_path.read_bytes()).hexdigest()}],
            "split": {"method": "chronological_group_holdout", "group_leakage": 0},
        },
    )
    monkeypatch.setattr(public_evaluation, "load_model", lambda *args, **kwargs: bundle)
    monkeypatch.setattr(
        public_evaluation,
        "spam_probabilities",
        lambda *args, **kwargs: pytest.fail("campaign leakage must block before scoring"),
    )
    plan_path = write_evaluation_plan(
        tmp_path / "plan.json",
        dataset_path,
        model_path,
        training_path=training_path,
    )

    report = public_evaluation.evaluate_public_dataset(
        dataset_path,
        model_path,
        tmp_path / "private-reports",
        training_data_path=training_path,
        evaluation_plan_path=plan_path,
    )

    assert report["status"] == "blocked"
    assert "campaign_group_overlap_across_splits" in report["readiness"]["blockers"]
    assert report["metrics"] is None


def test_private_readiness_output_refuses_repository_root_and_shared_directory(tmp_path):
    dataset_path = write_consent_dataset(tmp_path / "private-participant-named-file.csv")
    model_path = tmp_path / "missing-model.pkl"

    with pytest.raises(ValueError, match="outside the repository or under ignored"):
        public_evaluation.evaluate_public_dataset(dataset_path, model_path, public_evaluation.ROOT)

    shared_directory = tmp_path / "shared-reports"
    shared_directory.mkdir(mode=0o755)
    shared_directory.chmod(0o755)
    with pytest.raises(ValueError, match="restrictive permissions"):
        public_evaluation.evaluate_public_dataset(dataset_path, model_path, shared_directory)
    assert stat.S_IMODE(shared_directory.stat().st_mode) == 0o755


def test_consent_evaluation_is_claimed_once_before_scoring(monkeypatch, tmp_path):
    training_path, dataset_path = write_consent_splits(tmp_path)
    model_path = tmp_path / "fixture-model.pkl"
    model_path.write_bytes(b"synthetic fixture model")
    model_hash = hashlib.sha256(model_path.read_bytes()).hexdigest()
    bundle = SimpleNamespace(
        version="fixture-v1",
        threshold=0.5,
        artifact_sha256=model_hash,
        metadata={
            "probability_calibrated": False,
            "threshold_selection": {"decision": {"policy": "validation", "threshold": 0.5}},
            "training_config": {"threshold_policy": "validation", "split_by": "time"},
            "data_sources": [{"sha256": hashlib.sha256(training_path.read_bytes()).hexdigest()}],
            "split": {"method": "chronological_group_holdout", "group_leakage": 0},
        },
    )
    score_calls = []
    monkeypatch.setattr(public_evaluation, "load_model", lambda *args, **kwargs: bundle)
    monkeypatch.setattr(
        public_evaluation,
        "spam_probabilities",
        lambda _bundle, messages: (
            score_calls.append(len(messages)) or [0.1 if "ham" in item else 0.9 for item in messages]
        ),
    )
    plan_path = write_evaluation_plan(
        tmp_path / "plan.json",
        dataset_path,
        model_path,
        training_path=training_path,
    )
    output_dir = tmp_path / "private-reports"

    first = public_evaluation.evaluate_public_dataset(
        dataset_path,
        model_path,
        output_dir,
        training_data_path=training_path,
        evaluation_plan_path=plan_path,
    )
    second = public_evaluation.evaluate_public_dataset(
        dataset_path,
        model_path,
        tmp_path / "alternate-private-reports",
        training_data_path=training_path,
        evaluation_plan_path=plan_path,
    )

    assert first["status"] == "evaluated"
    assert second["status"] == "blocked"
    assert "sealed_evaluation_already_attempted" in second["readiness"]["blockers"]
    assert second["metrics"] is None
    assert len(score_calls) == 1
    attempt_path = (
        dataset_path.parent / f".{hashlib.sha256(dataset_path.read_bytes()).hexdigest()}.sealed-evaluation-attempt.json"
    )
    attempt = json.loads(attempt_path.read_text(encoding="utf-8"))
    assert attempt["dataset_sha256"] == hashlib.sha256(dataset_path.read_bytes()).hexdigest()
    assert attempt["model_sha256"] == model_hash
    assert attempt["evaluation_plan_sha256"] == hashlib.sha256(plan_path.read_bytes()).hexdigest()


def test_incomplete_plan_returns_content_free_readiness_without_scoring(monkeypatch, tmp_path):
    training_path, dataset_path = write_consent_splits(tmp_path)
    model_path = tmp_path / "fixture-model.pkl"
    model_path.write_bytes(b"synthetic fixture model")
    model_hash = hashlib.sha256(model_path.read_bytes()).hexdigest()
    bundle = SimpleNamespace(
        version="fixture-v1",
        threshold=0.5,
        artifact_sha256=model_hash,
        metadata={
            "probability_calibrated": False,
            "threshold_selection": {"decision": {"policy": "validation", "threshold": 0.5}},
            "training_config": {"threshold_policy": "validation", "split_by": "time"},
            "data_sources": [{"sha256": hashlib.sha256(training_path.read_bytes()).hexdigest()}],
            "split": {"method": "chronological_group_holdout", "group_leakage": 0},
        },
    )
    secret_fixture = "Synthetic fixture text must never be reported"
    monkeypatch.setattr(public_evaluation, "load_model", lambda *args, **kwargs: bundle)
    monkeypatch.setattr(
        public_evaluation,
        "spam_probabilities",
        lambda *args, **kwargs: pytest.fail("an incomplete pre-registration must block before scoring"),
    )
    plan_path = write_evaluation_plan(
        tmp_path / "incomplete-plan.json",
        dataset_path,
        model_path,
        training_path=training_path,
        coverage_rationale="",
    )
    output_dir = tmp_path / "private-readiness"

    report = public_evaluation.evaluate_public_dataset(
        dataset_path,
        model_path,
        output_dir,
        training_data_path=training_path,
        evaluation_plan_path=plan_path,
    )

    assert report["status"] == "blocked"
    assert "evaluation_plan_acceptance_rationale_missing" in report["readiness"]["blockers"]
    assert report["metrics"] is None
    serialized = "".join(path.read_text(encoding="utf-8") for path in output_dir.iterdir())
    assert secret_fixture not in serialized
    assert "Synthetic " not in serialized


def test_excessive_cluster_uncertainty_returns_content_free_readiness(monkeypatch, tmp_path):
    training_path, dataset_path = write_consent_splits(tmp_path)
    model_path = tmp_path / "fixture-model.pkl"
    model_path.write_bytes(b"synthetic fixture model")
    model_hash = hashlib.sha256(model_path.read_bytes()).hexdigest()
    bundle = SimpleNamespace(
        version="fixture-v1",
        threshold=0.5,
        artifact_sha256=model_hash,
        metadata={
            "probability_calibrated": False,
            "threshold_selection": {"decision": {"policy": "validation", "threshold": 0.5}},
            "training_config": {"threshold_policy": "validation", "split_by": "time"},
            "data_sources": [{"sha256": hashlib.sha256(training_path.read_bytes()).hexdigest()}],
            "split": {"method": "chronological_group_holdout", "group_leakage": 0},
        },
    )
    secret_fixture = "Synthetic fixture text must never be reported"
    monkeypatch.setattr(public_evaluation, "load_model", lambda *args, **kwargs: bundle)
    monkeypatch.setattr(
        public_evaluation,
        "spam_probabilities",
        lambda _bundle, messages: [0.1 if "ham" in item else 0.9 for item in messages],
    )
    monkeypatch.setattr(
        public_evaluation,
        "campaign_bootstrap_intervals",
        lambda *args, **kwargs: {
            "available": True,
            "intervals": {
                "precision": [0.0, 1.0],
                "recall": [0.0, 1.0],
                "f1": [0.0, 1.0],
                "false_positive_rate": [0.0, 1.0],
                "false_negative_rate": [0.0, 1.0],
            },
        },
    )
    plan_path = write_evaluation_plan(
        tmp_path / "strict-plan.json",
        dataset_path,
        model_path,
        training_path=training_path,
        maximum_cluster_interval_width={
            "precision": 0.2,
            "recall": 0.2,
            "f1": 0.2,
            "false_positive_rate": 0.2,
            "false_negative_rate": 0.2,
        },
    )
    output_dir = tmp_path / "private-uncertainty"

    report = public_evaluation.evaluate_public_dataset(
        dataset_path,
        model_path,
        output_dir,
        training_data_path=training_path,
        evaluation_plan_path=plan_path,
    )

    assert report["status"] == "blocked"
    assert "campaign_uncertainty_precision_below_plan" in report["readiness"]["blockers"]
    assert report["metrics"] is None
    serialized = "".join(path.read_text(encoding="utf-8") for path in output_dir.iterdir())
    assert secret_fixture not in serialized
    assert "Synthetic " not in serialized


def test_registered_performance_bounds_report_failure_without_retuning():
    plan = {
        "minimum_cluster_lower_bound": {"precision": 0.9, "recall": 0.8, "f1": 0.85},
        "maximum_cluster_upper_bound": {"false_positive_rate": 0.02, "false_negative_rate": 0.2},
    }
    intervals = {
        "precision": [0.91, 0.99],
        "recall": [0.75, 0.95],
        "f1": [0.85, 0.97],
        "false_positive_rate": [0.0, 0.03],
        "false_negative_rate": [0.05, 0.2],
    }
    result = public_evaluation._performance_gate_results(plan, intervals)
    assert result["status"] == "not_met"
    assert result["metrics"]["precision"]["met"]
    assert not result["metrics"]["recall"]["met"]
    assert not result["metrics"]["false_positive_rate"]["met"]
    assert result["metrics"]["false_negative_rate"]["met"]


def test_subgroup_gates_use_class_eligible_groups_and_report_unmet_bound():
    frame = pd.DataFrame(
        {
            "language": ["en"] * 4,
            "category": ["otp_legit", "otp_legit", "phishing", "phishing"],
            "label": ["ham", "ham", "spam", "spam"],
            "group": ["a", "b", "c", "d"],
        }
    )
    gate = {
        "dimension": "category",
        "code": "otp_legit",
        "metric": "false_positive_rate",
        "minimum_groups": 2,
        "maximum_upper_bound": 0.1,
        "maximum_interval_width": 1.0,
    }
    language_gate = {**gate, "dimension": "language", "code": "en", "metric": "false_negative_rate"}
    gates = [gate, language_gate]
    assert evaluation_plan.valid_subgroup_gates(gates)
    assert not evaluation_plan.valid_subgroup_gates([gate, gate])
    plan = {"subgroup_error_gates": gates, "minimum_valid_cluster_fraction": 0.5}
    result = public_evaluation._subgroup_gate_results(frame, [0.9, 0.9, 0.9, 0.9], 0.5, plan)
    assert result["status"] == "not_met"
    assert result["gates"][0]["eligible_rows"] == 2
    assert result["gates"][0]["interval"] == [1.0, 1.0]
    assert result["gates"][1]["status"] == "met"
    gate["minimum_groups"] = 3
    result = public_evaluation._subgroup_gate_results(frame, [0.9] * 4, 0.5, plan)
    assert result["status"] == "insufficient_evidence"


def test_annotation_gate_rejects_unavailable_or_insufficient_agreement():
    from src.dataset_loading import Dataset, FileRecord

    frame = pd.DataFrame({"label": ["ham", "spam"]})
    record = FileRecord(
        path="fixture",
        role="holdout",
        sha256="fixture",
        rows_in=2,
        rows_loaded=2,
        duplicates_removed=0,
        review_quality={
            "spam_label": {"paired_rows": 2, "agreement": 0.5, "cohen_kappa": 0.0},
            "scam_assessment": {"paired_rows": 2, "agreement": 1.0, "cohen_kappa": None},
        },
    )
    gate = {
        "minimum_pairs": 2,
        "minimum_agreement": 0.8,
        "minimum_kappa": 0.5,
        "rationale": "Fictional gate to exercise the failure path.",
    }
    plan = {"annotation_quality_gates": {"spam_label": gate, "scam_assessment": gate.copy()}}
    assert evaluation_plan.valid_annotation_gates(plan["annotation_quality_gates"])
    diagnostics, blockers = public_evaluation._annotation_gate_diagnostics(Dataset(frame, [record]), plan)
    assert blockers == ["annotation_quality_below_plan"]
    assert diagnostics["spam_label"]["met"] is False
    assert diagnostics["scam_assessment"]["met"] is False
    assert "review_quality" not in record.as_dict()


@pytest.mark.parametrize(
    "overrides,blocker",
    [
        ({"intended_use": ""}, "evaluation_plan_intended_use_missing"),
        ({"coverage_rationale": "short"}, "evaluation_plan_acceptance_rationale_missing"),
        ({"registered_at": "invalid"}, "evaluation_plan_registration_time_invalid"),
        ({"registered_at": "2026-01-01"}, "evaluation_plan_registration_time_invalid"),
        ({"dataset_sha256": "wrong"}, "evaluation_plan_dataset_hash_mismatch"),
        ({"training_dataset_sha256": "wrong"}, "evaluation_plan_training_hash_mismatch"),
        ({"training_membership_sha256": "wrong"}, "evaluation_plan_training_membership_mismatch"),
        ({"test_membership_sha256": "wrong"}, "evaluation_plan_test_membership_mismatch"),
        ({"model_sha256": "wrong"}, "evaluation_plan_model_hash_mismatch"),
        ({"model_version": "wrong"}, "evaluation_plan_model_version_mismatch"),
        ({"decision_threshold": True}, "evaluation_plan_threshold_mismatch"),
        ({"decision_threshold": 10**500}, "evaluation_plan_threshold_mismatch"),
        ({"decision_threshold": 0.6}, "evaluation_plan_threshold_mismatch"),
        ({"split_method": "random"}, "evaluation_plan_campaign_time_split_required"),
        ({"campaign_overlap_checked": False}, "evaluation_plan_campaign_overlap_not_verified"),
        ({"test_split_sealed": False}, "evaluation_plan_test_set_not_sealed"),
        ({"minimum_campaign_groups": True}, "evaluation_plan_campaign_group_minimum_invalid"),
        ({"minimum_coverage": []}, "evaluation_plan_coverage_requirements_invalid"),
        (
            {"minimum_coverage": {"language": {}, "category": {"otp": 1}}},
            "evaluation_plan_coverage_requirements_invalid",
        ),
        (
            {"minimum_coverage": {"language": {"fil": True}, "category": {"otp": 1}}},
            "evaluation_plan_coverage_requirements_invalid",
        ),
        ({"maximum_cluster_interval_width": {}}, "evaluation_plan_uncertainty_requirements_invalid"),
        ({"minimum_valid_cluster_fraction": 0}, "evaluation_plan_valid_replicate_fraction_invalid"),
        ({"minimum_cluster_lower_bound": {}}, "evaluation_plan_performance_bounds_invalid"),
        ({"annotation_quality_gates": {}}, "evaluation_plan_annotation_gates_invalid"),
        ({"subgroup_error_gates": []}, "evaluation_plan_subgroup_gates_invalid"),
    ],
)
def test_preregistered_plan_rejects_individual_invalid_fields(tmp_path, overrides, blocker):
    training, dataset = write_consent_splits(tmp_path)
    model = tmp_path / "fixture.pkl"
    model.write_bytes(b"fictional artifact")
    path = write_evaluation_plan(tmp_path / "plan.json", dataset, model, training_path=training)
    valid = json.loads(path.read_text(encoding="utf-8"))
    expected = {
        "dataset_sha256": valid["dataset_sha256"],
        "training_sha256": valid["training_dataset_sha256"],
        "training_membership_sha256": valid["training_membership_sha256"],
        "test_membership_sha256": valid["test_membership_sha256"],
        "model_sha256": valid["model_sha256"],
        "model_version": valid["model_version"],
        "threshold": valid["decision_threshold"],
    }
    accepted, blockers = public_evaluation._validate_consent_evaluation_plan(path, **expected)
    assert accepted is not None and not blockers
    valid.update(overrides)
    path.write_text(json.dumps(valid), encoding="utf-8")
    accepted, blockers = public_evaluation._validate_consent_evaluation_plan(path, **expected)
    assert accepted is None
    assert blocker in blockers


def test_public_cli_reports_blocked_without_metrics(monkeypatch, capsys):
    monkeypatch.setattr(
        public_evaluation,
        "evaluate_public_dataset",
        lambda *args, **kwargs: {
            "status": "blocked",
            "dataset": {"name": "fixture"},
            "readiness": {"blockers": ["evaluation_plan_missing"]},
            "metrics": None,
        },
    )
    assert public_evaluation.main(["--dataset", "fixture.csv", "--model", "fixture.pkl"]) == 2
    result = json.loads(capsys.readouterr().out)
    assert result == {
        "status": "blocked",
        "dataset": "fixture",
        "blockers": ["evaluation_plan_missing"],
        "metrics_generated": False,
    }


def test_coverage_uses_legitimate_critical_classes_and_actual_top_three_spam_categories():
    frame = pd.DataFrame(
        {
            "label": ["spam", "ham", "spam", "spam", "spam"],
            "category": ["otp", "bank_alert", "prize", "promo", "investment"],
            "language": ["en"] * 5,
            "group": ["a", "b", "c", "d", "e"],
        }
    )
    dataset = SimpleNamespace(frame=frame, groups=frame["group"].tolist())
    plan = {
        "minimum_coverage": {"language": {"en": 1}, "category": {"otp": 1, "spam_top3": 3}},
        "subgroup_error_gates": [],
        "minimum_campaign_groups": 1,
    }
    diagnostic, blockers = public_evaluation._consented_coverage_diagnostics(dataset, plan)
    assert diagnostic["coverage_counts"]["category"]["otp"] == 1
    assert diagnostic["legitimate_category_counts"]["otp"] == 0
    assert diagnostic["spam_top3_count"] == 3
    assert blockers == ["category_coverage_below_plan"]
    plan["minimum_coverage"]["category"] = {"bank_alert": 1, "spam_top3": 3}
    assert public_evaluation._consented_coverage_diagnostics(dataset, plan)[1] == []


def test_model_provenance_refuses_unregistered_additional_training_input():
    digest = "a" * 64
    bundle = SimpleNamespace(
        threshold=0.5,
        metadata={
            "training_config": {"split_by": "time", "threshold_policy": "validation"},
            "threshold_selection": {"decision": {"policy": "validation", "threshold": 0.5}},
            "split": {"method": "chronological_group_holdout", "group_leakage": 0},
            "data_sources": [{"sha256": digest}, {"sha256": "b" * 64}],
        },
    )
    assert public_evaluation._model_provenance_blockers(bundle, digest) == ["model_unregistered_training_sources"]
    bundle.metadata["data_sources"].pop()
    assert public_evaluation._model_provenance_blockers(bundle, digest) == []


def test_run_metadata_and_descriptive_helpers_fail_safely(monkeypatch):
    import importlib.metadata

    def unavailable(*args, **kwargs):
        raise OSError("synthetic command failure")

    def missing_distribution(_name):
        raise importlib.metadata.PackageNotFoundError

    monkeypatch.setattr(public_evaluation.subprocess, "run", unavailable)
    monkeypatch.setattr(public_evaluation.importlib.metadata, "version", missing_distribution)
    metadata = public_evaluation._run_metadata()
    assert metadata["source_revision"] is None
    assert metadata["source_tree_dirty"] is None
    assert set(metadata["libraries"].values()) == {"unknown"}
    assert public_evaluation._safe_slug("!!!", fallback="unknown-model") == "unknown-model"
    assert public_evaluation._wilson_interval(0, 0) is None
    assert public_evaluation._operating_threshold(["spam"], [0.9], 0.05)["status"] == ("unavailable_no_ham_examples")
    assert public_evaluation._operating_threshold(["ham", "spam"], [1.0, 1.0], 0.0)["status"] == (
        "unavailable_no_threshold_meets_observed_bound"
    )


def test_preregistered_plan_read_and_schema_failures_are_content_free(tmp_path):
    kwargs = {
        "dataset_sha256": "dataset",
        "training_sha256": "training",
        "training_membership_sha256": "training-membership",
        "test_membership_sha256": "test-membership",
        "model_sha256": "model",
        "model_version": "fixture-v1",
        "threshold": 0.5,
    }
    assert public_evaluation._validate_consent_evaluation_plan(None, **kwargs) == (
        None,
        ["evaluation_plan_missing"],
    )
    assert public_evaluation._validate_consent_evaluation_plan(tmp_path / "missing.json", **kwargs) == (
        None,
        ["evaluation_plan_unavailable"],
    )

    malformed = tmp_path / "malformed.json"
    malformed.write_text("{not json", encoding="utf-8")
    assert public_evaluation._validate_consent_evaluation_plan(malformed, **kwargs) == (
        None,
        ["evaluation_plan_unavailable"],
    )
    malformed.write_bytes(b"\xff")
    assert public_evaluation._validate_consent_evaluation_plan(malformed, **kwargs) == (
        None,
        ["evaluation_plan_unavailable"],
    )
    malformed.write_text("[]", encoding="utf-8")
    assert public_evaluation._validate_consent_evaluation_plan(malformed, **kwargs) == (
        None,
        ["evaluation_plan_invalid"],
    )


def test_annotation_gate_validation_rejects_each_malformed_field():
    valid_gate = {
        "minimum_pairs": 2,
        "minimum_agreement": 0.8,
        "minimum_kappa": 0.5,
        "rationale": "Synthetic fixture criterion with an explicit rationale.",
    }
    assert evaluation_plan.valid_annotation_gates(
        {"spam_label": valid_gate, "scam_assessment": {**valid_gate, "minimum_kappa": None}}
    )

    mutations = [
        lambda gates: gates["spam_label"].pop("rationale"),
        lambda gates: gates["spam_label"].update(minimum_pairs=True),
        lambda gates: gates["spam_label"].update(minimum_agreement=True),
        lambda gates: gates["spam_label"].update(minimum_kappa=None),
        lambda gates: gates["spam_label"].update(minimum_kappa=1.1),
        lambda gates: gates["spam_label"].update(rationale="short"),
    ]
    for mutate in mutations:
        gates = {"spam_label": valid_gate.copy(), "scam_assessment": valid_gate.copy()}
        mutate(gates)
        assert not evaluation_plan.valid_annotation_gates(gates)
    assert not evaluation_plan.valid_annotation_gates([])


def test_subgroup_gate_validation_rejects_invalid_dimensions_codes_and_bounds():
    import copy

    valid = [
        {
            "dimension": "language",
            "code": "en",
            "metric": "false_negative_rate",
            "minimum_groups": 2,
            "maximum_upper_bound": 0.5,
            "maximum_interval_width": 0.5,
        },
        {
            "dimension": "category",
            "code": "otp_legit",
            "metric": "false_positive_rate",
            "minimum_groups": 2,
            "maximum_upper_bound": 0.5,
            "maximum_interval_width": 0.5,
        },
    ]
    assert evaluation_plan.valid_subgroup_gates(valid)
    assert not evaluation_plan.valid_subgroup_gates({})

    mutations = [
        lambda gates: gates[0].pop("code"),
        lambda gates: gates[0].update(code="unknown"),
        lambda gates: gates[0].update(minimum_groups=True),
        lambda gates: gates[0].update(maximum_upper_bound=True),
        lambda gates: gates[0].update(maximum_interval_width=0),
        lambda gates: gates[1].update(dimension="language"),
    ]
    for mutate in mutations:
        gates = copy.deepcopy(valid)
        mutate(gates)
        assert not evaluation_plan.valid_subgroup_gates(gates)


def test_development_split_diagnostics_report_overlap_labels_and_chronology():
    from src.dataset_loading import Dataset

    development = Dataset(
        pd.DataFrame(
            {
                "message": ["shared template 123", "development only"],
                "label": ["ham", "ham"],
                "data_kind": ["public", "synthetic"],
                "group": ["shared-campaign", "development"],
                "received_at": [None, None],
            }
        )
    )
    evaluation = Dataset(
        pd.DataFrame(
            {
                "message": ["shared template 123", "evaluation only"],
                "label": ["spam", "spam"],
                "data_kind": ["consented", "consented"],
                "group": ["shared-campaign", "evaluation"],
                "received_at": ["2026-01-01T00:00:00Z", "2026-01-02T00:00:00Z"],
            }
        )
    )
    diagnostics, blockers = public_evaluation._consented_development_diagnostics(
        development,
        evaluation,
        development_sha256="development-sha",
        evaluation_sha256="evaluation-sha",
    )
    assert {
        "development_dataset_must_be_consented",
        "development_split_requires_both_labels",
        "evaluation_split_requires_both_labels",
        "campaign_group_overlap_across_splits",
        "duplicate_message_across_splits",
        "template_family_overlap_across_splits",
        "development_dates_missing_or_invalid",
    } <= set(blockers)
    assert diagnostics["development"]["date_range_utc"] is None

    development = Dataset(
        pd.DataFrame(
            {
                "message": ["alpha message", "beta message"],
                "label": ["ham", "spam"],
                "data_kind": ["consented", "consented"],
                "group": ["dev-a", "dev-b"],
                "received_at": ["2026-03-01T00:00:00Z", "2026-03-02T00:00:00Z"],
            }
        )
    )
    evaluation = Dataset(
        pd.DataFrame(
            {
                "message": ["gamma message", "delta message"],
                "label": ["ham", "spam"],
                "data_kind": ["consented", "consented"],
                "group": ["eval-a", "eval-b"],
                "received_at": ["2026-02-01T00:00:00Z", "2026-02-02T00:00:00Z"],
            }
        )
    )
    _, blockers = public_evaluation._consented_development_diagnostics(
        development,
        evaluation,
        development_sha256="development-sha",
        evaluation_sha256="evaluation-sha",
    )
    assert "campaign_dates_not_chronologically_separated" in blockers


def test_model_provenance_and_coverage_helpers_report_all_blockers():
    missing = public_evaluation._model_provenance_blockers(SimpleNamespace(metadata=None), "dev")
    assert missing == ["model_training_provenance_missing"]

    blockers = public_evaluation._model_provenance_blockers(SimpleNamespace(metadata={}, threshold=0.5), "dev")
    assert {
        "model_campaign_time_split_provenance_missing",
        "model_validation_threshold_provenance_missing",
        "model_development_dataset_hash_mismatch",
    } <= set(blockers)

    bundle = SimpleNamespace(
        threshold=0.6,
        metadata={
            "training_config": {"split_by": "time", "threshold_policy": "validation"},
            "threshold_selection": {"decision": {"policy": "validation", "threshold": 0.5}},
            "split": {"method": "chronological_group_holdout", "group_leakage": 0},
            "data_sources": [{"sha256": "dev"}, {"sha256": "unregistered"}],
        },
    )
    blockers = public_evaluation._model_provenance_blockers(bundle, "dev")
    assert blockers == [
        "model_unregistered_training_sources",
        "model_validation_threshold_provenance_missing",
    ]

    from src.dataset_loading import Dataset

    frame = pd.DataFrame(
        {
            "language": ["en", "en", "fil"],
            "category": ["otp_legit", "otp_legit", "phishing"],
            "label": ["ham", "ham", "spam"],
            "group": ["a", "a", "b"],
        }
    )
    plan = {
        "minimum_coverage": {"language": {"en": 3}, "category": {"otp_legit": 3}},
        "minimum_campaign_groups": 4,
        "subgroup_error_gates": [
            {
                "dimension": "language",
                "code": "en",
                "metric": "false_negative_rate",
                "minimum_groups": 2,
            },
            {
                "dimension": "category",
                "code": "otp_legit",
                "metric": "false_positive_rate",
                "minimum_groups": 2,
            },
        ],
    }
    diagnostics, blockers = public_evaluation._consented_coverage_diagnostics(Dataset(frame), plan)
    assert "language_coverage_below_plan" in blockers
    assert "category_coverage_below_plan" in blockers
    assert "subgroup_campaign_support_below_plan" in blockers
    assert "campaign_group_count_below_plan" in blockers
    assert diagnostics["legitimate_category_counts"] == {"otp": 0, "bank_alert": 0, "delivery": 0}


def test_private_report_and_attempt_refusals_are_safe(tmp_path, monkeypatch):
    report = {
        "status": "evaluated",
        "dataset": {"kind": "consented", "name": "consented-evaluation"},
        "model": {"version": "fixture-v1"},
    }
    destination = public_evaluation.ensure_private_directory(tmp_path / "reports")
    (destination / "consented-evaluation_fixture-v1.json").write_text("existing", encoding="utf-8")
    monkeypatch.setattr(public_evaluation, "_markdown", lambda _report: "synthetic markdown")
    with pytest.raises(FileExistsError, match="immutable"):
        public_evaluation._write_reports(report, destination)

    dataset_path = write_dataset(
        tmp_path / "public.csv",
        [("ham", "ordinary fixture", "public"), ("spam", "spam fixture", "public")],
    )
    readiness = public_evaluation.evaluate_public_dataset(
        dataset_path,
        tmp_path / "missing-model.pkl",
        tmp_path / "initial-readiness",
    )

    def fail_replace(_source, _target):
        raise OSError("synthetic replace failure")

    failed_output = tmp_path / "failed-output"
    monkeypatch.setattr(public_evaluation.os, "replace", fail_replace)
    with pytest.raises(OSError, match="synthetic replace failure"):
        public_evaluation._write_reports(readiness, failed_output)
    assert list(failed_output.glob("*.tmp")) == []
    assert list(failed_output.glob(".*.tmp")) == []

    monkeypatch.undo()
    common = {
        "dataset_name": "consented-evaluation",
        "dataset_sha256": "dataset-sha",
        "training_sha256": "training-sha",
        "model_sha256": "model-sha",
        "model_version": "fixture-v1",
        "threshold": 0.5,
        "evaluation_plan_sha256": "plan-sha",
    }
    assert (
        public_evaluation._claim_sealed_evaluation_attempt(
            public_evaluation.ROOT,
            tmp_path / "private" / "dataset.csv",
            **common,
        )
        == "sealed_evaluation_output_not_private"
    )

    blocked_output = tmp_path / "not-a-directory"
    blocked_output.write_text("fixture", encoding="utf-8")
    assert (
        public_evaluation._claim_sealed_evaluation_attempt(
            blocked_output,
            tmp_path / "private" / "dataset.csv",
            **common,
        )
        == "sealed_evaluation_output_not_private"
    )

    output_dir = tmp_path / "attempt-output"
    assert (
        public_evaluation._claim_sealed_evaluation_attempt(
            output_dir,
            blocked_output / "dataset.csv",
            **common,
        )
        == "sealed_evaluation_attempt_registry_not_private"
    )

    private_dataset_dir = public_evaluation.ensure_private_directory(tmp_path / "private-dataset")
    private_dataset = private_dataset_dir / "dataset.csv"
    private_dataset.write_text("synthetic", encoding="utf-8")
    marker = private_dataset_dir / ".dataset-sha.sealed-evaluation-attempt.json"
    marker.write_text("{}", encoding="utf-8")
    assert (
        public_evaluation._claim_sealed_evaluation_attempt(output_dir, private_dataset, **common)
        == "sealed_evaluation_already_attempted"
    )
    marker.unlink()
    output_dir = public_evaluation.ensure_private_directory(output_dir)
    (output_dir / "consented-evaluation.md").write_text("existing", encoding="utf-8")
    assert (
        public_evaluation._claim_sealed_evaluation_attempt(output_dir, private_dataset, **common)
        == "sealed_evaluation_already_reported"
    )

    (output_dir / "consented-evaluation.md").unlink()
    monkeypatch.setattr(
        public_evaluation.os,
        "open",
        lambda *args, **kwargs: (_ for _ in ()).throw(PermissionError("synthetic open failure")),
    )
    assert (
        public_evaluation._claim_sealed_evaluation_attempt(output_dir, private_dataset, **common)
        == "sealed_evaluation_attempt_could_not_be_recorded"
    )


def test_evaluation_input_and_model_failures_emit_content_free_readiness(tmp_path, monkeypatch):
    with pytest.raises(ValueError, match="operating_fpr"):
        public_evaluation.evaluate_public_dataset(
            tmp_path / "missing.csv",
            tmp_path / "missing-model.pkl",
            tmp_path / "reports",
            operating_fpr=1.1,
        )

    public_dataset = write_dataset(tmp_path / "public.csv", [("ham", "ordinary fixture", "public")])
    with pytest.raises(ValueError, match="Synthetic rehearsal labeling"):
        public_evaluation.evaluate_public_dataset(
            public_dataset,
            tmp_path / "missing-model.pkl",
            tmp_path / "reports",
            synthetic_rehearsal=True,
        )

    model_path = tmp_path / "broken-model.pkl"
    model_path.write_bytes(b"synthetic broken model")
    monkeypatch.setattr(
        public_evaluation,
        "load_model",
        lambda *args, **kwargs: (_ for _ in ()).throw(public_evaluation.ModelArtifactError("synthetic")),
    )
    report = public_evaluation.evaluate_public_dataset(public_dataset, model_path, tmp_path / "model-readiness")
    assert report["status"] == "blocked"
    assert report["readiness"]["blockers"] == ["model_artifact_unavailable"]
    assert report["model"]["status"] == "unavailable"
    assert report["metrics"] is None

    consented_dataset = write_consent_dataset(tmp_path / "consented.csv")
    dummy_plan = tmp_path / "plan.json"
    dummy_plan.write_text("{}", encoding="utf-8")
    report = public_evaluation.evaluate_public_dataset(
        consented_dataset,
        model_path,
        tmp_path / "missing-development",
        training_data_path=tmp_path / "missing-development.csv",
        evaluation_plan_path=dummy_plan,
    )
    assert "development_dataset_unavailable" in report["readiness"]["blockers"]

    invalid_training = tmp_path / "invalid-training.csv"
    invalid_training.write_text("not,a,consented,schema\n", encoding="utf-8")
    report = public_evaluation.evaluate_public_dataset(
        consented_dataset,
        model_path,
        tmp_path / "invalid-development",
        training_data_path=invalid_training,
        evaluation_plan_path=dummy_plan,
    )
    assert "development_dataset_invalid" in report["readiness"]["blockers"]


def test_model_provenance_refusal_precedes_plan_validation_and_scoring(tmp_path, monkeypatch):
    training_path, dataset_path = write_consent_splits(tmp_path)
    model_path = tmp_path / "fixture-model.pkl"
    model_path.write_bytes(b"synthetic fixture model")
    bundle = SimpleNamespace(
        version="fixture-v1",
        threshold=0.5,
        artifact_sha256=hashlib.sha256(model_path.read_bytes()).hexdigest(),
        metadata={},
    )
    monkeypatch.setattr(public_evaluation, "load_model", lambda *args, **kwargs: bundle)
    monkeypatch.setattr(
        public_evaluation,
        "spam_probabilities",
        lambda *args, **kwargs: pytest.fail("invalid model provenance must block before scoring"),
    )
    plan_path = tmp_path / "unvalidated-plan.json"
    plan_path.write_text("{}", encoding="utf-8")
    report = public_evaluation.evaluate_public_dataset(
        dataset_path,
        model_path,
        tmp_path / "provenance-readiness",
        training_data_path=training_path,
        evaluation_plan_path=plan_path,
    )
    assert report["status"] == "blocked"
    assert report["readiness"]["blockers"] == [
        "model_campaign_time_split_provenance_missing",
        "model_development_dataset_hash_mismatch",
        "model_validation_threshold_provenance_missing",
    ]
    assert report["model"]["status"] == "verified"
    assert report["metrics"] is None


def test_unavailable_campaign_intervals_block_before_scoring(tmp_path, monkeypatch):
    training_path, dataset_path = write_consent_splits(tmp_path)
    model_path = tmp_path / "fixture-model.pkl"
    model_path.write_bytes(b"synthetic fixture model")
    training_sha256 = hashlib.sha256(training_path.read_bytes()).hexdigest()
    bundle = SimpleNamespace(
        version="fixture-v1",
        threshold=0.5,
        artifact_sha256=hashlib.sha256(model_path.read_bytes()).hexdigest(),
        metadata={
            "probability_calibrated": False,
            "threshold_selection": {"decision": {"policy": "validation", "threshold": 0.5}},
            "training_config": {"threshold_policy": "validation", "split_by": "time"},
            "data_sources": [{"sha256": training_sha256}],
            "split": {"method": "chronological_group_holdout", "group_leakage": 0},
        },
    )
    monkeypatch.setattr(public_evaluation, "load_model", lambda *args, **kwargs: bundle)
    monkeypatch.setattr(
        public_evaluation,
        "spam_probabilities",
        lambda _bundle, messages: [0.1 if index % 2 == 0 else 0.9 for index, _ in enumerate(messages)],
    )
    monkeypatch.setattr(
        public_evaluation,
        "campaign_bootstrap_intervals",
        lambda *args, **kwargs: {
            "available": False,
            "intervals": {},
            "valid_replicates": {
                "precision": 1000,
                "recall": 1000,
                "f1": 1000,
                "false_positive_rate": 1000,
                "false_negative_rate": 1000,
            },
        },
    )
    plan_path = write_evaluation_plan(
        tmp_path / "unavailable-intervals-plan.json",
        dataset_path,
        model_path,
        training_path=training_path,
    )
    report = public_evaluation.evaluate_public_dataset(
        dataset_path,
        model_path,
        tmp_path / "interval-readiness",
        training_data_path=training_path,
        evaluation_plan_path=plan_path,
    )
    assert report["status"] == "blocked"
    assert "campaign_uncertainty_unavailable" in report["readiness"]["blockers"]
    assert set(report["readiness"]["diagnostics"]["campaign_interval_widths"].values()) == {None}
    assert report["metrics"] is None


def test_public_cli_uses_default_model_and_prints_success_summary(monkeypatch, capsys):
    import src.predict

    monkeypatch.setattr(src.predict, "default_model_path", lambda: Path("fixture-default-model.pkl"))
    observed = {}

    def fake_evaluate(dataset, model, output_dir, **kwargs):
        observed.update(dataset=dataset, model=model, output_dir=output_dir, **kwargs)
        return {"status": "evaluated", "dataset": {"name": "fixture"}, "metrics": {"f1": 1.0}}

    monkeypatch.setattr(public_evaluation, "evaluate_public_dataset", fake_evaluate)
    assert public_evaluation.main(["--dataset", "fixture.csv", "--operating-fpr", "0.1"]) == 0
    assert observed == {
        "dataset": "fixture.csv",
        "model": Path("fixture-default-model.pkl"),
        "output_dir": "reports/eval",
        "operating_fpr": 0.1,
        "evaluation_plan_path": None,
        "training_data_path": None,
        "redact_pii": False,
    }
    assert json.loads(capsys.readouterr().out) == {
        "status": "evaluated",
        "dataset": "fixture",
        "metrics": {"f1": 1.0},
    }
