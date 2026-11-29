from __future__ import annotations

import csv
from pathlib import Path

import pytest

from api.donations import DEFAULT_DONATION_DB, EXPORT_COLUMNS, create_donation, delete_donation, export_donations
from scripts.export_donations import main

ROOT = Path(__file__).resolve().parents[1]


def test_export_refuses_tracked_repository_destinations(tmp_path):
    database = tmp_path / "donations.sqlite3"
    create_donation(
        database,
        message="Synthetic private fixture string",
        label_hint=None,
        language=None,
        notice_version="2026-11-01-v1",
        review_consent=True,
        authorized_to_share=True,
        model_research_consent=False,
    )

    with pytest.raises(ValueError, match="outside the repository"):
        export_donations(database, ROOT / "docs" / "accidental-donation-export.csv")


def test_export_uses_staging_schema_and_counts_withdrawals_and_label_status(tmp_path):
    database = tmp_path / "donations.sqlite3"
    hinted = create_donation(
        database,
        message="Synthetic review-only hinted example",
        label_hint="spam",
        language="tl",
        notice_version="2026-11-01-v1",
        review_consent=True,
        authorized_to_share=True,
        model_research_consent=True,
    )
    unlabelled = create_donation(
        database,
        message="Synthetic review-only unlabelled example",
        label_hint=None,
        language=None,
        notice_version="2026-11-01-v1",
        review_consent=True,
        authorized_to_share=True,
        model_research_consent=False,
    )
    deleted = create_donation(
        database,
        message="Synthetic withdrawn example",
        label_hint="ham",
        language="en",
        notice_version="2026-11-01-v1",
        review_consent=True,
        authorized_to_share=True,
        model_research_consent=False,
    )
    delete_donation(database, deleted)
    output = tmp_path / "private" / "staging.csv"

    counts = export_donations(database, output)

    with output.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        rows = list(reader)
        assert tuple(reader.fieldnames or ()) == EXPORT_COLUMNS
    assert counts == {"exported": 2, "withdrawn": 1, "pending_review": 2, "pii_blocked": 0}
    research = tmp_path / "private" / "research-staging.csv"
    assert export_donations(database, research, research_only=True)["exported"] == 1
    with research.open(encoding="utf-8", newline="") as handle:
        selected = list(csv.DictReader(handle))
    assert [row["record_id"] for row in selected] == [hinted]
    assert unlabelled not in research.read_text(encoding="utf-8")
    assert {row["record_id"] for row in rows} == {hinted, unlabelled}
    assert all(row["label"] == "" for row in rows)
    assert all(row["review_status"] == "pending_review" for row in rows)
    assert all(row["eligible_for_modeling"] == "false" for row in rows)
    by_id = {row["record_id"]: row for row in rows}
    assert "label_hint" not in by_id[hinted]
    assert "label_hint" not in by_id[unlabelled]
    assert by_id[hinted]["review_consent"] == "true"
    assert by_id[hinted]["model_research_consent"] == "true"
    assert by_id[unlabelled]["model_research_consent"] == "false"
    assert all(row["authorized_to_share"] == "true" for row in rows)
    assert all(row["data_kind"] == "consented" for row in rows)
    assert "Synthetic withdrawn example" not in output.read_text(encoding="utf-8")


def test_export_command_prints_counts_without_message_text(tmp_path, capsys):
    database = tmp_path / "donations.sqlite3"
    private_text = "Synthetic unique phrase that must not appear in output"
    create_donation(
        database,
        message=private_text,
        label_hint=None,
        language=None,
        notice_version="2026-11-01-v1",
        review_consent=True,
        authorized_to_share=True,
        model_research_consent=False,
    )
    output = tmp_path / "external" / "review.csv"

    assert main(["--database", str(database), "--output", str(output)]) == 0

    stdout = capsys.readouterr().out
    assert "1" in stdout and "pending review" in stdout.lower()
    assert "0 pii-flagged" in stdout.lower()
    assert private_text not in stdout
    assert output.is_file()


def test_export_command_defaults_to_ignored_database(tmp_path, monkeypatch, capsys):
    database = tmp_path / "local.sqlite3"
    output = tmp_path / "export.csv"
    create_donation(
        database,
        message="Synthetic fixture",
        label_hint=None,
        language=None,
        notice_version="2026-11-01-v1",
        review_consent=True,
        authorized_to_share=True,
        model_research_consent=False,
    )
    monkeypatch.setattr("scripts.export_donations.DEFAULT_DONATION_DB", database)

    assert main(["--output", str(output)]) == 0

    assert "1" in capsys.readouterr().out
    assert DEFAULT_DONATION_DB.name == "donations.sqlite3"


