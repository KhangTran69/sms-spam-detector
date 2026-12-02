from __future__ import annotations

import hashlib
import json
import os
import stat
import string
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pandas as pd
import pytest

from src.consented_split import split_consented_dataset
from src.dataset_splits import load_dataset


def write_consent_fixture(path: Path, row_count: int = 30) -> Path:
    today = datetime.now(UTC).date()
    rows = []
    for index in range(row_count):
        label = "ham" if index % 2 == 0 else "spam"
        scam = "not_suspected" if label == "ham" else "suspected"
        token = f"{string.ascii_lowercase[index // 26]}{string.ascii_lowercase[index % 26]}"
        rows.append(
            {
                "label": label,
                "scam_assessment": scam,
                "message": f"Synthetic {token} fixture message category {label}",
                "data_kind": "consented",
                "source": "consented_batch_01",
                "category": "otp_legit" if label == "ham" else "phishing",
                "language": "fil" if index % 3 == 0 else "en",
                "group": f"campaign_{index:04d}",
                "consent_record_id": f"consent_{index:04d}",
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
                "reviewer_a_label": label,
                "reviewer_a_scam_assessment": scam,
                "reviewer_a_label_confidence": "high",
                "reviewer_b_id": "reviewer_b",
                "reviewer_b_label": label,
                "reviewer_b_scam_assessment": scam,
                "reviewer_b_label_confidence": "high",
                "adjudicator_id": "",
                "adjudicated_label": label,
                "adjudicated_scam_assessment": scam,
                "adjudicated_label_confidence": "high",
                "review_status": "adjudicated",
                "received_at": f"{(today - timedelta(days=row_count - index)).isoformat()}T12:00:00Z",
            }
        )
    pd.DataFrame(rows).to_csv(path, index=False)
    return path


def test_splitter_writes_private_chronological_campaign_holdout_and_safe_manifest(tmp_path):
    source = write_consent_fixture(tmp_path / "synthetic-consented.csv")
    development_dir = tmp_path / "development-private"
    evaluation_dir = tmp_path / "sealed-private"

    result = split_consented_dataset(
        source,
        development_output_dir=development_dir,
        evaluation_output_dir=evaluation_dir,
    )

    development = development_dir / result["development"]["filename"]
    evaluation = evaluation_dir / result["sealed_evaluation"]["filename"]
    manifest_path = development_dir / result["manifest"]
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    development_data = load_dataset(development, role="training", require_both_classes=True, min_class_count=0)
    evaluation_data = load_dataset(evaluation, role="holdout", require_both_classes=True, min_class_count=0)

    assert result["status"] == "split"
    assert result["split_method"] == "chronological_group_holdout"
    assert set(development_data.groups).isdisjoint(evaluation_data.groups)
    assert set(development_data.messages).isdisjoint(evaluation_data.messages)
    assert (
        pd.to_datetime(development_data.frame["received_at"]).max()
        < pd.to_datetime(evaluation_data.frame["received_at"]).min()
    )
    assert manifest["split"]["group_leakage"] == 0
    assert manifest["sealed_evaluation"]["sealed"] is True
    assert set(manifest["sealed_evaluation"]["coverage_counts"]) == {"language", "category"}
    assert (
        sum(manifest["sealed_evaluation"]["coverage_counts"]["language"].values())
        == result["sealed_evaluation"]["rows"]
    )
    assert manifest["message_text_included"] is False
    serialized = manifest_path.read_text(encoding="utf-8")
    assert "Synthetic" not in serialized
    assert "campaign_0000" not in serialized
    if os.name == "posix":
        assert stat.S_IMODE(development_dir.stat().st_mode) == 0o700
        assert stat.S_IMODE(evaluation_dir.stat().st_mode) == 0o700
        assert all(stat.S_IMODE(path.stat().st_mode) == 0o600 for path in (development, evaluation, manifest_path))


