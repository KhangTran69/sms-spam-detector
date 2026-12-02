"""Model training, artifact/persistence, threshold, and inference contract tests."""

from __future__ import annotations

import hashlib
import io
import json
import shutil
from pathlib import Path

import joblib
import numpy as np
import pytest
from sklearn.naive_bayes import MultinomialNB

from src.features import make_model, messages_to_frame
from src.predict import (
    ARTIFACT_SCHEMA_VERSION,
    ModelArtifactError,
    ModelBundle,
    analyze_batch,
    analyze_message,
    analyze_messages,
    load_model,
    model_info,
    predict_message,
    spam_probabilities,
)
from src.preprocess import extract_features
from src.train import log_experiment_run, train

SPAM = [
    "Congratulations! You won a free prize. Claim now! Call 09171234567",
    "Free entry to win ₱100,000 cash. Text CLAIM to 09175551234 now!",
    "Winner! Claim your free prize money now, limited offer!",
    "You have won a brand new phone. Claim your free prize now!",
    "₱50,000 cash prize waiting. Text WIN to 09175551234 agad!",
    "Claim your free ₱1M prize now! Winner winner!",
    "Free gift for you! Claim your prize now, limited slots only.",
    "Congrats winner! Claim free cash prize now. Call 09171234567",
    "You are selected! Send your account details to 09176667777 to receive ₱20,000.",
    "Final notice: claim your unclaimed prize of PHP 75,000 today!",
    "Lucky texter! Win a free iPhone. Register at bit.ly/prize-now agad.",
    "You won ₱500,000 from PCSO. Text your name to 09178889999 now.",
    "Free load giveaway! First 100 texters get PHP 1,000. Text JOIN now.",
    "Your parcel is held. Pay ₱150 customs fee at bit.ly/parcel-fee today.",
    "Account suspended. Verify at bdo-secure.xyz/login immediately.",
    "Investment opportunity: 20% monthly return guaranteed. Message 09179990000 now.",
]

HAM = [
    "Thanks, see you at lunch tomorrow",
    "Ok po, salamat. See you at the meeting",
    "Don't forget the meeting at 3pm",
    "Salamat sa tulong mo kahapon",
    "See you Sunday, bring the report",
    "Ok lang ako, salamat po sa tanong",
    "Lunch at the usual place tomorrow?",
    "Meeting moved to Friday, salamat",
    "Your BDO OTP is 294831. Do not share with anyone.",
    "GCash: You received ₱1,500 from ANA LIM. Balance: ₱6,200.00.",
    "Meralco: Your bill of ₱1,890.50 is due Nov 5. Pay via app.",
    "J&T Express: Parcel JT5522878 out for delivery. Track at jtexpress.ph/track",
    "LBC: Your parcel is at the branch. Claim within 5 days.",
    "Uwi ka na agad, ulan na dito sa amin. Ingat!",
    "Salamat sa regalo mo! See you Sunday sa reunion.",
    "BPI: OTP 558201. Never share this code with anyone.",
]


def make_tiny_dataset(path: Path) -> Path:
    import csv

    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["label", "message", "category", "language", "group"])
        for index, message in enumerate(SPAM):
            writer.writerow(["spam", message, "prize_scam", "taglish", f"spam-family-{index}"])
        for index, message in enumerate(HAM):
            writer.writerow(["ham", message, "personal", "taglish", f"ham-family-{index}"])
    return path


@pytest.fixture(scope="module")
def trained_artifact(tmp_path_factory):
    data_path = make_tiny_dataset(tmp_path_factory.mktemp("data") / "tiny.csv")
    model_path = tmp_path_factory.mktemp("models") / "tiny_model.pkl"
    artifact = train(
        data_path=data_path,
        model_path=model_path,
        supplement_path=None,
        holdout_path=None,
        val_size=0.2,
        test_size=0.2,
        random_state=7,
        target_precision=0.5,
        min_recall=0.0,
        write_metadata=True,
        verbose=False,
    )
    return artifact, model_path


def test_artifact_contains_required_metadata(trained_artifact):
    artifact, model_path = trained_artifact
    assert artifact["artifact_schema_version"] == ARTIFACT_SCHEMA_VERSION
    assert 0.0 < artifact["threshold"] < 1.0
    assert artifact["label_map"] == {"ham": "ham", "spam": "spam"}
    assert artifact["classes"] == ["ham", "spam"]
    assert artifact["training_config"]["random_state"] == 7
    assert artifact["text_feature_mode"] == "combined"
    assert artifact["training_config"]["text_features"] == "combined"
    # Uncalibrated until held-out real-data verification meets the registered bar
    # (ROADMAP calibration-verification rule; 2026-11-28 recalibration record).
    assert artifact["probability_calibrated"] is False
    assert artifact["model_selection"]["selected"] in {
        row["candidate"] for row in artifact["model_selection"]["candidates"]
    }
    decision = artifact["threshold_selection"]["decision"]
    assert decision["policy"] == "cv-robust"
    assert artifact["threshold"] == decision["threshold"]
    assert artifact["data_sources"][0]["sha256"]
    assert artifact["artifact_sha256"] == hashlib.sha256(model_path.read_bytes()).hexdigest()
    assert "model_version" in artifact
    assert "metrics" in artifact
    assert "split" in artifact
    assert artifact["split"]["group_leakage"] == 0
    assert artifact["threshold_selection"]["target_precision"] == 0.5
    assert "data_note" in artifact and "synthetic" in artifact["data_note"].lower()


