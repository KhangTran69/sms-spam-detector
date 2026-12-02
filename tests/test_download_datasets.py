from __future__ import annotations

import io
import os
import urllib.error
import urllib.request
import zipfile
from types import SimpleNamespace

import pytest

import scripts.download_datasets as dataset_downloader
import src.public_datasets as public_datasets
from scripts.download_datasets import main
from src.public_datasets import (
    _KaggleCredentialRedirectHandler,
    download_kaggle_ph,
    download_kaggle_tagalog,
    download_ph_github_csv,
)


def zip_bytes(*members: tuple[str, str]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, content in members:
            archive.writestr(name, content)
    return buffer.getvalue()


def mock_kaggle_opener(monkeypatch, content: bytes):
    captured = {}

    class FakeOpener:
        def open(self, request, *, timeout):
            captured["request"] = request
            captured["timeout"] = timeout
            return io.BytesIO(content)

    def build_opener(*handlers):
        captured["handlers"] = handlers
        return FakeOpener()

    monkeypatch.setattr("urllib.request.build_opener", build_opener)
    return captured


def test_kaggle_redirect_handler_removes_authorization_across_origins():
    request = urllib.request.Request(
        "https://www.kaggle.com/api/v1/download",
        headers={"Authorization": "Basic fixture-credential", "User-Agent": "test-agent"},
    )
    handler = _KaggleCredentialRedirectHandler()

    redirected = handler.redirect_request(
        request,
        None,
        302,
        "Found",
        {},
        "https://storage.googleapis.com/dataset/archive.zip",
    )

    assert redirected is not None
    assert redirected.get_header("Authorization") is None
    assert redirected.get_header("User-agent") == "test-agent"


def test_kaggle_redirect_handler_keeps_authorization_on_same_origin():
    request = urllib.request.Request(
        "https://www.kaggle.com/api/v1/download",
        headers={"Authorization": "Basic fixture-credential"},
    )
    redirected = _KaggleCredentialRedirectHandler().redirect_request(
        request, None, 302, "Found", {}, "https://www.kaggle.com/datasets/archive.zip"
    )

    assert redirected is not None
    assert redirected.get_header("Authorization") == "Basic fixture-credential"


def test_downloader_requires_kaggle_credentials_before_network(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("KAGGLE_USERNAME", raising=False)
    monkeypatch.delenv("KAGGLE_KEY", raising=False)

    with pytest.raises(SystemExit) as error:
        main(["--dataset", "tagalog-sms", "--output", str(tmp_path / "dataset.csv")])

    assert error.value.code == 2
    assert "KAGGLE_USERNAME" in capsys.readouterr().err


def test_downloader_extracts_csv_and_writes_message_free_metadata(tmp_path, monkeypatch):
    content = b"date-received,category,text\n2026-01-01,spam,secret SMS text\n"
    archive = zip_bytes(("nested/messages.csv", content))
    captured = mock_kaggle_opener(monkeypatch, archive)
    output = tmp_path / "data.csv"

    result = download_kaggle_ph(output, "kaggle-user", "kaggle-token")

    assert result == output
    assert any(isinstance(handler, _KaggleCredentialRedirectHandler) for handler in captured["handlers"])
    assert captured["request"].get_header("Authorization") is not None
    assert output.read_bytes() == content
    metadata = (tmp_path / "data.csv.metadata.json").read_text(encoding="utf-8")
    assert "secret SMS text" not in metadata
    assert "CC BY 4.0" in metadata
    assert "sha256" in metadata
    assert "downloaded_at_utc" in metadata
    if os.name != "nt":
        assert output.stat().st_mode & 0o777 == 0o600
        assert output.with_suffix(output.suffix + ".metadata.json").stat().st_mode & 0o777 == 0o600
        assert output.parent.stat().st_mode & 0o777 == 0o700


def test_ph_downloader_uses_the_public_github_csv_without_credentials(tmp_path, monkeypatch):
    content = b"date-received,date-read,sender,category,text\n2026-01-01,,redacted_contact,spam,Synthetic fixture\n"
    request_urls = []

    def open_request(request, **_kwargs):
        request_urls.append(request.full_url)
        return io.BytesIO(content)

    monkeypatch.setattr("urllib.request.urlopen", open_request)
    output = tmp_path / "ph-raw.csv"

    result = download_ph_github_csv(output)

    assert result == output
    assert output.read_bytes() == content
    assert request_urls == [
        "https://raw.githubusercontent.com/scottleechua/data/main/spam-and-marketing-sms/text-messages.csv"
    ]
    metadata = output.with_suffix(".csv.metadata.json").read_text(encoding="utf-8")
    assert "CC BY 4.0" in metadata
    assert "raw.githubusercontent.com/scottleechua/data/main/spam-and-marketing-sms/text-messages.csv" in metadata
    assert "Synthetic fixture" not in metadata
    if os.name != "nt":
        assert output.stat().st_mode & 0o777 == 0o600
        assert output.with_suffix(".csv.metadata.json").stat().st_mode & 0o777 == 0o600


def test_ph_downloader_rejects_non_csv_responses_without_writing(tmp_path, monkeypatch):
    monkeypatch.setattr("urllib.request.urlopen", lambda *_args, **_kwargs: io.BytesIO(b"upstream error"))
    output = tmp_path / "ph-raw.csv"

    with pytest.raises(ValueError, match="text and category columns"):
        download_ph_github_csv(output)

    assert not output.exists()


def test_downloader_restricts_managed_external_directory(tmp_path, monkeypatch):
    external = tmp_path / "data" / "external"
    external.mkdir(parents=True)
    monkeypatch.setattr("src.import_public_dataset.ROOT", tmp_path)
    archive = zip_bytes(("messages.csv", "date-received,category,text\n2026-01-01,spam,synthetic\n"))
    mock_kaggle_opener(monkeypatch, archive)

    output = download_kaggle_ph(external / "raw.csv", "kaggle-user", "kaggle-token")

    assert output.is_file()
    if os.name != "nt":
        assert external.stat().st_mode & 0o777 == 0o700
        assert output.stat().st_mode & 0o777 == 0o600


def test_downloader_rejects_unsafe_archive_paths(tmp_path, monkeypatch):
    archive = zip_bytes(("../outside.csv", "text"), ("messages.csv", "text"))
    mock_kaggle_opener(monkeypatch, archive)

    with pytest.raises(ValueError, match="unsafe archive path"):
        download_kaggle_ph(tmp_path / "data.csv", "kaggle-user", "kaggle-token")

    assert not (tmp_path.parent / "outside.csv").exists()


def test_downloader_refuses_to_overwrite_output(tmp_path):
    output = tmp_path / "existing.csv"
    output.write_text("keep", encoding="utf-8")

    with pytest.raises(ValueError, match="overwrite"):
        download_kaggle_ph(output, "kaggle-user", "kaggle-token")


def test_tagalog_downloader_converts_xlsx_archive(tmp_path, monkeypatch):
    pytest.importorskip("openpyxl")
    import io as io_module

    import openpyxl

    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.title = "Sheet1"
    sheet.append(("Date", "sender", "text", "category"))
    sheet.append(("2026-04-01 08:00:00", "BDO", "Your OTP is 123456. Do not share it.", "otp"))
    sheet.append(("2026-04-02 09:30:00", "GOMO", "Get GOMO FIBER and enjoy speeds like never before.", "ads"))
    sheet.append(("2026-04-03 10:00:00", "Unknown", "Mag-ingat sa mga SCAM. Maging mapanuri.", "gov"))
    buffer = io_module.BytesIO()
    workbook.save(buffer)
    xlsx_bytes = buffer.getvalue()

    monkeypatch.setattr(dataset_downloader, "ROOT", tmp_path)
    monkeypatch.setattr("src.import_public_dataset.ROOT", tmp_path)
    external = tmp_path / "data" / "external"
    external.mkdir(parents=True)
    archive = zip_bytes(("tagalog-sms.xlsx", xlsx_bytes))
    mock_kaggle_opener(monkeypatch, archive)
    monkeypatch.setenv("KAGGLE_USERNAME", "kaggle-user")
    monkeypatch.setenv("KAGGLE_KEY", "kaggle-token")
    output = external / "tagalog-sms-raw.csv"

    main(["--dataset", "tagalog-sms", "--output", str(output)])

    raw_text = output.read_text(encoding="utf-8")
    assert raw_text.splitlines()[0] == "Date,sender,text,category"
    normalized_text = (external / "tagalog-sms.csv").read_text(encoding="utf-8")
    assert "Example sender" not in normalized_text, "sender metadata is dropped"
    assert "Your OTP is 123456" in normalized_text and "GOMO FIBER" in normalized_text
    assert normalized_text.count("\nspam,") == 1 and normalized_text.count("\nham,") == 2


def test_tagalog_downloader_records_cc0_source_metadata(tmp_path, monkeypatch):
    content = b"Date,Sender,Text,Category\n2026-01-01,Example sender,Synthetic spam,spam\n"
    archive = zip_bytes(("tagalog-sms.csv", content))
    mock_kaggle_opener(monkeypatch, archive)
    output = tmp_path / "tagalog-sms-raw.csv"

    download_kaggle_tagalog(output, "kaggle-user", "kaggle-token")

    assert output.read_bytes() == content
    metadata = (tmp_path / "tagalog-sms-raw.csv.metadata.json").read_text(encoding="utf-8")
    assert "onzero0/tagalog-sms" in metadata
    assert "CC0: Public Domain" in metadata
    assert "Synthetic spam" not in metadata


def test_cli_downloads_tagalog_dataset_to_ignored_external_paths(tmp_path, monkeypatch):
    external = tmp_path / "data" / "external"
    external.mkdir(parents=True)
    monkeypatch.setattr(dataset_downloader, "ROOT", tmp_path)
    monkeypatch.setattr("src.import_public_dataset.ROOT", tmp_path)
    monkeypatch.setenv("KAGGLE_USERNAME", "kaggle-user")
    monkeypatch.setenv("KAGGLE_KEY", "kaggle-token")

    def write_tagalog_csv(destination, _username, _key):
        destination.write_text(
            "Date,Sender,Text,Category\n"
            "2026-01-01,Example sender,Synthetic prize message,spam\n"
            "2026-01-02,Example sender,Synthetic bill reminder,notifs\n",
            encoding="utf-8",
        )
        return destination

    options = dict(dataset_downloader.DATASET_OPTIONS)
    _, import_tagalog, raw_name, normalized_name, requires_credentials = options["tagalog-sms"]
    options["tagalog-sms"] = (write_tagalog_csv, import_tagalog, raw_name, normalized_name, requires_credentials)
    monkeypatch.setattr(dataset_downloader, "DATASET_OPTIONS", options)

    result = main(["--dataset", "tagalog-sms"])

    assert result == 0
    normalized = external / "tagalog-sms.csv"
    assert normalized.is_file()
    assert "Example sender" not in normalized.read_text(encoding="utf-8")


def test_default_ph_cli_path_needs_no_kaggle_credentials(tmp_path, monkeypatch):
    external = tmp_path / "data" / "external"
    external.mkdir(parents=True)
    monkeypatch.setattr(dataset_downloader, "ROOT", tmp_path)
    monkeypatch.setattr("src.import_public_dataset.ROOT", tmp_path)
    monkeypatch.delenv("KAGGLE_USERNAME", raising=False)
    monkeypatch.delenv("KAGGLE_KEY", raising=False)

    def write_ph_csv(destination):
        destination.write_text(
            "date-received,date-read,sender,category,text\n2026-01-01,,redacted_contact,spam,Synthetic fixture\n",
            encoding="utf-8",
        )
        return destination

    options = dict(dataset_downloader.DATASET_OPTIONS)
    _, import_ph, raw_name, normalized_name, requires_credentials = options["ph-spam-marketing-sms"]
    options["ph-spam-marketing-sms"] = (write_ph_csv, import_ph, raw_name, normalized_name, requires_credentials)
    monkeypatch.setattr(dataset_downloader, "DATASET_OPTIONS", options)

    result = main([])

    assert result == 0
    assert (external / "ph-spam-marketing-sms.csv").is_file()


def test_private_writer_removes_a_partial_file_when_writing_fails(tmp_path, monkeypatch):
    destination = tmp_path / "partial.csv"

    def fail_write(_handle, _content):
        raise OSError("simulated full disk")

    monkeypatch.setattr(public_datasets.os, "fdopen", fail_write)

    with pytest.raises(OSError, match="simulated full disk"):
        public_datasets._write_private_bytes(destination, b"fixture")

    assert not destination.exists(), "failed private writes must not leave a partial artifact"


def test_archive_member_validation_rejects_windows_traversal(tmp_path):
    class Archive:
        @staticmethod
        def infolist():
            return [SimpleNamespace(filename="..\\outside.csv", file_size=20)]

    with pytest.raises(ValueError, match="unsafe archive path"):
        public_datasets._safe_data_member(Archive())  # type: ignore[arg-type]

    assert not (tmp_path / "outside.csv").exists()


def test_archive_member_validation_rejects_oversized_and_ambiguous_members(tmp_path):
    class Archive:
        def __init__(self, members):
            self.members = members

        def infolist(self):
            return self.members

    oversized = Archive([SimpleNamespace(filename="messages.csv", file_size=public_datasets.MAX_CSV_BYTES + 1)])
    with pytest.raises(ValueError, match="size limit"):
        public_datasets._safe_data_member(oversized)  # type: ignore[arg-type]

    ambiguous = Archive(
        [
            SimpleNamespace(filename="first.csv", file_size=10),
            SimpleNamespace(filename="second.xlsx", file_size=10),
        ]
    )
    with pytest.raises(ValueError, match="exactly one"):
        public_datasets._safe_data_member(ambiguous)  # type: ignore[arg-type]

    nested = Archive(
        [
            SimpleNamespace(filename="nested\\messages.csv", file_size=10),
            SimpleNamespace(filename="README.txt", file_size=5),
        ]
    )
    member, suffix = public_datasets._safe_data_member(nested)  # type: ignore[arg-type]
    assert member.filename == "nested\\messages.csv"
    assert suffix == ".csv"


def test_excel_normalization_rejects_an_empty_workbook(tmp_path, monkeypatch):
    pytest.importorskip("openpyxl")
    import openpyxl

    workbook = openpyxl.Workbook()
    buffer = io.BytesIO()
    workbook.save(buffer)
    archive_bytes = zip_bytes(("tagalog.xlsx", buffer.getvalue()))
    mock_kaggle_opener(monkeypatch, archive_bytes)

    with pytest.raises(ValueError, match="no header row"):
        download_kaggle_tagalog(tmp_path / "tagalog.csv", "kaggle-user", "kaggle-token")

    assert not (tmp_path / "tagalog.csv").exists()


def test_same_origin_handles_default_ports_bad_ports_and_missing_hosts():
    same_origin = public_datasets._same_origin

    assert same_origin("https://example.com/path", "https://example.com:443/other")
    assert same_origin("http://example.com/path", "http://example.com:80/other")
    assert not same_origin("http://example.com/path", "https://example.com/path")
    assert not same_origin("not a URL", "https://example.com")
    assert not same_origin("https://example.com:invalid/", "https://example.com/")


def test_downloaders_refuse_existing_metadata_and_blank_credentials(tmp_path, monkeypatch):
    output = tmp_path / "raw.csv"
    metadata = tmp_path / "raw.csv.metadata.json"
    metadata.write_text("{}\n", encoding="utf-8")

    with pytest.raises(ValueError, match="overwrite"):
        download_kaggle_ph(output, "kaggle-user", "kaggle-token")
    with pytest.raises(ValueError, match="overwrite"):
        download_ph_github_csv(output)

    metadata.unlink()
    with pytest.raises(ValueError, match="requires KAGGLE_USERNAME and KAGGLE_KEY"):
        download_kaggle_ph(output, " ", " ")
    assert not output.exists()


def test_kaggle_download_reports_network_and_size_failures(tmp_path, monkeypatch):
    class FailingOpener:
        def open(self, _request, *, timeout):
            raise urllib.error.URLError("offline fixture")

    monkeypatch.setattr(
        "urllib.request.build_opener",
        lambda *handlers: FailingOpener(),
    )

    with pytest.raises(ValueError, match="Could not download the Kaggle dataset"):
        download_kaggle_ph(tmp_path / "network.csv", "kaggle-user", "kaggle-token")

    mock_kaggle_opener(monkeypatch, b"x" * (public_datasets.MAX_ARCHIVE_BYTES + 1))
    with pytest.raises(ValueError, match="download size limit"):
        download_kaggle_ph(tmp_path / "large.csv", "kaggle-user", "kaggle-token")

    mock_kaggle_opener(monkeypatch, b"not a zip archive")
    with pytest.raises(ValueError, match="invalid dataset archive"):
        download_kaggle_ph(tmp_path / "invalid.csv", "kaggle-user", "kaggle-token")


def test_publisher_download_reports_network_and_size_failures(tmp_path, monkeypatch):
    def offline(*_args, **_kwargs):
        raise urllib.error.URLError("offline fixture")

    monkeypatch.setattr("urllib.request.urlopen", offline)
    with pytest.raises(ValueError, match="Could not download the publisher"):
        download_ph_github_csv(tmp_path / "network.csv")

    monkeypatch.setattr(
        "urllib.request.urlopen",
        lambda *_args, **_kwargs: io.BytesIO(b"x" * (public_datasets.MAX_CSV_BYTES + 1)),
    )
    with pytest.raises(ValueError, match="download size limit"):
        download_ph_github_csv(tmp_path / "large.csv")


@pytest.mark.parametrize(
    ("payload", "expected"),
    [
        (b"\xff\xfe\x00", "valid UTF-8"),
        (b"text,text\nfixture,duplicate\n", "unique headers"),
        (b"", "empty"),
        (b"text,message\nfixture,duplicate columns\n", "missing the expected"),
    ],
)
def test_publisher_download_rejects_invalid_headers(tmp_path, monkeypatch, payload, expected):
    monkeypatch.setattr("urllib.request.urlopen", lambda *_args, **_kwargs: io.BytesIO(payload))

    with pytest.raises(ValueError, match=expected):
        download_ph_github_csv(tmp_path / "invalid.csv")

    assert not (tmp_path / "invalid.csv").exists()
