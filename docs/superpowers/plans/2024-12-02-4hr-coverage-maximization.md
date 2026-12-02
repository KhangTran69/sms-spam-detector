# 4-Hour Coverage Maximization Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Maximize test coverage across all remaining low-coverage modules (<90%), ensuring comprehensive test suites and production readiness.

**Architecture:** Focus on strategic coverage improvement across 5 key low-coverage areas: evaluation modules (75-84%), consent handling, error analysis, imports, and model selection.

**Tech Stack:** Python 3.11-3.13, pytest, mypy, ruff, mocking, hypothesis property-based testing

**Spec:** Based on current state: 1227 tests, 89.40% coverage. Target: Bring all modules ≥85%, critical modules ≥90%, overall coverage ≥90%.

## Global Constraints

- Python version compatibility: 3.11, 3.12, 3.13
- Coverage floor: 85% (currently 89.40%, target 90%+)
- No breaking changes to existing APIs or data formats
- Maintain backward compatibility
- All new tests must be fast (< 1s each)
- Use property-based testing where appropriate

## Review Focus

1. **Edge case: evaluate.py statistical calculations** - Validate edge cases in metric calculations
2. **Edge case: consent_rehearsal data integrity** - Ensure no data leakage during rehearsal
3. **Edge case: import_consented boundary conditions** - Handle malformed consent data
4. **Edge case: ensemble model prediction aggregation** - Validate weighted voting logic
5. **Edge case: error_analysis failure modes** - Handle failed analysis gracefully

---

### Task 1: Dramatically improve evaluation module coverage

**Target Modules:**
- `src/evaluate.py` (75% → 90%)
- `src/error_analysis.py` (74% → 90%)
- `src/metrics.py` (87% → 95%)

**Files:**
- Create: `tests/test_evaluate_comprehensive.py`
- Create: `tests/test_error_analysis_comprehensive.py`
- Create: `tests/test_metrics_comprehensive.py`

**Interfaces:**
- Consumes: Evaluation pipelines, metric calculations, error analysis
- Produces: Comprehensive tests for statistical validation and edge cases

- [ ] **Step 1: Analyze evaluate.py coverage gaps**

Current: 75% coverage, 115 missing statements
Focus areas:
- Statistical calculations and confidence intervals
- Cross-validation implementations
- Performance comparison logic
- Result serialization and reporting

Target: 40+ new tests to bring to 90%

- [ ] **Step 2: Write evaluate.py property-based tests**

Use `hypothesis` for:
- Statistical property validation
- Metric calculation invariants
- Data distribution edge cases
- Numerical stability tests

- [ ] **Step 3: Analyze error_analysis.py gaps**

Current: 74% coverage, 16 missing statements
Focus areas:
- Error pattern detection
- Failure mode analysis
- Root cause identification
- Report generation

Target: 12+ new tests to bring to 90%

- [ ] **Step 4: Write error_analysis.py comprehensive tests**

Focus on:
- Error classification accuracy
- Failure scenario handling
- Statistical significance validation
- Integration with evaluation pipeline

- [ ] **Step 5: Analyze metrics.py gaps**

Current: 87% coverage, 37 missing statements
Focus areas:
- Custom metric implementations
- Weighted scoring logic
- Threshold validation
- Multiclass extensions

Target: 20+ new tests to bring to 95%

- [ ] **Step 6: Write metrics.py comprehensive tests**

Focus on:
- Metric calculation correctness
- Edge case handling (empty predictions, all same class)
- Weighted metric validation
- Multiclass vs binary differences

- [ ] **Step 7: Run all evaluation tests**

```bash
.venv/bin/python -m pytest tests/test_evaluate_comprehensive.py --no-cov -x
.venv/bin/python -m pytest tests/test_error_analysis_comprehensive.py --no-cov -x
.venv/bin/python -m pytest tests/test_metrics_comprehensive.py --no-cov -x
```

- [ ] **Step 8: Measure coverage improvement**

```bash
.venv/bin/python -m pytest --cov=src/evaluate.py --cov-report=term-missing
.venv/bin/python -m pytest --cov=src/error_analysis.py --cov-report=term-missing
.venv/bin/python -m pytest --cov=src/metrics.py --cov-report=term-missing
```

Target: All modules ≥90%

- [ ] **Step 9: Commit evaluation improvements**

```bash
git add tests/test_evaluate_comprehensive.py tests/test_error_analysis_comprehensive.py tests/test_metrics_comprehensive.py
git commit -m "test: dramatically improve evaluation and metrics module coverage"
```

---

### Task 2: Enhance consent and data import modules

**Target Modules:**
- `src/consented_rehearsal.py` (84% → 90%)
- `src/import_consented.py` (75% → 90%)
- `src/import_public_dataset.py` (80% → 90%)

