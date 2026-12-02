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

# Public routes that are deliberately not part of the OpenAPI schema because
# they are content-free (metrics exposition) or operator-gated (admin reload,
# privacy notice, donation form). The UI may still reference them.
HIDDEN_API_ROUTES: set[str] = {
    "/metrics",
    "/metrics/distribution",
    "/metrics/operations",
    "/admin/reload-model",
    "/privacy-notice",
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


def build_openapi_schema(root: Path) -> dict:
    """Return the app's OpenAPI schema built from the routers (no model needed)."""
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    import api.main as api_main

    return api_main.app.openapi()


def expected_span_routes() -> set[str]:
    return {
        "/health",
        "/ready",
        "/model-info",
        "/predict",
        "/analyze",
        "/analyze/batch",
        "/feedback",
        "/donate",
    }


def openapi_span(schema: dict) -> set[tuple[str, str]]:
    return {(method.upper(), path) for path, methods in schema.get("paths", {}).items() for method in methods}


def missing_span_routes(schema: dict) -> list[str]:
    served = {path for _, path in openapi_span(schema)}
    return sorted(expected_span_routes() - served)


def ui_api_paths(js_text: str) -> set[str]:
    return {match.removeprefix("/v1") for match in re.findall(r'["\'](/v1/[a-z][a-z0-9/_-]*)["\']', js_text)}


def unserved_ui_paths(schema: dict, js_text: str) -> list[str]:
    served = {path for _, path in openapi_span(schema)}
    return sorted(ui_api_paths(js_text) - served - HIDDEN_API_ROUTES)


def _report(rule: str, paths: list[str]) -> int:
    for path in paths:
        print(f"error: {rule} {path}", file=sys.stderr)
    return 1 if paths else 0


def main(argv: list[str] | None = None) -> int:
    args = list(argv) if argv is not None else sys.argv[1:]
    root = ROOT
    if args and not Path(args[0]).is_file():
        root = Path(args[0]).resolve()
    text = (root / DEFAULT_SOURCE).read_text(encoding="utf-8")
    exit_code = check_errors_from(declared_error_codes(text))

    schema = build_openapi_schema(root)
    exit_code |= _report("api route is missing from the OpenAPI span:", missing_span_routes(schema))
    ui_js = "\n".join(
        (root / "api" / "web" / name).read_text(encoding="utf-8")
        for name in ("app.js", "sw.js", "api-client.js", "donate.js")
    )
    exit_code |= _report("api route is not served by the OpenAPI span:", unserved_ui_paths(schema, ui_js))
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
