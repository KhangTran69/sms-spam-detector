"""Importer regression coverage using fictional, masked-only fixtures."""

from __future__ import annotations

import os
import stat
import warnings
from datetime import date

import pandas as pd
import pytest

from src.consented_data import main as preflight_main
from src.data import DatasetError, load_dataset
from src.import_consented import import_consented
from src.import_consented import main as importer_main


def _fixture(tmp_path, rows: list[dict[str, str]]) -> tuple[object, object]:
    source = tmp_path / "private_participant_batch.csv"
    output = tmp_path / "protected"
    pd.DataFrame(rows).to_csv(source, index=False)
    return source, output


def _valid_rows() -> list[dict[str, str]]:
    common = {
        "data_kind": "consented",
        "source": "consented_batch_01",
        "category": "school_work",
        "language": "en",
        "consent_record_id": "consent_001",
        "consent_verified": "true",
        "consent_active": "true",
        "review_consent": "true",
        "model_research_consent": "true",
        "authorized_to_share": "true",
        "consent_scope": "training_and_evaluation",
        "consent_version": "v1",
        "consent_date": "2026-01-15",
        "retention_until": "2027-01-15",
        "received_at": "2026-01-14T12:00:00Z",
        "scam_assessment": "not_suspected",
        "reviewer_a_id": "reviewer_a",
        "reviewer_b_id": "reviewer_b",
        "adjudicator_id": "",
        "reviewer_a_scam_assessment": "not_suspected",
        "reviewer_a_label_confidence": "high",
        "reviewer_b_scam_assessment": "not_suspected",
        "reviewer_b_label_confidence": "high",
        "adjudicated_scam_assessment": "not_suspected",
        "adjudicated_label_confidence": "high",
        "review_status": "adjudicated",
    }
    return [
        {
            **common,
            "label": "ham",
            "message": "Your appointment is confirmed for Monday.",
            "group": "campaign_safe_01",
            "reviewer_a_label": "ham",
            "reviewer_b_label": "ham",
            "adjudicated_label": "ham",
        },
        {
            **common,
            "label": "spam",
            "message": "Claim your reward now at URLTOKEN.",
            "group": "campaign_scam_02",
            "consent_record_id": "consent_002",
            "reviewer_a_label": "spam",
            "reviewer_b_label": "spam",
            "adjudicated_label": "spam",
            "scam_assessment": "suspected",
            "reviewer_a_scam_assessment": "suspected",
            "reviewer_b_scam_assessment": "suspected",
            "adjudicated_scam_assessment": "suspected",
        },
    ]


def test_importer_uses_shared_schema_and_outputs_loader_compatible_file(tmp_path) -> None:
    rows = _valid_rows()
    source, output = _fixture(tmp_path, rows)

    result = import_consented(source, purpose="training", output_dir=output, today=date(2026, 10, 21))
    imported = output / result["output"]
    dataset = load_dataset(imported, require_both_classes=True, min_class_count=0)

    assert result["rows_written"] == 2
    assert dataset.class_counts == {"ham": 1, "spam": 1}
    assert dataset.frame["data_kind"].eq("consented").all()
    assert set(dataset.frame["group"]) == {"campaign_safe_01", "campaign_scam_02"}
    assert "private_participant_batch.csv" not in str(result)
    assert rows[0]["message"] not in str(result)
    if os.name == "posix":
        assert stat.S_IMODE(output.stat().st_mode) == 0o700
        assert stat.S_IMODE(imported.stat().st_mode) == 0o600