def test_load_model_returns_bundle_with_matching_threshold(trained_artifact):
    artifact, model_path = trained_artifact
    bundle = load_model(model_path)
    assert isinstance(bundle, ModelBundle)
    assert bundle.threshold == pytest.approx(artifact["threshold"])
    assert bundle.classes == ["ham", "spam"]
    assert bundle.version == artifact["model_version"]
    assert bundle.bands["likely_scam"] == pytest.approx(bundle.threshold)
    assert bundle.bands["suspicious"] < bundle.bands["likely_scam"]
    assert bundle.legacy is False


def test_model_info_is_json_safe_and_contains_provenance(trained_artifact):
    _, model_path = trained_artifact
    info = model_info(model_path=model_path)
    json.dumps(info)
    assert info["model_version"]
    assert info["decision_threshold"] > 0
    assert info["training_data"]
    assert info["synthetic_training_data"] is None
    assert "synthetic" in info["data_note"].lower()


def test_model_info_marks_cached_undefined_subgroup_rates_without_mutating_artifact(trained_artifact, tmp_path):
    _, original_path = trained_artifact
    artifact = joblib.load(original_path)
    cached_group = {
        "tp": 5,
        "fp": 0,
        "tn": 0,
        "fn": 0,
        "precision": 1.0,
        "recall": 1.0,
        "f1": 1.0,
        "false_positive_rate": 0.0,
    }
    for key in ("test_by_category", "holdout_by_category"):
        artifact["metrics"][key] = [dict(cached_group)]
    model_path = tmp_path / "cached-groups.pkl"
    joblib.dump(artifact, model_path, compress=3)
    model_path.with_suffix(".metadata.json").write_text(
        json.dumps({"artifact_sha256": hashlib.sha256(model_path.read_bytes()).hexdigest()}), encoding="utf-8"
    )
    bundle = load_model(model_path)

    info = bundle.model_info()

    for key in ("test_by_category", "holdout_by_category"):
        assert info["metrics"][key][0]["false_positive_rate"] is None
        assert bundle.metadata["metrics"][key][0]["false_positive_rate"] == 0.0
        assert joblib.load(model_path)["metrics"][key][0]["false_positive_rate"] == 0.0
    assert load_model(model_path).model_info()["metrics"]["holdout_by_category"][0]["false_positive_rate"] is None


def test_predict_message_contract(trained_artifact):
    _, model_path = trained_artifact
    result = predict_message("Claim your free prize now!", model_path=model_path)
    assert set(result) == {"prediction", "probability", "flags"}
    assert result["prediction"] in {"spam", "ham"}
    assert 0.0 <= result["probability"] <= 1.0
    assert set(result["flags"]) <= {"has_url", "has_phone", "has_money", "has_urgency"}


def test_analyze_message_contract_and_threshold_consistency(trained_artifact):
    _, model_path = trained_artifact
    bundle = load_model(model_path)
    result = analyze_message("Congratulations! Claim your free ₱100,000 now", model_path=model_path)
    assert set(result) == {
        "message",
        "prediction",
        "spam_probability",
        "probability_calibrated",
        "probability",
        "decision_threshold",
        "suspicious_threshold",
        "margin",
        "confidence",
        "risk_band",
        "flags",
        "matches",
        "brands",
        "model_version",
        "model_path",
    }
    assert result["model_path"] == "linear"
    assert result["decision_threshold"] == pytest.approx(bundle.threshold)
    assert result["suspicious_threshold"] == pytest.approx(bundle.suspicious_threshold)
    assert result["probability_calibrated"] is False
    assert result["prediction"] == ("spam" if result["spam_probability"] >= bundle.threshold else "ham")
    assert result["margin"] == pytest.approx(abs(result["spam_probability"] - bundle.threshold))
    assert result["confidence"] in {"low", "medium", "high"}
    assert result["risk_band"] in {"likely_scam", "suspicious", "looks_safe"}
    expected_probability = (
        result["spam_probability"] if result["prediction"] == "spam" else 1 - result["spam_probability"]
    )
    assert result["probability"] == pytest.approx(expected_probability)


def test_batch_analysis_matches_single_analysis(trained_artifact):
    _, model_path = trained_artifact
    messages = ["Claim your free prize now!", "Thanks, see you at lunch tomorrow", "GCash: You received ₱1,500"]
    batch = analyze_batch(messages, model_path=model_path)
    singles = [analyze_message(message, model_path=model_path) for message in messages]
    assert [item["message"] for item in batch] == messages
    assert [item["prediction"] for item in batch] == [item["prediction"] for item in singles]
    assert [item["spam_probability"] for item in batch] == pytest.approx([item["spam_probability"] for item in singles])


