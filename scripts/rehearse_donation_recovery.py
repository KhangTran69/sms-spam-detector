"""Disposable SQLite recovery rehearsal. No user database or model is accepted."""

from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
import sys
import tempfile
import time
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path

from api.donations import (
    RETENTION_DAYS,
    DonationConflict,
    _timestamp,
    create_donation,
    delete_donation,
    donation_summary,
    export_donations,
    maintain_donations,
)
from src.consented_data import RATIFIED_NOTICE
from src.donation_backup import create_private_backup
from src.donation_restore import restore_private_backup
from src.review_reconciliation import donation_record_digest

ROOT = Path(__file__).resolve().parents[1]


def rehearse() -> dict[str, object]:
    with tempfile.TemporaryDirectory(prefix="smsd-recovery-fixture-") as root:
        source = Path(root) / "source.sqlite3"
        backup = Path(root) / "backup.sqlite3"
        restored = Path(root) / "restored.sqlite3"
        payload = {
            "message": "Synthetic recovery fixture",
            "label_hint": None,
            "language": "en",
            "notice_version": RATIFIED_NOTICE,
            "review_consent": True,
            "authorized_to_share": True,
            "submission_key": "a" * 32,
        }
        receipt = create_donation(source, **payload)
        retained = create_donation(
            source,
            **(
                payload
                | {
                    "message": "Synthetic retained fixture",
                    "submission_key": "b" * 32,
                    "model_research_consent": True,
                }
            ),
        )
        started = time.monotonic()
        backup_report = create_private_backup(source, backup, authorized=True)
        backup_seconds = time.monotonic() - started
        if backup_report["snapshot_sha256"] != hashlib.sha256(backup.read_bytes()).hexdigest():
            raise RuntimeError("Fixture backup fingerprint mismatch.")
        if not delete_donation(source, receipt):
            raise RuntimeError("Fixture withdrawal failed.")
        # Inspect only this disposable fixture to demonstrate stale membership.
        with closing(sqlite3.connect(backup.as_uri() + "?mode=ro", uri=True)) as copy:
            stale_count = copy.execute("SELECT COUNT(*) FROM donations WHERE withdrawn_at IS NULL").fetchone()[0]
        if stale_count != 2:
            raise RuntimeError("Stale backup fixture did not reproduce the expected risk.")
        # Capture the pre-withdrawal snapshot fingerprint for the report.
        pre_withdrawal_backup_sha256 = str(backup_report["snapshot_sha256"])
        # A second backup taken after the withdrawal must show the withdrawn row
        # already gone: the current state, not the stale pre-withdrawal state.
        second_backup = Path(root) / "backup-post-withdrawal.sqlite3"
        started = time.monotonic()
        second_report = create_private_backup(source, second_backup, authorized=True)
        post_withdrawal_backup_seconds = time.monotonic() - started
        post_withdrawal_backup_sha256 = str(second_report["snapshot_sha256"])
        if second_report["snapshot_sha256"] != hashlib.sha256(second_backup.read_bytes()).hexdigest():
            raise RuntimeError("Fixture second backup fingerprint mismatch.")
        with closing(sqlite3.connect(second_backup.as_uri() + "?mode=ro", uri=True)) as post:
            post_withdrawal_backup_active_rows = post.execute(
                "SELECT COUNT(*) FROM donations WHERE withdrawn_at IS NULL"
            ).fetchone()[0]
        if post_withdrawal_backup_active_rows != 1:
            raise RuntimeError("Post-withdrawal backup did not reflect the withdrawal.")
        # In a real recovery the custodian must reconcile against current
        # consent/withdrawal records BEFORE reopening or exporting the store.
        register = Path(root) / "independent-current.json"
        register.write_text(
            json.dumps(
                {
                    "schema_version": 2,
                    "complete": True,
                    "as_of_utc": datetime.now(UTC).isoformat(),
                    "active_records": {donation_record_digest(retained): False},
                }
            ),
            encoding="utf-8",
        )
        register.chmod(0o600)
        approval = dict(
            isolated=True,
            approved_backup_sha256=str(backup_report["snapshot_sha256"]),
            approved_register_sha256=hashlib.sha256(register.read_bytes()).hexdigest(),
        )
        started = time.monotonic()
        result = restore_private_backup(backup, register, restored, **approval)
        restore_seconds = time.monotonic() - started
        if not result["published"] or donation_summary(restored)["active"] != 1:
            raise RuntimeError("Fixture restore publication failed.")
        if result["unapproved_tombstoned"] != 1 or result["research_permissions_downgraded"] != 1:
            raise RuntimeError("Fixture reconciliation failed.")
        try:
            create_donation(restored, **payload)
        except DonationConflict:
            blocked = True
        else:
            blocked = False
        export = export_donations(restored, Path(root) / "research.csv", research_only=True)
        review_export = export_donations(restored, Path(root) / "review.csv")
        if not blocked or export["exported"] != 0 or review_export["exported"] != 1:
            raise RuntimeError("Fixture restore safety check failed.")
        with closing(sqlite3.connect(restored)) as connection:
            integrity = connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
            notice, consented_at, expires_at = connection.execute(
                "SELECT notice_version, consented_at, expires_at FROM donations WHERE withdrawn_at IS NULL"
            ).fetchone()
            retention = datetime.fromisoformat(expires_at) - datetime.fromisoformat(consented_at)
            if notice != RATIFIED_NOTICE or retention != timedelta(days=RETENTION_DAYS):
                raise RuntimeError("Fixture retention metadata check failed.")
            # Simulate the passage of time in the restored fixture only.
            expired_at = datetime.now(UTC) - timedelta(seconds=1)
            accepted_at = _timestamp(expired_at - retention)
            with connection:
                connection.execute(
                    "UPDATE donations SET consented_at=?, created_at=?, expires_at=? WHERE withdrawn_at IS NULL",
                    (accepted_at, accepted_at, _timestamp(expired_at)),
                )
        if not integrity:
            raise RuntimeError("Fixture integrity check failed.")
        maintenance = maintain_donations(restored)
        if maintenance["purged"] != 1 or maintenance["remaining"] != 1:
            raise RuntimeError("Fixture retention purge failed.")
        if donation_summary(restored)["active"] != 0:
            raise RuntimeError("Fixture retention left an active donation.")

        backup.unlink()
        second_backup.unlink()
        fixture_backups_removed = 2
        removed_backup_restore = Path(root) / "removed-backup-restore.sqlite3"
        try:
            restore_private_backup(backup, register, removed_backup_restore, **approval)
        except FileNotFoundError:
            pass
        else:
            raise RuntimeError("Removed fixture backup was available for restore.")
        if removed_backup_restore.exists():
            raise RuntimeError("Removed fixture backup published a restore.")

        return {
            "purpose": "synthetic_recovery_rehearsal_only",
            "backup_cycles": 2,
            "pre_withdrawal_backup_sha256": pre_withdrawal_backup_sha256,
            "post_withdrawal_backup_sha256": post_withdrawal_backup_sha256,
            "pre_withdrawal_backup_active_rows": 2,
            "post_withdrawal_backup_active_rows": post_withdrawal_backup_active_rows,
            "post_withdrawal_backup_seconds": round(post_withdrawal_backup_seconds, 6),
            "fixture_backups_removed": fixture_backups_removed,
            "sqlite_integrity_ok": integrity,
            "private_backup_verified": backup_report["integrity_check_passed"],
            "approved_backup_restoration_verified": result["backup_fingerprint_matched"],
            "stale_snapshot_resurrection_risk_reproduced": True,
            "withdrawal_reconciled_before_export": True,
            "retry_blocked_after_reconciliation": blocked,
            "scope_downgrade_verified": result["research_permissions_downgraded"] == 1,
            "register_fingerprint_matched": result["register_fingerprint_matched"],
            "exported_rows": export["exported"],
            "backup_seconds": round(backup_seconds, 6),
            "restore_seconds": round(restore_seconds, 6),
            "notice_version": RATIFIED_NOTICE,
            "retention_days": retention.days,
            "expired_fixture_rows_purged": maintenance["purged"],
            "stale_fixture_backup_removed": True,
            "real_restore_verified": False,
        }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the disposable synthetic backup/recovery drill")
    parser.add_argument("--output", metavar="PATH", help="write the JSON report to PATH instead of stdout")
    args = parser.parse_args(argv if argv is not None else [])

    report = rehearse()
    if args.output:
        output_path = Path(args.output).resolve()
        if output_path.is_relative_to(ROOT / "data") or output_path.is_relative_to(ROOT / "models"):
            print(json.dumps({"status": "unsafe_output_path"}), file=sys.stderr)
            return 2
        output_path.write_text(json.dumps(report, sort_keys=True, indent=2) + "\n", encoding="utf-8")
        return 0
    print(json.dumps(report, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
