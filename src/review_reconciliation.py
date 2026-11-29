"""Reconcile an unmodified private review export with the current live donation store.

This check neither grants consent nor deletes external copies. It must be
repeated before reuse and cannot establish that a restored store is current.
"""

from __future__ import annotations

import csv
import hashlib
import io
import os
import re
import sqlite3
import stat
from collections.abc import Callable, Iterable, Iterator
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

from api.donations import (
    EXPORT_COLUMNS,
    MAX_EXPORT_BYTES,
    MAX_EXPORT_ROWS,
    SCHEMA_VERSION,
    _timestamp,
    _validated_database_path,
    review_export_row,
)
from src.consented_data import RATIFIED_NOTICE, normalize_intake_columns

if TYPE_CHECKING:
    import pandas as pd


def _private_file(path: Path) -> Path:
    resolved = path.expanduser().resolve()
    info = resolved.stat()
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise ValueError("A regular unshared private file is required.")
    if os.name == "posix" and (info.st_mode & 0o077 or resolved.parent.stat().st_mode & 0o077):
        raise ValueError("Private file and directory permissions are required.")
    return resolved


def _read_export(path: Path) -> list[dict[str, str]]:
    with _private_file(path).open("rb") as handle:
        content = handle.read(MAX_EXPORT_BYTES + 1)
    if len(content) > MAX_EXPORT_BYTES:
        raise ValueError("Review export exceeds byte budget.")
    reader = csv.DictReader(io.StringIO(content.decode("utf-8-sig"), newline=""), strict=True)
    if tuple(reader.fieldnames or ()) != EXPORT_COLUMNS:
        raise ValueError("Expected the unmodified review export schema.")
    rows = []
    seen = set()
    for row in reader:
        if None in row or any(value is None for value in row.values()):
            raise ValueError("Malformed review export row.")
        record_id = row["record_id"]
        if not re.fullmatch(r"[a-f0-9]{32}", record_id) or record_id in seen:
            raise ValueError("Invalid or duplicate export record identifier.")
        seen.add(record_id)
        rows.append(row)
        if len(rows) > MAX_EXPORT_ROWS:
            raise ValueError("Review export exceeds row budget.")
    return rows


def verify_export(database: Path, export: Path, *, require_model_research: bool = False) -> dict[str, object]:
    """Compare full encoded rows in a read-only SQLite snapshot, without printing values."""
    database = _private_file(_validated_database_path(database))
    rows = _read_export(export)
    unavailable = changed = research_missing = matched = 0
    matched_expiries: list[str] = []
    try:
        with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True, timeout=2.0)) as connection:
            if str(connection.execute("PRAGMA journal_mode").fetchone()[0]).lower() != "delete":
                raise ValueError("Current donation store must use DELETE journaling.")
            connection.execute("BEGIN")
            if int(connection.execute("PRAGMA user_version").fetchone()[0]) != SCHEMA_VERSION:
                raise ValueError("Current supported donation schema required.")
            now = _timestamp(datetime.now(UTC))
            for row in rows:
                stored = connection.execute(
                    """SELECT record_id, message, language, notice_version, consented_at, expires_at,
                              review_consent, model_research_consent, authorized_to_share
                       FROM donations WHERE record_id=? AND withdrawn_at IS NULL AND expires_at>?
                         AND review_consent=1 AND authorized_to_share=1""",
                    (row["record_id"], now),
                ).fetchone()
                if stored is None:
                    unavailable += 1
                elif review_export_row(stored) != row:
                    changed += 1
                elif require_model_research and stored[7] != 1:
                    research_missing += 1
                else:
                    matched += 1
                    matched_expiries.append(row["expires_at"])
            # Read snapshots do not freeze wall-clock time.
            cutoff = _timestamp(datetime.now(UTC))
            newly_expired = sum(expiry <= cutoff for expiry in matched_expiries)
            matched -= newly_expired
            unavailable += newly_expired
    except sqlite3.Error as exc:
        raise RuntimeError(f"Review reconciliation unavailable ({type(exc).__name__}).") from None
    return {
        "purpose": "current_store_snapshot_check_only",
        "status": "matched" if rows and matched == len(rows) else "blocked",
        "rows": len(rows),
        "matched": matched,
        "unavailable": unavailable,
        "changed_or_flagged": changed,
        "research_consent_missing": research_missing,
        "model_research_required": require_model_research,
        "consent_approval_verified": False,
    }