def test_threshold_changes_decision_consistently():
    model = make_model(MultinomialNB())
    model.fit(messages_to_frame(SPAM + HAM), ["spam"] * len(SPAM) + ["ham"] * len(HAM))
    low = ModelBundle(pipeline=model, threshold=0.1)
    high = ModelBundle(pipeline=model, threshold=0.99)
    message = "Claim your free prize now!"
    low_result = analyze_message(message, model=low)
    high_result = analyze_message(message, model=high)
    assert low_result["decision_threshold"] == pytest.approx(0.1)
    assert high_result["decision_threshold"] == pytest.approx(0.99)
    assert low_result["prediction"] == ("spam" if low_result["spam_probability"] >= 0.1 else "ham")
    assert high_result["prediction"] == ("spam" if high_result["spam_probability"] >= 0.99 else "ham")


def test_legacy_bare_pipeline_artifact_is_supported_with_warning(tmp_path):
    model = make_model(MultinomialNB())
    model.fit(messages_to_frame(SPAM + HAM), ["spam"] * len(SPAM) + ["ham"] * len(HAM))
    path = tmp_path / "legacy.pkl"
    joblib.dump(model, path)
    bundle = load_model(path)
    assert bundle.legacy is True
    assert bundle.threshold == pytest.approx(0.5)
    assert any("Legacy artifact" in warning for warning in bundle.model_info()["warnings"])


def test_missing_model_raises_file_not_found(tmp_path):
    with pytest.raises(FileNotFoundError, match="python -m src.train"):
        load_model(tmp_path / "missing.pkl")


def test_corrupt_artifact_fails_safely(tmp_path):
    path = tmp_path / "corrupt.pkl"
    path.write_text("this is not a joblib artifact", encoding="utf-8")
    with pytest.raises(ModelArtifactError, match="Could not read|corrupt"):
        load_model(path)


def test_model_hash_verification_accepts_matching_digest(trained_artifact, monkeypatch):
    _, model_path = trained_artifact
    digest = hashlib.sha256(model_path.read_bytes()).hexdigest()
    monkeypatch.setenv("SMSD_MODEL_SHA256", digest)
    assert load_model(model_path).path == model_path


def test_hash_verified_bytes_are_the_bytes_given_to_joblib(trained_artifact, monkeypatch):
    _, model_path = trained_artifact
    import joblib

    original_load = joblib.load
    received: list[bytes] = []

    def capture(source):
        payload = source.read()
        received.append(payload)
        return original_load(io.BytesIO(payload))

    monkeypatch.setattr(joblib, "load", capture)
    monkeypatch.setenv("SMSD_MODEL_SHA256", hashlib.sha256(model_path.read_bytes()).hexdigest())
    assert load_model(model_path).path == model_path
    assert received == [model_path.read_bytes()]


def test_identified_artifact_hash_matches_the_exact_bytes_deserialized(trained_artifact, tmp_path, monkeypatch):
    _, trained_path = trained_artifact
    model_path = tmp_path / "replace-after-read.pkl"
    original_bytes = trained_path.read_bytes()
    model_path.write_bytes(original_bytes)
    original_load = joblib.load

    def replace_file_after_read(source):
        payload = source.read()
        model_path.write_bytes(b"replacement artifact")
        return original_load(io.BytesIO(payload))

    monkeypatch.setattr(joblib, "load", replace_file_after_read)
    bundle = load_model(model_path, identify_artifact=True)

    assert bundle.artifact_sha256 == hashlib.sha256(original_bytes).hexdigest()
    assert hashlib.sha256(model_path.read_bytes()).hexdigest() != bundle.artifact_sha256


def test_compatible_word_only_feature_version_loads_with_warning(tmp_path):
    data_path = make_tiny_dataset(tmp_path / "tiny.csv")
    artifact = train(
        data_path=data_path,
        model_path=tmp_path / "word.pkl",
        supplement_path=None,
        holdout_path=None,
        val_size=0.2,
        test_size=0.2,
        random_state=7,
        target_precision=0.5,
        min_recall=0.0,
        text_features="word",
        write_metadata=False,
        verbose=False,
    )
    payload = dict(artifact)
    payload["feature_version"] = "2.1.0"
    path = tmp_path / "compatible-word.pkl"
    joblib.dump(payload, path)
    bundle = load_model(path)
    assert bundle.version == artifact["model_version"]
    assert any("compatible 2.1.0 word-only" in warning for warning in bundle.metadata["warnings"])


def test_model_hash_verification_rejects_mismatch(trained_artifact, monkeypatch):
    _, model_path = trained_artifact
    monkeypatch.setenv("SMSD_MODEL_SHA256", "0" * 64)
    with pytest.raises(ModelArtifactError, match="SHA-256 mismatch"):
        load_model(model_path)


def test_model_hash_verification_rejects_malformed_digest(trained_artifact, monkeypatch):
    _, model_path = trained_artifact
    monkeypatch.setenv("SMSD_MODEL_SHA256", "not-a-digest")
    with pytest.raises(ModelArtifactError, match="64-character hexadecimal"):
        load_model(model_path)


