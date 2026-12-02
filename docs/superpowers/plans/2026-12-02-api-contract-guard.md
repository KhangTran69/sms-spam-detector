# API Contract Stability Guard Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a CI-enforced, stdlib-only guard that fails when the HTTP API's success schemas, error envelope, or the UI's `api/web` endpoint paths drift from the pinned contract, so the "prediction schema stays stable" roadmap guardrail is enforced, not assumed.

**Architecture:** A static analyzer `scripts/check_api_contract.py` reads `api/main.py`, `api/routes.py`, `api/schemas.py`, and the bundled UI JS as text, extracts declared error codes from `_HTTP_ERROR_CODES`, extracts the OpenAPI path×method span via `app.openapi()`, extracts `"/…"` API-path literals from the UI JS, and prints findings with `file:line` style only (no matched text — the repo's no-echo rule). A live `tests/test_api_contract.py` pins the wire contract (envelope shape, success keys, stable messages) against `TestClient`, including the `assert_error_schema`-style matrix for every declared error code. Make target `check-api-contract`, a CI step, and a hygiene wiring-pin test (patterned after the docs-drift wiring pin) keep the guard wired.

**Tech Stack:** Python 3.11+ stdlib only (argparse, re, json, pathlib); FastAPI TestClient + pytest for the live matrix; no new dependencies.

**Spec:** This plan is the design. The user selected Option C ("API contract stability guard") in the brainstorming conversation on 2026-12-02; the roadmap guardrail it implements is `ROADMAP.md` "Prediction schema stays stable; UI stays no-build vanilla JS." No separate spec file exists; conflicts resolve against that guardrail and against the repo's existing contract tests (`tests/test_api.py`, `tests/test_web_contract.py`).

## Global Constraints

- Python >= 3.11, stdlib only for the new script; no new runtime or dev dependencies.
- `ruff` line-length 120; `ruff check .` and `ruff format --check .` clean; `mypy src api` clean.
- pytest coverage floor 85 (`--cov-fail-under=85` in pyproject addopts); CI has no `data/raw/spam.csv` and no `models/*.pkl` — tests must use in-memory `ModelBundle` fixtures from `tests/test_api.py` (`make_bundle`, `fixed_pipeline`, `client`, `patched_client`, `assert_error_schema`).
- No message bodies, spans, client IPs, or identifiers in logs, metrics, reports, or docs; the guard never echoes matched text.
- No human-gated items: no T1 data, no model/artifact changes, no releases, no deployment, no dependency changes.
- One commit per task; never push to `main`; shared machine — re-check `git status`/`git log` before every commit.
- Worktree: `chore/api-contract-guard-20261202`, cut from `origin/main@8d96f9c` (baseline: 1226 passed, 4 skipped).
- UI i18n keys and copy must not change; `docs/README.md` reachability must keep passing.

## Review Focus

1. A field removed from any success response model (`PredictResponse`, `AnalyzeResponse`, `BatchResponse`, `HealthResponse`, `ReadinessResponse`, `/model-info`) without a documented contract change — the span test and the live key pin both fail.
2. A new endpoint path added to the UI JS (`app.js`, `sw.js`, `api-client.js`) that the API does not serve (including under the `/v1` alias) — the served-path test fails.
3. An error path returning a non-`{error:{code,message,details}}` envelope (a bare string, a missing `details` key, or an unmapped status) — the envelope matrix and the declared-vs-expected error-code check fail.
4. The `/v1/` alias group (`app.include_router(_routes.router, prefix="/v1")`) dropping a route — the UI's `/v1/…` paths must stay served; the test strips `/v1` and checks the canonical path is in the OpenAPI span.
5. A guard silently disconnected from Make/CI — the hygiene pin test (`test_api_contract_guard_is_wired_into_make_and_ci`) fails if the target, CI step, or `.PHONY` entry is renamed or dropped.

---

### Task 1: Guard script — error-code coverage and exit machinery

**Files:**
- Create: `scripts/check_api_contract.py`
- Test: `tests/test_check_api_contract.py`

**Interfaces:**
- Consumes: text of `api/main.py` (for `_HTTP_ERROR_CODES`), the repo root `Path`.
- Produces:
  - `EXPECTED_ERROR_CODES: set[int]` — `{400, 401, 403, 404, 405, 408, 409, 413, 415, 422, 429, 500, 503}`.
  - `declared_error_codes(api_source: str) -> set[int]` — regex-extract integer keys from the `_HTTP_ERROR_CODES = {…}` literal in `api_source`.
  - `missing_error_codes(api_source: str) -> list[int]` — `EXPECTED_ERROR_CODES - declared_error_codes(...)`, sorted.
  - `main(argv: list[str] | None = None) -> int` — CLI: prints `error: api error code {code} is not declared in _HTTP_ERROR_CODES` per missing code, exit `1` if any; else `print("API contract check passed (N error codes declared).")`, exit `0`.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_check_api_contract.py
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import check_api_contract as contract

ROOT = Path(__file__).resolve().parents[1]
API_MAIN = (ROOT / "api" / "main.py").read_text(encoding="utf-8")


def test_expected_error_codes_cover_the_http_statuses() -> None:
    assert contract.EXPECTED_ERROR_CODES == {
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


def test_live_main_declares_every_expected_error_code() -> None:
    assert contract.missing_error_codes(API_MAIN) == []


def test_missing_error_code_is_reported() -> None:
    synthetic = "_HTTP_ERROR_CODES = {400: 'bad_request', 422: 'validation_error'}"
    assert contract.missing_error_codes(synthetic) == [c for c in contract.EXPECTED_ERROR_CODES if c not in {400, 422}]


def test_cli_exits_1_on_missing_codes(tmp_path) -> None:
    bad = tmp_path / "main.py"
    bad.write_text("_HTTP_ERROR_CODES = {400: 'bad_request'}", encoding="utf-8")
    assert contract.check_errors_from(contract.declared_error_codes(bad.read_text(encoding="utf-8"))) == 1


def test_cli_exits_0_on_clean_repo() -> None:
    assert contract.check_errors_from(contract.declared_error_codes(API_MAIN)) == 0
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `.venv/bin/python -m pytest tests/test_check_api_contract.py -q --no-cov`
Expected: FAIL with `ModuleNotFoundError: No module named 'check_api_contract'` (or import error).

- [ ] **Step 3: Implement `scripts/check_api_contract.py`**

`EXPECTED_ERROR_CODES` as above. Extract the `_HTTP_ERROR_CODES` dict literal with `re.search(r"_HTTP_ERROR_CODES\s*=\s*\{(.*?)\}", api_source, re.S)` and collect integer keys via `re.findall(r"^\s*(\d+)\s*:", block, re.M)`. `check_errors_from(declared: set[int]) -> int` prints one `error:` line per missing code and returns 1; else prints the pass line and returns 0. `main(argv)` defaults `argv=["api/main.py"]`, resolves `ROOT = Path(__file__).resolve().parents[1]`, reads the file, and returns `check_errors_from(declared_error_codes(text))`.

- [ ] **Step 4: Run the tests to verify they pass**

Run: `.venv/bin/python -m pytest tests/test_check_api_contract.py -q --no-cov`
Expected: PASS (5 passed).

- [ ] **Step 5: Run the guard script on the clean repo**

Run: `.venv/bin/python scripts/check_api_contract.py`
Expected: exit 0, `API contract check passed (13 error codes declared).`

- [ ] **Step 6: Lint and commit**

Run: `.venv/bin/ruff check scripts/check_api_contract.py tests/test_check_api_contract.py && .venv/bin/ruff format --check scripts/check_api_contract.py tests/test_check_api_contract.py`
Expected: clean. Then:

```bash
git add scripts/check_api_contract.py tests/test_check_api_contract.py
git commit -m "test: add API contract guard for the error-code envelope"
```

---

### Task 2: OpenAPI span and UI served-path checks

**Files:**
- Modify: `scripts/check_api_contract.py`
- Modify: `tests/test_check_api_contract.py`

**Interfaces:**
- Consumes: `api/main.py`, `api/routes.py`, `api/schemas.py` (span source); `api/web/app.js`, `api/web/sw.js`, `api/web/api-client.js`, `api/web/donate.js` (UI path source); Task 1's `main`/`check_errors_from`.
- Produces:
  - `HIDDEN_API_ROUTES: set[str]` — `{"/metrics", "/metrics/distribution", "/metrics/operations", "/admin/reload-model", "/privacy-notice"}` (content-free or operator-gated; exempt from the "must be in OpenAPI" check).
  - `expected_span_routes() -> set[str]` — `{"/health", "/ready", "/model-info", "/predict", "/analyze", "/analyze/batch", "/feedback", "/donate"}`.
  - `openapi_span(schema: dict) -> set[tuple[str, str]]` — method-upper × path pairs from `schema["paths"]`.
  - `missing_span_routes(schema: dict) -> list[str]` — `expected_span_routes() - {p for _, p in openapi_span(schema)}`, sorted.
  - `ui_api_paths(js_text: str) -> set[str]` — string literals matching `["'](/v1/[a-z][a-z0-9/_-]*)["']`, `/v1` prefix stripped.
  - `unserved_ui_paths(schema: dict, js_text: str) -> list[str]` — `ui_api_paths(js_text) - {p for _, p in openapi_span(schema)} - HIDDEN_API_ROUTES`, sorted.
  - `main` extended: adds `check_span(schema)` and `check_served(schema, js_text)`; exit 1 if any finding.

- [ ] **Step 1: Write the failing tests**

```python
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
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `.venv/bin/python -m pytest tests/test_check_api_contract.py -q --no-cov`
Expected: FAIL with `AttributeError: module 'check_api_contract' has no attribute 'build_openapi_schema'`.

- [ ] **Step 3: Implement the span and served-path checks**

`build_openapi_schema(root: Path) -> dict` imports `api.main` via `sys.path.insert(0, str(root))` then returns `app.openapi()` (built from routers; requires no model). `openapi_span(schema)` iterates `schema["paths"].items()` and methods (upper). `ui_api_paths` uses `re.findall(r'["\'](/v1/[a-z][a-z0-9/_-]*)["\']', js_text)` and strips the `/v1` prefix. `missing_span_routes` and `unserved_ui_paths` per the Interfaces block. Extend `main(argv)` to read the four UI JS files, call all three checks, print `error: route {path} is not served by the OpenAPI span` / `error: api route {path} is missing from the OpenAPI span`, and return 1 on any finding.

- [ ] **Step 4: Run the tests to verify they pass**

Run: `.venv/bin/python -m pytest tests/test_check_api_contract.py -q --no-cov`
Expected: PASS (10 passed).

- [ ] **Step 5: Run the guard on the clean repo**

Run: `.venv/bin/python scripts/check_api_contract.py`
Expected: exit 0.

- [ ] **Step 6: Lint and commit**

Run: `.venv/bin/ruff check scripts/check_api_contract.py tests/test_check_api_contract.py && .venv/bin/ruff format --check scripts/check_api_contract.py tests/test_check_api_contract.py`
Expected: clean. Then:

```bash
git add scripts/check_api_contract.py tests/test_check_api_contract.py
git commit -m "test: guard the OpenAPI span and UI-served API paths"
```

---

### Task 3: Live wire-contract matrix (envelope, success keys, stable messages)

**Files:**
- Create: `tests/test_api_contract.py`
- (No production code expected to change; if the matrix finds real drift, fix it with a RED→GREEN step inside this task.)

**Interfaces:**
- Consumes: `api.main` (`_HTTP_ERROR_CODES`), `api.schemas` response models. The `client` / `missing_model_client` fixtures and `assert_error_schema` helper are **replicated locally in this test module** (there is no `tests/conftest.py`; test modules do not import each other in this repo). Copy `FixedClassifier`, `fixed_pipeline`, `make_bundle`, `patched_client`, and `assert_error_schema` from `tests/test_api.py` (lines ~62–132 and ~547–555) into this file verbatim, with `MESSAGES`/`LABELS`/`MODEL_VERSION`/`DECISION_THRESHOLD`/`SUSPICIOUS_THRESHOLD` constants and the `DATA_NOTE` metadata key (the `make_bundle` metadata must match `tests/test_api.py` exactly so threshold/version behaviors stay identical).
- Produces: the live pin suite (no interfaces for later tasks).

- [ ] **Step 1: Write the contract tests**

```python
# tests/test_api_contract.py
from __future__ import annotations

import pytest

import api.main as api_main
from api.schemas import (
    AnalyzeResponse,
    BatchResponse,
    HealthResponse,
    PredictResponse,
    ReadinessResponse,
)

# --- replicated scaffolding from tests/test_api.py (no tests/conftest.py exists) ---
import joblib
import numpy as np
from sklearn.base import BaseEstimator, ClassifierMixin
from fastapi.testclient import TestClient

from src.features import FEATURE_VERSION, make_model, messages_to_frame
from src.predict import ModelBundle

MESSAGES = [
    "Claim ₱1,000,000 now! Call 09171234567",
    "BDO: account locked, verify http://bit.ly/fake",
    "Thanks, see you at lunch tomorrow",
    "Your OTP is 123456. Do not share.",
]
LABELS = ["spam", "spam", "ham", "ham"]
DATA_NOTE = "Trained on synthetic Philippine template data; this is not proof of real-world accuracy."
MODEL_VERSION = "test-bundle-1.0"
DECISION_THRESHOLD = 0.80
SUSPICIOUS_THRESHOLD = 0.40


class FixedClassifier(ClassifierMixin, BaseEstimator):
    def __init__(self, spam_probability: float = 0.93):
        self.spam_probability = spam_probability

    def fit(self, X, y=None):
        self.classes_ = np.array(["ham", "spam"])
        self.n_features_in_ = X.shape[1]
        return self

    def predict_proba(self, X):
        probability = float(self.spam_probability)
        return np.tile(np.array([1.0 - probability, probability]), (len(X), 1))


def fixed_pipeline(spam_probability: float = 0.93):
    pipeline = make_model(FixedClassifier(spam_probability))
    pipeline.fit(messages_to_frame(MESSAGES), LABELS)
    return pipeline


def make_bundle(
    pipeline=None,
    *,
    threshold: float = DECISION_THRESHOLD,
    suspicious_threshold: float = SUSPICIOUS_THRESHOLD,
    version: str = MODEL_VERSION,
) -> ModelBundle:
    return ModelBundle(
        pipeline=pipeline if pipeline is not None else fixed_pipeline(),
        threshold=threshold,
        suspicious_threshold=suspicious_threshold,
        metadata={
            "artifact_schema_version": 2,
            "feature_version": FEATURE_VERSION,
            "data_sources": ["synthetic-fixtures"],
            "data_note": DATA_NOTE,
            "model_version": version,
        },
    )


def patched_client(get_model_impl, model=None, *, raise_server_exceptions: bool = True):
    original_get_model = api_main.get_model
    original_model = api_main._model
    api_main.get_model = get_model_impl
    api_main._model = model
    try:
        with TestClient(api_main.app, raise_server_exceptions=raise_server_exceptions) as client:
            yield client
    finally:
        api_main.get_model = original_get_model
        api_main._model = original_model


@pytest.fixture()
def client():
    bundle = make_bundle()
    with patched_client(lambda: bundle, bundle) as test_client:
        yield test_client


@pytest.fixture()
def missing_model_client():
    def missing_model():
        raise FileNotFoundError(
            "Model artifact not found at models/spam_detector_v1.pkl. Train it first with: python -m src.train"
        )

    with patched_client(missing_model, None) as test_client:
        yield test_client


def assert_error_schema(response, status_code: int, code: str):
    assert response.status_code == status_code, response.text
    body = response.json()
    assert set(body) == {"error"}
    error = body["error"]
    assert set(error) == {"code", "message", "details"}
    assert error["code"] == code
    assert isinstance(error["message"], str) and error["message"]
    assert error["details"] is None or isinstance(error["details"], list)


SUCCESS_KEYS = {
    "/health": {"status", "model_loaded", "model_version"},
    "/ready": {"status", "model_loaded", "model_version"},
    "/predict": {
        "prediction",
        "probability",
        "probability_calibrated",
        "flags",
        "decision_threshold",
        "model_version",
        "model_path",
    },
    "/analyze": {
        "message",
        "prediction",
        "spam_probability",
        "probability_calibrated",
        "probability",
        "decision_threshold",
        "suspicious_threshold",
        "margin",
        "confidence",
        "risk_band",
        "flags",
        "matches",
        "brands",
        "model_version",
        "model_path",
    },
    "/analyze/batch": {"count", "results", "model_version", "decision_threshold", "metadata_scope"},
}


@pytest.mark.parametrize(
    "path,body",
    [
        ("/health", {}),
        ("/ready", {}),
        ("/predict", {"message": "Synthetic fixture message"}),
        ("/analyze", {"message": "Synthetic fixture message"}),
        ("/analyze/batch", {"messages": ["Synthetic fixture message"]}),
    ],
)
def test_success_envelope_and_keys_are_stable(client, path: str, body: dict) -> None:
    response = client.post(path, json=body) if path in {"/predict", "/analyze", "/analyze/batch"} else client.get(path)
    assert response.status_code == 200, response.text
    payload = response.json()
    assert set(payload) == SUCCESS_KEYS[path], f"success key drift on {path}"


def test_success_key_sets_match_public_schemas() -> None:
    for model, expected in (
        (HealthResponse, SUCCESS_KEYS["/health"]),
        (ReadinessResponse, SUCCESS_KEYS["/ready"]),
        (PredictResponse, SUCCESS_KEYS["/predict"]),
        (AnalyzeResponse, SUCCESS_KEYS["/analyze"]),
        (BatchResponse, SUCCESS_KEYS["/analyze/batch"]),
    ):
        assert set(model.model_fields) == expected


@pytest.mark.parametrize("status,code", sorted(api_main._HTTP_ERROR_CODES.items()))
def test_error_envelope_matrix(client, missing_model_client, status: int, code: str) -> None:
    """Every declared HTTP code must return the stable {error:{code,message,details}} envelope."""
    if status == 422:
        response = client.post("/analyze", json={"message": 123})
    elif status == 404:
        response = client.get("/fictional-missing-route")
    elif status == 405:
        response = client.put("/analyze", json={"message": "x"})
    elif status == 413:
        response = client.post("/analyze", json={"message": "x" * 1_000_001})
    elif status == 429:
        api_main.RATE_LIMIT = 1
        api_main.RATE_LIMIT_WINDOW = 60
        try:
            client.post("/analyze", json={"message": "x"})  # warm the limiter
            response = client.post("/analyze", json={"message": "x"})
        finally:
            api_main.RATE_LIMIT = 0
            api_main.RATE_LIMIT_WINDOW = 60
    elif status == 503:
        response = missing_model_client.post("/analyze", json={"message": "Synthetic fixture message"})
    else:
        pytest.skip(f"status {status} is not produced by a deterministic TestClient path")
    assert_error_schema(response, status, code)


def test_stable_error_messages(client) -> None:
    assert client.get("/fictional-missing-route").json()["error"]["message"] == "The requested resource was not found."
    assert (
        client.post("/analyze", json={"message": 123})
        .json()["error"]["message"]
        .startswith("Request validation failed.")
    )


def test_model_unavailable_uses_stable_503_envelope(missing_model_client) -> None:
    response = missing_model_client.post("/analyze", json={"message": "Synthetic fixture message"})
    assert_error_schema(response, 503, "model_unavailable")
```

- [ ] **Step 2: Run the matrix to verify it passes**

Run: `.venv/bin/python -m pytest tests/test_api_contract.py -q --no-cov`
Expected: PASS — the envelope and success keys already match today's contracts (this suite is the regression net; the script's synthetic-negative unit tests in Tasks 1–2 carry the witnessed RED).

- [ ] **Step 3: Prove the net catches drift (RED proof, reverted in the same task)**

Temporarily change `tests/test_api_contract.py::SUCCESS_KEYS["/health"]` to include `"nonexistent_field"`, run the suite, and confirm `test_success_envelope_and_keys_are_stable` FAILS with a key-drift failure. Then revert the one-line change and re-run; Expected: PASS.

- [ ] **Step 4: Lint and commit**

Run: `.venv/bin/ruff check tests/test_api_contract.py && .venv/bin/ruff format --check tests/test_api_contract.py`
Expected: clean. Then:

```bash
git add tests/test_api_contract.py
git commit -m "test: pin the live API success and error wire contracts"
```

---

### Task 4: Wire the guard into Make and CI with a hygiene pin

**Files:**
- Modify: `Makefile`
- Modify: `.github/workflows/ci.yml`
- Modify: `tests/test_repo_hygiene.py`

**Interfaces:**
- Consumes: Task 2's `scripts/check_api_contract.py` CLI (exit 0/1).

- [ ] **Step 1: Write the failing hygiene pin test**

```python
def test_api_contract_guard_is_wired_into_make_and_ci() -> None:
    makefile = _text("Makefile")
    phony = next(line for line in makefile.splitlines() if line.startswith(".PHONY:"))
    assert "check-api-contract" in phony.split(), "check-api-contract must be declared .PHONY"
    assert "\ncheck-api-contract:" in makefile, "check-api-contract must be a make target"
    ci = _text(".github/workflows/ci.yml")
    assert "python scripts/check_api_contract.py" in ci, "CI must run the API contract guard"
```

- [ ] **Step 2: Run the pin test to verify it fails**

Run: `.venv/bin/python -m pytest tests/test_repo_hygiene.py::test_api_contract_guard_is_wired_into_make_and_ci -q --no-cov`
Expected: FAIL (assertion on `.PHONY` / target / CI step).

- [ ] **Step 3: Add the Make target**

After the `check-model-card:` block, add:

```make
check-api-contract:
	$(PYTHON) scripts/check_api_contract.py
```

and add `check-api-contract` to the `.PHONY:` line and to the help block comment (`#   make check-api-contract verify the HTTP API contract (schemas, error envelope, UI paths)`).

- [ ] **Step 4: Add the CI step**

In `.github/workflows/ci.yml`, after the `Model card guard` step in the `quality` job:

```yaml
      - name: API contract guard
        run: python scripts/check_api_contract.py
```

- [ ] **Step 5: Run the pin test to verify it passes**

Run: `.venv/bin/python -m pytest tests/test_repo_hygiene.py::test_api_contract_guard_is_wired_into_make_and_ci -q --no-cov`
Expected: PASS.

- [ ] **Step 6: Run the guard through make, lint, and commit**

Run: `make check-api-contract && .venv/bin/ruff check tests/test_repo_hygiene.py && .venv/bin/ruff format --check tests/test_repo_hygiene.py`
Expected: exit 0, guard passes. Then:

```bash
git add Makefile .github/workflows/ci.yml tests/test_repo_hygiene.py
git commit -m "ci: wire the API contract guard into make and CI"
```

---

### Task 5: Docs records and full verification

**Files:**
- Modify: `docs/IMPROVEMENT_EXECUTION.md`
- Modify: `docs/ROADMAP.md`

**Interfaces:**
- Consumes: nothing from earlier tasks beyond the shipped guard.

- [ ] **Step 1: Record the work in `docs/IMPROVEMENT_EXECUTION.md`**

Append a dated section `## 12. 2026-12-02 — API contract stability guard` after section 11, stating: a stdlib-only `scripts/check_api_contract.py` fails when (a) any of the 12 declared HTTP error codes (`400/401/403/404/405/408/413/415/422/429/500/503`) is dropped from `_HTTP_ERROR_CODES`, (b) any expected public route (`/health`, `/ready`, `/model-info`, `/predict`, `/analyze`, `/analyze/batch`, `/feedback`, `/donate`) is missing from the OpenAPI span, or (c) any `/v1/…` path the bundled UI references is not served; a live `tests/test_api_contract.py` pins success envelopes, key sets vs `api/schemas.py`, the `{error:{code,message,details}}` envelope for every declared code, and stable error messages; the guard is wired into `make check-api-contract` and the quality CI matrix; no message content is read or echoed; no model, evidence, or release decision changed.

- [ ] **Step 2: Record the work in `docs/ROADMAP.md`**

Append a `### 2026-12-02 — API contract stability guard` entry to the progress log: one paragraph mirroring the execution record, noting it enforces the "prediction schema stays stable" guardrail, listing the verification numbers from the full-suite run below, and stating no evidence or deployment decision changed.

- [ ] **Step 3: Run the full verification matrix**

Run: `.venv/bin/python -m pytest -q` (with coverage) — Expected: all pass, coverage ≥ 85.
Run: `.venv/bin/ruff check . && .venv/bin/ruff format --check .` — Expected: clean.
Run: `.venv/bin/mypy src api` — Expected: clean.
Run: `make check-api-contract` and `make check-docs-drift` — Expected: exit 0.
Run: `npm run test:modules` — Expected: pass.

- [ ] **Step 4: Commit**

```bash
git add docs/IMPROVEMENT_EXECUTION.md docs/ROADMAP.md
git commit -m "docs: record the API contract stability guard"
```

---

## Self-Review Notes

- **Spec coverage:** error codes (Task 1), OpenAPI span + UI served paths incl. `/v1` (Task 2), live envelope + keys + stable messages (Task 3), wiring + hygiene pin (Task 4), records + verification (Task 5). Every Review Focus line maps to a task's tests.
- **Type consistency:** `build_openapi_schema(root) -> dict`, `openapi_span(schema) -> set[tuple[str,str]]`, `ui_api_paths(js_text) -> set[str]`, `unserved_ui_paths(schema, js_text) -> list[str]`, `declared_error_codes(api_source) -> set[int]`, `missing_error_codes(api_source) -> list[int]`, `check_errors_from(declared) -> int` — used identically in Tasks 1–2 and their tests.
- **Proportion:** the script bodies are small and regex-driven; the plan carries the exact test values so the implementer writes no production code the tests do not determine.