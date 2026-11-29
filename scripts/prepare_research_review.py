"""Prepare a private, receipt-free blind research-review worksheet.

Use only an approved research-only custodian export and current authoritative
store. Neither an approval flag nor a matching snapshot establishes legal consent.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import tempfile
from pathlib import Path

from api.donations import MAX_EXPORT_BYTES
from scripts.label_import import _validate_output_path
from src.privacy.storage import ensure_private_directory
from src.review_reconciliation import check_current_expiry, current_review_rows, reviewer_record_id

COLUMNS = ("record_id", "message", "language", "label", "scam_assessment", "category", "confidence")


def prepare_review(database: Path, export: Path, output: Path, *, approved_review: bool = False) -> dict[str, object]:
    if approved_review is not True:
        raise ValueError("Independent review authorization must be confirmed.")
    destination = _validate_output_path(output)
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
            os.link(temporary, destination)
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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, required=True)
    parser.add_argument("--research-export", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--confirm-approved-review", action="store_true")
    args = parser.parse_args(argv)
    try:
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