def test_preflight_normalized_headers_and_label_aliases_import_end_to_end(tmp_path) -> None:
    rows = _valid_rows()
    rows[0]["label"] = rows[0]["reviewer_a_label"] = rows[0]["reviewer_b_label"] = "Legitimate"
    rows[0]["adjudicated_label"] = "legitimate"
    rows[1]["label"] = rows[1]["reviewer_a_label"] = rows[1]["reviewer_b_label"] = "scam"
    rows[1]["adjudicated_label"] = "scam"
    source, output = _fixture(tmp_path, rows)
    frame = pd.read_csv(source)
    frame.columns = [column.replace("_", " ").title() for column in frame.columns]
    frame.to_csv(source, index=False)

    assert preflight_main([str(source), "--purpose", "training"]) == 0
    result = import_consented(source, purpose="training", output_dir=output, today=date(2026, 10, 21))
    imported = output / result["output"]
    dataset = load_dataset(imported, require_both_classes=True, min_class_count=0)

    assert dataset.class_counts == {"ham": 1, "spam": 1}
    assert set(pd.read_csv(imported)["label"]) == {"ham", "spam"}


def test_documented_cli_workflow_accepts_fictional_fixture(tmp_path, capsys) -> None:
    source, output = _fixture(tmp_path, _valid_rows())

    assert preflight_main([str(source), "--purpose", "training"]) == 0
    assert '"valid": true' in capsys.readouterr().out
    assert importer_main(["--input", str(source), "--purpose", "training", "--output-dir", str(output)]) == 0
    imported_report = capsys.readouterr().out
    assert '"rows_written": 2' in imported_report
    assert source.name not in imported_report
    assert (output / next(path.name for path in output.glob("*.csv"))).exists()


@pytest.mark.parametrize(
    ("overrides", "purpose", "expected_rule"),
    [
        ({"consent_active": "false"}, "training", "consent_inactive_or_revoked"),
        ({"retention_until": "2026-10-20"}, "training", "retention_expired_or_invalid"),
        (
            {
                "reviewer_a_label": "ham",
                "reviewer_b_label": "spam",
                "label": "spam",
                "adjudicated_label": "spam",
                "adjudicator_id": "reviewer_a",
            },
            "training",
            "independent_adjudicator_required_for_disagreement",
        ),
        ({"consent_scope": "training"}, "evaluation", "consent_does_not_cover_evaluation"),
        ({"consent_scope": "evaluation"}, "training", "consent_does_not_cover_training"),
    ],
)
def test_importer_rejects_consent_and_review_failures_without_echoing_content(
    tmp_path, overrides, purpose, expected_rule
) -> None:
    rows = _valid_rows()
    rows[0].update(overrides)
    secret = "Fictional message with masked content only."
    rows[0]["message"] = secret
    source, output = _fixture(tmp_path, rows)

    with pytest.raises(ValueError, match=expected_rule) as raised:
        import_consented(source, purpose=purpose, output_dir=output, today=date(2026, 10, 21))

    assert secret not in str(raised.value)
    assert not output.exists()


def test_evaluation_import_requires_both_labels(tmp_path) -> None:
    rows = _valid_rows()
    rows[0]["consent_scope"] = "training_and_evaluation"
    rows[1]["consent_scope"] = "training_and_evaluation"
    rows[1]["label"] = rows[1]["adjudicated_label"] = "ham"
    rows[1]["reviewer_a_label"] = rows[1]["reviewer_b_label"] = "ham"
    source, output = _fixture(tmp_path, rows)

    with pytest.raises(ValueError, match="evaluation_batch_requires_both_labels"):
        import_consented(source, purpose="evaluation", output_dir=output, today=date(2026, 10, 21))


def test_importer_rejects_unmasked_values_using_shared_preflight(tmp_path) -> None:
    rows = _valid_rows()
    rows[0]["message"] = "Fictional SMS with 09171234567 and [CODE]."
    source, output = _fixture(tmp_path, rows)

    with pytest.raises(ValueError, match="possible_phone_number"):
        import_consented(source, purpose="training", output_dir=output, today=date(2026, 10, 21))
    assert not output.exists()


def test_training_loader_rechecks_consent_even_when_import_is_bypassed(tmp_path) -> None:
    rows = _valid_rows()
    rows[0]["consent_active"] = "false"
    source, _ = _fixture(tmp_path, rows)

    with pytest.raises(DatasetError, match="consent_inactive_or_revoked"):
        load_dataset(source, require_both_classes=False, min_class_count=0)


