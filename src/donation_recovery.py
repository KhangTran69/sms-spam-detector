"""Reconcile an isolated restored donation store against an independent register.

The supplied register must be current, complete and approved by the custodian.
This tool cannot authenticate that claim, reopen a service or erase other backups.
"""

from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import re
import sqlite3
import sys
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from api.donations import RETENTION_DAYS, SCHEMA_VERSION, _timestamp, _validated_database_path
from src.review_reconciliation import _private_file, donation_record_digest

MAX_RECOVERY_RECORDS = 100_000
MAX_REGISTER_BYTES = 8 * 1024 * 1024
REGISTER_MAX_AGE = timedelta(minutes=15)


def _unique_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate recovery register key.")
        result[key] = value
    return result


def _register_bytes(path: Path) -> bytes:
    with _private_file(path).open("rb") as handle:
        content = handle.read(MAX_REGISTER_BYTES + 1)
    if len(content) > MAX_REGISTER_BYTES:
        raise ValueError("Recovery register exceeds byte budget.")
    return content


def _read_register(
    content: bytes, *, now: datetime, expected_sha256: str | None
) -> tuple[datetime, dict[str, bool], int]:
    if expected_sha256 is not None and (
        not re.fullmatch(r"[0-9a-f]{64}", expected_sha256)
        or not hmac.compare_digest(hashlib.sha256(content).hexdigest(), expected_sha256)
    ):
        raise ValueError("Recovery register fingerprint mismatch.")
    register = json.loads(content.decode("utf-8"), object_pairs_hook=_unique_keys)
    if (
        not isinstance(register, dict)
        or type(register.get("schema_version")) is not int
        or register["schema_version"] not in {1, 2}
        or register.get("complete") is not True
        or not isinstance(register.get("as_of_utc"), str)
    ):
        raise ValueError("Recovery register schema or completeness assertion invalid.")
    as_of = datetime.fromisoformat(register["as_of_utc"])
    if as_of.utcoffset() != timedelta(0) or not timedelta(0) <= now - as_of <= REGISTER_MAX_AGE:
        raise ValueError("Recovery register must be current UTC evidence.")
    version = register["schema_version"]
    common = {"schema_version", "as_of_utc", "complete"}
    if version == 1:
        if set(register) != common | {"active_record_digests"} or not isinstance(
            register["active_record_digests"], list
        ):
            raise ValueError("Recovery register schema invalid.")
        digests = register["active_record_digests"]
        if len(digests) > MAX_RECOVERY_RECORDS or any(
            not isinstance(value, str) or not re.fullmatch(r"[a-f0-9]{64}", value) for value in digests
        ):
            raise ValueError("Recovery register contains invalid linkage or exceeds row budget.")
        if len(set(digests)) != len(digests):
            raise ValueError("Duplicate recovery register linkage.")
        # Membership alone does not establish current research permission.
        return as_of, dict.fromkeys(digests, False), version
    if expected_sha256 is None:
        raise ValueError("Scope-aware recovery requires an independently approved register fingerprint.")
    if set(register) != common | {"active_records"} or not isinstance(register["active_records"], dict):
        raise ValueError("Recovery register schema invalid.")
    records = register["active_records"]
    if len(records) > MAX_RECOVERY_RECORDS or any(
        not re.fullmatch(r"[a-f0-9]{64}", key) or type(value) is not bool for key, value in records.items()
    ):
        raise ValueError("Recovery register contains invalid scope or exceeds row budget.")
    return as_of, records, version


