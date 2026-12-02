"""Verify the HTTP API's declared error-code envelope stays complete.

A stdlib-only drift guard: fails when any of the project's pinned HTTP error
codes is missing from the _HTTP_ERROR_CODES literal in api/main.py. Prints
findings as error: lines (no matched text is echoed) and exits nonzero.

This guard is one of the API contract controls; the wire-level envelope shape
is pinned by tests/test_api_contract.py.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SOURCE = "api/main.py"

# The canonical set of HTTP statuses every public API error uses. Removing one
# changes the documented wire contract and must be a deliberate, reviewed act.
EXPECTED_ERROR_CODES: set[int] = {
    400,
    401,
    403,
    404,
    405,
    408,
    409,
    413,
    415,
    422,
    429,
    500,
    503,
}


def declared_error_codes(api_source: str) -> set[int]:
    """Extract integer keys from the _HTTP_ERROR_CODES literal in api_source."""
    match = re.search(r"_HTTP_ERROR_CODES\s*=\s*\{(.*?)\}", api_source, re.S)
    if not match:
        return set()
    block = match.group(1)
    return {int(code) for code in re.findall(r"(\d+)\s*:", block)}


def missing_error_codes(api_source: str) -> list[int]:
    """Sorted list of EXPECTED_ERROR_CODES absent from the declaration."""
    declared = declared_error_codes(api_source)
    return sorted(EXPECTED_ERROR_CODES - declared)


def check_errors_from(declared: set[int]) -> int:
    """Print findings for any missing code and return 0 (clean) or 1 (drift)."""
    missing = sorted(EXPECTED_ERROR_CODES - declared)
    if missing:
        for code in missing:
            print(f"error: api error code {code} is not declared in _HTTP_ERROR_CODES", file=sys.stderr)
        return 1
    print(f"API contract check passed ({len(declared)} error codes declared).")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = list(argv) if argv is not None else sys.argv[1:]
    source = args[0] if args else str(ROOT / DEFAULT_SOURCE)
    text = Path(source).read_text(encoding="utf-8")
    return check_errors_from(declared_error_codes(text))


if __name__ == "__main__":
    raise SystemExit(main())