def test_splitter_rejects_duplicate_and_unseparated_input_before_writing(tmp_path):
    source = write_consent_fixture(tmp_path / "duplicate.csv")
    frame = pd.read_csv(source)
    frame.loc[1, "message"] = frame.loc[0, "message"]
    frame.to_csv(source, index=False)
    development_dir = tmp_path / "development-private"
    evaluation_dir = tmp_path / "sealed-private"

    with pytest.raises(ValueError, match="duplicate_message_before_split"):
        split_consented_dataset(
            source,
            development_output_dir=development_dir,
            evaluation_output_dir=evaluation_dir,
        )

    assert not development_dir.exists()
    assert not evaluation_dir.exists()


def test_splitter_rejects_near_duplicate_templates_across_campaign_groups(tmp_path):
    source = write_consent_fixture(tmp_path / "near-duplicate.csv")
    frame = pd.read_csv(source)
    frame.loc[0, "message"] = "Your account service notification is ready for review today."
    frame.loc[1, "message"] = "Your account service notification is ready for review now!"
    frame.loc[[0, 1], "category"] = "bank_alert"
    frame.to_csv(source, index=False)
    development_dir = tmp_path / "development-private"
    evaluation_dir = tmp_path / "sealed-private"

    with pytest.raises(ValueError, match="near_duplicate_template_spans_campaign_groups"):
        split_consented_dataset(
            source,
            development_output_dir=development_dir,
            evaluation_output_dir=evaluation_dir,
        )

    assert not development_dir.exists()
    assert not evaluation_dir.exists()


def test_splitter_rejects_source_changed_after_consent_preflight(tmp_path, monkeypatch):
    import src.consented_split as consented_split

    source = write_consent_fixture(tmp_path / "changing.csv")
    original_load_dataset = consented_split.load_dataset

    def change_source_before_load(path, **kwargs):
        frame = pd.read_csv(path)
        frame.loc[0, "language"] = "tl"
        frame.to_csv(path, index=False)
        return original_load_dataset(path, **kwargs)

    monkeypatch.setattr(consented_split, "load_dataset", change_source_before_load)
    development_dir = tmp_path / "development-private"
    evaluation_dir = tmp_path / "sealed-private"

    with pytest.raises(ValueError, match="changed after preflight"):
        split_consented_dataset(
            source,
            development_output_dir=development_dir,
            evaluation_output_dir=evaluation_dir,
        )

    assert not development_dir.exists()
    assert not evaluation_dir.exists()


@pytest.mark.parametrize(
    ("changed_field", "changed_value"),
    [
        ("consent_active", "false"),
        ("retention_until", "2000-01-01"),
        ("consent_scope", "training"),
        ("consent_record_id", None),
    ],
)
def test_splitter_fails_closed_for_missing_withdrawn_expired_or_insufficient_consent(
    tmp_path, changed_field, changed_value
):
    source = write_consent_fixture(tmp_path / "invalid-consent.csv")
    frame = pd.read_csv(source, dtype=str, keep_default_na=False)
    if changed_value is None:
        frame = frame.drop(columns=[changed_field])
    else:
        frame[changed_field] = changed_value
    frame.to_csv(source, index=False)
    development_dir = tmp_path / "development-private"
    evaluation_dir = tmp_path / "sealed-private"

    with pytest.raises(ValueError):
        split_consented_dataset(
            source,
            development_output_dir=development_dir,
            evaluation_output_dir=evaluation_dir,
        )

    assert not development_dir.exists()
    assert not evaluation_dir.exists()


def test_split_cli_rejects_missing_input_without_creating_outputs(tmp_path, capsys):
    from src.consented_split import main

    development = tmp_path / "development"
    evaluation = tmp_path / "evaluation"
    assert (
        main(
            [
                "--input",
                str(tmp_path / "missing.csv"),
                "--development-output-dir",
                str(development),
                "--evaluation-output-dir",
                str(evaluation),
            ]
        )
        == 2
    )
    assert "blocked" in capsys.readouterr().err
    assert not list(development.glob("*.csv"))
    assert not list(evaluation.glob("*.csv"))


