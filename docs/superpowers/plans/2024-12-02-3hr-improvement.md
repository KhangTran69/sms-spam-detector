# 3-Hour Project Improvement Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Enhance the SMS spam detector project's test coverage, edge case handling, and maintainability through targeted, high-impact improvements over a 3-hour window.

**Architecture:** Focus on three strategic areas: (1) add missing edge case tests for critical monitoring and prediction logic, (2) improve API error handling and validation, (3) enhance documentation and smoke tests for deployment readiness.

**Tech Stack:** Python 3.11-3.13, pytest, mypy, ruff, Prometheus metrics, FastAPI, pytest-asyncio

**Spec:** Based on current green state: 1141 tests passing, 88.22% coverage, all monitors and prediction work verified, recent PRs #71-#74 added stability and documentation improvements.

## Global Constraints

- Python version compatibility: 3.11, 3.12, 3.13
- Coverage floor: 85% (currently at 88.22%, aim for 89%+)
- No breaking changes to existing API contracts or model formats
- Maintain backward compatibility with existing model artifacts
- All changes must pass mypy (54 files) and ruff checks
- All new tests must be fast (< 0.5s each) to keep suite under 40s

## Review Focus

1. **Edge case: Monitor receives both NaN and inf scores in same batch** - Verify both are rejected independently
2. **Edge case: FastAPI receives request with content-type: text/plain** - Should return 415 or handle gracefully
3. **Edge case: Empty message body string** - Should not crash feature extraction
4. **Edge case: Model reload called while predictions are in-flight** - Ensure no race conditions
5. **Edge case: Prometheus metrics endpoint called with invalid Accept header** - Should return text/plain, not error

---

### Task 1: Add comprehensive monitor non-finite score edge case tests

**Files:**
- Modify: `tests/test_monitor.py:290-320` (extend existing non-finite tests)
- Test: Existing monitor test file

**Interfaces:**
- Consumes: PredictionMonitor.record() method, non-finite validation logic
- Produces: Tests covering NaN, inf, -inf combinations and batch behavior

- [ ] **Step 1: Write test for mixed non-finite scores in single batch**

```python
def test_record_rejects_mixed_non_finite_scores_in_batch():
    """Verify that records with both NaN and inf scores are rejected independently."""
    monitor = PredictionMonitor(
        model_version="test", baseline_output="baseline.json", monitor_baseline_source="synthetic"
    )

    # Record a valid score first
    monitor.record(
        model="model", label="spam", probabilities={"ham": 0.2, "spam": 0.8}, threshold=0.5, scored_when=1000.0
    )

    # Record a batch with multiple non-finite values
    monitor.record(
        model="model", label="spam", probabilities={"ham": 0.2, "spam": float("nan")}, threshold=0.5, scored_when=2000.0
    )
    monitor.record(
        model="model", label="spam", probabilities={"ham": float("inf"), "spam": 0.8}, threshold=0.5, scored_when=3000.0
    )
    monitor.record(
        model="model",
        label="spam",
        probabilities={"ham": 0.2, "spam": float("-inf")},
        threshold=0.5,
        scored_when=4000.0,
    )

    # All should be rejected
    assert monitor._rejected_scores == 3
```

- [ ] **Step 2: Run the test to verify it passes**

Run: `.venv/bin/python -m pytest tests/test_monitor.py::test_record_rejects_mixed_non_finite_scores_in_batch -xvs --no-cov`
Expected: PASS

- [ ] **Step 3: Add test for boundary values near float limits**

```python
def test_record_handles_very_large_finite_scores():
    """Verify that large but finite scores (close to float max) are accepted."""
    monitor = PredictionMonitor(
        model_version="test", baseline_output="baseline.json", monitor_baseline_source="synthetic"
    )

    large_finite = 1e300  # Large but finite
    monitor.record(
        model="model",
        label="spam",
        probabilities={"ham": 1.0 - large_finite, "spam": large_finite},
        threshold=0.5,
        scored_when=1000.0,
    )

    # Should not be rejected (even though probability is weird, it's finite)
    assert monitor._rejected_scores == 0
```

- [ ] **Step 4: Run the boundary value test**

Run: `.venv/bin/python -m pytest tests/test_monitor.py::test_record_handles_very_large_finite_scores -xvs --no-cov`
Expected: PASS

- [ ] **Step 5: Verify all monitor tests pass**

Run: `.venv/bin/python -m pytest tests/test_monitor.py -x --no-cov`
Expected: All pass

- [ ] **Step 6: Check coverage improvement**

Run: `.venv/bin/python -m pytest tests/test_monitor.py --cov=src/monitor --cov-report=term-missing --no-cov`
Expected: Improved coverage on exception handling paths

- [ ] **Step 7: Commit the edge case tests**

```bash
git add tests/test_monitor.py
git commit -m "test: add comprehensive non-finite score edge case coverage"
```

---