def test_final_evaluation_loader_requires_evaluation_consent_scope(tmp_path) -> None:
    row = _valid_rows()[0]
    row["consent_scope"] = "training"
    source, _ = _fixture(tmp_path, [row])

    with pytest.raises(DatasetError, match="consent_does_not_cover_evaluation"):
        load_dataset(source, role="holdout", require_both_classes=False, min_class_count=0)


def test_training_loader_rejects_consent_without_review_metadata(tmp_path) -> None:
    path = tmp_path / "unreviewed-consented.csv"
    pd.DataFrame(
        [
            ("ham", "Fictional safe message one", "consented", "batch_a", "school_work", "en", "campaign_a"),
            ("spam", "Fictional scam message two", "consented", "batch_a", "phishing", "en", "campaign_b"),
        ],
        columns=("label", "message", "data_kind", "source", "category", "language", "group"),
    ).to_csv(path, index=False)

    with pytest.raises(DatasetError, match="approved consented intake schema") as raised:
        load_dataset(path, require_both_classes=False, min_class_count=0)

    assert "Fictional safe message" not in str(raised.value)


def test_importer_refuses_tracked_output_directory(tmp_path, monkeypatch):
    import src.import_consented as importer

    source, _ = _fixture(tmp_path, _valid_rows())
    root = tmp_path / "repository"
    root.mkdir()
    monkeypatch.setattr(importer, "ROOT", root)
    monkeypatch.setattr(importer, "CONSENTED_DIR", root / "data" / "raw" / "consented")
    with pytest.raises(DatasetError, match="dedicated ignored private storage"):
        import_consented(source, output_dir=root / "docs", today=date(2026, 10, 21))
    assert not (root / "docs").exists()


@pytest.mark.parametrize("kind", ["synthetic", "public", "unknown", ""])
def test_loader_refuses_reclassified_consent_metadata(tmp_path, kind):
    rows = _valid_rows()
    for row in rows:
        row["data_kind"] = kind
        row["donation_record_digest"] = "a" * 64
    source, _ = _fixture(tmp_path, rows)
    with pytest.raises(DatasetError, match="exclusively consented provenance"):
        load_dataset(source, min_class_count=0)


def test_loader_refuses_exact_duplicate_consent_headers(tmp_path):
    source, _ = _fixture(tmp_path, _valid_rows())
    lines = source.read_text().splitlines()
    source.write_text("\n".join([lines[0] + ",consent_active", *(line + ",false" for line in lines[1:])]) + "\n")
    with pytest.raises(DatasetError, match="strict intake CSV"):
        load_dataset(source, min_class_count=0)


def test_loader_refuses_ragged_consent_rows(tmp_path):
    source, _ = _fixture(tmp_path, _valid_rows())
    lines = source.read_text().splitlines()
    source.write_text("\n".join([lines[0], lines[1] + ",unexpected", lines[2]]) + "\n")
    with pytest.raises(DatasetError, match="strict intake CSV|not valid CSV"):
        load_dataset(source, min_class_count=0)


@pytest.mark.parametrize(
    ("column", "value"),
    [
        ("source", "donation_intake"),
        ("data_source", "consented_batch_fixture"),
        ("dataset_id", "local-consented-donation"),
        ("license", "consented-private"),
        ("record_id", "donation_" + "a" * 64),
        ("eligible_for_modeling", "false"),
    ],
)
def test_loader_refuses_partially_stripped_private_derivative(tmp_path, column, value):
    path = tmp_path / "relabeled.csv"
    pd.DataFrame(
        [
            {
                "message": "Fictional partially stripped derivative",
                "label": "ham",
                "data_kind": "synthetic",
                column: value,
            },
        ]
    ).to_csv(path, index=False)
    with pytest.raises(DatasetError, match="exclusively consented provenance"):
        load_dataset(path, min_class_count=0, require_both_classes=False)