def test_splitter_rejects_long_running_campaign_crossing_temporal_boundary(tmp_path):
    source = write_consent_fixture(tmp_path / "overlap.csv")
    frame = pd.read_csv(source, dtype=str, keep_default_na=False)
    frame.loc[0, "group"] = frame.loc[len(frame) - 1, "group"]
    frame.to_csv(source, index=False)
    with pytest.raises(ValueError, match="overlap chronological split boundaries"):
        split_consented_dataset(
            source,
            development_output_dir=tmp_path / "development",
            evaluation_output_dir=tmp_path / "evaluation",
        )
    assert not (tmp_path / "development").exists()
    assert not (tmp_path / "evaluation").exists()


def _linked_split_fixture(tmp_path, messages=None):
    from api.donations import create_donation, export_donations
    from src.review_reconciliation import donation_record_digest

    source = write_consent_fixture(tmp_path / "linked.csv", row_count=12)
    frame = pd.read_csv(source, dtype=str, keep_default_na=False)
    if messages is not None:
        frame["message"] = messages
    database = tmp_path / "current.sqlite3"
    export = tmp_path / "review.csv"
    accepted = datetime.now(UTC).replace(microsecond=0)
    receipts = [
        create_donation(
            database,
            message=row.message,
            label_hint=None,
            language=row.language,
            notice_version="2026-11-01-v4",
            review_consent=True,
            authorized_to_share=True,
            model_research_consent=True,
            consented_at=accepted,
        )
        for row in frame.itertuples(index=False)
    ]
    frame["consent_version"] = "2026-11-01-v4"
    frame["consent_date"] = accepted.date().isoformat()
    frame["retention_until"] = (accepted + timedelta(days=90)).date().isoformat()
    frame["donation_record_digest"] = [donation_record_digest(receipt) for receipt in receipts]
    frame.to_csv(source, index=False)
    export_donations(database, export)
    return source, database, export, receipts


def test_linked_split_requires_current_consent_and_preserves_linkage(tmp_path):
    from api.donations import delete_donation

    source, database, export, receipts = _linked_split_fixture(tmp_path)
    dev = tmp_path / "development"
    sealed = tmp_path / "sealed-fixture-only"
    options = {"development_output_dir": dev, "evaluation_output_dir": sealed}
    with pytest.raises(ValueError, match="reconciliation"):
        split_consented_dataset(source, **options)
    assert not dev.exists() and not sealed.exists()
    result = split_consented_dataset(source, current_database=database, review_export=export, **options)
    manifest = json.loads((dev / result["manifest"]).read_text())
    assert manifest["split"]["current_donation_reconciliation_required"] is True
    assert "donation_record_digest" in pd.read_csv(dev / result["development"]["filename"]).columns
    assert delete_donation(database, receipts[0])
    with pytest.raises(ValueError, match="reconciliation"):
        split_consented_dataset(
            source,
            development_output_dir=tmp_path / "withdrawn-dev",
            evaluation_output_dir=tmp_path / "withdrawn-eval",
            current_database=database,
            review_export=export,
        )


def test_pilot_campaign_diagnostics_require_current_donation_context(tmp_path, capsys):
    from api.donations import delete_donation
    from scripts.pilot_status import main as pilot_status

    source, database, export, receipts = _linked_split_fixture(tmp_path)
    arguments = [str(source), "--current-database", str(database), "--review-export", str(export)]
    output = tmp_path / "pilot-status.json"
    assert pilot_status([*arguments, "--output", str(output)]) == 1
    captured = capsys.readouterr()
    raw_report = output.read_text(encoding="utf-8")
    diagnostics = json.loads(raw_report)["sampling_diagnostics"]
    assert diagnostics["current_donation_rows_checked"] == 12
    assert diagnostics["language_label_support"]["en"]["spam"] == {"rows": 4, "campaign_groups": 4}
    assert all(receipt not in raw_report and receipt not in captured.out for receipt in receipts)

    assert delete_donation(database, receipts[0])
    later_output = tmp_path / "withdrawn-pilot-status.json"
    assert pilot_status([*arguments, "--output", str(later_output)]) == 2
    refused = capsys.readouterr()
    assert "Current donation reconciliation required or refused" in refused.err
    assert not refused.out
    assert not later_output.exists()