def test_training_sidecar_records_the_exact_model_hash(trained_artifact):
    artifact, model_path = trained_artifact
    digest = hashlib.sha256(model_path.read_bytes()).hexdigest()
    sidecar = json.loads(model_path.with_suffix(".metadata.json").read_text(encoding="utf-8"))
    assert artifact["artifact_sha256"] == digest
    assert sidecar["artifact_sha256"] == digest


def test_model_sidecar_mismatch_is_rejected_before_deserialization(trained_artifact, tmp_path, monkeypatch):
    _, original_model_path = trained_artifact
    model_path = tmp_path / "tampered.pkl"
    shutil.copyfile(original_model_path, model_path)
    sidecar = model_path.with_suffix(".metadata.json")
    sidecar.write_text(json.dumps({"artifact_sha256": hashlib.sha256(model_path.read_bytes()).hexdigest()}))
    model_path.write_bytes(model_path.read_bytes() + b"tampered")

    def fail_if_deserialized(_source):
        raise AssertionError("tampered artifact must be rejected before joblib.load")

    monkeypatch.setattr(joblib, "load", fail_if_deserialized)
    with pytest.raises(ModelArtifactError, match="sidecar SHA-256 mismatch"):
        load_model(model_path)


def test_non_utf8_model_sidecar_is_rejected_before_deserialization(trained_artifact, tmp_path, monkeypatch):
    _, original_model_path = trained_artifact
    model_path = tmp_path / "invalid-sidecar.pkl"
    shutil.copyfile(original_model_path, model_path)
    model_path.with_suffix(".metadata.json").write_bytes(b"\xff\xfe")

    def fail_if_deserialized(_source):
        raise AssertionError("invalid metadata must be rejected before joblib.load")

    monkeypatch.setattr(joblib, "load", fail_if_deserialized)
    with pytest.raises(ModelArtifactError, match="UTF-8"):
        load_model(model_path)


def test_old_sidecar_without_hash_warns_but_remains_loadable(trained_artifact, tmp_path, monkeypatch):
    artifact, original_model_path = trained_artifact
    model_path = tmp_path / "legacy.pkl"
    shutil.copyfile(original_model_path, model_path)
    sidecar = model_path.with_suffix(".metadata.json")
    sidecar.write_text(json.dumps({"model_version": "legacy-without-hash"}))
    monkeypatch.setattr(joblib, "load", lambda _source: artifact)

    bundle = load_model(model_path)

    assert bundle.path == model_path
    assert any("sidecar" in warning.lower() and "sha-256" in warning.lower() for warning in bundle.metadata["warnings"])


def test_explicit_metadata_path_requires_a_matching_sidecar(trained_artifact, tmp_path, monkeypatch):
    _, model_path = trained_artifact
    monkeypatch.setenv("SMSD_MODEL_METADATA_PATH", str(tmp_path / "missing-metadata.json"))

    with pytest.raises(ModelArtifactError, match="Model metadata sidecar is missing"):
        load_model(model_path)


def test_production_requires_verified_model_sidecar(trained_artifact, tmp_path, monkeypatch):
    _, model_path = trained_artifact
    bare_path = tmp_path / "production-no-sidecar.pkl"
    shutil.copyfile(model_path, bare_path)
    monkeypatch.setenv("SMSD_ENV", "production")
    monkeypatch.delenv("SMSD_MODEL_METADATA_PATH", raising=False)
    monkeypatch.delenv("SMSD_MODEL_SHA256", raising=False)

    with pytest.raises(ModelArtifactError, match="sidecar"):
        load_model(bare_path)


def test_production_accepts_an_explicit_artifact_sha256(trained_artifact, tmp_path, monkeypatch):
    _, model_path = trained_artifact
    bare_path = tmp_path / "production-explicit-hash.pkl"
    shutil.copyfile(model_path, bare_path)
    monkeypatch.setenv("SMSD_ENV", "production")
    monkeypatch.delenv("SMSD_MODEL_METADATA_PATH", raising=False)
    monkeypatch.setenv("SMSD_MODEL_SHA256", hashlib.sha256(bare_path.read_bytes()).hexdigest())

    bundle = load_model(bare_path)

    assert bundle.path == bare_path


def test_training_without_metadata_removes_stale_sidecar(tmp_path):
    data_path = make_tiny_dataset(tmp_path / "tiny.csv")
    model_path = tmp_path / "model.pkl"
    sidecar_path = model_path.with_suffix(".metadata.json")
    sidecar_path.write_text(json.dumps({"artifact_sha256": "0" * 64}), encoding="utf-8")

    train(
        data_path=data_path,
        model_path=model_path,
        supplement_path=None,
        holdout_path=None,
        val_size=0.2,
        test_size=0.2,
        random_state=7,
        target_precision=0.5,
        min_recall=0.0,
        write_metadata=False,
        verbose=False,
    )

    assert not sidecar_path.exists()
    bundle = load_model(model_path)
    assert any("sidecar is missing" in warning.lower() for warning in bundle.metadata["warnings"])


