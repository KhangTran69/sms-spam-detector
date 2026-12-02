"""Unit tests for the API contract guard's error-code coverage."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import check_api_contract as contract  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
API_MAIN = (ROOT / "api" / "main.py").read_text(encoding="utf-8")


def test_expected_error_codes_cover_the_http_statuses() -> None:
    assert {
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
    } == contract.EXPECTED_ERROR_CODES


def test_live_main_declares_every_expected_error_code() -> None:
    assert contract.missing_error_codes(API_MAIN) == []


def test_missing_error_code_is_reported() -> None:
    synthetic = "_HTTP_ERROR_CODES = {400: 'bad_request', 422: 'validation_error'}"
    assert contract.missing_error_codes(synthetic) == sorted(contract.EXPECTED_ERROR_CODES - {400, 422})


def test_cli_exits_1_on_missing_codes(tmp_path) -> None:
    bad = tmp_path / "main.py"
    bad.write_text("_HTTP_ERROR_CODES = {400: 'bad_request'}", encoding="utf-8")
    assert contract.check_errors_from(contract.declared_error_codes(bad.read_text(encoding="utf-8"))) == 1


def test_cli_exits_0_on_clean_repo() -> None:
    assert contract.check_errors_from(contract.declared_error_codes(API_MAIN)) == 0


def test_openapi_span_covers_expected_routes() -> None:
    schema = contract.build_openapi_schema(ROOT)
    assert contract.missing_span_routes(schema) == []


def test_missing_span_route_is_reported() -> None:
    schema = {"paths": {"/health": {"get": {}}, "/analyze": {"post": {}}}}
    assert contract.missing_span_routes(schema) == [
        p for p in sorted(contract.expected_span_routes()) if p not in {"/health", "/analyze"}
    ]


def test_ui_paths_strip_v1_alias() -> None:
    assert contract.ui_api_paths('fetch("/v1/analyze")') == {"/analyze"}


def test_all_ui_api_paths_are_served() -> None:
    js = "\n".join(
        (ROOT / "api" / "web" / name).read_text(encoding="utf-8")
        for name in ("app.js", "sw.js", "api-client.js", "donate.js")
    )
    schema = contract.build_openapi_schema(ROOT)
    assert contract.unserved_ui_paths(schema, js) == []


def test_unserved_ui_path_is_reported() -> None:
    schema = {"paths": {"/analyze": {"post": {}}}}
    assert contract.unserved_ui_paths(schema, 'fetch("/v1/predict")') == ["/predict"]