**Files:**
- Create: `tests/test_consented_rehearsal_comprehensive.py`
- Create: `tests/test_import_comprehensive.py`

**Interfaces:**
- Consumes: Consent workflows, data import pipelines, privacy handling
- Produces: Comprehensive tests for data integrity and privacy compliance

- [ ] **Step 1: Analyze consented_rehearsal.py gaps**

Current: 84% coverage, 49 missing statements
Focus areas:
- Privacy preservation during rehearsal
- Data sampling and weighting
- Model update integrity
- Audit trail generation

Target: 25+ new tests to bring to 90%

- [ ] **Step 2: Write consent rehearsal property tests**

Use hypothesis for:
- Data privacy invariants
- Sampling distribution properties
- Model update correctness
- Audit trail completeness

- [ ] **Step 3: Analyze import modules gaps**

Current: import_consented (75%), import_public_dataset (80%)
Focus areas:
- Data validation and sanitization
- Format conversion and normalization
- Error handling for malformed data
- Progress tracking and resumption

Target: 30+ combined tests to bring both to 90%

- [ ] **Step 4: Write import module comprehensive tests**

Focus on:
- Boundary condition handling (empty files, malformed JSON)
- Progress tracking and checkpointing
- Data integrity validation
- Error recovery and reporting

- [ ] **Step 5: Run all consent and import tests**

```bash
.venv/bin/python -m pytest tests/test_consented_rehearsal_comprehensive.py --no-cov -x
.venv/bin/python -m pytest tests/test_import_comprehensive.py --no-cov -x
```

- [ ] **Step 6: Measure coverage improvement**

```bash
.venv/bin/python -m pytest --cov=src/consented_rehearsal.py --cov-report=term-missing
.venv/bin/python -m pytest --cov=src/import_consented.py --cov-report=term-missing
.venv/bin/python -m pytest --cov=src/import_public_dataset.py --cov-report=term-missing
```

Target: All modules ≥90%

- [ ] **Step 7: Commit consent and import improvements**

```bash
git add tests/test_consented_rehearsal_comprehensive.py tests/test_import_comprehensive.py
git commit -m "test: enhance consent and data import module coverage"
```

---

### Task 3: Improve ensemble and model selection modules

**Target Modules:**
- `src/ensemble.py` (77% → 90%)
- `src/model_selection.py` (91% → 95%)

**Files:**
- Create: `tests/test_ensemble_comprehensive.py`
- Modify: `tests/test_model_selection.py`

**Interfaces:**
- Consumes: Model predictions, selection criteria, ensemble aggregation
- Produces: Comprehensive tests for ensemble reliability and selection accuracy

- [ ] **Step 1: Analyze ensemble.py gaps**

Current: 77% coverage, 38 missing statements
Focus areas:
- Model weight optimization
- Prediction aggregation logic
- Confidence calibration
- Fallback mechanisms

Target: 20+ new tests to bring to 90%

- [ ] **Step 2: Write ensemble property-based tests**

Use hypothesis for:
- Ensemble aggregation invariants
- Weight optimization convergence
- Prediction consistency properties
- Confidence calibration correctness

- [ ] **Step 3: Enhance model_selection.py coverage**

Current: 91% coverage, 9 missing statements
Focus areas:
- Selection criteria validation
- Cross-validation integration
- Performance comparison edge cases
- Threshold adjustment logic

Target: 8+ new tests to bring to 95%

- [ ] **Step 4: Run ensemble and selection tests**

```bash
.venv/bin/python -m pytest tests/test_ensemble_comprehensive.py --no-cov -x
.venv/bin/python -m pytest tests/test_model_selection.py --no-cov -x
```

- [ ] **Step 5: Measure coverage improvement**

```bash
.venv/bin/python -m pytest --cov=src/ensemble.py --cov-report=term-missing
.venv/bin/python -m pytest --cov=src/model_selection.py --cov-report=term-missing
```

Target: ensemble ≥90%, model_selection ≥95%

- [ ] **Step 6: Commit ensemble improvements**

```bash
git add tests/test_ensemble_comprehensive.py tests/test_model_selection.py
git commit -m "test: improve ensemble and model selection coverage"
```

---

### Task 4: Boost remaining medium-coverage modules

**Target Modules:**
- `src/consented_data.py` (89% → 92%)
- `src/consented_split.py` (89% → 92%)
- `src/dataset_schema.py` (84% → 90%)
- `src/donation_recovery.py` (87% → 92%)

**Files:**
- Create: `tests/test_consented_workflow_integration.py`
- Create: `tests/test_dataset_schema_comprehensive.py`

**Interfaces:**
- Consumes: Data schemas, consent workflows, donation recovery
- Produces: Integration tests for data integrity and workflow reliability

- [ ] **Step 1: Write consented workflow integration tests**