def test_newer_schema_fails_with_actionable_error(trained_artifact, tmp_path):
    artifact, _ = trained_artifact
    payload = dict(artifact)
    payload["artifact_schema_version"] = ARTIFACT_SCHEMA_VERSION + 1
    path = tmp_path / "newer.pkl"
    joblib.dump(payload, path)
    with pytest.raises(ModelArtifactError, match="newer than this code"):
        load_model(path)


def test_feature_version_mismatch_fails(trained_artifact, tmp_path):
    artifact, _ = trained_artifact
    payload = dict(artifact)
    payload["feature_version"] = "0.0.1"
    path = tmp_path / "old_features.pkl"
    joblib.dump(payload, path)
    with pytest.raises(ModelArtifactError, match="feature_version"):
        load_model(path)


def test_invalid_threshold_fails(trained_artifact, tmp_path):
    artifact, _ = trained_artifact
    payload = dict(artifact)
    payload["threshold"] = 1.5
    path = tmp_path / "bad_threshold.pkl"
    joblib.dump(payload, path)
    with pytest.raises(ModelArtifactError, match="threshold"):
        load_model(path)


def test_unsupported_object_fails_safely(tmp_path):
    path = tmp_path / "unsupported.pkl"
    joblib.dump({"hello": "world"}, path)
    with pytest.raises(ModelArtifactError, match="artifact_schema_version"):
        load_model(path)


def test_input_validation(trained_artifact):
    _, model_path = trained_artifact
    for bad in ("", "   "):
        with pytest.raises(ValueError, match="blank"):
            analyze_message(bad, model_path=model_path)
    with pytest.raises(ValueError, match="maximum"):
        analyze_message("a" * 10_001, model_path=model_path)
    with pytest.raises(ValueError, match="iterable of strings"):
        analyze_messages(12345, model_path=model_path)
    with pytest.raises(ValueError, match="must be a string"):
        analyze_message(["not", "a", "string"], model_path=model_path)


def test_smsd_model_path_env_override(monkeypatch, trained_artifact):
    _, model_path = trained_artifact
    monkeypatch.setenv("SMSD_MODEL_PATH", str(model_path))
    bundle = load_model()
    assert bundle.threshold > 0


def test_training_is_reproducible(trained_artifact, tmp_path):
    artifact, _ = trained_artifact
    data_path = make_tiny_dataset(tmp_path / "reproducible_data.csv")
    second_path = tmp_path / "second.pkl"
    second = train(
        data_path=data_path,
        model_path=second_path,
        supplement_path=None,
        holdout_path=None,
        val_size=0.2,
        test_size=0.2,
        random_state=7,
        target_precision=0.5,
        min_recall=0.0,
        write_metadata=False,
        verbose=False,
    )
    assert second["threshold"] == pytest.approx(artifact["threshold"])
    assert second["split"] == artifact["split"]
    assert second["metrics"]["test_at_threshold"] == artifact["metrics"]["test_at_threshold"]


def test_artifact_metadata_does_not_retain_private_source_paths(tmp_path):
    import json

    private_dir = tmp_path / "participant-khang-private"
    private_dir.mkdir()
    data_path = make_tiny_dataset(private_dir / "khang_sms_messages.csv")
    artifact = train(
        data_path=data_path,
        model_path=tmp_path / "candidate.pkl",
        supplement_path=None,
        holdout_path=None,
        val_size=0.2,
        test_size=0.2,
        random_state=7,
        target_precision=0.5,
        min_recall=0.0,
        write_metadata=False,
        verbose=False,
    )
    metadata = {key: value for key, value in artifact.items() if key != "model"}
    serialized = json.dumps(metadata)

    assert "participant-khang-private" not in serialized
    assert "khang_sms_messages.csv" not in serialized
    assert artifact["data_sources"][0]["path"].startswith("base:")
    assert artifact["dataset"]["files"][0]["path"].startswith("base:")


@pytest.mark.parametrize("kind, expected", [("synthetic", True), ("unknown", None)])
def test_training_provenance_comes_from_declared_rows(tmp_path, kind, expected):
    import pandas as pd

    data_path = make_tiny_dataset(tmp_path / "declared.csv")
    frame = pd.read_csv(data_path)
    frame["data_kind"] = kind
    frame.to_csv(data_path, index=False)
    artifact = train(
        data_path=data_path,
        model_path=tmp_path / "model.pkl",
        supplement_path=None,
        holdout_path=None,
        val_size=0.2,
        test_size=0.2,
        random_state=7,
        target_precision=0.5,
        min_recall=0,
        verbose=False,
        write_metadata=False,
    )
    assert artifact["synthetic_training_data"] is expected
    assert set(artifact["training_data_kind_counts"]) == {kind}
    assert artifact["metrics"]["test_by_category"]


