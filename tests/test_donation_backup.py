from __future__ import annotations

import hashlib
import json
import sqlite3
from contextlib import closing
from datetime import UTC, datetime, timedelta

import pytest

from api.donations import create_donation, delete_donation
from src import donation_backup


def _source(tmp_path):
    database = tmp_path / "source.sqlite3"
    receipt = create_donation(
        database,
        message="Fictional private backup fixture",
        label_hint=None,
        language="en",
        notice_version="fixture",
        review_consent=True,
        authorized_to_share=True,
        model_research_consent=True,
    )
    return database, receipt


def test_backup_snapshot_is_private_exclusive_and_not_current_consent(tmp_path, capsys):
    database, receipt = _source(tmp_path)
    backup = tmp_path / "backup.sqlite3"
    args = ["--database", str(database), "--output", str(backup)]
    assert donation_backup.main(args) == 2
    assert not backup.exists()
    capsys.readouterr()
    assert donation_backup.main([*args, "--confirm-authorized-backup"]) == 0
    raw = capsys.readouterr().out
    report = json.loads(raw)
    assert report["records"] == 1
    assert report["snapshot_sha256"] == hashlib.sha256(backup.read_bytes()).hexdigest()
    assert report["restore_requires_current_register"] is True
    assert receipt not in raw and "Fictional" not in raw and str(database) not in raw
    assert backup.stat().st_mode & 0o077 == 0
    assert delete_donation(database, receipt)
    with closing(sqlite3.connect(backup)) as connection:
        assert connection.execute("SELECT withdrawn_at FROM donations").fetchone() == (None,)
    original = backup.read_bytes()
    assert donation_backup.main([*args, "--confirm-authorized-backup"]) == 2
    assert backup.read_bytes() == original


@pytest.mark.parametrize("limit", ["MAX_BACKUP_BYTES", "MAX_RECOVERY_RECORDS", "BACKUP_COPY_SECONDS"])
def test_backup_work_bounds_refuse_publication(tmp_path, monkeypatch, limit):
    database, _ = _source(tmp_path)
    monkeypatch.setattr(donation_backup, limit, -1)
    backup = tmp_path / "backup.sqlite3"
    with pytest.raises(ValueError, match="budget"):
        donation_backup.create_private_backup(database, backup, authorized=True)
    assert not backup.exists()
    assert not list(tmp_path.glob(".backup-*"))


def test_backup_refuses_wal_and_expired_rows(tmp_path):
    database, _ = _source(tmp_path)
    backup = tmp_path / "backup.sqlite3"
    with closing(sqlite3.connect(database)) as connection:
        connection.execute("PRAGMA journal_mode=WAL")
    with pytest.raises(ValueError, match="DELETE"):
        donation_backup.create_private_backup(database, backup, authorized=True)
    with closing(sqlite3.connect(database)) as connection, connection:
        connection.execute("PRAGMA journal_mode=DELETE")
        connection.execute(
            "UPDATE donations SET expires_at=?",
            ((datetime.now(UTC) - timedelta(days=1)).isoformat(timespec="seconds"),),
        )
    with pytest.raises(ValueError, match="maintenance"):
        donation_backup.create_private_backup(database, backup, authorized=True)
    assert not backup.exists()


def test_backup_publication_failure_cleans_private_staging(tmp_path, monkeypatch):
    database, _ = _source(tmp_path)

    def fail(*args):
        raise OSError("fictional publication failure")

    monkeypatch.setattr(donation_backup, "publish_private_file", fail)
    with pytest.raises(OSError):
        donation_backup.create_private_backup(database, tmp_path / "backup.sqlite3", authorized=True)
    assert not list(tmp_path.glob(".backup-*"))


@pytest.mark.parametrize("fault", ["extended", "future", "withdrawn_content", "scope"])
def test_backup_refuses_invalid_private_metadata(tmp_path, fault):
    database, receipt = _source(tmp_path)
    with closing(sqlite3.connect(database)) as connection, connection:
        if fault == "extended":
            connection.execute(
                "UPDATE donations SET expires_at=?",
                ((datetime.now(UTC) + timedelta(days=91)).isoformat(timespec="seconds"),),
            )
        elif fault == "future":
            connection.execute(
                "UPDATE donations SET consented_at=?",
                ((datetime.now(UTC) + timedelta(minutes=10)).isoformat(timespec="seconds"),),
            )
        elif fault == "withdrawn_content":
            connection.execute("UPDATE donations SET withdrawn_at=?", (datetime.now(UTC).isoformat(),))
        else:
            connection.execute("UPDATE donations SET model_research_consent=2 WHERE record_id=?", (receipt,))
    with pytest.raises(ValueError, match="retention metadata and scrubbed tombstones"):
        donation_backup.create_private_backup(database, tmp_path / "backup.sqlite3", authorized=True)
    assert not (tmp_path / "backup.sqlite3").exists()


def test_backup_refuses_unsupported_schema_and_named_database_conflicts(tmp_path):
    database, _ = _source(tmp_path)
    with closing(sqlite3.connect(database)) as connection, connection:
        connection.execute("PRAGMA user_version=999")
    with pytest.raises(ValueError, match="current donation schema"):
        donation_backup.create_private_backup(database, tmp_path / "backup.sqlite3", authorized=True)
    assert not (tmp_path / "backup.sqlite3").exists()
    with pytest.raises(ValueError, match="separate unused destination"):
        donation_backup.create_private_backup(database, database, authorized=True)
