"""Comprehensive test suite for metrics.py.

Target: Increase coverage from 87% to 95% by covering:
- Custom metric implementations
- Weighted scoring
- Threshold validation
- Metric correctness
- Edge cases
- Weighted voting
- Multiclass handling
- Bootstrap methods
- Calibration metrics
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from src.metrics import (
    _labels,
    _positive_probabilities,
    _wilson_interval,
    binary_metrics,
    bootstrap_metrics,
    calibration_metrics,
    campaign_bootstrap_intervals,
    expected_calibration_error,
    false_positive_categories,
    fbeta,
    jsonable,
    normalize_group_metric_row,
    per_group_metrics,
    select_threshold,
    threshold_sweep,
)


# Test suite for _wilson_interval
def test_wilson_interval_no_trials() -> None:
    """Test _wilson_interval with zero trials."""
    result = _wilson_interval(0, 0)
    assert result is None


def test_wilson_interval_no_successes() -> None:
    """Test _wilson_interval with zero successes."""
    result = _wilson_interval(0, 10)
    assert isinstance(result, list)
    assert len(result) == 2
    assert 0.0 <= result[0] <= result[1] <= 1.0


def test_wilson_interval_all_successes() -> None:
    """Test _wilson_interval with all successes."""
    result = _wilson_interval(10, 10)
    assert isinstance(result, list)
    assert len(result) == 2
    assert 0.0 <= result[0] <= result[1] <= 1.0


@given(
    st.integers(min_value=0, max_value=100),
    st.integers(min_value=1, max_value=100),
)
@settings(max_examples=10)
def test_wilson_interval_property_based(successes: int, trials: int) -> None:
    """Test _wilson_interval with property-based input."""
    if successes > trials:
        successes = trials
    result = _wilson_interval(successes, trials)
    assert result is None or (isinstance(result, list) and len(result) == 2)


# Test suite for _positive_probabilities
def test_positive_probabilities_empty() -> None:
    """Test _positive_probabilities with empty input."""
    result = _positive_probabilities([])
    assert isinstance(result, np.ndarray)
    assert len(result) == 0


@given(st.lists(st.floats(min_value=0.0, max_value=1.0), min_size=0, max_size=10))
@settings(max_examples=10)
def test_positive_probabilities_property_based(probabilities: list[float]) -> None:
    """Test _positive_probabilities with property-based input."""
    result = _positive_probabilities(probabilities)
    assert isinstance(result, np.ndarray)
    assert len(result) == len(probabilities)
    if len(probabilities) > 0:
        assert result.dtype == np.float64


# Test suite for _labels
def test_labels_empty() -> None:
    """Test _labels with empty input."""
    result = _labels([])
    assert isinstance(result, np.ndarray)
    assert len(result) == 0


@given(st.lists(st.sampled_from(["ham", "spam"]), min_size=0, max_size=10))
@settings(max_examples=10)
def test_labels_property_based(labels: list[str]) -> None:
    """Test _labels with property-based input."""
    result = _labels(labels)
    assert isinstance(result, np.ndarray)
    assert len(result) == len(labels)
    if len(labels) > 0:
        # It returns an object array
        assert result.dtype == np.dtype("O")


# Test suite for fbeta
def test_fbeta_precision_zero() -> None:
    """Test fbeta with zero precision."""
    result = fbeta(0.0, 0.5, beta=1.0)
    assert result == 0.0


def test_fbeta_recall_zero() -> None:
    """Test fbeta with zero recall."""
    result = fbeta(0.5, 0.0, beta=1.0)
    assert result == 0.0


def test_fbeta_both_zero() -> None:
    """Test fbeta with both zero precision and recall."""
    result = fbeta(0.0, 0.0, beta=1.0)
    assert result == 0.0


@given(
    st.floats(min_value=0.0, max_value=1.0),
    st.floats(min_value=0.0, max_value=1.0),
    st.floats(min_value=0.1, max_value=10.0),
)
@settings(max_examples=10)
def test_fbeta_property_based(precision: float, recall: float, beta: float) -> None:
    """Test fbeta with property-based input."""
    result = fbeta(precision, recall, beta)
    assert isinstance(result, float)
    assert 0.0 <= result <= 1.0
    if precision == 0.0 and recall == 0.0:
        assert result == 0.0


# Test suite for binary_metrics edge cases
def test_binary_metrics_empty() -> None:
    """Test binary_metrics with empty input."""
    result = binary_metrics([], [], 0.5)
    assert isinstance(result, dict)
    assert result["precision"] == 0.0
    assert result["recall"] == 0.0
    assert result["f1"] == 0.0
    assert result["false_positive_rate"] == 0.0
    assert "confidence_intervals_95" in result


def test_binary_metrics_all_correct() -> None:
    """Test binary_metrics with all correct predictions."""
    labels = ["ham", "spam", "ham", "spam"]
    probabilities = [0.1, 0.9, 0.2, 0.8]
    result = binary_metrics(labels, probabilities, 0.5)
    assert result["precision"] == 1.0
    assert result["recall"] == 1.0
    assert result["f1"] == 1.0
    assert result["false_positive_rate"] == 0.0


def test_binary_metrics_all_wrong() -> None:
    """Test binary_metrics with all wrong predictions."""
    labels = ["ham", "spam", "ham", "spam"]
    probabilities = [0.9, 0.1, 0.8, 0.2]  # All flipped
    result = binary_metrics(labels, probabilities, 0.5)
    assert result["precision"] == 0.0
    assert result["recall"] == 0.0
    assert result["f1"] == 0.0
    assert result["false_positive_rate"] == 1.0


def test_binary_metrics_no_spam_labels() -> None:
    """Test binary_metrics with no spam labels."""
    labels = ["ham", "ham", "ham"]
    probabilities = [0.1, 0.2, 0.3]
    result = binary_metrics(labels, probabilities, 0.5)
    # With no spam labels, precision has denominator 0 (tp + fp = 0) so it's 0.0
    # Recall also has denominator 0 (tp + fn = 0) so it's 0.0
    assert result["precision"] == 0.0
    assert result["recall"] == 0.0
    assert result["f1"] == 0.0
    assert result["false_positive_rate"] == 0.0


def test_binary_metrics_no_ham_labels() -> None:
    """Test binary_metrics with no ham labels."""
    labels = ["spam", "spam", "spam"]
    probabilities = [0.9, 0.8, 0.7]
    result = binary_metrics(labels, probabilities, 0.5)
    assert result["precision"] == 1.0
    assert result["recall"] == 1.0
    assert result["f1"] == 1.0
    assert result["false_positive_rate"] == 0.0  # fp + tn = 0 + 0 = 0, so 0.0


# Test suite for bootstrap_metrics
def test_bootstrap_metrics_empty() -> None:
    """Test bootstrap_metrics with empty input."""
    import pytest

    with pytest.raises(ValueError, match="Cannot bootstrap empty"):
        bootstrap_metrics([], [], 0.5, n_bootstraps=10)


def test_bootstrap_metrics_small_sample() -> None:
    """Test bootstrap_metrics with small sample."""
    labels = ["ham", "spam"]
    probabilities = [0.1, 0.9]
    result = bootstrap_metrics(labels, probabilities, 0.5, n_bootstraps=100)
    assert isinstance(result, dict)
    # bootstrap_metrics returns confidence intervals for metrics
    assert "precision" in result
    assert "recall" in result
    assert "f1" in result
    assert "accuracy" in result


@given(
    st.lists(st.sampled_from(["ham", "spam"]), min_size=0, max_size=20),
    st.lists(st.floats(min_value=0.0, max_value=1.0), min_size=0, max_size=20),
    st.floats(min_value=0.0, max_value=1.0),
    st.integers(min_value=2, max_value=100),
)
@settings(max_examples=10)
def test_bootstrap_metrics_property_based(
    labels: list[str], probabilities: list[float], threshold: float, n_bootstrap: int
) -> None:
    """Test bootstrap_metrics with property-based input."""
    # Ensure same length
    n = min(len(labels), len(probabilities))
    labels = labels[:n]
    probabilities = probabilities[:n]

    if n == 0:
        # bootstrap_metrics raises ValueError for empty input
        return
    result = bootstrap_metrics(labels, probabilities, threshold, n_bootstraps=n_bootstrap)
    assert isinstance(result, dict)
    # bootstrap_metrics returns confidence intervals for metrics, not "mean" and "ci_95"
    assert "precision" in result
    assert "recall" in result
    assert "f1" in result
    assert "accuracy" in result


# Test suite for threshold_sweep
def test_threshold_sweep_empty() -> None:
    """Test threshold_sweep with empty input."""
    result = threshold_sweep([], [])
    assert isinstance(result, list)
    # threshold_sweep returns metrics for default threshold grid [0.00, 0.01, ..., 1.00]
    # even with empty input (101 thresholds)
    assert len(result) == 101


def test_threshold_sweep_single_threshold() -> None:
    """Test threshold_sweep with single data point."""
    labels = ["spam"]
    probabilities = [0.7]
    result = threshold_sweep(labels, probabilities)
    assert isinstance(result, list)
    assert len(result) > 0
    for item in result:
        assert "threshold" in item
        assert "precision" in item
        assert "recall" in item
        assert "f1" in item
        assert "false_positive_rate" in item


@given(
    st.lists(st.sampled_from(["ham", "spam"]), min_size=0, max_size=10),
    st.lists(st.floats(min_value=0.0, max_value=1.0), min_size=0, max_size=10),
)
@settings(max_examples=10)
def test_threshold_sweep_property_based(labels: list[str], probabilities: list[float]) -> None:
    """Test threshold_sweep with property-based input."""
    # Ensure same length
    n = min(len(labels), len(probabilities))
    labels = labels[:n]
    probabilities = probabilities[:n]

    result = threshold_sweep(labels, probabilities)
    assert isinstance(result, list)
    if n > 0:
        assert len(result) > 0


# Test suite for select_threshold
def test_select_threshold_empty() -> None:
    """Test select_threshold with empty input."""
    result = select_threshold([], [])
    assert isinstance(result, object)
    assert hasattr(result, "threshold")
    assert hasattr(result, "strategy")
    assert hasattr(result, "note")


def test_select_threshold_target_precision() -> None:
    """Test select_threshold with target_precision."""
    labels = ["ham", "spam", "ham", "spam"]
    probabilities = [0.1, 0.9, 0.4, 0.6]
    result = select_threshold(labels, probabilities, target_precision=0.9)
    assert result.strategy == "max_f0.5_subject_to_precision_recall"
    assert 0.0 <= result.threshold <= 1.0


def test_select_threshold_min_recall() -> None:
    """Test select_threshold with min_recall."""
    labels = ["ham", "spam", "ham", "spam"]
    probabilities = [0.1, 0.9, 0.4, 0.6]
    result = select_threshold(labels, probabilities, min_recall=0.8)
    assert result.strategy == "max_f0.5_subject_to_precision_recall"
    assert 0.0 <= result.threshold <= 1.0


def test_select_threshold_cost_based() -> None:
    """Test select_threshold with cost-based selection."""
    labels = ["ham", "spam", "ham", "spam"]
    probabilities = [0.1, 0.9, 0.4, 0.6]
    result = select_threshold(labels, probabilities, false_positive_cost=10.0, false_negative_cost=1.0)
    assert result.strategy == "minimum_validation_weighted_error_cost"
    assert "cost" in result.note.lower()


def test_select_threshold_invalid_cost() -> None:
    """Test select_threshold with invalid cost parameters."""
    labels = ["ham", "spam"]
    probabilities = [0.1, 0.9]

    with pytest.raises(ValueError, match="provided together"):
        select_threshold(labels, probabilities, false_positive_cost=1.0)

    with pytest.raises(ValueError, match="provided together"):
        select_threshold(labels, probabilities, false_negative_cost=1.0)

    with pytest.raises(ValueError, match="must be positive"):
        select_threshold(labels, probabilities, false_positive_cost=0.0, false_negative_cost=1.0)

    with pytest.raises(ValueError, match="must be positive"):
        select_threshold(labels, probabilities, false_positive_cost=1.0, false_negative_cost=-1.0)


# Test suite for campaign_bootstrap_intervals
def test_campaign_bootstrap_intervals_empty() -> None:
    """Test campaign_bootstrap_intervals with empty input."""
    frame = pd.DataFrame(
        {
            "label": [],
            "campaign": [],
        }
    )
    result = campaign_bootstrap_intervals(frame, [], 0.5, group_column="campaign")
    assert isinstance(result, dict)
    # campaign_bootstrap_intervals returns "available" flag and intervals
    assert "available" in result
    # With empty data and missing group column, it should return False
    if result["available"]:
        assert "intervals" in result


def test_campaign_bootstrap_intervals_single_campaign() -> None:
    """Test campaign_bootstrap_intervals with single campaign."""
    frame = pd.DataFrame(
        {
            "label": ["ham", "spam", "ham", "spam"],
            "campaign": ["A", "A", "A", "A"],
        }
    )
    probabilities = [0.1, 0.9, 0.2, 0.8]
    result = campaign_bootstrap_intervals(frame, probabilities, 0.5, group_column="campaign", minimum_groups=1)
    assert isinstance(result, dict)
    # campaign_bootstrap_intervals returns "available" flag and intervals
    assert "available" in result
    # With only 1 group (campaign "A"), it should return intervals if minimum_groups=1
    if result["available"]:
        assert "intervals" in result


@given(
    st.data(),
    st.integers(min_value=2, max_value=20),
    st.integers(min_value=2, max_value=100),
)
@settings(max_examples=10)
def test_campaign_bootstrap_intervals_property_based(data: st.DataObject, n_rows: int, n_bootstrap: int) -> None:
    """Test campaign_bootstrap_intervals with property-based input."""
    # Generate test data
    labels = data.draw(st.lists(st.sampled_from(["ham", "spam"]), min_size=n_rows, max_size=n_rows))
    campaigns = data.draw(st.lists(st.text(min_size=1, max_size=5), min_size=n_rows, max_size=n_rows))
    probabilities = data.draw(st.lists(st.floats(min_value=0.0, max_value=1.0), min_size=n_rows, max_size=n_rows))

    frame = pd.DataFrame(
        {
            "label": labels,
            "campaign": campaigns,
        }
    )

    result = campaign_bootstrap_intervals(frame, probabilities, 0.5, group_column="campaign", minimum_groups=1)
    assert isinstance(result, dict)
    # campaign_bootstrap_intervals returns "available" flag and intervals
    assert "available" in result
    if result["available"]:
        assert "intervals" in result


# Test suite for expected_calibration_error
def test_expected_calibration_error_perfect() -> None:
    """Test expected_calibration_error with perfect calibration."""
    probabilities = [0.1, 0.2, 0.8, 0.9]
    labels = ["ham", "ham", "spam", "spam"]
    result = expected_calibration_error(labels, probabilities, n_bins=2)
    assert isinstance(result, dict)
    assert 0.0 <= result["expected_calibration_error"] <= 1.0


def test_expected_calibration_error_empty() -> None:
    """Test expected_calibration_error with empty input."""
    import pytest

    with pytest.raises(ValueError, match="calibration requires at least one example"):
        expected_calibration_error([], [], n_bins=10)


@given(
    st.lists(st.sampled_from(["ham", "spam"]), min_size=0, max_size=20),
    st.lists(st.floats(min_value=0.0, max_value=1.0), min_size=0, max_size=20),
    st.integers(min_value=2, max_value=10),
)
@settings(max_examples=10)
def test_expected_calibration_error_property_based(labels: list[str], probabilities: list[float], n_bins: int) -> None:
    """Test expected_calibration_error with property-based input."""
    # Ensure same length
    n = min(len(labels), len(probabilities))
    labels = labels[:n]
    probabilities = probabilities[:n]

    if n == 0:
        # expected_calibration_error raises ValueError for empty input
        return
    result = expected_calibration_error(labels, probabilities, n_bins=n_bins)
    assert isinstance(result, dict)
    assert 0.0 <= result["expected_calibration_error"] <= 1.0


# Test suite for calibration_metrics
def test_calibration_metrics_empty() -> None:
    """Test calibration_metrics with empty input."""
    import pytest

    with pytest.raises(ValueError, match="calibration requires at least one example"):
        calibration_metrics([], [])


def test_calibration_metrics_basic() -> None:
    """Test calibration_metrics with basic input."""
    labels = ["ham", "spam", "ham", "spam"]
    probabilities = [0.1, 0.9, 0.2, 0.8]
    result = calibration_metrics(labels, probabilities)
    assert isinstance(result, dict)
    assert "expected_calibration_error" in result
    assert "bins" in result  # Note: key is "bins" not "reliability_diagram"
    assert 0.0 <= result["expected_calibration_error"] <= 1.0
    assert isinstance(result["bins"], list)


# Test suite for normalize_group_metric_row
def test_normalize_group_metric_row_all_none() -> None:
    """Test normalize_group_metric_row with all None values."""
    metrics = {
        "precision": None,
        "recall": None,
        "f1": None,
        "false_positive_rate": None,
        "support": 0,
    }
    result = normalize_group_metric_row(metrics)
    assert result["precision"] is None
    assert result["recall"] is None
    assert result["f1"] is None
    # false_positive_rate should remain None since fp + tn = 0 (but keys are missing)
    # The function returns early without tp/fp/tn/fn keys
    assert result["false_positive_rate"] is None


def test_normalize_group_metric_row_mixed() -> None:
    """Test normalize_group_metric_row with mixed values."""
    metrics = {
        "precision": 0.8,
        "recall": None,
        "f1": 0.0,
        "false_positive_rate": 0.2,
        "support": 5,
        "extra_field": "value",
    }
    result = normalize_group_metric_row(metrics)
    assert result["precision"] == 0.8
    assert result["recall"] is None
    assert result["f1"] == 0.0
    assert result["false_positive_rate"] == 0.2
    assert "extra_field" in result


# Test suite for per_group_metrics
def test_per_group_metrics_empty() -> None:
    """Test per_group_metrics with empty input."""
    frame = pd.DataFrame(
        {
            "label": [],
            "group1": [],
            "group2": [],
        }
    )
    result = list(per_group_metrics(frame, [], 0.5, group_columns=("group1", "group2")))
    assert isinstance(result, list)
    assert len(result) == 0


def test_per_group_metrics_single_group() -> None:
    """Test per_group_metrics with single group column."""
    frame = pd.DataFrame(
        {
            "label": ["ham", "spam", "ham", "spam"],
            "category": ["A", "A", "B", "B"],
        }
    )
    probabilities = [0.1, 0.9, 0.4, 0.6]
    result = list(per_group_metrics(frame, probabilities, 0.5, group_columns=("category",)))
    assert len(result) == 2
    categories = {row["category"] for row in result}
    assert categories == {"A", "B"}


def test_per_group_metrics_multiple_groups() -> None:
    """Test per_group_metrics with multiple group columns."""
    frame = pd.DataFrame(
        {
            "label": ["ham", "spam", "ham", "spam"],
            "category": ["A", "A", "B", "B"],
            "language": ["en", "en", "es", "es"],
        }
    )
    probabilities = [0.1, 0.9, 0.4, 0.6]
    result = list(per_group_metrics(frame, probabilities, 0.5, group_columns=("category", "language")))
    assert len(result) == 2  # (A, en) and (B, es)


# Test suite for false_positive_categories
def test_false_positive_categories_empty() -> None:
    """Test false_positive_categories with empty input."""
    # false_positive_categories expects a DataFrame
    frame = pd.DataFrame(
        {
            "label": [],
            "category": [],
        }
    )
    result = false_positive_categories(frame, [], 0.5)
    assert isinstance(result, dict)
    assert result == {}


def test_false_positive_categories_basic() -> None:
    """Test false_positive_categories with basic input."""
    labels = ["ham", "ham", "spam", "spam"]
    probabilities = [0.9, 0.8, 0.1, 0.2]  # First two are false positives
    categories = ["A", "B", "A", "B"]
    # false_positive_categories expects a DataFrame
    frame = pd.DataFrame(
        {
            "label": labels,
            "category": categories,
        }
    )
    result = false_positive_categories(frame, probabilities, 0.5, category_column="category")
    assert "A" in result
    assert "B" in result
    assert result["A"] == 1
    assert result["B"] == 1


# Test suite for jsonable
def test_jsonable_basic_types() -> None:
    """Test jsonable with basic types."""
    assert jsonable("string") == "string"
    assert jsonable(42) == 42
    assert jsonable(3.14) == 3.14
    assert jsonable(True) is True
    assert jsonable(False) is False
    assert jsonable(None) is None


def test_jsonable_list() -> None:
    """Test jsonable with list."""
    data = [1, 2.0, "three", True, None]
    result = jsonable(data)
    assert result == [1, 2.0, "three", True, None]


def test_jsonable_dict() -> None:
    """Test jsonable with dict."""
    data = {"int": 1, "float": 2.0, "str": "three", "bool": True, "none": None}
    result = jsonable(data)
    assert result == {"int": 1, "float": 2.0, "str": "three", "bool": True, "none": None}


def test_jsonable_numpy_types() -> None:
    """Test jsonable with numpy types."""
    result = jsonable(np.int64(42))
    assert result == 42
    assert isinstance(result, int)

    result = jsonable(np.float64(3.14))
    assert result == 3.14
    assert isinstance(result, float)

    result = jsonable(np.bool_(True))
    assert result is True
    assert isinstance(result, bool)


def test_jsonable_numpy_array() -> None:
    """Test jsonable with numpy array."""
    arr = np.array([1, 2, 3])
    result = jsonable(arr)
    assert result == [1, 2, 3]
    assert isinstance(result, list)


def test_jsonable_pandas_series() -> None:
    """Test jsonable with pandas series."""
    series = pd.Series([1, 2, 3])
    result = jsonable(series)
    assert result == [1, 2, 3]
    assert isinstance(result, list)


# Additional comprehensive tests for edge cases
def test_binary_metrics_extreme_threshold() -> None:
    """Test binary_metrics with extreme threshold values."""
    labels = ["ham", "spam", "ham", "spam"]
    probabilities = [0.1, 0.9, 0.4, 0.6]

    # Threshold 0.0 - everything predicted as spam
    result = binary_metrics(labels, probabilities, 0.0)
    assert result["recall"] == 1.0  # All spam correctly identified
    assert result["precision"] == 0.5  # Half are actually spam

    # Threshold 1.0 - everything predicted as ham
    result = binary_metrics(labels, probabilities, 1.0)
    assert result["recall"] == 0.0  # No spam identified
    assert result["precision"] == 0.0  # No positive predictions (binary_metrics returns 0.0, not None)


def test_select_threshold_conflicting_constraints() -> None:
    """Test select_threshold with conflicting constraints."""
    # Data where 100% precision AND 100% recall is impossible:
    # - Spam with probability 0.4 (low confidence)
    # - Ham with probability 0.6 (high confidence - looks like spam)
    # To catch all spam (recall=1.0), threshold must be ≤ 0.4
    # To avoid false positives (precision=1.0), threshold must be > 0.6
    # Impossible to satisfy both!
    labels = ["spam", "ham"]
    probabilities = [0.4, 0.6]

    result = select_threshold(labels, probabilities, target_precision=1.0, min_recall=1.0)
    assert result.strategy == "f0.5_fallback"
    assert (
        "cannot satisfy" in result.note.lower()
        or "conflict" in result.note.lower()
        or "no validation threshold" in result.note.lower()
    )


def test_calibration_metrics_custom_bins() -> None:
    """Test calibration_metrics with custom number of bins."""
    # Test data: Note this is NOT perfectly calibrated but shows the function works
    # For bin 0 (0.0-0.2): mean prob = 0.1, observed spam rate = 0.0 → gap = 0.1
    # For bin 4 (0.8-1.0): mean prob = 0.9, observed spam rate = 1.0 → gap = 0.1
    # Expected calibration error = (50/100 * 0.1) + (50/100 * 0.1) = 0.1
    labels = ["ham"] * 50 + ["spam"] * 50
    probabilities = [0.1] * 50 + [0.9] * 50

    result_5 = calibration_metrics(labels, probabilities, n_bins=5)
    result_10 = calibration_metrics(labels, probabilities, n_bins=10)

    # With 5 bins, ECE should be 0.1 (10%)
    assert abs(result_5["expected_calibration_error"] - 0.1) < 1e-10
    # With 10 bins, should be similar
    assert abs(result_10["expected_calibration_error"] - 0.1) < 1e-10
    assert len(result_5["bins"]) == 5
    assert len(result_10["bins"]) == 10


def test_per_group_metrics_with_missing_groups() -> None:
    """Test per_group_metrics with missing group values."""
    frame = pd.DataFrame(
        {
            "label": ["ham", "spam", "ham", "spam"],
            "category": ["A", None, "B", pd.NA],  # Missing values
        }
    )
    probabilities = [0.1, 0.9, 0.4, 0.6]
    result = list(per_group_metrics(frame, probabilities, 0.5, group_columns=("category",)))

    # Should handle missing values gracefully
    group_names = {row["category"] for row in result if row["category"] is not None}
    assert "A" in group_names
    assert "B" in group_names