REGRESSION_PINNED_CASES = [
    # Canonical Spam templates
    ("Congratulations! You won a free prize. Claim now! Call 09171234567", "spam"),
    ("Free entry to win ₱100,000 cash. Text CLAIM to 09175551234 now!", "spam"),
    ("Winner! Claim your free prize money now, limited offer!", "spam"),
    ("Final notice: claim your unclaimed prize of PHP 75,000 today!", "spam"),
    ("Account suspended. Verify at bdo-secure.xyz/login immediately.", "spam"),
    # Canonical Ham templates
    ("Your BDO OTP is 294831. Do not share with anyone.", "ham"),
    ("Thanks, see you at lunch tomorrow", "ham"),
    ("Ok po, salamat. See you at the meeting", "ham"),
    ("Don't forget the meeting at 3pm", "ham"),
    ("BPI: OTP 558201. Never share this code with anyone.", "ham"),
]


def test_model_regression_pinned_suite(trained_artifact):
    """Verify that retrained models maintain exact expected classifications on canonical messages."""
    _, model_path = trained_artifact
    bundle = load_model(model_path)
    for message, expected in REGRESSION_PINNED_CASES:
        res = analyze_message(message, model=bundle)
        assert res["prediction"] == expected, f"Regression failure on message: {message}"


def test_log_experiment_run(trained_artifact, tmp_path):
    artifact, model_path = trained_artifact
    runs_dir = tmp_path / "runs"
    run_file = log_experiment_run(artifact, runs_dir=runs_dir, model_path=model_path)

    assert run_file.exists()
    assert run_file.parent == runs_dir
    data = json.loads(run_file.read_text(encoding="utf-8"))
    assert "run_id" in data
    assert "metrics" in data
    assert "training_config" in data
    assert data["model_path"] == str(model_path)


@pytest.mark.parametrize(
    "matrix",
    [
        [[0.1, 0.9], [0.2, 0.8]],
        [[0.1]],
        [[0.4, 0.4]],
        [[0.1, 0.3, 0.6]],
        [["invalid", 0.5]],
        [[float("nan"), 0.5]],
    ],
)
def test_probability_matrix_contract_refuses_invalid_outputs(trained_artifact, monkeypatch, matrix):
    _, path = trained_artifact
    bundle = load_model(path)
    monkeypatch.setattr(bundle.pipeline, "predict_proba", lambda frame: np.asarray(matrix))
    with pytest.raises(ModelArtifactError, match="invalid probability matrix"):
        spam_probabilities(bundle, ["Synthetic fixture"])


def test_training_and_evaluation_cli_roundtrip_is_message_free(tmp_path, capsys):
    from src.evaluate import _main as evaluate_main
    from src.train import _main as train_main

    dataset = make_tiny_dataset(tmp_path / "fixture.csv")
    artifact = tmp_path / "fixture.pkl"
    report = tmp_path / "evaluation" / "report.json"
    plot = tmp_path / "evaluation" / "plot.png"
    train_args = [
        "--data",
        str(dataset),
        "--output",
        str(artifact),
        "--no-supplements",
        "--holdout",
        "none",
        "--val-size",
        "0.2",
        "--test-size",
        "0.2",
        "--seed",
        "7",
        "--target-precision",
        "0.5",
        "--min-recall",
        "0",
    ]
    assert train_main(train_args) == 0
    assert artifact.is_file()
    assert artifact.with_suffix(".metadata.json").is_file()
    eval_args = [
        "--data",
        str(dataset),
        "--model",
        str(artifact),
        "--no-supplements",
        "--holdout",
        "none",
        "--plot",
        str(plot),
        "--json-out",
        str(report),
    ]
    assert evaluate_main(eval_args) == 0
    data = json.loads(report.read_text(encoding="utf-8"))
    assert data["threshold"] == load_model(artifact).threshold
    assert plot.read_bytes().startswith(b"\x89PNG")
    assert data["model"]["probability_calibrated"] is False
    output = capsys.readouterr().out + report.read_text(encoding="utf-8")
    assert "Calibration" in output
    assert not any(message in output for message in SPAM + HAM)


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"ensemble": True}, "requires both"),
        ({"transformer_base_model": "local-checkpoint"}, "require --ensemble"),
        ({"transformer_output": "new-output"}, "require --ensemble"),
        ({"allow_synthetic_demo": True}, "require --ensemble"),
        ({"threshold_policy": "fixed"}, "threshold_policy must be one of"),
    ],
)
def test_training_rejects_invalid_mode_combinations_before_fitting(tmp_path, overrides, message):
    data_path = make_tiny_dataset(tmp_path / "fixture.csv")

    with pytest.raises((ValueError, RuntimeError), match=message):
        train(
            data_path=data_path,
            model_path=tmp_path / "model.pkl",
            supplement_path=None,
            holdout_path=None,
            target_precision=0.5,
            min_recall=0.0,
            write_metadata=False,
            verbose=False,
            **overrides,
        )

    assert not (tmp_path / "model.pkl").exists()