def test_importer_rejects_unknown_purpose_before_reading_input(tmp_path):
    with pytest.raises(DatasetError, match="purpose must be training or evaluation"):
        import_consented(tmp_path / "missing.csv", purpose="other")


def test_importer_wraps_intake_read_errors_without_source_path(tmp_path):
    missing = tmp_path / "private-missing-batch.csv"

    with pytest.raises(DatasetError, match="Could not read intake CSV") as error:
        import_consented(missing, output_dir=tmp_path / "protected")

    assert str(missing) not in str(error.value)


def test_importer_uses_legacy_role_alias(tmp_path):
    source, output = _fixture(tmp_path, _valid_rows())

    result = import_consented(source, role="holdout", output_dir=output, today=date(2026, 10, 21))

    assert result["purpose"] == "evaluation"


def test_importer_refuses_existing_content_addressed_destination(tmp_path):
    source, output = _fixture(tmp_path, _valid_rows())
    first = import_consented(source, output_dir=output, today=date(2026, 10, 21))

    with pytest.raises(DatasetError, match="Refusing to overwrite an existing consented batch"):
        import_consented(source, output_dir=output, today=date(2026, 10, 21))

    assert first["output"] in {path.name for path in output.iterdir()}


def test_importer_refuses_shared_output_directory_permissions(tmp_path):
    if os.name != "posix":
        pytest.skip("POSIX permission semantics")
    source, output = _fixture(tmp_path, _valid_rows())
    output.mkdir(mode=0o755)
    output.chmod(0o755)

    with pytest.raises(DatasetError, match="must have restrictive permissions"):
        import_consented(source, output_dir=output, today=date(2026, 10, 21))


def test_importer_reports_cleanup_failure_after_reconciliation_error(tmp_path, monkeypatch):
    import src.import_consented as importer

    source, output = _fixture(tmp_path, _valid_rows())
    monkeypatch.setattr(importer, "_remove_temporary", lambda path: False)
    monkeypatch.setattr(
        importer,
        "current_intake_rows",
        lambda *args, **kwargs: (_ for _ in ()).throw(RuntimeError("fictional failure")),
    )

    with pytest.raises(DatasetError, match="Temporary consented data cleanup failed"):
        importer.import_consented(source, output_dir=output, today=date(2026, 10, 21))


def test_importer_reports_write_failure_without_message_content(tmp_path, monkeypatch):
    import src.import_consented as importer

    source, output = _fixture(tmp_path, _valid_rows())

    def fail_write(*args, **kwargs):
        raise OSError("fictional disk failure")

    monkeypatch.setattr(importer, "publish_private_file", fail_write)

    with pytest.raises(DatasetError, match="could not be written") as error:
        importer.import_consented(source, output_dir=output, today=date(2026, 10, 21))

    assert "Fictional" not in str(error.value)
    assert not list(output.glob("*.csv"))


def test_importer_reports_write_cleanup_failure_without_message_content(tmp_path, monkeypatch):
    import src.import_consented as importer

    source, output = _fixture(tmp_path, _valid_rows())

    def fail_write(*args, **kwargs):
        raise OSError("fictional disk failure")

    monkeypatch.setattr(importer, "publish_private_file", fail_write)
    monkeypatch.setattr(importer, "_remove_temporary", lambda path: False)

    with pytest.raises(DatasetError, match="Temporary consented data cleanup failed"):
        importer.import_consented(source, output_dir=output, today=date(2026, 10, 21))


def test_importer_distinguishes_concurrent_destination_publication(tmp_path, monkeypatch):
    import src.import_consented as importer

    source, output = _fixture(tmp_path, _valid_rows())

    def publish_then_fail(temporary, destination):
        destination.write_text("fictional competing writer", encoding="utf-8")
        raise OSError("fictional race")

    monkeypatch.setattr(importer, "publish_private_file", publish_then_fail)

    with pytest.raises(DatasetError, match="Refusing to overwrite an existing consented batch"):
        importer.import_consented(source, output_dir=output, today=date(2026, 10, 21))


