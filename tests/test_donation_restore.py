from __future__ import annotations

import hashlib
import json
import os
import sqlite3
from contextlib import closing
from datetime import UTC, datetime, timedelta

import pytest

from api.donations import create_donation, delete_donation, export_donations
from src.donation_backup import create_private_backup
from src.donation_restore import main, restore_private_backup
from src.review_reconciliation import donation_record_digest


def _fixture(tmp_path):
    source = tmp_path / "source.sqlite3"
    receipts = [
        create_donation(
            source,
            message=message,
            label_hint=None,
            language="en",
            notice_version="fixture",
            review_consent=True,
            authorized_to_share=True,
            model_research_consent=research,
        )
        for message, research in (("Fictional garden reminder", True), ("Fictional library reminder", False))
    ]
    backup = tmp_path / "backup.sqlite3"
    report = create_private_backup(source, backup, authorized=True)
    assert delete_donation(source, receipts[0])
    register = tmp_path / "register.json"
    register.write_text(
        json.dumps(
            {
                "schema_version": 2,
                "complete": True,
                "as_of_utc": datetime.now(UTC).isoformat(),
                "active_records": {donation_record_digest(receipts[1]): False},
            }
        )
    )
    register.chmod(0o600)
    output = tmp_path / "quarantined.sqlite3"
    options = {
        "approved_backup_sha256": report["snapshot_sha256"],
        "approved_register_sha256": hashlib.sha256(register.read_bytes()).hexdigest(),
        "isolated": True,
    }
    return backup, register, output, options, receipts


def test_verified_restore_publishes_only_reconciled_copy(tmp_path):
    backup, register, output, options, receipts = _fixture(tmp_path)
    before = backup.read_bytes()
    report = restore_private_backup(backup, register, output, **options)
    assert report["published"] is True and report["service_reopened"] is False
    assert report["unapproved_tombstoned"] == 1
    assert backup.read_bytes() == before
    assert output.stat().st_mode & 0o077 == 0
    assert all(receipt not in str(report) for receipt in receipts)
    assert export_donations(output, tmp_path / "research.csv", research_only=True)["exported"] == 0
    with closing(sqlite3.connect(output)) as connection:
        assert connection.execute("SELECT message FROM donations WHERE record_id=?", (receipts[0],)).fetchone() == ("",)
    with pytest.raises(ValueError, match="unused"):
        restore_private_backup(backup, register, output, **options)


@pytest.mark.parametrize(
    "fault", ["backup", "register", "sidecar", "output_sidecar", "stale", "missing_scope", "budget"]
)
def test_restore_refuses_bad_evidence_without_publication(tmp_path, monkeypatch, fault):
    from src import donation_restore

    backup, register, output, options, receipts = _fixture(tmp_path)
    if fault == "backup":
        backup.write_bytes(backup.read_bytes() + b"changed")
    elif fault == "register":
        register.write_bytes(register.read_bytes() + b" ")
    elif fault in {"sidecar", "output_sidecar"}:
        path = backup if fault == "sidecar" else output
        path.with_name(path.name + "-wal").touch()
    elif fault in {"stale", "missing_scope"}:
        record = json.loads(register.read_bytes())
        if fault == "stale":
            record["as_of_utc"] = (datetime.now(UTC) - timedelta(minutes=16)).isoformat()
        else:
            record["active_records"][donation_record_digest(receipts[1])] = True
        register.write_text(json.dumps(record))
        options["approved_register_sha256"] = hashlib.sha256(register.read_bytes()).hexdigest()
    else:
        monkeypatch.setattr(donation_restore, "MAX_BACKUP_BYTES", 1)
    if fault == "missing_scope":
        report = restore_private_backup(backup, register, output, **options)
        assert report["status"] == "restore_discrepancy"
        assert report["approved_research_scope_missing"] == 1
    else:
        with pytest.raises(ValueError):
            restore_private_backup(backup, register, output, **options)
    assert not output.exists()
    assert not list(tmp_path.glob(".restore-*"))


def test_restore_cli_failure_is_aggregate_only(tmp_path, capsys):
    backup, register, output, options, receipts = _fixture(tmp_path)
    args = [
        "--backup",
        str(backup),
        "--current-register",
        str(register),
        "--output",
        str(output),
        "--approved-backup-sha256",
        "0" * 64,
        "--approved-register-sha256",
        options["approved_register_sha256"],
        "--confirm-isolated-restore",
    ]
    assert main(args) == 2
    raw = capsys.readouterr().err
    assert json.loads(raw) == {"status": "restore_refused"}
    assert all(receipt not in raw for receipt in receipts)


