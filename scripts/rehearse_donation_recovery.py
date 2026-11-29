"""Disposable SQLite recovery rehearsal. No user database or model is accepted."""

from __future__ import annotations

import hashlib
import json
import sqlite3
import tempfile
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

from api.donations import DonationConflict, create_donation, delete_donation, donation_summary, export_donations
from src.donation_backup import create_private_backup
from src.donation_restore import restore_private_backup
from src.review_reconciliation import donation_record_digest


def rehearse() -> dict[str, object]:
    with tempfile.TemporaryDirectory(prefix="smsd-recovery-fixture-") as root:
        source = Path(root) / "source.sqlite3"
        backup = Path(root) / "backup.sqlite3"
        restored = Path(root) / "restored.sqlite3"
        payload = {
            "message": "Synthetic recovery fixture",
            "label_hint": None,
            "language": "en",
            "notice_version": "fixture-v1",
            "review_consent": True,
            "authorized_to_share": True,
            "submission_key": "a" * 32,
        }
        receipt = create_donation(source, **payload)
        retained = create_donation(source, **(payload | {"submission_key": "b" * 32, "model_research_consent": True}))
        backup_report = create_private_backup(source, backup, authorized=True)
        if backup_report["snapshot_sha256"] != hashlib.sha256(backup.read_bytes()).hexdigest():
            raise RuntimeError("Fixture backup fingerprint mismatch.")
        if not delete_donation(source, receipt):
            raise RuntimeError("Fixture withdrawal failed.")
        # Inspect only this disposable fixture to demonstrate stale membership.
        with closing(sqlite3.connect(backup.as_uri() + "?mode=ro", uri=True)) as copy:
            stale_count = copy.execute("SELECT COUNT(*) FROM donations WHERE withdrawn_at IS NULL").fetchone()[0]
        if stale_count != 2:
            raise RuntimeError("Stale backup fixture did not reproduce the expected risk.")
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
        result = restore_private_backup(
            backup,
            register,
            restored,
            isolated=True,
            approved_backup_sha256=str(backup_report["snapshot_sha256"]),
            approved_register_sha256=hashlib.sha256(register.read_bytes()).hexdigest(),
        )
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
        if not blocked or export["exported"] != 0:
            raise RuntimeError("Fixture restore safety check failed.")
        with closing(sqlite3.connect(restored)) as connection:
            integrity = connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        if not integrity:
            raise RuntimeError("Fixture integrity check failed.")
        return {
            "purpose": "synthetic_recovery_rehearsal_only",
            "sqlite_integrity_ok": integrity,
            "private_backup_verified": backup_report["integrity_check_passed"],
            "approved_backup_restoration_verified": result["backup_fingerprint_matched"],
            "stale_snapshot_resurrection_risk_reproduced": True,
            "withdrawal_reconciled_before_export": True,
            "retry_blocked_after_reconciliation": blocked,
            "scope_downgrade_verified": result["research_permissions_downgraded"] == 1,
            "register_fingerprint_matched": result["register_fingerprint_matched"],
            "exported_rows": export["exported"],
            "real_restore_verified": False,
        }


def main() -> int:
    print(json.dumps(rehearse(), sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
