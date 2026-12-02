from __future__ import annotations

import json
import warnings

import pandas as pd
import pytest

import src.import_public_dataset as public_import
from src.data import DatasetError, dataset_manifest, load_dataset
from src.import_public_dataset import UCI_LICENSE


def use_temporary_raw_dir(tmp_path, monkeypatch):
    raw = tmp_path / "data" / "raw"
    raw.mkdir(parents=True)
    monkeypatch.setattr(public_import, "ROOT", tmp_path)
    return raw


def test_import_uci_tsv_adds_attribution_and_public_provenance(tmp_path, monkeypatch):
    raw = use_temporary_raw_dir(tmp_path, monkeypatch)
    source = tmp_path / "uci.tsv"
    source.write_text("ham\tSalamat po\nspam\tClaim your prize now\n", encoding="utf-8")
    output = public_import.import_dataset(source, raw / "uci.csv", input_format="uci-tsv")
    dataset = load_dataset(output, require_both_classes=True, min_class_count=0)

    assert dataset.class_counts == {"ham": 1, "spam": 1}
    assert dataset.records[0].provenance == {
        "dataset_id": "uci-sms-spam-collection-228",
        "dataset_version": "1.0",
        "license": UCI_LICENSE,
        "collection_period": "historical; exact per-message dates unavailable",
    }
    assert dataset.summary()["data_kind_counts"] == {"public": 2}
    manifest = dataset_manifest(dataset)
    assert "Salamat po" not in json.dumps(manifest)
    assert manifest["sources"][0]["class_counts"] == dataset.class_counts


def test_cli_imports_uci_and_prints_attribution(tmp_path, monkeypatch, capsys):
    raw = use_temporary_raw_dir(tmp_path, monkeypatch)
    source = tmp_path / "uci.tsv"
    source.write_text("ham\tSalamat po\nspam\tClaim your prize now\n", encoding="utf-8")
    output = raw / "imported" / "uci.csv"

    assert public_import.main(["--input", str(source), "--output", str(output)]) == 0

    assert output.is_file()
    printed = capsys.readouterr().out
    assert UCI_LICENSE in printed
    assert "uci-sms-spam-collection" not in printed


def test_cli_rejects_a_missing_input_with_a_data_error(tmp_path, monkeypatch):
    use_temporary_raw_dir(tmp_path, monkeypatch)

    with pytest.raises(DatasetError, match="Input dataset not found"):
        public_import.main(["--input", str(tmp_path / "missing.csv")])