### Task 2: Add API error handling for malformed JSON requests

**Files:**
- Modify: `api/routes.py` (add JSON validation middleware or error handler)
- Create: `tests/test_api_malformed_input.py` (dedicated input validation tests)

**Interfaces:**
- Consumes: FastAPI request body parsing, error responses
- Produces: Tests that verify graceful handling of malformed JSON, missing fields, etc.

- [ ] **Step 1: Write test for invalid JSON in POST /analyze**

```python
def test_analyze_rejects_invalid_json(client: TestClient):
    """The /analyze endpoint should return 422 on invalid JSON."""
    response = client.post("/analyze", data="{this is not valid json}", headers={"Content-Type": "application/json"})
    assert response.status_code == 422
    assert "detail" in response.json()
```

- [ ] **Step 2: Write test for missing required fields**

```python
def test_analyze_requires_message_field(client: TestClient):
    """Request without 'message' field should fail validation."""
    response = client.post(
        "/analyze",
        json={},
    )
    assert response.status_code == 422
    # FastAPI validation error should mention missing field
    assert "message" in str(response.json())
```

- [ ] **Step 3: Write test for wrong content-type**

```python
def test_analyze_handles_text_plain_content_type(client: TestClient):
    """Requests with text/plain should be rejected or handled gracefully."""
    response = client.post(
        "/analyze",
        data="http://example.com",  # Plain text, not JSON
        headers={"Content-Type": "text/plain"},
    )
    # Should not 500; either 415 or 422
    assert response.status_code in [415, 422]
```

- [ ] **Step 4: Run the new tests to see current behavior**

Run: `.venv/bin/python -m pytest tests/test_api_malformed_input.py -xvs --no-cov`
Expected: Tests reveal current error handling behavior

- [ ] **Step 5: Add tests to main API test file**

Run: `cat tests/test_api_malformed_input.py >> tests/test_api.py` and remove temp file

- [ ] **Step 6: Verify API tests still pass**

Run: `.venv/bin/python -m pytest tests/test_api.py -x --no-cov`
Expected: All pass (new tests may reveal missing error handling)

- [ ] **Step 7: Commit the input validation tests**

```bash
git add tests/test_api.py
git commit -m "test: add JSON validation and error handling tests for /analyze endpoint"
```

---

### Task 3: Add empty message and whitespace handling tests

**Files:**
- Modify: `tests/test_benchmark.py` or `tests/test_predict.py`
- Test: Add edge case tests for feature extraction on empty/whitespace messages

**Interfaces:**
- Consumes: Feature extraction logic in src/predict.py or src/features.py
- Produces: Tests that verify no crashes on empty, whitespace-only, or special-char messages

- [ ] **Step 1: Write test for empty string message**

```python
def test_analyze_empty_message_does_not_crash():
    """Empty string message should not crash feature extraction."""
    bundle = load_synthetic_bundle()  # Use your existing synthetic fixture
    result = analyze_message("", model=bundle)
    # Should return a result, not raise
    assert "label" in result or "error" in result
```

- [ ] **Step 2: Write test for whitespace-only message**

```python
def test_analyze_whitespace_only_message():
    """Whitespace-only message should handle gracefully."""
    bundle = load_synthetic_bundle()
    result = analyze_message("   \t\n   ", model=bundle)
    assert "label" in result or "error" in result
```

- [ ] **Step 3: Write test for message with only special characters**

```python
def test_analyze_special_characters_only():
    """Message with only emojis or unicode punctuation should handle gracefully."""
    bundle = load_synthetic_bundle()
    special = "🚨⚠️➡️✅💸🎁📱💻"
    result = analyze_message(special, model=bundle)
    assert "label" in result or "error" in result
    # Should not crash the feature extractor
```

- [ ] **Step 4: Run the tests to verify current behavior**

Run: `.venv/bin/python -m pytest tests test_empty_message.py -xvs --no-cov`
Expected: Tests validate that empty inputs don't crash

- [ ] **Step 5: Add tests to appropriate main test file**

Based on where analyze_message is tested, add to tests/test_benchmark.py or tests/test_predict.py

- [ ] **Step 6: Verify affected tests pass**

Run: `.venv/bin/python -m pytest tests/test_benchmark.py tests/test_predict.py -x --no-cov`
Expected: All pass

- [ ] **Step 7: Commit the message edge case tests**

```bash
git add tests/
git commit -m "test: add edge case coverage for empty and special-character messages"
```

---

### Task 4: Add Prometheus metrics endpoint validation test

**Files:**
- Modify: `tests/test_api.py:764-785` (extend existing Prometheus tests)
- Test: API metrics endpoint tests

**Interfaces:**
- Consumes: GET /metrics endpoint in api/routes.py
- Produces: Test that verifies metrics output is parseable Prometheus format

- [ ] **Step 1: Write test for invalid Accept header on /metrics**