def test_split_publication_rolls_back_created_outputs_on_midway_failure(tmp_path, monkeypatch):
    import src.consented_split as module

    source = write_consent_fixture(tmp_path / "intake.csv")
    dev = tmp_path / "development"
    sealed = tmp_path / "sealed-fixture-only"
    real_link = os.link
    calls = 0

    def interrupted(temporary, destination):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise OSError("Fictional publication interruption.")
        real_link(temporary, destination)

    monkeypatch.setattr(module.os, "link", interrupted)
    with pytest.raises(ValueError, match="publish protected split"):
        split_consented_dataset(source, development_output_dir=dev, evaluation_output_dir=sealed)
    assert not list(dev.iterdir())
    assert not list(sealed.iterdir())


def test_linked_development_study_uses_only_approved_member_and_rechecks_withdrawal(tmp_path, monkeypatch):
    from api.donations import delete_donation
    from src import development_study

    messages = [
        "Please bring the blue folder tomorrow",
        "Congratulations on the fictional prize",
        "Dinner is ready in the kitchen",
        "Exclusive imaginary cash reward",
        "Our garden needs watering this morning",
        "Unsolicited promotional offer awaits",
        "The library closes early on Friday",
        "Fictional urgent account warning",
        "Your appointment moved to Thursday",
        "Pretend advertisement for a giveaway",
        "We can walk home after school",
        "Claim the imaginary bonus today",
    ]
    source, database, export, receipts = _linked_split_fixture(tmp_path, messages)
    dev = tmp_path / "development"
    sealed = tmp_path / "sealed-fixture-only"
    options = {"current_database": database, "review_export": export}
    result = split_consented_dataset(source, development_output_dir=dev, evaluation_output_dir=sealed, **options)
    development = dev / result["development"]["filename"]
    manifest = dev / result["manifest"]
    digest = result["development"]["sha256"]
    # The development study must not need to open even the fictional sealed
    # member. Removing it also makes any accidental read fail the test.
    (sealed / result["sealed_evaluation"]["filename"]).unlink()
    with pytest.raises(ValueError, match="approval"):
        development_study.study_consented_development(development, manifest, digest, **options)
    manifest_bytes = manifest.read_bytes()
    manifest_digest = hashlib.sha256(manifest_bytes).hexdigest()
    approved = {
        **options,
        "independent_development_confirmed": True,
        "folds": 2,
        "expected_manifest_sha256": manifest_digest,
    }
    with pytest.raises(ValueError, match="manifest fingerprint"):
        development_study.study_consented_development(
            development, manifest, digest, **(approved | {"expected_manifest_sha256": None})
        )
    manifest.write_bytes(manifest_bytes + b" ")
    with pytest.raises(ValueError, match="manifest fingerprint"):
        development_study.study_consented_development(development, manifest, digest, **approved)
    manifest.write_bytes(manifest_bytes)
    oversized = json.loads(manifest_bytes)
    oversized["sealed_evaluation"]["rows"] = 10**12
    oversized["source_rows"] = 10**12 + oversized["development"]["rows"]
    manifest.write_text(json.dumps(oversized))
    with pytest.raises(ValueError, match="manifest evidence"):
        development_study.study_consented_development(
            development,
            manifest,
            digest,
            **(approved | {"expected_manifest_sha256": hashlib.sha256(manifest.read_bytes()).hexdigest()}),
        )
    manifest.write_bytes(manifest_bytes)
    report = development_study.study_consented_development(development, manifest, digest, **approved)
    assert report["consented_development"]["sealed_input_read"] is False
    assert report["consented_development"]["model_persisted"] is False
    assert len(report["recipes"]) == 4
    with pytest.raises(ValueError, match="fingerprint|manifest"):
        development_study.study_consented_development(development, manifest, "0" * 64, **approved)
    assert not list(tmp_path.rglob("*.pkl"))
    real_study = development_study.study

    def change_manifest_after_fit(*args, **kwargs):
        result = real_study(*args, **kwargs)
        manifest.write_bytes(manifest_bytes + b" ")
        return result

    monkeypatch.setattr(development_study, "study", change_manifest_after_fit)
    with pytest.raises(ValueError, match="manifest changed"):
        development_study.study_consented_development(development, manifest, digest, **approved)
    manifest.write_bytes(manifest_bytes)

    def withdraw_after_fit(*args, **kwargs):
        result = real_study(*args, **kwargs)
        assert delete_donation(database, receipts[0])
        return result

    monkeypatch.setattr(development_study, "study", withdraw_after_fit)
    with pytest.raises(ValueError, match="no longer eligible"):
        development_study.study_consented_development(development, manifest, digest, **approved)


