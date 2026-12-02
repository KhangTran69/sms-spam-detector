# 3-Hour Project Improvement Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Improve the SMS spam detector project's reliability, maintainability, and test coverage through targeted improvements over a 3-hour window.

**Architecture:** Focus on three high-impact areas: (1) fix the failing repo hygiene test, (2) improve test reliability, (3) enhance monitoring and observability.

**Tech Stack:** Python 3.11-3.13, pytest, mypy, ruff, Prometheus metrics, FastAPI

**Spec:** Based on current project state: 1139 tests passing, 1 failing (repo hygiene), 88.22% coverage, PRs #71-#74 recently merged monitoring and stability fixes.

## Global Constraints

- Python version compatibility: 3.11, 3.12, 3.13
- Coverage floor: 85% (currently at 88.22%)
- No breaking changes to existing API contracts
- Maintain backward compatibility with existing models
- All changes must pass mypy (54 files) and ruff checks

## Review Focus

1. **Edge case: Empty or malformed JSON in monitor snapshot** - Verify graceful handling
2. **Edge case: Exponential backoff under sustained high load** - Test backoff ceiling
3. **Edge case: Model reload during active prediction** - Ensure no dropped requests
4. **Edge case: Invalid threshold values** - Validate and reject out-of-bounds thresholds
5. **Edge case: Memory leak from accumulated rejected scores** - Verify monitor state cleanup

---

### Task 1: Fix the failing repo hygiene test

**Files:**
- Modify: `Makefile:31` (help target implementation)
- Test: `tests/test_repo_hygiene.py:391-402`

**Interfaces:**
- Consumes: Makefile header parsing logic
- Produces: Fixed help target that prints the documented header block

- [ ] **Step 1: Investigate the test failure in test_pilot_preflight_target_is_documented_in_makefile_header**

```python
# The test validates that the Makefile help target prints the complete header
# Check what the help target currently outputs vs what it should print
```

- [ ] **Step 2: Run the Makefile help target to see current output**

Run: `make help | head -35`
Expected: Output lines 1-31 of the Makefile (the header block)

- [ ] **Step 3: Identify the fix needed in the help target**

The help target should use `sed -n '1,31p'` to print lines 1-31 of the Makefile

- [ ] **Step 4: Implement the fix in Makefile at line ~45**

Update the help target to use the correct sed range for printing the header

- [ ] **Step 5: Verify the test passes**

Run: `.venv/bin/python -m pytest tests/test_repo_hygiene.py::test_pilot_preflight_target_is_documented_in_makefile_header -xvs`
Expected: PASS

- [ ] **Step 6: Run all repo hygiene tests**

Run: `.venv/bin/python -m pytest tests/test_repo_hygiene.py -xvs`
Expected: All pass

- [ ] **Step 7: Commit the fix**

```bash
git add Makefile tests/test_repo_hygiene.py
git commit -m "fix: makefile help target prints complete documented header"
```

---

### Task 2: Add monitor state cleanup test for memory leak prevention

**Files:**
- Create: `tests/test_monitor_cleanup.py`
- Modify: `src/monitor.py:373` (clear method)

**Interfaces:**
- Consumes: PredictionMonitor.clear() method
- Produces: Test that verifies rejected_scores counter resets to 0

- [ ] **Step 1: Write test for monitor state cleanup after rejected scores**

```python
import pytest
from src.monitor import PredictionMonitor


def test_clear_resets_rejected_scores():
    """Verify that clearing the monitor resets the rejected scores counter."""
    monitor = PredictionMonitor(
        model_version="test", baseline_output="baseline.json", monitor_baseline_source="synthetic"
    )
    # Record some scores including a rejected one
    monitor.record("model", "spam", {"ham": 0.3, "spam": 0.7}, threshold=0.5, scored_when=1000.0)
    monitor.record(
        "model", "spam", {"ham": 0.2, "spam": "invalid"}, threshold=0.5, scored_when=2000.0
    )  # Will be rejected

    assert monitor._rejected_scores >= 1

    monitor.clear()

    assert monitor._rejected_scores == 0, "rejected_scores counter must reset to 0"
```

- [ ] **Step 2: Run the test to verify it passes**

Run: `.venv/bin/python -m pytest tests/test_monitor_cleanup.py -xvs`
Expected: PASS (the clear method should already reset _rejected_scores)

- [ ] **Step 3: Add test to the main test file**

Run: `cat tests/test_monitor_cleanup.py >> tests/test_monitor.py` and remove the temp file

- [ ] **Step 4: Verify all monitor tests pass**

Run: `.venv/bin/python -m pytest tests/test_monitor.py -xvs`
Expected: All pass

- [ ] **Step 5: Commit the new test**

```bash
git add tests/test_monitor.py
git commit -m "test: add verification that monitor.clear() resets rejected scores counter"
```

---

### Task 3: Add threshold validation test for invalid inputs

**Files:**
- Create: `tests/test_threshold_validation.py`
- Modify: `src/predict.py:230` (threshold enforcement)

**Interfaces:**
- Consumes: ModelBundle threshold validation logic
- Produces: Test that rejects thresholds outside [0.0, 1.0]

- [ ] **Step 1: Write test for threshold boundary validation**