def reconcile_restored_store(
    database: Path, register: Path, *, isolated: bool = False, expected_sha256: str | None = None
) -> dict[str, object]:
    """Purge expired rows and tombstone unlisted active rows in one transaction.

    Missing or contradictory approved records are counted; they are never
    recreated. Even a successful result leaves the store quarantined.
    """
    if isolated is not True:
        raise ValueError("Operator must confirm the restored store is isolated.")
    database = _private_file(_validated_database_path(database))
    if database == register.expanduser().resolve():
        raise ValueError("Recovery register must be separate from the restored database.")
    content = _register_bytes(register)
    as_of, approved, register_version = _read_register(content, now=datetime.now(UTC), expected_sha256=expected_sha256)
    retained: dict[str, str] = {}
    missing_scope: set[str] = set()
    expired = tombstoned = downgraded = scrubbed = 0
    try:
        with closing(sqlite3.connect(database.as_uri() + "?mode=rw", uri=True, timeout=2.0)) as connection:
            if str(connection.execute("PRAGMA journal_mode").fetchone()[0]).lower() != "delete":
                raise ValueError("Recovery requires a DELETE journal store.")
            if int(connection.execute("PRAGMA secure_delete=ON").fetchone()[0]) != 1:
                raise ValueError("Recovery requires secure_delete.")
            connection.execute("BEGIN IMMEDIATE")
            if int(connection.execute("PRAGMA user_version").fetchone()[0]) != SCHEMA_VERSION:
                raise ValueError("Recovery requires the current donation schema.")
            if connection.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                raise ValueError("Restored database integrity check failed.")
            now = datetime.now(UTC)
            if not timedelta(0) <= now - as_of <= REGISTER_MAX_AGE:
                raise ValueError("Recovery register expired while acquiring reservation.")
            cutoff = _timestamp(now)
            records = connection.execute(
                """SELECT record_id, expires_at, withdrawn_at, review_consent, authorized_to_share,
                          model_research_consent, consented_at,
                          (message != '' OR label_hint IS NOT NULL OR language IS NOT NULL)
                   FROM donations LIMIT ?""",
                (MAX_RECOVERY_RECORDS + 1,),
            ).fetchall()
            if len(records) > MAX_RECOVERY_RECORDS:
                raise ValueError("Restored store exceeds reconciliation row budget.")
            for receipt, expiry, withdrawn, review, share, research, accepted, has_content in records:
                digest = donation_record_digest(receipt)
                if not isinstance(expiry, str) or _timestamp(datetime.fromisoformat(expiry)) != expiry:
                    raise ValueError("Restored store has invalid retention timestamp.")
                if not isinstance(accepted, str) or _timestamp(datetime.fromisoformat(accepted)) != accepted:
                    raise ValueError("Restored store has invalid consent timestamp.")
                accepted_at = datetime.fromisoformat(accepted)
                # Expired historical rows can be purged even if their expiry
                # predates acceptance. An active row cannot have this shape.
                if expiry > cutoff and not accepted_at < datetime.fromisoformat(expiry):
                    raise ValueError("Restored store has invalid active retention interval.")
                if accepted_at > now + timedelta(minutes=5):
                    raise ValueError("Restored store has a future consent timestamp.")
                if datetime.fromisoformat(expiry) > accepted_at + timedelta(days=RETENTION_DAYS):
                    raise ValueError("Restored store exceeds donation retention policy.")
                if expiry <= cutoff:
                    connection.execute("DELETE FROM donations WHERE record_id=?", (receipt,))
                    expired += 1
                elif withdrawn is not None:
                    if has_content:
                        connection.execute(
                            "UPDATE donations SET message='', label_hint=NULL, language=NULL WHERE record_id=?",
                            (receipt,),
                        )
                        scrubbed += 1
                else:
                    if digest in approved and review == 1 and share == 1:
                        retained[digest] = expiry
                        if approved[digest] and research != 1:
                            missing_scope.add(digest)
                        if research != 0 and (not approved[digest] or research != 1):
                            connection.execute(
                                "UPDATE donations SET model_research_consent=0 WHERE record_id=?", (receipt,)
                            )
                            downgraded += 1
                    else:
                        connection.execute(
                            """UPDATE donations SET message='', label_hint=NULL, language=NULL, withdrawn_at=?
                               WHERE record_id=?""",
                            (cutoff, receipt),
                        )
                        tombstoned += 1
            if not timedelta(0) <= datetime.now(UTC) - as_of <= REGISTER_MAX_AGE:
                raise ValueError("Recovery register expired before commit.")
            if _register_bytes(register) != content:
                raise ValueError("Recovery register changed during reconciliation.")
            final_now = datetime.now(UTC)
            if not timedelta(0) <= final_now - as_of <= REGISTER_MAX_AGE:
                raise ValueError("Recovery register expired before commit.")
            final_cutoff = _timestamp(final_now)
            # A long reconciliation may span a retention boundary. The
            # final transaction must not retain rows that expired in flight.
            expired += connection.execute("DELETE FROM donations WHERE expires_at <= ?", (final_cutoff,)).rowcount
            for digest in list(retained):
                if retained[digest] <= final_cutoff:
                    del retained[digest]
                    missing_scope.discard(digest)
            connection.commit()
    except sqlite3.Error as exc:
        raise RuntimeError(f"Restored store reconciliation failed ({type(exc).__name__}).") from None
    return {
        "status": "reconciled_quarantined",
        "expired_purged": expired,
        "unapproved_tombstoned": tombstoned,
        "approved_retained": len(retained),
        "approved_missing_or_ineligible": len(set(approved) - set(retained)),
        "research_permissions_downgraded": downgraded,
        "approved_research_scope_missing": len(missing_scope),
        "withdrawn_content_scrubbed": scrubbed,
        "register_schema_version": register_version,
        "register_fingerprint_matched": expected_sha256 is not None,
        "register_authenticity_verified": False,
        "service_reopened": False,
        "external_backups_erased": False,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", required=True, type=Path)
    parser.add_argument("--current-register", required=True, type=Path)
    parser.add_argument("--confirm-isolated-restore", action="store_true")
    parser.add_argument(
        "--approved-register-sha256", help="Separately approved register digest, required for schema v2."
    )
    args = parser.parse_args(argv)
    try:
        report = reconcile_restored_store(
            args.database,
            args.current_register,
            isolated=args.confirm_isolated_restore,
            expected_sha256=args.approved_register_sha256,
        )
    except (OSError, ValueError, RuntimeError, RecursionError, OverflowError):
        print(json.dumps({"status": "recovery_refused"}), file=sys.stderr)
        return 2
    print(json.dumps(report, sort_keys=True))
    return 1 if report["approved_missing_or_ineligible"] or report["approved_research_scope_missing"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
