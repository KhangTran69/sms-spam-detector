# 3-Hour Debugging Focus Plan

> **Goal:** Fix all 45 failing tests from the 4-hour coverage maximization effort

**Time:** 3 hours
**Status:** Created, ready for execution
**Priority Order:** Metrics → Imports → Integration → Schema

## Quick Wins (First Hour)

### 1. Fix Metrics Tests (Estimated: 30 min)
**Status:** Mostly fixed - 2 more fixes needed

**Remaining Issues:**
- `test_binary_metrics_extreme_threshold` - Likely threshold boundary issue
- `test_select_threshold_conflicting_constraints` - Constraint validation logic
- `test_calibration_metrics_custom_bins` - Bin edge cases

**Action Plan:**
```bash
# Debug specific tests
.venv/bin/python -m pytest tests/test_metrics_comprehensive.py::test_binary_metrics_extreme_threshold -xvs
.venv/bin/python -m pytest tests/test_metrics_comprehensive.py::test_select_threshold_conflicting_constraints -xvs
.venv/bin/python -m pytest tests/test_metrics_comprehensive.py::test_calibration_metrics_custom_bins -xvs

# Run all metrics tests
.venv/bin/python -m pytest tests/test_metrics_comprehensive.py -q
```

**Debug Methodology:**
1. Check test expectations vs actual function behavior
2. Fix test assertions if they're wrong
3. Fix function logic if function is wrong
4. Test edge cases thoroughly

### 2. Fix Import Tests (Estimated: 90 min)
**Status:** 32 failing tests

**Test Categories Failing:**
1. Public dataset import validation (10 tests)
2. Permission handling (2 tests)
3. Data quality checks (10 tests)
4. Edge cases (10 tests)

**Action Plan:**
```bash
# Create debug harness for import module
.venv/bin/python tests/debug_import_public_dataset.py

# Run failing import tests one by one
for test in $(grep "def test_import_public_dataset" tests/test_import_comprehensive_fixed.py | cut -d' ' -f2); do
    echo "Testing: $test"
    .venv/bin/python -m pytest "tests/test_import_comprehensive_fixed.py::$test" -xvs
done
```

**Focus Areas:**
1. Invalid label handling
2. Empty message validation
3. Output directory permissions
4. File size limits
5. Single class detection

**Debug Methodology:**
1. Mock filesystem for isolated testing
2. Verify import function logic matches test expectations
3. Add proper error handling if missing

## Complex Issues (Second Hour)

### 3. Fix Integration Tests (Estimated: 30 min)
**Status:** 1 failing test

**Failing Test:**
- `test_rehearsal_completes_without_leakage` - consent rehearsal workflow

**Action Plan:**
```bash
# Debug the integration test
.venv/bin/python -m pytest tests/test_consented_rehearsal_comprehensive.py::test_rehearsal_completes_without_leakage -xvs

# Check the failing stage
grep -B5 -A5 "withdrawal_reconciliation" src/consented_rehearsal.py
```

**Debug Steps:**
1. Check if withdrawal stage has proper error handling
2. Add missing mock dependencies
3. Validate data flow assumptions

### 4. Fix Schema Tests (Estimated: 30 min)
**Status:** FileRecord import issues

**Action Plan:**
```bash
# Find FileRecord import
grep -r "from.*FileRecord\|import.*FileRecord" src/ tests/

# Fix imports in schema tests
.venv/bin/python -m pytest tests/test_dataset_schema_comprehensive.py -xvs
```

**Debug Steps:**
1. Add missing imports to test files
2. Check if FileRecord needs to be mocked
3. Ensure API compatibility

## Final Verification (Third Hour)

### 5. Complete Coverage Validation (Estimated: 60 min)

**Action Plan:**
```bash
# Run all comprehensive tests
.venv/bin/python -m pytest tests/*comprehensive*.py -q

# Measure coverage for improved modules
.venv/bin/python -m pytest --cov=src/evaluate.py --cov-report=term-missing
.venv/bin/python -m pytest --cov=src/error_analysis.py --cov-report=term-missing
.venv/bin/python -m pytest --cov=src/metrics.py --cov-report=term-missing
.venv/bin/python -m pytest --cov=src/ensemble.py --cov-report=term-missing
.venv/bin/python -m pytest --cov=src/model_selection.py --cov-report=term-missing

# Check overall test performance
.venv/bin/python -m pytest --durations=10 -q --no-cov
```

**Success Criteria:**
1. All comprehensive tests pass
2. Target modules achieve coverage goals:
   - evaluate.py: ≥90%
   - error_analysis.py: ≥90%
   - metrics.py: ≥95%
   - ensemble.py: ≥90%
   - model_selection.py: ≥95%

### 6. Document Results and Cleanup (Estimated: 30 min)

**Actions:**
1. Update `docs/superpowers/4hr-coverage-summary.md` with final results
2. Commit fixes with descriptive messages
3. Verify mypy and ruff are clean
4. Run full test suite one final time

```bash
# Final verification
.venv/bin/python -m mypy src api
.venv/bin/python -m ruff check .
.venv/bin/python -m pytest -q --cov=src --cov=api

# Commit
git add src/ tests/
git commit -m "test: complete debugging of coverage maximization tests"
git push
```

## Resource Allocation

**Time Budget:**
- Hour 1: Quick wins (metrics + easy imports) - 50% of failing tests
- Hour 2: Complex issues (hard imports + integration) - 40% of failing tests
- Hour 3: Validation + cleanup - final 10% and documentation

**Debugging Strategy:**
1. **Isolation**: Create minimal reproducers for each failure
2. **Assertion-first**: Fix tests before production code
3. **Progressive**: Fix easy issues first to build momentum
4. **Documentation**: Update test expectations with comments

## Risk Mitigation

**High Risk Areas:**
1. Import validation logic may be complex
2. Integration tests may have extensive dependencies
3. Coverage measurement may be time-consuming

**Mitigation:**
1. Mock filesystem aggressively for import tests
2. Use hypothesis property tests for statistical validation
3. Accept partial progress if time runs out

## Expected Outcomes

**Minimum Viable Progress:**
- Fix all metrics tests (estimated 100% success)
- Fix 80% of import tests
- Fix integration test
- Achieve 90%+ coverage on target modules

**Stretch Goals:**
- Fix all failing tests (100% success)
- All target modules meet coverage goals
- Test suite runtime < 35s
- Property tests fully validated

**Success Metrics:**
- Test pass rate: 100%
- Coverage goals met for all target modules
- Code quality: mypy clean, ruff clean
- Performance: test suite < 35s total