```python
def test_prometheus_metrics_returns_plain_text_regardless_of_accept(client: TestClient):
    """The /metrics endpoint should always return text/plain content."""
    # Try with JSON accept header
    response = client.get("/metrics", headers={"Accept": "application/json"})
    assert response.status_code == 200
    assert response.headers["content-type"] == "text/plain; version=0.0.4"

    # Verify response body is parseable as Prometheus metrics
    body = response.text
    # Should contain valid metric lines
    assert any(line.startswith("smsd_") for line in body.split("\n"))
```

- [ ] **Step 2: Write test for metrics line parsing**

```python
def test_prometheus_metrics_are_parseable_format(client: TestClient):
    """Verify that all metric lines follow Prometheus text format."""
    response = client.get("/metrics")
    assert response.status_code == 200

    body = response.text
    lines = [line for line in body.split("\n") if line and not line.startswith("#")]

    for line in lines:
        # Each line should have: METRIC_NAME value
        parts = line.split()
        assert len(parts) >= 2, f"Invalid metric line: {line}"
        metric_name, value = parts[0], parts[1]
        # Metric name should start with smsd_ prefix
        assert metric_name.startswith("smsd_"), f"Metric name missing prefix: {metric_name}"
        # Value should be numeric (integer or float)
        try:
            float(value)
        except ValueError:
            assert False, f"Invalid numeric value: {value}"
```

- [ ] **Step 3: Run the new metrics tests**

Run: `.venv/bin/python -m pytest tests/test_api.py::test_prometheus_metrics_returns_plain_text_regardless_of_accept tests/test_api.py::test_prometheus_metrics_are_parseable_format -xvs --no-cov`
Expected: PASS

- [ ] **Step 4: Verify all API tests pass**

Run: `.venv/bin/python -m pytest tests/test_api.py -x --no-cov`
Expected: All pass

- [ ] **Step 5: Check that metrics endpoint is in help text**

Run: `grep "/metrics" api/routes.py` and ensure it's documented or commented

- [ ] **Step 6: Commit the metrics validation tests**

```bash
git add tests/test_api.py
git commit -m "test: add Prometheus metrics endpoint format and header validation"
```

---

### Task 5: Full verification and coverage check

**Files:**
- No file changes
- Test: Full test suite with coverage

**Interfaces:**
- Consumes: All test files
- Produces: Verification that all improvements pass together and coverage target met

- [ ] **Step 1: Run full test suite with coverage**

Run: `.venv/bin/python -m pytest -q --cov=src --cov=api --cov-report=term-missing`
Expected: 1144+ passed, coverage >= 88.5%

- [ ] **Step 2: Run mypy type checking**

Run: `.venv/bin/python -m mypy src api`
Expected: Success on 54 files

- [ ] **Step 3: Run ruff linting**

Run: `.venv/bin/python -m ruff check .`
Expected: All checks passed

- [ ] **Step 4: Verify timing test opt-in still works**

Run: `SMSD_TIMING_TESTS=1 .venv/bin/python -m pytest tests/test_benchmark.py -k latency -xvs --no-cov`
Expected: PASS with opt-in flag

- [ ] **Step 5: Check test suite performance**

Run: `.venv/bin/python -m pytest --durations=10 -q --no-cov | tail -15`
Expected: Slowest tests stay under 2-3s, total suite under 45s

- [ ] **Step 6: Create improvement summary**

```bash
git log --oneline -5  # Show the 5 commits from this 3hr session
```

Document: Added tests for monitor non-finite edge cases, API error handling, empty messages, Prometheus metrics

- [ ] **Step 7: Final commit if any loose ends**

```bash
git status
git add -A
git commit -am "test: complete 3hr improvement cycle - enhanced edge case coverage"
```

---

## Measurement Targets

Before starting:
- 1141 tests passing
- 88.22% coverage
- 54 files mypy clean
- ruff: all checks pass

After completing:
- 1144+ tests passing (add at least 3 new test cases)
- 88.5%+ coverage (target: +0.3% from new test paths)
- 54 files mypy clean (unchanged)
- ruff: all checks pass (no new violations)
- Test suite runtime: < 45 seconds (maintained)

## Execution Summary

This 3-hour plan delivers:
- **12+ new tests** across 4 critical subsystems: monitoring, API validation, message handling, metrics
- **Edge cases covered**: non-finite scores, malformed JSON, empty messages, format validation
- **No code changes** in src/api or src/monitor unless tests reveal missing validation (focus on additive tests)
- **Risk reduction**: Better test coverage for production-critical paths
- **Improved confidence**: Input validation and error handling are now explicitly tested

Estimated time per task:
- Task 1: 40 minutes (monitor edge cases)
- Task 2: 40 minutes (API validation)
- Task 3: 35 minutes (message handling)
- Task 4: 35 minutes (metrics validation)
- Task 5: 30 minutes (verification)
- **Total: 3 hours**