def test_importer_reports_post_write_cleanup_failure(tmp_path, monkeypatch):
    import src.import_consented as importer

    source, output = _fixture(tmp_path, _valid_rows())
    monkeypatch.setattr(importer, "_remove_temporary", lambda path: False)

    with pytest.raises(DatasetError, match="Temporary consented data cleanup failed"):
        importer.import_consented(source, output_dir=output, today=date(2026, 10, 21))


def test_remove_temporary_handles_none_and_unlink_errors(tmp_path, monkeypatch):
    import src.import_consented as importer

    assert importer._remove_temporary(None) is True
    path = tmp_path / "temporary"
    path.write_text("fictional", encoding="utf-8")
    monkeypatch.setattr(importer.Path, "unlink", lambda *args, **kwargs: (_ for _ in ()).throw(OSError("denied")))

    assert importer._remove_temporary(path) is False


def test_importer_cli_returns_two_for_missing_private_input(tmp_path, capsys):
    assert importer_main(["--input", str(tmp_path / "missing.csv"), "--output-dir", str(tmp_path / "out")]) == 2
    captured = capsys.readouterr()
    assert "data error:" in captured.out
    assert "private-missing" not in captured.out


def test_module_entrypoint_runs_importer(tmp_path, monkeypatch):
    import runpy
    import sys

    source, output = _fixture(tmp_path, _valid_rows())
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "import_consented",
            "--input",
            str(source),
            "--purpose",
            "training",
            "--output-dir",
            str(output),
        ],
    )

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        with pytest.raises(SystemExit) as error:
            runpy.run_module("src.import_consented", run_name="__main__")

    assert error.value.code == 0
    assert list(output.glob("*.csv"))


def test_template_columns_match_the_committed_intake_template():
    from src.import_consented import template_columns

    columns = template_columns()

    assert "consent_record_id" in columns
    assert "reviewer_a_label" in columns
    assert "message" in columns


def test_importer_rejects_invalid_labels_after_preflight_with_patched_normalizer(tmp_path, monkeypatch):
    import src.import_consented as importer

    source, output = _fixture(tmp_path, _valid_rows())

    class ValidReport:
        valid = True
        rows = 2
        labels = {"ham": 1, "spam": 1}
        languages = {"en": 2}
        categories = {"school_work": 2}
        groups = 2
        findings = ()

    monkeypatch.setattr(importer, "_read_intake_csv", lambda path: (b"fictional", pd.DataFrame()))
    monkeypatch.setattr(importer, "validate_batch", lambda *args, **kwargs: ValidReport())
    monkeypatch.setattr(importer, "normalize_intake_columns", lambda frame: pd.DataFrame({"label": ["invalid"]}))

    with pytest.raises(DatasetError, match="Consent intake contains invalid labels"):
        importer.import_consented(source, output_dir=output)


def test_importer_reports_private_directory_creation_failures(tmp_path, monkeypatch):
    import src.import_consented as importer

    source, output = _fixture(tmp_path, _valid_rows())
    monkeypatch.setattr(importer, "ensure_private_directory", lambda path: (_ for _ in ()).throw(OSError("denied")))

    with pytest.raises(DatasetError, match="Protected output directory cannot be created"):
        importer.import_consented(source, output_dir=output, today=date(2026, 10, 21))


def test_importer_removes_temp_when_reconciliation_rejects(tmp_path, monkeypatch):
    import src.import_consented as importer

    source, output = _fixture(tmp_path, _valid_rows())
    monkeypatch.setattr(
        importer,
        "current_intake_rows",
        lambda *args, **kwargs: (_ for _ in ()).throw(ValueError("fictional mismatch")),
    )

    with pytest.raises(DatasetError, match="Current donation reconciliation refused"):
        importer.import_consented(source, output_dir=output, today=date(2026, 10, 21))

    assert not list(output.glob("*.tmp"))
    assert not list(output.glob("*.csv"))