@contextmanager
def current_review_rows(
    database: Path, export: Path, *, required_digests: set[str] | None = None
) -> Iterator[dict[str, dict[str, str]]]:
    """Hold a short write reservation through a private intake publication.

    No human review or training is performed while locked. Withdrawals and
    maintenance either precede this check or follow publication. The output
    is still a revocable copy, not permanent consent.
    """
    database = _private_file(_validated_database_path(database))
    rows = _read_export(export)
    if not rows:
        raise ValueError("Nonempty review export required.")
    try:
        with closing(sqlite3.connect(database.as_uri() + "?mode=rw", uri=True, timeout=2.0)) as connection:
            if str(connection.execute("PRAGMA journal_mode").fetchone()[0]).lower() != "delete":
                raise ValueError("Current donation store must use DELETE journaling.")
            connection.execute("BEGIN IMMEDIATE")
            if int(connection.execute("PRAGMA user_version").fetchone()[0]) != SCHEMA_VERSION:
                raise ValueError("Current supported donation schema required.")
            current: dict[str, dict[str, str]] = {}
            cutoff = _timestamp(datetime.now(UTC))
            for row in rows:
                stored = connection.execute(
                    """SELECT record_id, message, language, notice_version, consented_at, expires_at,
                              review_consent, model_research_consent, authorized_to_share
                       FROM donations WHERE record_id=? AND withdrawn_at IS NULL AND expires_at>?
                         AND review_consent=1 AND authorized_to_share=1""",
                    (row["record_id"], cutoff),
                ).fetchone()
                if stored is None or review_export_row(stored) != row:
                    raise ValueError("Review export is no longer eligible.")
                selected = required_digests is None or donation_record_digest(row["record_id"]) in required_digests
                if selected:
                    if stored[7] != 1:
                        raise ValueError("Selected review export is no longer eligible for research.")
                    current[row["record_id"]] = row
            if required_digests is not None and {donation_record_digest(key) for key in current} != required_digests:
                raise ValueError("Selected donation linkage is absent from current review export.")
            check_current_expiry(current.values())
            yield current
            # This transaction made no database changes.
            connection.rollback()
    except sqlite3.Error as exc:
        raise RuntimeError(f"Current review reservation unavailable ({type(exc).__name__}).") from None


def donation_record_digest(record_id: str) -> str:
    """Link private derivatives without copying the withdrawal credential."""
    if not re.fullmatch(r"[a-f0-9]{32}", record_id):
        raise ValueError("Invalid donation record identifier.")
    return hashlib.sha256(f"smsd-donation-record-v1:{record_id}".encode("ascii")).hexdigest()


def reviewer_record_id(record_id: str) -> str:
    """Stable private pseudonym, distinct from the withdrawal credential."""
    return "donation_" + donation_record_digest(record_id)


def worksheet_donation_digest(record_id: str) -> str:
    """Resolve a new reviewer pseudonym or a historical raw receipt."""
    if re.fullmatch(r"donation_[a-f0-9]{64}", record_id):
        return record_id.removeprefix("donation_")
    return donation_record_digest(record_id)


def check_current_expiry(rows: Iterable[dict[str, str]]) -> None:
    """Recheck wall-clock expiry immediately before publication or use."""
    cutoff = _timestamp(datetime.now(UTC))
    if any(row["expires_at"] <= cutoff for row in rows):
        raise ValueError("Donation expired during reconciliation.")


def needs_current_intake(frame: pd.DataFrame) -> bool:
    normalized = normalize_intake_columns(frame)
    return bool(
        normalized["consent_version"].astype(str).str.strip().str.casefold().eq(RATIFIED_NOTICE.casefold()).any()
        or (
            "donation_record_digest" in normalized
            and normalized["donation_record_digest"].astype(str).str.strip().ne("").any()
        )
    )


@contextmanager
def current_intake_rows(
    frame: pd.DataFrame, database: Path | None, export: Path | None
) -> Iterator[Callable[[], None]]:
    """Require a live reservation when consuming donation-linked intake.

    Historical register-only batches retain their existing policy. This is a
    point-of-use check, not proof of the legal register or backup currency.
    """
    if (database is None) != (export is None):
        raise ValueError("Current database and review export must be supplied together.")
    if not needs_current_intake(frame):
        if database is not None:
            raise ValueError("Current donation context supplied without donation linkage.")
        yield lambda: None
        return
    if database is None or export is None:
        raise ValueError("Current donation database and review export required.")
    normalized = normalize_intake_columns(frame)
    if "donation_record_digest" not in normalized:
        raise ValueError("Donation linkage missing; regenerate the intake from current review.")
    required = {str(value).strip() for value in normalized["donation_record_digest"] if str(value).strip()}
    if not required:
        raise ValueError("Donation linkage missing; regenerate the intake from current review.")
    with current_review_rows(database, export, required_digests=required) as current:
        by_digest = {donation_record_digest(key): value for key, value in current.items()}
        seen: set[str] = set()
        for row in normalized.to_dict("records"):
            digest = str(row["donation_record_digest"]).strip()
            version = str(row["consent_version"]).strip()
            if not digest and version.casefold() != RATIFIED_NOTICE.casefold():
                continue
            source = by_digest.get(digest)
            now = datetime.now(UTC)
            retention = str(row["retention_until"]).strip()
            if (
                source is None
                or digest in seen
                or str(row["message"]) != source["message"]
                or str(row["language"]).strip() != source["language"]
                or version != source["consent_notice_version"]
                or str(row["consent_date"]).strip() != source["consented_at"][:10]
                or retention > source["expires_at"][:10]
                or retention < now.date().isoformat()
                or source["expires_at"] <= _timestamp(now)
            ):
                raise ValueError("Current donation linkage or eligibility mismatch.")
            seen.add(digest)

        def check() -> None:
            check_current_expiry(current.values())
            today = datetime.now(UTC).date().isoformat()
            if any(
                str(row["retention_until"]).strip() < today
                for row in normalized.to_dict("records")
                if str(row["donation_record_digest"]).strip()
            ):
                raise ValueError("Intake retention expired during reconciliation.")

        check()
        yield check
