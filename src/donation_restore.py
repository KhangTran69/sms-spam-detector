"""Verify and reconcile a private donation snapshot before isolated publication.

Never accepts an implicit database, starts a service, or authenticates consent.
The destination must be dedicated quarantine storage, not a serving path.
"""

from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import os
import re
import sqlite3
import sys
import tempfile
import time
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

from api.donations import _timestamp, _validated_database_path
from src.donation_backup import BACKUP_COPY_SECONDS, MAX_BACKUP_BYTES, refuse_sidecars
from src.donation_recovery import _read_register, _register_bytes, reconcile_restored_store
from src.privacy.storage import ensure_private_directory, publish_private_file
from src.review_reconciliation import _private_file


def restore_private_backup(
    backup: Path,
    register: Path,
    output: Path,
    *,
    approved_backup_sha256: str,
    approved_register_sha256: str,
    isolated: bool = False,
) -> dict[str, object]:
    if isolated is not True:
        raise ValueError("Confirm isolated quarantine destination and stopped writers.")
    if any(not re.fullmatch(r"[a-f0-9]{64}", value) for value in (approved_backup_sha256, approved_register_sha256)):
        raise ValueError("Both independently approved fingerprints are required.")
    source = _private_file(_validated_database_path(backup))
    register = _private_file(register)
    destination = _validated_database_path(output)
    if len({source, register, destination}) != 3 or destination.exists():
        raise ValueError("Restore requires separate inputs and an unused destination.")
    ensure_private_directory(destination.parent)
    refuse_sidecars(source)
    refuse_sidecars(destination)
    # Reject stale or malformed authorization evidence before copying private bytes.
    register_content = _register_bytes(register)
    _read_register(register_content, now=datetime.now(UTC), expected_sha256=approved_register_sha256)
    temporary: Path | None = None
    try:
        digest = hashlib.sha256()
        copied = 0
        deadline = time.monotonic() + BACKUP_COPY_SECONDS
        with (
            source.open("rb") as original,
            tempfile.NamedTemporaryFile(dir=destination.parent, prefix=".restore-", delete=False) as staged,
        ):
            temporary = Path(staged.name)
            while block := original.read(1024 * 1024):
                copied += len(block)
                if copied > MAX_BACKUP_BYTES or time.monotonic() > deadline:
                    raise ValueError("Restore copy exceeds work budget.")
                digest.update(block)
                staged.write(block)
            staged.flush()
            os.fsync(staged.fileno())
        if not hmac.compare_digest(digest.hexdigest(), approved_backup_sha256):
            raise ValueError("Approved backup fingerprint mismatch.")
        refuse_sidecars(source)
        report = reconcile_restored_store(temporary, register, isolated=True, expected_sha256=approved_register_sha256)
        # Discrepancies are not published, even as a candidate restore.
        if report["approved_missing_or_ineligible"] or report["approved_research_scope_missing"]:
            return {
                **report,
                "status": "restore_discrepancy",
                "backup_fingerprint_matched": True,
                "published": False,
            }
        refuse_sidecars(temporary)
        refuse_sidecars(destination)
        with temporary.open("rb") as reconciled:
            os.fsync(reconciled.fileno())
        try:
            with closing(sqlite3.connect(temporary.as_uri() + "?mode=ro", uri=True, timeout=2.0)) as staged_db:
                earliest_expiry = staged_db.execute("SELECT MIN(expires_at) FROM donations").fetchone()[0]
        except sqlite3.Error:
            raise RuntimeError("Staged restore retention check failed.") from None
        if _register_bytes(register) != register_content:
            raise ValueError("Recovery register changed before restore publication.")
        checked_at = datetime.now(UTC)
        _read_register(register_content, now=checked_at, expected_sha256=approved_register_sha256)
        if earliest_expiry is not None and earliest_expiry <= _timestamp(checked_at):
            raise ValueError("Restored record expired before publication; reconcile again.")
        publish_private_file(temporary, destination)
        return {
            **report,
            "status": "restore_published_quarantined",
            "backup_fingerprint_matched": True,
            "published": True,
            "service_reopened": False,
        }
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backup", type=Path, required=True)
    parser.add_argument("--current-register", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--approved-backup-sha256", required=True)
    parser.add_argument("--approved-register-sha256", required=True)
    parser.add_argument("--confirm-isolated-restore", action="store_true")
    args = parser.parse_args(argv)
    try:
        report = restore_private_backup(
            args.backup,
            args.current_register,
            args.output,
            approved_backup_sha256=args.approved_backup_sha256,
            approved_register_sha256=args.approved_register_sha256,
            isolated=args.confirm_isolated_restore,
        )
    except (OSError, ValueError, RuntimeError, RecursionError, OverflowError):
        print(json.dumps({"status": "restore_refused"}), file=sys.stderr)
        return 2
    print(json.dumps(report, sort_keys=True))
    return 0 if report["published"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