def test_training_ensemble_plan_rejects_unknown_provenance_before_fitting(tmp_path):
    from src.transformer_training import TransformerTrainingError

    data_path = make_tiny_dataset(tmp_path / "fixture.csv")

    with pytest.raises(TransformerTrainingError, match="unknown provenance"):
        train(
            data_path=data_path,
            model_path=tmp_path / "model.pkl",
            supplement_path=None,
            holdout_path=None,
            target_precision=0.5,
            min_recall=0.0,
            write_metadata=False,
            verbose=False,
            ensemble=True,
            transformer_base_model=tmp_path / "checkpoint",
            transformer_output=tmp_path / "transformer",
        )

    assert not (tmp_path / "model.pkl").exists()


def test_training_threshold_policy_validation_records_adopted_validation_choice(tmp_path):
    data_path = make_tiny_dataset(tmp_path / "fixture.csv")

    artifact = train(
        data_path=data_path,
        model_path=tmp_path / "model.pkl",
        supplement_path=None,
        holdout_path=None,
        target_precision=0.5,
        min_recall=0.0,
        threshold_policy="validation",
        split_by="random",
        write_metadata=False,
        verbose=False,
    )

    decision = artifact["threshold_selection"]["decision"]
    assert decision == {
        "policy": "validation",
        "threshold": artifact["threshold"],
        "adopted": True,
        "candidate_threshold": artifact["threshold"],
    }


def test_training_with_holdout_and_run_tracking_writes_content_free_audit_outputs(tmp_path, capsys):
    data_path = make_tiny_dataset(tmp_path / "fixture.csv")
    holdout = tmp_path / "holdout.csv"
    holdout.write_text(
        "data_kind,label,message,category,language,group\n"
        + "\n".join(
            [
                f"synthetic,spam,fictional holdout prize {index},prize_scam,en,"
                f"{'spam-family-0' if index == 0 else f'holdout-spam-{index}'}"
                for index in range(4)
            ]
            + [f"synthetic,ham,fictional holdout lunch {index},personal,en,holdout-ham-{index}" for index in range(4)]
        )
        + "\n",
        encoding="utf-8",
    )
    metadata_path = tmp_path / "custom" / "metadata.json"
    runs_dir = tmp_path / "runs"

    artifact = train(
        data_path=data_path,
        model_path=tmp_path / "model.pkl",
        supplement_path=None,
        holdout_path=holdout,
        target_precision=0.5,
        min_recall=0.0,
        split_by="random",
        metadata_output=metadata_path,
        track_run=True,
        runs_dir=runs_dir,
        write_metadata=True,
        verbose=True,
    )

    assert metadata_path.is_file()
    assert not (tmp_path / "model.metadata.json").exists()
    assert artifact["metrics"]["holdout_at_threshold"]["support"] == 8
    assert "holdout_calibration" in artifact["metrics"]
    assert "holdout_by_category" in artifact["metrics"]
    assert "holdout_false_positive_categories" in artifact["metrics"]
    assert any("Holdout template families overlap training" in warning for warning in artifact["warnings"])
    assert any("random split" in warning for warning in artifact["warnings"])
    run_files = list(runs_dir.glob("run_*.json"))
    assert len(run_files) == 1
    run_record = json.loads(run_files[0].read_text(encoding="utf-8"))
    assert run_record["model_path"] == str(tmp_path / "model.pkl")
    output = capsys.readouterr().out
    assert "Synthetic Philippine holdout benchmark" in output
    assert "Holdout template-family overlap with training" in output
    assert "Legitimate messages flagged: 0" in output
    assert "Requested random split" in output
    assert "  val: rows=" in output


@pytest.mark.parametrize(
    ("argv", "expected_supplements", "strict"),
    [
        (["--no-supplements"], None, False),
        ([], None, False),
        (["--supplement", "first.csv", "second.csv"], ["first.csv", "second.csv"], True),
    ],
)
def test_training_cli_resolves_supplement_arguments_without_running_training(
    monkeypatch, argv, expected_supplements, strict
):
    from src import train as train_module

    captured = {}

    def fake_train(**kwargs):
        captured.update(kwargs)
        return {}

    monkeypatch.setattr(train_module, "train", fake_train)

    assert train_module._main(["--data", "base.csv", "--output", "model.pkl", *argv]) == 0
    if argv:
        assert captured["supplement_path"] == expected_supplements
    else:
        assert captured["supplement_path"] == train_module.DEFAULT_SUPPLEMENTS
    assert captured["strict_supplement_paths"] is strict
    assert captured["holdout_path"] == str(train_module.DEFAULT_HOLDOUT)


def test_training_cli_rejects_conflicting_supplement_options(monkeypatch, capsys):
    from src import train as train_module

    monkeypatch.setattr(train_module, "train", lambda **kwargs: pytest.fail("training must not start"))

    with pytest.raises(SystemExit, match="cannot be combined"):
        train_module._main(["--no-supplements", "--supplement", "fixture.csv"])


@pytest.mark.parametrize("error", ["data", "transformer"])
def test_training_cli_reports_data_errors_without_traceback(monkeypatch, capsys, error):
    from src import train as train_module
    from src.data import DatasetError
    from src.transformer_training import TransformerTrainingError

    exception = (
        DatasetError("fictional data problem")
        if error == "data"
        else TransformerTrainingError("fictional plan problem")
    )
    monkeypatch.setattr(train_module, "train", lambda **kwargs: (_ for _ in ()).throw(exception))

    assert train_module._main(["--data", "missing.csv", "--no-supplements", "--holdout", "none"]) == 2
    assert capsys.readouterr().out.strip() == f"data error: {exception}"