def test_cli_normalizes_a_kaggle_export_into_external_storage(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(public_import, "ROOT", tmp_path)
    (tmp_path / "data" / "external").mkdir(parents=True)
    source = tmp_path / "kaggle.csv"
    source.write_text(
        "text,category,date_received,language\nSalamat po,otp,2026-01-01,tl\nWin a prize now,spam,2026-01-02,en\n",
        encoding="utf-8",
    )
    output = tmp_path / "data" / "external" / "ph-spam.csv"

    assert public_import.main(["--input", str(source), "--source", "kaggle-ph", "--output", str(output)]) == 0

    assert output.is_file()
    assert "Normalized Kaggle PH SMS rows: 2" in capsys.readouterr().out


def test_import_refuses_output_outside_ignored_raw_dir(tmp_path, monkeypatch):
    use_temporary_raw_dir(tmp_path, monkeypatch)
    source = tmp_path / "uci.tsv"
    source.write_text("ham\tHello\nspam\tPrize\n", encoding="utf-8")
    with pytest.raises(DatasetError, match="inside ignored raw-data"):
        public_import.import_dataset(source, tmp_path / "public.csv", input_format="uci-tsv")


def test_import_refuses_to_overwrite(tmp_path, monkeypatch):
    raw = use_temporary_raw_dir(tmp_path, monkeypatch)
    source = tmp_path / "uci.tsv"
    source.write_text("ham\tHello\nspam\tPrize\n", encoding="utf-8")
    output = raw / "uci.csv"
    output.write_text("existing", encoding="utf-8")
    with pytest.raises(DatasetError, match="overwrite"):
        public_import.import_dataset(source, output, input_format="uci-tsv")


def test_source_provenance_must_be_consistent_per_file(tmp_path):
    path = tmp_path / "inconsistent.csv"
    pd.DataFrame(
        [
            ("ham", "hello", "dataset-a"),
            ("spam", "prize", "dataset-b"),
        ],
        columns=("label", "message", "dataset_id"),
    ).to_csv(path, index=False)
    with pytest.raises(DatasetError, match="dataset_id must be consistent"):
        load_dataset(path, min_class_count=0)


def test_validation_errors_do_not_echo_sms_content(tmp_path):
    secret = "Your secret OTP is 493821; never disclose"
    path = tmp_path / "conflict.csv"
    pd.DataFrame([("ham", secret), ("spam", secret)], columns=("label", "message")).to_csv(path, index=False)
    with pytest.raises(DatasetError) as error:
        load_dataset(path, min_class_count=0)
    assert secret not in str(error.value)


def test_import_rejects_unknown_input_format_without_echoing_data(tmp_path, monkeypatch):
    raw = use_temporary_raw_dir(tmp_path, monkeypatch)
    source = tmp_path / "source.csv"
    source.write_text("label,message\nham,Fictional message\n", encoding="utf-8")

    with pytest.raises(DatasetError, match="input_format must be auto, csv, or uci-tsv"):
        public_import.import_dataset(source, raw / "out.csv", input_format="yaml")

    assert not (raw / "out.csv").exists()


def test_import_auto_detects_kaggle_v1_v2_csv_columns(tmp_path, monkeypatch):
    raw = use_temporary_raw_dir(tmp_path, monkeypatch)
    source = tmp_path / "kaggle.csv"
    source.write_text("v1,v2\nham,Fictional safe\nspam,Fictional prize\n", encoding="utf-8")

    output = public_import.import_dataset(source, raw / "normalized.csv")

    assert pd.read_csv(output)["label"].tolist() == ["ham", "spam"]


def test_import_rejects_unreadable_csv_without_exposing_source(tmp_path, monkeypatch):
    raw = use_temporary_raw_dir(tmp_path, monkeypatch)
    source = tmp_path / "invalid.csv"
    source.write_bytes(b"\xff\xfe\x00")

    with pytest.raises(DatasetError, match="cannot be read as a valid CSV or TSV") as error:
        public_import.import_dataset(source, raw / "out.csv")

    assert str(source) not in str(error.value)
    assert not (raw / "out.csv").exists()


def test_import_requires_label_message_or_v1_v2_columns(tmp_path, monkeypatch):
    raw = use_temporary_raw_dir(tmp_path, monkeypatch)
    source = tmp_path / "wrong-columns.csv"
    source.write_text("text,category\nFictional,prize\n", encoding="utf-8")

    with pytest.raises(DatasetError, match="label/message or Kaggle v1/v2"):
        public_import.import_dataset(source, raw / "out.csv")


def test_import_rejects_blank_messages(tmp_path, monkeypatch):
    raw = use_temporary_raw_dir(tmp_path, monkeypatch)
    source = tmp_path / "blank.csv"
    source.write_text("label,message\nham,   \n", encoding="utf-8")

    with pytest.raises(DatasetError, match="contains blank messages"):
        public_import.import_dataset(source, raw / "out.csv")

    assert not (raw / "out.csv").exists()


def test_cli_normalizes_tagalog_export_to_default_external_path(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(public_import, "ROOT", tmp_path)
    (tmp_path / "data" / "external").mkdir(parents=True)
    source = tmp_path / "tagalog.csv"
    source.write_text(
        "text,label,language\nFictional OTP,otp,tl\nFictional promo,ads,tl\n",
        encoding="utf-8",
    )

    assert public_import.main(["--input", str(source), "--source", "kaggle-tagalog"]) == 0

    output = tmp_path / "data" / "external" / "tagalog-sms.csv"
    assert output.is_file()
    assert pd.read_csv(output)["label"].tolist() == ["ham", "spam"]
    assert "Normalized Kaggle Tagalog-SMS rows: 2" in capsys.readouterr().out


def test_cli_kaggle_validation_errors_are_parser_errors(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(public_import, "ROOT", tmp_path)
    (tmp_path / "data" / "external").mkdir(parents=True)

    with pytest.raises(SystemExit) as error:
        public_import.main(
            [
                "--input",
                str(tmp_path / "missing.csv"),
                "--source",
                "kaggle-ph",
                "--output",
                str(tmp_path / "data" / "external" / "out.csv"),
            ]
        )

    assert error.value.code == 2
    assert "Kaggle SMS CSV was not found" in capsys.readouterr().err


def test_module_entrypoint_imports_uci(tmp_path, monkeypatch):
    import runpy
    import sys

    monkeypatch.setattr("src.data.ROOT", tmp_path)
    raw = tmp_path / "data" / "raw"
    raw.mkdir(parents=True)
    source = tmp_path / "entry.csv"
    output = raw / "entry-output.csv"
    source.write_text("label,message\nham,Fictional safe\nspam,Fictional prize\n", encoding="utf-8")
    monkeypatch.setattr(
        sys,
        "argv",
        ["import_public_dataset", "--input", str(source), "--output", str(output)],
    )

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        with pytest.raises(SystemExit) as error:
            runpy.run_module("src.import_public_dataset", run_name="__main__")

    assert error.value.code == 0
    assert output.is_file()