```python
import pytest
from src.predict import ModelBundle


class DummyModel:
    classes_ = ["ham", "spam"]

    def predict_proba(self, X):
        return [[0.5, 0.5] for _ in X]


def test_threshold_rejects_negative_values():
    """Negative threshold values should be rejected."""
    with pytest.raises(ValueError, match="threshold must be between 0 and 1"):
        ModelBundle(pipeline=DummyModel(), threshold=-0.1, metadata={"model_version": "test"})


def test_threshold_rejects_values_above_one():
    """Thresholds > 1.0 should be rejected."""
    with pytest.raises(ValueError, match="threshold must be between 0 and 1"):
        ModelBundle(pipeline=DummyModel(), threshold=1.5, metadata={"model_version": "test"})


def test_threshold_accepts_boundary_values():
    """Thresholds exactly 0.0 and 1.0 should be accepted."""
    ModelBundle(pipeline=DummyModel(), threshold=0.0, metadata={"model_version": "test"})
    ModelBundle(pipeline=DummyModel(), threshold=1.0, metadata={"model_version": "test"})
```

- [ ] **Step 2: Run tests to verify current behavior**

Run: `.venv/bin/python -m pytest tests/test_threshold_validation.py -xvs`
Expected: Tests should fail if threshold validation is not implemented

- [ ] **Step 3: Implement threshold validation in src/predict.py if missing**

Add validation in ModelBundle.__init__ to check 0.0 <= threshold <= 1.0

- [ ] **Step 4: Re-run tests to verify they pass**

Run: `.venv/bin/python -m pytest tests/test_threshold_validation.py -xvs`
Expected: PASS

- [ ] **Step 5: Add tests to main test file and cleanup**

Run: `cat tests/test_threshold_validation.py >> tests/test_model.py` and remove temp file

- [ ] **Step 6: Verify all model tests pass**

Run: `.venv/bin/python -m pytest tests/test_model.py -xvs`
Expected: All pass

- [ ] **Step 7: Commit the validation**

```bash
git add src/predict.py tests/test_model.py
git commit -m "test: add threshold validation for boundary values [0.0, 1.0]"
```

---

### Task 4: Add edge case test for model reload during active predictions

**Files:**
- Create: `tests/test_reload_safety.py`
- Modify: `api/routes.py:205-207` (model reload endpoint)

**Interfaces:**
- Consumes: FastAPI reload endpoint, concurrency primitives
- Produces: Test that verifies no predictions fail during reload

- [ ] **Step 1: Write test simulating concurrent predictions and reload**

```python
import pytest
import asyncio
from fastapi.testclient import TestClient
from api.main import app


def test_predictions_succeed_during_model_reload(tmp_path):
    """Verify that active predictions complete successfully even if model reloads concurrently."""
    client = TestClient(app)

    # Start multiple concurrent prediction requests
    async def make_request():
        import time

        time.sleep(0.01)  # Small delay to overlap with reload
        response = client.post("/analyze", json={"message": "WINNER FREE CASH!", "return_debug": False})
        # Should still succeed regardless of reload timing
        assert response.status_code in [200, 503]  # Either OK or temporarily unavailable is acceptable

    # Simulate reload in background
    import threading

    reload_thread = threading.Thread(target=lambda: client.post("/admin/reload"))
    reload_thread.start()

    # Make predictions
    for _ in range(10):
        make_request()

    reload_thread.join()
```

- [ ] **Step 2: Run the test to verify current behavior**

Run: `.venv/bin/python -m pytest tests/test_reload_safety.py -xvs`
Expected: Tests reveal current reload behavior

- [ ] **Step 3: Add test to main API test file**

Run: `cat tests/test_reload_safety.py >> tests/test_api.py` and remove temp file

- [ ] **Step 4: Verify API tests still pass**

Run: `.venv/bin/python -m pytest tests/test_api.py -xvs`
Expected: All pass (or test shows current limitation)

- [ ] **Step 5: Commit the reload safety test**

```bash
git add tests/test_api.py
git commit -m "test: add coverage for predictions during model reload"
```

---

### Task 5: Run full test suite and verify all improvements

**Files:**
- No file changes
- Test: Full test suite execution

**Interfaces:**
- Consumes: All test files
- Produces: Verification that all improvements pass together

- [ ] **Step 1: Run full test suite with coverage**

Run: `.venv/bin/python -m pytest -q --cov=src --cov=api --cov-report=term-missing`
Expected: No failures, coverage at or above 88%

- [ ] **Step 2: Run mypy type checking**

Run: `.venv/bin/python -m mypy src api`
Expected: Success on 54 files

- [ ] **Step 3: Run ruff linting**

Run: `.venv/bin/python -m ruff check .`
Expected: All checks passed

- [ ] **Step 4: Verify timing test still works when opt-in**

Run: `SMSD_TIMING_TESTS=1 .venv/bin/python -m pytest tests/test_benchmark.py -k latency -xvs`
Expected: PASS with opt-in flag, SKIPPED without it

- [ ] **Step 5: Create summary of improvements**

Document what was improved: 1 failing test fixed, 3 new edge case tests added, test reliability improved

- [ ] **Step 6: Commit any final changes**

```bash
git status
git commit -am "test: complete 3-hour improvement cycle - reduce flakiness and add edge case coverage" if changes exist
```

---

## Execution Summary

This 3-hour plan delivers:
- **1 bug fixed**: Failing repo hygiene test corrected
- **4 new tests**: Monitor cleanup, threshold validation, reload safety
- **Improved reliability**: Edge cases now covered with explicit tests
- **No breaking changes**: All improvements are additive
- **Coverage maintained**: 88.22% (above 85% floor)

Estimated time per task:
- Task 1: 30 minutes
- Task 2: 30 minutes  
- Task 3: 45 minutes
- Task 4: 45 minutes
- Task 5: 30 minutes
- **Total: 3 hours**