def test_restore_cli_success_and_discrepancy_are_aggregate_only(tmp_path, capsys):
    import hashlib

    backup, register, output, options, receipts = _fixture(tmp_path)
    args = [
        "--backup",
        str(backup),
        "--current-register",
        str(register),
        "--output",
        str(output),
        "--approved-backup-sha256",
        options["approved_backup_sha256"],
        "--approved-register-sha256",
        options["approved_register_sha256"],
    ]
    assert main(args) == 2
    assert json.loads(capsys.readouterr().err) == {"status": "restore_refused"}
    assert main([*args, "--confirm-isolated-restore"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["status"] == "restore_published_quarantined"
    assert report["backup_fingerprint_matched"] is True
    assert all(receipt not in json.dumps(report) for receipt in receipts)

    record = json.loads(register.read_bytes())
    record["active_records"][donation_record_digest(receipts[1])] = True
    register.write_text(json.dumps(record))
    options["approved_register_sha256"] = hashlib.sha256(register.read_bytes()).hexdigest()
    discrepancy_output = tmp_path / "discrepancy.sqlite3"
    discrepancy_args = [
        "--backup",
        str(backup),
        "--current-register",
        str(register),
        "--output",
        str(discrepancy_output),
        "--approved-backup-sha256",
        options["approved_backup_sha256"],
        "--approved-register-sha256",
        options["approved_register_sha256"],
        "--confirm-isolated-restore",
    ]
    assert main(discrepancy_args) == 1
    report = json.loads(capsys.readouterr().out)
    assert report["status"] == "restore_discrepancy"
    assert report["published"] is False
    assert not discrepancy_output.exists()


def test_restore_rejects_bad_approval_and_changed_register_before_publication(tmp_path, monkeypatch):
    from src import donation_restore

    backup, register, output, options, _receipts = _fixture(tmp_path)
    with pytest.raises(ValueError, match="isolated"):
        restore_private_backup(backup, register, output, **{**options, "isolated": False})
    with pytest.raises(ValueError, match="fingerprints"):
        restore_private_backup(backup, register, output, **{**options, "approved_backup_sha256": "bad"})

    original = donation_restore.reconcile_restored_store

    def reconcile_then_mutate(*args, **kwargs):
        report = original(*args, **kwargs)
        with register.open("ab") as handle:
            handle.write(b"\n")
        return report

    monkeypatch.setattr(donation_restore, "reconcile_restored_store", reconcile_then_mutate)
    with pytest.raises(ValueError, match="changed before restore publication"):
        restore_private_backup(backup, register, output, **options)
    assert not output.exists()
    assert not list(tmp_path.glob(".restore-*"))


def test_register_changed_during_final_sync_refuses_publication(tmp_path, monkeypatch):
    backup, register, output, options, _ = _fixture(tmp_path)
    sync = os.fsync
    calls = 0

    def change_register_during_sync(descriptor):
        nonlocal calls
        sync(descriptor)
        calls += 1
        if calls == 2:
            register.write_bytes(register.read_bytes() + b" ")

    monkeypatch.setattr(os, "fsync", change_register_during_sync)
    with pytest.raises(ValueError, match="register changed before restore publication"):
        restore_private_backup(backup, register, output, **options)
    assert not output.exists()
    assert not list(tmp_path.glob(".restore-*"))


@pytest.mark.parametrize("receipt_index", [0, 1], ids=["withdrawal-tombstone", "retained-donation"])
def test_expiry_crossing_after_reconciliation_refuses_publication(tmp_path, monkeypatch, receipt_index):
    from src import donation_restore

    backup, register, output, options, receipts = _fixture(tmp_path)
    expiry = datetime.now(UTC).replace(microsecond=0) + timedelta(minutes=2)
    with closing(sqlite3.connect(backup)) as connection, connection:
        connection.execute(
            "UPDATE donations SET expires_at=? WHERE record_id=?", (expiry.isoformat(), receipts[receipt_index])
        )
    options["approved_backup_sha256"] = hashlib.sha256(backup.read_bytes()).hexdigest()
    reconcile = donation_restore.reconcile_restored_store

    class PublicationClock(datetime):
        @classmethod
        def now(cls, tz=None):
            return expiry.replace(tzinfo=None) if tz is None else expiry.astimezone(tz)

    def advance_clock_after_reconciliation(*args, **kwargs):
        report = reconcile(*args, **kwargs)
        assert report["approved_retained"] == 1
        assert report["unapproved_tombstoned"] == 1
        monkeypatch.setattr(donation_restore, "datetime", PublicationClock)
        return report

    monkeypatch.setattr(donation_restore, "reconcile_restored_store", advance_clock_after_reconciliation)
    with pytest.raises(ValueError, match="record expired before publication"):
        restore_private_backup(backup, register, output, **options)
    assert not output.exists()
    assert not list(tmp_path.glob(".restore-*"))