def test_export_serializes_withdrawal_through_publication(tmp_path, monkeypatch):
    import sqlite3
    from contextlib import closing

    from api import donations

    database = tmp_path / "donations.sqlite3"
    receipt = create_donation(
        database,
        message="Fictional review transaction fixture",
        label_hint=None,
        language="en",
        notice_version="fixture",
        review_consent=True,
        authorized_to_share=True,
    )
    output = tmp_path / "review.csv"
    original_link = donations.os.link

    def publish(source, destination):
        with (
            closing(sqlite3.connect(database, timeout=0.01)) as competing,
            pytest.raises(sqlite3.OperationalError, match="locked"),
        ):
            competing.execute("BEGIN IMMEDIATE")
        original_link(source, destination)

    monkeypatch.setattr(donations.os, "link", publish)
    assert export_donations(database, output)["exported"] == 1
    assert delete_donation(database, receipt)


@pytest.mark.parametrize(("limit", "value"), [("MAX_EXPORT_BYTES", 10), ("MAX_EXPORT_ROWS", 0)])
def test_export_budget_refuses_publication_and_cleans_staging(tmp_path, monkeypatch, limit, value):
    from api import donations

    database = tmp_path / "donations.sqlite3"
    create_donation(
        database,
        message="Fictional bounded review fixture",
        label_hint=None,
        language="en",
        notice_version="fixture",
        review_consent=True,
        authorized_to_share=True,
    )
    monkeypatch.setattr(donations, limit, value)
    output = tmp_path / "review.csv"
    with pytest.raises(ValueError, match="budget"):
        export_donations(database, output)
    assert not output.exists()
    assert not list(tmp_path.glob(".review-*"))


def test_expiry_during_export_refuses_staged_snapshot(tmp_path, monkeypatch):
    from datetime import UTC, datetime, timedelta

    from api import donations

    database = tmp_path / "donations.sqlite3"
    accepted = datetime.now(UTC).replace(microsecond=0)
    receipt = create_donation(
        database,
        message="Fictional expiring review fixture",
        label_hint=None,
        language="en",
        notice_version="fixture",
        review_consent=True,
        authorized_to_share=True,
        consented_at=accepted,
    )
    original = donations.review_export_row

    def encode(stored):
        row = original(stored)

        class FutureClock(datetime):
            @classmethod
            def now(cls, tz=None):
                return accepted + timedelta(days=91)

        monkeypatch.setattr(donations, "datetime", FutureClock)
        return row

    monkeypatch.setattr(donations, "review_export_row", encode)
    output = tmp_path / "review.csv"
    with pytest.raises(ValueError, match="expired during export"):
        export_donations(database, output)
    assert not output.exists()
    assert not list(tmp_path.glob(".review-*"))
    monkeypatch.setattr(donations, "datetime", datetime)
    assert delete_donation(database, receipt)


def test_research_export_budget_applies_to_selected_scope(tmp_path, monkeypatch, capsys):
    from api import donations

    database = tmp_path / "donations.sqlite3"
    for research in (False, True):
        create_donation(
            database,
            message=f"Fictional scope fixture {research}",
            label_hint=None,
            language="en",
            notice_version="fixture",
            review_consent=True,
            authorized_to_share=True,
            model_research_consent=research,
        )
    monkeypatch.setattr(donations, "MAX_EXPORT_ROWS", 1)
    with pytest.raises(ValueError, match="row budget"):
        export_donations(database, tmp_path / "all.csv")
    output = tmp_path / "research.csv"
    assert main(["--database", str(database), "--output", str(output), "--research-only"]) == 0
    assert "1 active message" in capsys.readouterr().out
    assert "Fictional scope fixture False" not in output.read_text()
    assert "Fictional scope fixture True" in output.read_text()


def test_export_rejects_manually_extended_retention_before_publication(tmp_path):
    import sqlite3
    from contextlib import closing
    from datetime import UTC, datetime, timedelta

    database = tmp_path / "donations.sqlite3"
    create_donation(
        database,
        message="Fictional review expiry fixture",
        label_hint=None,
        language="en",
        notice_version="fixture",
        review_consent=True,
        authorized_to_share=True,
    )
    with closing(sqlite3.connect(database)) as connection, connection:
        connection.execute(
            "UPDATE donations SET expires_at=?",
            ((datetime.now(UTC) + timedelta(days=91)).isoformat(timespec="seconds"),),
        )
    output = tmp_path / "review.csv"
    with pytest.raises(ValueError, match="invalid review eligibility"):
        export_donations(database, output)
    assert not output.exists()
    assert not list(tmp_path.glob(".review-*"))


@pytest.mark.parametrize(
    "field,value",
    [
        ("message", ""),
        ("language", "invalid language"),
        ("notice_version", "invalid notice"),
    ],
)
def test_export_refuses_corrupted_stored_content_metadata(tmp_path, field, value):
    import sqlite3
    from contextlib import closing

    database = tmp_path / "donations.sqlite3"
    create_donation(
        database,
        message="Fictional metadata fixture",
        label_hint=None,
        language="en",
        notice_version="fixture",
        review_consent=True,
        authorized_to_share=True,
    )
    with closing(sqlite3.connect(database)) as connection, connection:
        connection.execute(f"UPDATE donations SET {field}=?", (value,))
    with pytest.raises(ValueError, match="invalid review eligibility"):
        export_donations(database, tmp_path / "review.csv")
    assert not (tmp_path / "review.csv").exists()
