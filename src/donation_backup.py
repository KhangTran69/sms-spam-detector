"""Create a bounded, private SQLite snapshot for an authorized custodian.

Snapshots are revocable private data, not authorization to restore service.
This module never operates on a default store or opens an existing backup
as a source of current consent evidence.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sqlite3
import sys
import tempfile
import time
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path

from api.donations import RETENTION_DAYS, SCHEMA_VERSION, _timestamp, _validated_database_path
from src.donation_recovery import MAX_RECOVERY_RECORDS
from src.privacy.storage import ensure_private_directory, publish_private_file
from src.review_reconciliation import _private_file

MAX_BACKUP_BYTES = 256 * 1024 * 1024
BACKUP_COPY_SECONDS = 15.0


def refuse_sidecars(path: Path) -> None:
    """A standalone snapshot must not depend on unverified SQLite sidecars."""
    for suffix in ("-wal", "-shm", "-journal"):
        candidate = Path(str(path) + suffix)
        if candidate.exists() or candidate.is_symlink():
            raise ValueError("Standalone SQLite snapshot requires no sidecars.")


def create_private_backup(database: Path, output: Path, *, authorized: bool = False) -> dict[str, object]:
    """Copy a consistent DELETE-journal snapshot without changing the source."""
    if authorized is not True:
        raise ValueError("Explicit private backup authorization required.")
    source = _private_file(_validated_database_path(database))
    destination = _validated_database_path(output)
    if source == destination or destination.exists():
        raise ValueError("Backup must have a separate unused destination.")
    ensure_private_directory(destination.parent)
    refuse_sidecars(destination)
    temporary: Path | None = None
    try:
        with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True, timeout=2.0)) as original:
            if original.execute("PRAGMA journal_mode").fetchone()[0].lower() != "delete":
                raise ValueError("Backup requires DELETE journaling.")
            original.execute("BEGIN")
            if original.execute("PRAGMA user_version").fetchone()[0] != SCHEMA_VERSION:
                raise ValueError("Backup requires the current donation schema.")
            pages = original.execute("PRAGMA page_count").fetchone()[0]
            page_size = original.execute("PRAGMA page_size").fetchone()[0]
            if pages * page_size > MAX_BACKUP_BYTES:
                raise ValueError("Backup exceeds byte budget.")
            count, expiry = original.execute("SELECT COUNT(*), MIN(expires_at) FROM donations").fetchone()
            if count > MAX_RECOVERY_RECORDS:
                raise ValueError("Backup exceeds row budget.")
            now = datetime.now(UTC)
            if expiry is not None and expiry <= _timestamp(now):
                raise ValueError("Expired records require retention maintenance before backup.")
            # Do not multiply malformed retention or unsanitized tombstones
            # into additional backups. Inspect only metadata and a content flag.
            for accepted, expires, withdrawn, review, research, share, has_content in original.execute(
                """SELECT consented_at, expires_at, withdrawn_at, review_consent,
                          model_research_consent, authorized_to_share,
                          (message != '' OR label_hint IS NOT NULL OR language IS NOT NULL)
                   FROM donations"""
            ):
                try:
                    start = datetime.fromisoformat(accepted)
                    end = datetime.fromisoformat(expires)
                    if (
                        _timestamp(start) != accepted
                        or _timestamp(end) != expires
                        or not start < end <= start + timedelta(days=RETENTION_DAYS)
                        or start > now + timedelta(minutes=5)
                        or any(value not in {0, 1} for value in (review, research, share))
                        or (withdrawn is not None and has_content)
                    ):
                        raise ValueError
                except (TypeError, ValueError, OverflowError):
                    raise ValueError("Backup requires valid retention metadata and scrubbed tombstones.") from None
            with tempfile.NamedTemporaryFile(dir=destination.parent, prefix=".backup-", delete=False) as handle:
                temporary = Path(handle.name)
            deadline = time.monotonic() + BACKUP_COPY_SECONDS

            def progress(_status: int, _remaining: int, total: int) -> None:
                if time.monotonic() > deadline or total * page_size > MAX_BACKUP_BYTES:
                    raise ValueError("Backup copy exceeded its work budget.")

            with closing(sqlite3.connect(temporary, timeout=2.0)) as target:
                original.backup(target, pages=128, progress=progress, sleep=0.05)
                if target.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                    raise ValueError("Backup integrity check failed.")
                if target.execute("SELECT COUNT(*) FROM donations").fetchone()[0] != count:
                    raise ValueError("Backup membership changed.")
            digest = hashlib.sha256()
            with temporary.open("rb") as snapshot_handle:
                for block in iter(lambda: snapshot_handle.read(1024 * 1024), b""):
                    digest.update(block)
                os.fsync(snapshot_handle.fileno())
            if expiry is not None and expiry <= _timestamp(datetime.now(UTC)):
                raise ValueError("A record expired during backup; perform maintenance and retry.")
            refuse_sidecars(destination)
            publish_private_file(temporary, destination)
    except sqlite3.Error as exc:
        raise RuntimeError(f"Private backup refused ({type(exc).__name__}).") from None
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return {
        "status": "private_snapshot_created",
        "records": count,
        "snapshot_sha256": digest.hexdigest(),
        "integrity_check_passed": True,
        "restore_requires_current_register": True,
        "service_reopened": False,
        "external_copies_erased": False,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--confirm-authorized-backup", action="store_true")
    args = parser.parse_args(argv)
    try:
        report = create_private_backup(args.database, args.output, authorized=args.confirm_authorized_backup)
    except (OSError, ValueError, RuntimeError):
        print(json.dumps({"status": "backup_refused"}), file=sys.stderr)
        return 2
    print(json.dumps(report, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
