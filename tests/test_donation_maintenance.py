from __future__ import annotations

import json
from pathlib import Path

from api.donations import bootstrap_database
from scripts.maintain_donations import main
from scripts.rehearse_donation_recovery import main as recovery_rehearsal


def test_maintenance_cli_requires_existing_database_and_reports_counts(tmp_path, capsys):
    database = tmp_path / "private.sqlite3"
    assert main(["--database", str(database)]) == 2
    assert json.loads(capsys.readouterr().err) == {"status": "maintenance_refused"}
    bootstrap_database(database)
    assert main(["--database", str(database), "--compact"]) == 0
    output = capsys.readouterr().out
    assert json.loads(output)["remaining"] == 0
    assert str(database) not in output


def test_disposable_recovery_rehearsal_reconciles_withdrawal_and_blocks_replay(capsys):
    assert recovery_rehearsal() == 0
    output = capsys.readouterr().out
    report = json.loads(output)
    assert report["sqlite_integrity_ok"] is True
    assert report["private_backup_verified"] is True
    assert report["approved_backup_restoration_verified"] is True
    assert report["stale_snapshot_resurrection_risk_reproduced"] is True
    assert report["withdrawal_reconciled_before_export"] is True
    assert report["retry_blocked_after_reconciliation"] is True
    assert report["scope_downgrade_verified"] is True
    assert report["register_fingerprint_matched"] is True
    assert report["exported_rows"] == 0
    assert report["backup_seconds"] >= 0
    assert report["restore_seconds"] >= 0
    assert report["notice_version"] == "2026-11-01-v4"
    assert report["retention_days"] == 90
    assert report["expired_fixture_rows_purged"] == 1
    assert report["stale_fixture_backup_removed"] is True
    assert report["real_restore_verified"] is False
    assert "Synthetic recovery fixture" not in output
    assert "Synthetic retained fixture" not in output
    assert ".sqlite3" not in output


def test_disposable_recovery_rehearsal_reports_two_backup_cycles(capsys):
    assert recovery_rehearsal() == 0
    output = capsys.readouterr().out
    report = json.loads(output)
    assert report["backup_cycles"] == 2
    assert report["pre_withdrawal_backup_active_rows"] == 2
    assert report["post_withdrawal_backup_active_rows"] == 1
    assert report["post_withdrawal_backup_seconds"] >= 0
    assert report["fixture_backups_removed"] == 2
    assert report["backup_seconds"] >= 0
    assert report["restore_seconds"] >= 0
    assert report["notice_version"] == "2026-11-01-v4"
    assert report["retention_days"] == 90
    assert report["real_restore_verified"] is False
    assert "Synthetic recovery fixture" not in output
    assert "Synthetic retained fixture" not in output
    assert "a" * 32 not in output
    assert ".sqlite3" not in output


def test_recovery_rehearsal_writes_a_message_free_report(tmp_path, capsys):
    output_path = tmp_path / "drill.json"
    assert recovery_rehearsal(["--output", str(output_path)]) == 0
    assert capsys.readouterr().out == ""
    report = json.loads(output_path.read_text(encoding="utf-8"))
    assert report["purpose"] == "synthetic_recovery_rehearsal_only"
    assert "Synthetic" not in output_path.read_text(encoding="utf-8")


def test_recovery_rehearsal_refuses_private_output_dirs(tmp_path, capsys):
    root = Path(__file__).resolve().parents[1]
    assert recovery_rehearsal(["--output", str(root / "data" / "drill.json")]) == 2
    assert json.loads(capsys.readouterr().err) == {"status": "unsafe_output_path"}