def test_source_metadata_survives_unavailable_git_and_package_metadata(monkeypatch):
    import importlib.metadata
    import subprocess

    import src.consented_split as module

    def unavailable(*_args, **_kwargs):
        raise subprocess.CalledProcessError(1, ["git"])

    monkeypatch.setattr(module.subprocess, "run", unavailable)

    def missing_package(_name):
        raise importlib.metadata.PackageNotFoundError

    monkeypatch.setattr(module.importlib.metadata, "version", missing_package)

    metadata = module._source_metadata()

    assert metadata["source_revision"] is None
    assert metadata["source_tree_dirty"] is None
    assert metadata["libraries"] == {"pandas": "unknown", "scikit-learn": "unknown"}


def test_source_metadata_survives_git_executable_failure(monkeypatch):
    import src.consented_split as module

    monkeypatch.setattr(
        module.subprocess,
        "run",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(OSError("git unavailable")),
    )

    metadata = module._source_metadata()

    assert metadata["source_revision"] is None
    assert metadata["source_tree_dirty"] is None


def test_private_output_directory_rejects_repository_and_unsafe_paths(tmp_path, monkeypatch):
    import src.consented_split as module

    repository = tmp_path / "repository"
    repository.mkdir()
    monkeypatch.setattr(module, "ROOT", repository)

    with pytest.raises(ValueError, match="outside the repository"):
        module._private_output_directory(repository)
    with pytest.raises(ValueError, match="outside the repository"):
        module._private_output_directory(repository / "scratch" / "splits")

    private = repository / "data" / "donations" / "split"
    assert module._private_output_directory(private) == private
    assert private.is_dir()

    monkeypatch.setattr(
        module,
        "ensure_private_directory",
        lambda _path: (_ for _ in ()).throw(OSError("unsafe permissions")),
    )
    with pytest.raises(ValueError, match="OSError"):
        module._private_output_directory(tmp_path / "outside")


def test_private_output_writer_refuses_any_existing_output(tmp_path):
    from src.consented_split import _write_private_outputs

    existing = tmp_path / "existing.csv"
    existing.write_text("keep\n", encoding="utf-8")
    missing = tmp_path / "missing.csv"

    with pytest.raises(ValueError, match="refusing to overwrite"):
        _write_private_outputs([(missing, b"new\n"), (existing, b"old\n")], before_publish=lambda: None)

    assert existing.read_text(encoding="utf-8") == "keep\n"
    assert not missing.exists()


def test_private_output_writer_surfaces_staging_failure_without_artifacts(tmp_path, monkeypatch):
    import src.consented_split as module

    destination = tmp_path / "split.csv"
    real_named_temporary_file = module.tempfile.NamedTemporaryFile

    class FailingWriter:
        def __init__(self):
            self.name = str(tmp_path / ".split-fixture")

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def write(self, _content):
            raise OSError("simulated staging failure")

        def flush(self):
            return None

        def fileno(self):
            return 0

    monkeypatch.setattr(module.tempfile, "NamedTemporaryFile", lambda **_kwargs: FailingWriter())
    try:
        with pytest.raises(ValueError, match="OSError"):
            module._write_private_outputs([(destination, b"fixture\n")], before_publish=lambda: None)
    finally:
        monkeypatch.setattr(module.tempfile, "NamedTemporaryFile", real_named_temporary_file)

    assert not destination.exists()