@pytest.mark.parametrize("failure", [OSError("private storage"), ValueError("invalid baseline")])
def test_monitor_baseline_export_failures_block_candidate(tmp_path, monkeypatch, failure):
    from src import train as train_module

    root = Path(__file__).resolve().parents[1]
    supplements = [root / "data" / "raw" / f"ph_supplement_{index}.csv" for index in range(2, 6)]
    monkeypatch.setattr(
        train_module,
        "write_artifact_baseline",
        lambda *args: (_ for _ in ()).throw(failure),
    )

    with pytest.raises(train_module.DatasetError, match="must not be promoted"):
        train_module.train(
            data_path=root / "data" / "raw" / "ph_supplement.csv",
            supplement_path=supplements,
            model_path=tmp_path / "model.pkl",
            holdout_path=None,
            write_metadata=False,
            verbose=False,
            monitor_baseline_output=tmp_path / "baseline.json",
            monitor_baseline_source="synthetic_diagnostic",
        )


def test_training_report_prints_false_positive_categories_when_present(tmp_path, capsys):
    from types import SimpleNamespace

    from src.train import _print_report

    metric = {"precision": 0.5, "recall": 0.5, "f1": 0.5, "accuracy": 0.5, "fp": 1, "fn": 1, "support": 2}
    artifact = {
        "split_summary": {
            name: {"rows": 2, "groups": 2, "class_counts": {"ham": 1, "spam": 1}} for name in ("train", "val", "test")
        },
        "model_selection": {"candidates": [], "selected": "fixture"},
        "calibration_method": "fixture",
        "threshold_selection": {
            "decision": {"policy": "validation", "candidate_threshold": 0.5, "adopted": True, "threshold": 0.5}
        },
        "metrics": {"validation_sweep": [], "classification_report": {}},
        "warnings": [],
        "model_version": "fixture",
        "threshold": 0.5,
    }
    choice = SimpleNamespace(note="fixture", threshold=0.5, precision=0.5, recall=0.5, achieved_target=True)
    split = SimpleNamespace(method="fixture", seed=7, warnings=[])
    calibration = {"brier_score": 0.1, "log_loss": 0.2, "expected_calibration_error": 0.05}

    _print_report(
        artifact=artifact,
        split=split,
        dataset=SimpleNamespace(),
        choice=choice,
        primary_metrics=metric,
        primary_at_default=metric,
        baseline_metrics=metric,
        test_calibration=calibration,
        holdout_metrics=metric,
        holdout_fp_categories={"otp": 1},
        leakage={"template_family_overlap": 1, "holdout_template_family_count": 2},
        model_path=tmp_path / "model.pkl",
    )

    assert "Legitimate messages flagged by category: {'otp': 1}" in capsys.readouterr().out


def test_experiment_log_survives_unavailable_git_metadata(trained_artifact, tmp_path, monkeypatch):
    import subprocess

    artifact, model_path = trained_artifact
    monkeypatch.setattr(subprocess, "run", lambda *args, **kwargs: (_ for _ in ()).throw(OSError("git unavailable")))

    run_file = log_experiment_run(artifact, runs_dir=tmp_path / "runs", model_path=model_path)

    assert json.loads(run_file.read_text(encoding="utf-8"))["git_commit"] is None


def test_analyze_empty_message_does_not_crash():
    """Empty string message feature extraction should not crash and returns a valid result."""
    result = extract_features("")
    assert set(result.keys()) == {
        "has_url",
        "has_phone",
        "has_money",
        "has_urgency",
        "has_brand",
        "message_length",
        "capital_ratio",
    }
    assert result["message_length"] == 0.0
    assert result["capital_ratio"] == 0.0
    assert all(isinstance(v, float) for v in result.values())


def test_analyze_whitespace_only_message():
    """Whitespace-only message feature extraction should handle gracefully."""
    whitespace_message = "   \t\n   "
    result = extract_features(whitespace_message)
    assert set(result.keys()) == {
        "has_url",
        "has_phone",
        "has_money",
        "has_urgency",
        "has_brand",
        "message_length",
        "capital_ratio",
    }
    assert result["message_length"] == len(whitespace_message)
    assert result["capital_ratio"] == 0.0
    assert all(isinstance(v, float) for v in result.values())


def test_analyze_special_characters_only():
    """Message with only emojis or unicode punctuation should not crash."""
    special_chars_message = "😀😁😂🤣😃😄😅"
    result = extract_features(special_chars_message)
    assert set(result.keys()) == {
        "has_url",
        "has_phone",
        "has_money",
        "has_urgency",
        "has_brand",
        "message_length",
        "capital_ratio",
    }
    assert result["message_length"] == len(special_chars_message)
    assert result["capital_ratio"] == 0.0
    assert all(isinstance(v, float) for v in result.values())
