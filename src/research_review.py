"""Prepare a private, receipt-free blind research-review worksheet.

Use only an approved research-only custodian export and current authoritative
store. Neither an approval flag nor a matching snapshot establishes legal consent.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import os
import re
import sys
import tempfile
from pathlib import Path

from api.donations import MAX_EXPORT_BYTES, MAX_EXPORT_ROWS, _validated_database_path
from src.privacy.storage import ensure_private_directory, publish_private_file
from src.review_reconciliation import (
    _private_file,
    check_current_expiry,
    current_review_rows,
    reviewer_record_id,
)

COLUMNS = ("record_id", "message", "language", "label", "scam_assessment", "category", "confidence")


def prepare_review(database: Path, export: Path, output: Path, *, approved_review: bool = False) -> dict[str, object]:
    if approved_review is not True:
        raise ValueError("Independent review authorization must be confirmed.")
    destination = _validated_database_path(output)
    if destination in {database.resolve(), export.resolve()}:
        raise ValueError("Review output must be separate from custodian inputs.")
    ensure_private_directory(destination.parent)
    temporary: Path | None = None
    try:
        # No mixed-consent input here: every row must be research eligible.
        with current_review_rows(database, export) as current:
            with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", newline="", dir=destination.parent, prefix=".blind-review-", delete=False
            ) as handle:
                temporary = Path(handle.name)
                writer = csv.DictWriter(handle, fieldnames=COLUMNS)
                writer.writeheader()
                for receipt, row in current.items():
                    writer.writerow(
                        {
                            "record_id": reviewer_record_id(receipt),
                            "message": row["message"],
                            "language": row["language"],
                        }
                    )
                handle.flush()
                if os.fstat(handle.fileno()).st_size > MAX_EXPORT_BYTES:
                    raise ValueError("Research worksheet exceeds byte budget.")
                os.fsync(handle.fileno())
            check_current_expiry(current.values())
            publish_private_file(temporary, destination)
            count = len(current)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return {
        "status": "prepared_private_review",
        "rows": count,
        "withdrawal_receipts_included": False,
        "donor_hints_included": False,
        "model_predictions_included": False,
        "approval_authenticated": False,
    }


def verify_review_worksheet(database: Path, export: Path, worksheet: Path) -> dict[str, object]:
    """Reconcile a private reviewer sheet without trusting its annotations.

    A fresh export may contain additional records. The sheet may be a subset,
    but every selected identity and original message must still be eligible.
    No replacement worksheet or per-record report is emitted.
    """
    with _private_file(worksheet).open("rb") as handle:
        content = handle.read(MAX_EXPORT_BYTES + 1)
    if len(content) > MAX_EXPORT_BYTES:
        raise ValueError("Reviewer worksheet exceeds byte budget.")
    reader = csv.DictReader(io.StringIO(content.decode("utf-8-sig"), newline=""), strict=True)
    if tuple(reader.fieldnames or ()) != COLUMNS:
        raise ValueError("Unexpected reviewer worksheet schema.")
    rows: dict[str, dict[str, str]] = {}
    for row in reader:
        if None in row or any(value is None for value in row.values()):
            raise ValueError("Malformed reviewer worksheet.")
        identifier = row["record_id"]
        if not re.fullmatch(r"donation_[a-f0-9]{64}", identifier) or identifier in rows:
            raise ValueError("Invalid or duplicate reviewer linkage.")
        rows[identifier] = row
        if len(rows) > MAX_EXPORT_ROWS:
            raise ValueError("Reviewer worksheet exceeds row budget.")
    if not rows:
        raise ValueError("Nonempty reviewer worksheet required.")
    required = {identifier.removeprefix("donation_") for identifier in rows}
    with current_review_rows(database, export, required_digests=required) as current:
        for receipt, source in current.items():
            row = rows[reviewer_record_id(receipt)]
            if row["message"] != source["message"] or row["language"] != source["language"]:
                raise ValueError("Reviewer worksheet content mismatch.")
        check_current_expiry(current.values())
        with _private_file(worksheet).open("rb") as handle:
            if handle.read(MAX_EXPORT_BYTES + 1) != content:
                raise ValueError("Reviewer worksheet changed during reconciliation.")
        check_current_expiry(current.values())
    return {
        "status": "matched_current_snapshot",
        "rows": len(rows),
        "annotations_verified": False,
        "approval_authenticated": False,
        "future_eligibility_guaranteed": False,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, required=True)
    parser.add_argument("--research-export", type=Path, required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--output", type=Path)
    mode.add_argument("--verify-worksheet", type=Path, help="Recheck a previously distributed private worksheet.")
    parser.add_argument("--confirm-approved-review", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.verify_worksheet:
            report = verify_review_worksheet(args.database, args.research_export, args.verify_worksheet)
        else:
            report = prepare_review(
                args.database, args.research_export, args.output, approved_review=args.confirm_approved_review
            )
    except (OSError, ValueError, RuntimeError, csv.Error):
        print(json.dumps({"status": "review_preparation_refused"}), file=sys.stderr)
        return 2
    print(json.dumps(report, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
