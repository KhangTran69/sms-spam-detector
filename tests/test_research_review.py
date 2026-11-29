from __future__ import annotations

import csv
import json
import sqlite3
from contextlib import closing
from datetime import UTC, datetime

import pytest

from api.donations import create_donation, delete_donation, export_donations
from src import research_review
from src.review_reconciliation import reviewer_record_id


def _fixture(tmp_path):
    database = tmp_path / "current.sqlite3"
    receipts = [
        create_donation(
            database,
            message=message,
            label_hint=None,
            language="en",
            notice_version="fixture",
            review_consent=True,
            authorized_to_share=True,
            model_research_consent=True,
        )
        for message in ("Fictional library appointment", "Fictional garden update")
    ]
    export = tmp_path / "research.csv"
    export_donations(database, export, research_only=True)
    sheet = tmp_path / "sheet.csv"
    research_review.prepare_review(database, export, sheet, approved_review=True)
    return database, export, sheet, receipts


def _rows(sheet):
    with sheet.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def _write(sheet, rows):
    with sheet.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=research_review.COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


def test_distributed_subset_reconciles_against_fresh_export(tmp_path, capsys):
    database, export, sheet, receipts = _fixture(tmp_path)
    rows = _rows(sheet)
    kept = next(row for row in rows if row["record_id"] == reviewer_record_id(receipts[0]))
    kept["label"] = "ham"
    _write(sheet, [kept])
    assert delete_donation(database, receipts[1])
    fresh = tmp_path / "fresh.csv"
    export_donations(database, fresh, research_only=True)
    args = ["--database", str(database), "--research-export", str(fresh), "--verify-worksheet", str(sheet)]
    assert research_review.main(args) == 0
    raw = capsys.readouterr().out
    assert json.loads(raw)["rows"] == 1
    assert json.loads(raw)["annotations_verified"] is False
    assert all(receipt not in raw for receipt in receipts)
    assert kept["message"] not in raw
    assert delete_donation(database, receipts[0])
    assert research_review.main(args) == 2
    assert json.loads(capsys.readouterr().err)["status"] == "review_preparation_refused"


@pytest.mark.parametrize("change", ["message", "language", "duplicate", "receipt", "empty"])
def test_distributed_worksheet_tampering_refused(tmp_path, change):
    database, export, sheet, receipts = _fixture(tmp_path)
    rows = _rows(sheet)
    if change in {"message", "language"}:
        rows[0][change] = "changed"
    elif change == "duplicate":
        rows.append(rows[0])
    elif change == "receipt":
        rows[0]["record_id"] = receipts[0]
    else:
        rows = []
    _write(sheet, rows)
    with pytest.raises(ValueError):
        research_review.verify_review_worksheet(database, export, sheet)


def test_distributed_worksheet_expiry_and_scope_changes_refused(tmp_path):
    database, export, sheet, receipts = _fixture(tmp_path)
    with closing(sqlite3.connect(database)) as connection, connection:
        connection.execute("UPDATE donations SET model_research_consent=0 WHERE record_id=?", (receipts[0],))
    with pytest.raises(ValueError):
        research_review.verify_review_worksheet(database, export, sheet)
    with closing(sqlite3.connect(database)) as connection, connection:
        connection.execute(
            "UPDATE donations SET model_research_consent=1, expires_at=? WHERE record_id=?",
            (datetime.now(UTC).isoformat(timespec="seconds"), receipts[0]),
        )
    with pytest.raises(ValueError):
        research_review.verify_review_worksheet(database, export, sheet)


def test_worksheet_change_during_reconciliation_refused(tmp_path, monkeypatch):
    database, export, sheet, _ = _fixture(tmp_path)
    original = research_review.check_current_expiry

    def change(rows):
        original(rows)
        sheet.write_bytes(sheet.read_bytes() + b"\n")

    monkeypatch.setattr(research_review, "check_current_expiry", change)
    with pytest.raises(ValueError, match="changed during reconciliation"):
        research_review.verify_review_worksheet(database, export, sheet)