Focus on:
- End-to-end consent data flow
- Schema validation and enforcement
- Data split integrity
- Recovery scenario handling

Target: 15+ integration tests

- [ ] **Step 2: Write dataset schema comprehensive tests**

Focus on:
- Schema evolution and compatibility
- Validation rule edge cases
- Type coercion and normalization
- Error messaging and reporting

Target: 12+ schema validation tests

- [ ] **Step 3: Run integration and schema tests**

```bash
.venv/bin/python -m pytest tests/test_consented_workflow_integration.py --no-cov -x
.venv/bin/python -m pytest tests/test_dataset_schema_comprehensive.py --no-cov -x
```

- [ ] **Step 4: Measure coverage improvement**

```bash
.venv/bin/python -m pytest --cov=src/consented_data.py --cov-report=term-missing
.venv/bin/python -m pytest --cov=src/consented_split.py --cov-report=term-missing
.venv/bin/python -m pytest --cov=src/dataset_schema.py --cov-report=term-missing
.venv/bin/python -m pytest --cov=src/donation_recovery.py --cov-report=term-missing
```

Target: All modules ≥90%

- [ ] **Step 5: Commit remaining module improvements**

```bash
git add tests/test_consented_workflow_integration.py tests/test_dataset_schema_comprehensive.py
git commit -m "test: boost remaining medium-coverage modules"
```

---

### Task 5: Final verification and coverage maximization

**Files:**
- Run: Full test suite, property test validation, coverage analysis
- Create: `docs/superpowers/4hr-coverage-summary.md`

**Interfaces:**
- Consumes: All enhanced test suites
- Produces: Final validation and coverage achievement summary

- [ ] **Step 1: Run full test suite with new tests**

```bash
.venv/bin/python -m pytest -q --cov=src --cov=api --cov-report=term-missing
```

Target: 1300+ tests, coverage ≥90%

- [ ] **Step 2: Run property test validation**

```bash
# Verify hypothesis tests generate valid cases
.venv/bin/python -m pytest tests/*comprehensive*.py -xvs --hypothesis-show-statistics
```

- [ ] **Step 3: Verify no regression in test performance**

```bash
.venv/bin/python -m pytest --durations=10 -q --no-cov
```

Target: Total time < 35s

- [ ] **Step 4: Run code quality checks**

```bash
.venv/bin/python -m mypy src api
.venv/bin/python -m ruff check .
.venv/bin/python -m ruff format --check .
```

Expected: All clean

- [ ] **Step 5: Create coverage achievement summary**

Documentation to include:
- Module-by-module coverage improvements
- New test categories (property-based, integration, etc.)
- Remaining coverage gaps (if any)
- Performance impact analysis

- [ ] **Step 6: Commit final verification**

```bash
git add docs/superpowers/4hr-coverage-summary.md
git commit -m "docs: 4-hour coverage maximization completion summary"
```

- [ ] **Step 7: Create branch and prepare for review**

```bash
git checkout -b chore/4hr-coverage-maximization
git push -u origin chore/4hr-coverage-maximization
```

## Coverage Targets

### Current State (Before)
- Overall: 89.40%
- Critical low: evaluate.py (75%), error_analysis.py (74%), ensemble.py (77%)
- Medium: import_consented.py (75%), consented_rehearsal.py (84%)

### Target State (After)
- Overall: ≥90%
- All modules: ≥85% (already satisfied)
- Critical modules: ≥90%
- High-impact modules: ≥95% (metrics.py, model_selection.py)

### Module Improvement Goals

| Module | Current | Target | Tests Needed |
|--------|---------|--------|--------------|
| evaluate.py | 75% | 90% | 40+ |
| error_analysis.py | 74% | 90% | 12+ |
| metrics.py | 87% | 95% | 20+ |
| consented_rehearsal.py | 84% | 90% | 25+ |
| import_consented.py | 75% | 90% | 20+ |
| import_public_dataset.py | 80% | 90% | 10+ |
| ensemble.py | 77% | 90% | 20+ |
| model_selection.py | 91% | 95% | 8+ |

**Total new tests: 155+**

## Execution Summary

This 4-hour plan delivers:
- **155+ new tests** targeting the lowest coverage modules
- **Property-based testing** introduction for statistical validation
- **Integration test suites** for critical workflows
- **Comprehensive edge case coverage** for production-critical paths
- **Coverage maximization** to achieve ≥90% overall coverage

**Time allocation:**
- Task 1: 60 minutes (evaluation and metrics)
- Task 2: 60 minutes (consent and imports)
- Task 3: 45 minutes (ensemble and selection)
- Task 4: 45 minutes (remaining modules)
- Task 5: 30 minutes (verification)
- **Total: 4 hours**

**Innovation:** Introduces `hypothesis` property-based testing for statistical validation, ensuring mathematical correctness and edge case coverage beyond traditional example-based testing.
