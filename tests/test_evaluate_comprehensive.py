"""Comprehensive test suite for evaluate.py with property-based testing.

Target: Increase coverage from 75% to 90% by covering:
- Statistical calculations
- Cross-validation
- Performance comparison
- Result serialization
- Confidence intervals
- Metric calculations
- Result validation
"""

from __future__ import annotations

import json
import tempfile
from pathlib import Path
from unittest.mock import Mock, patch

import numpy as np
import pandas as pd
from hypothesis import given, settings
from hypothesis import strategies as st
from sklearn.base import BaseEstimator

from src.data import Dataset, FileRecord
from src.evaluate import (
    DEFAULT_SEED,
    _benchmark_run_info,
    _coverage_counts,
    _cv_robust_threshold_status,
    _data_hash_warnings,
    _errors,
    _format_metrics,
    _length_strata,
    _metadata_number,
    _metadata_threshold,
    _plot,
    _probabilities,
    _repeated_group_stability,
    _require_gated_consent_holdout,
    _require_gated_consent_training_data,
    _score_interpretation,
    _split_from_artifact,
    _threshold_diagnostic,
    evaluate,
)
from src.predict import ModelBundle


# Helper functions for testing
def _create_mock_bundle() -> ModelBundle:
    """Create a mock ModelBundle for testing."""
    mock_pipeline = Mock(spec=BaseEstimator)
    # Add required attributes
    # Return proper probabilities for 3 messages, sums to 1.0
    mock_pipeline.predict_proba = Mock(return_value=np.array([[0.3, 0.7], [0.8, 0.2], [0.6, 0.4]]))
    mock_pipeline.classes_ = ["ham", "spam"]
    mock_pipeline.fit = Mock()
    mock_pipeline.predict = Mock(return_value=np.array(["ham", "spam", "ham"]))

    return ModelBundle(pipeline=mock_pipeline, artifact_sha256="test_hash", metadata={})


def _create_test_dataset(row_count: int = 3, message_prefix: str = "Test message") -> Dataset:
    """Create a test dataset."""
    frame = pd.DataFrame(
        {
            "message": [f"{message_prefix} {index}" for index in range(row_count)],
            "label": (["ham", "spam"] * ((row_count + 1) // 2))[:row_count],
            "group": [f"g{index}" for index in range(row_count)],
            "category": (["personal", "promo"] * ((row_count + 1) // 2))[:row_count],
            "language": (["english", "taglish"] * ((row_count + 1) // 2))[:row_count],
            "data_kind": ["public"] * row_count,
            "source_file": ["test.csv"] * row_count,
        }
    )
    records = [
        FileRecord(
            path=f"test{index}.txt", role="test", sha256=f"hash{index}", rows_in=1, rows_loaded=1, duplicates_removed=0
        )
        for index in range(row_count)
    ]
    return Dataset(frame=frame, records=records)


# Property-based tests for statistical functions
@given(st.text(min_size=1, max_size=100))
@settings(max_examples=10)
def test_coverage_counts_with_hypothesis(text: str) -> None:
    """Test _coverage_counts with property-based input."""
    frame = pd.DataFrame({"column": [text, text, text]})
    result = _coverage_counts(frame, "column")
    assert isinstance(result, dict)
    assert text in result
    assert result[text] == 3


@given(st.floats(min_value=0.0, max_value=1.0))
@settings(max_examples=10)
def test_metadata_threshold_with_hypothesis(value: float) -> None:
    """Test _metadata_threshold with property-based input."""
    result = _metadata_threshold(value)
    assert isinstance(result, float)
    assert 0.0 <= result <= 1.0


@given(st.floats(allow_nan=False, allow_infinity=False))
@settings(max_examples=10)
def test_metadata_number_with_hypothesis(value: float) -> None:
    """Test _metadata_number with property-based input."""
    result = _metadata_number(value)
    assert isinstance(result, float)


# Test suite for _benchmark_run_info
def test_benchmark_run_info_with_none_hash() -> None:
    """Test _benchmark_run_info with None model hash."""
    result = _benchmark_run_info(None)
    assert isinstance(result, dict)
    assert "model_sha256" in result
    assert result["model_sha256"] is None
    assert "source_revision" in result
    assert "libraries" in result


def test_benchmark_run_info_with_hash() -> None:
    """Test _benchmark_run_info with model hash."""
    test_hash = "a" * 64
    result = _benchmark_run_info(test_hash)
    assert result["model_sha256"] == test_hash


# Test suite for _coverage_counts
def test_coverage_counts_empty_frame() -> None:
    """Test _coverage_counts with empty DataFrame."""
    frame = pd.DataFrame({"column": []})
    result = _coverage_counts(frame, "column")
    assert result == {}


def test_coverage_counts_missing_column() -> None:
    """Test _coverage_counts with missing column."""
    frame = pd.DataFrame({"other_column": ["a", "b", "c"]})
    result = _coverage_counts(frame, "column")
    assert result == {"unknown": 3}


# Test suite for _score_interpretation
def test_score_interpretation_random_model() -> None:
    """Test _score_interpretation for random model."""
    bundle = _create_mock_bundle()
    result = _score_interpretation(bundle)
    assert isinstance(result, str)
    assert len(result) > 0


# Test suite for _threshold_diagnostic
def test_threshold_diagnostic() -> None:
    """Test _threshold_diagnostic function."""
    bundle = _create_mock_bundle()
    bundle.metadata = {"threshold": 0.5, "threshold_args": {"target_precision": 0.95}}
    result = _threshold_diagnostic(bundle, 0.6)
    assert isinstance(result, dict)
    assert "artifact_threshold" in result
    assert "recomputed_validation_candidate" in result


def test_threshold_diagnostic_no_meta() -> None:
    """Test _threshold_diagnostic with bundle without metadata."""
    bundle = _create_mock_bundle()
    bundle.metadata = {}
    result = _threshold_diagnostic(bundle, 0.6)
    assert "artifact_threshold" in result
    # The function returns bundle.threshold which defaults to 0.5
    assert result["artifact_threshold"] == 0.5


# Test suite for _cv_robust_threshold_status
def test_cv_robust_threshold_status() -> None:
    """Test _cv_robust_threshold_status function."""
    # The function takes (artifact_threshold, candidate, decided_threshold, decision)
    # Not (bundle, candidate, decided_threshold)
    decision = {"policy": "cv-robust", "adopted": True, "candidate_threshold": 0.55, "threshold": 0.5}
    result = _cv_robust_threshold_status(0.5, 0.55, 0.5, decision)
    assert isinstance(result, str)  # Returns a string, not a dict
    assert len(result) > 0


# Test suite for _metadata_threshold
def test_metadata_threshold_invalid() -> None:
    """Test _metadata_threshold with invalid values."""
    assert _metadata_threshold(None) is None
    assert _metadata_threshold("invalid") is None
    assert _metadata_threshold(-1.0) is None
    assert _metadata_threshold(2.0) is None


# Test suite for _metadata_number
def test_metadata_number_invalid() -> None:
    """Test _metadata_number with invalid values."""
    assert _metadata_number(None) is None
    assert _metadata_number("invalid") is None
    assert _metadata_number(float("inf")) is None
    assert _metadata_number(float("-inf")) is None


# Test suite for _probabilities
def test_probabilities() -> None:
    """Test _probabilities function."""
    bundle = _create_mock_bundle()
    dataset = _create_test_dataset()
    result = _probabilities(bundle, dataset)
    assert isinstance(result, list)
    assert len(result) == len(dataset.frame)
    assert all(0.0 <= p <= 1.0 for p in result)


# Test suite for _format_metrics
def test_format_metrics() -> None:
    """Test _format_metrics function."""
    metrics = {
        "precision": 0.85,
        "recall": 0.90,
        "f1": 0.875,
        "accuracy": 0.88,
        "fp": 5,
        "fn": 3,
        "support": 100,
        "confidence_intervals_95": {"precision": [0.80, 0.90], "recall": [0.85, 0.95]},
    }
    result = _format_metrics("test", metrics)
    assert isinstance(result, str)
    assert "test" in result
    assert "0.8500" in result  # The function formats as 0.8500, not 85%


# Test suite for _split_from_artifact
def test_split_from_artifact() -> None:
    """Test _split_from_artifact function."""
    bundle = _create_mock_bundle()
    # Create a larger dataset for splitting (needs at least 6 messages)
    frame = pd.DataFrame(
        {
            "message": [f"Test message {i}" for i in range(10)],
            "label": ["ham", "spam"] * 5,
            "group": [f"g{i}" for i in range(10)],
            "category": ["personal", "promo"] * 5,
            "language": ["english", "taglish"] * 5,
        }
    )
    records = [
        FileRecord(path=f"test{i}.txt", role="test", sha256=f"hash{i}", rows_in=1, rows_loaded=1, duplicates_removed=0)
        for i in range(10)
    ]
    dataset = Dataset(frame=frame, records=records)
    overrides = {}
    result = _split_from_artifact(bundle, dataset, overrides)
    assert hasattr(result, "train_idx")
    assert hasattr(result, "val_idx")
    assert hasattr(result, "test_idx")


def test_split_from_artifact_with_overrides() -> None:
    """Test _split_from_artifact with index overrides."""
    bundle = _create_mock_bundle()
    # Create a larger dataset for splitting
    frame = pd.DataFrame(
        {
            "message": [f"Test message {i}" for i in range(10)],
            "label": ["ham", "spam"] * 5,
            "group": [f"g{i}" for i in range(10)],
            "category": ["personal", "promo"] * 5,
            "language": ["english", "taglish"] * 5,
        }
    )
    records = [
        FileRecord(path=f"test{i}.txt", role="test", sha256=f"hash{i}", rows_in=1, rows_loaded=1, duplicates_removed=0)
        for i in range(10)
    ]
    dataset = Dataset(frame=frame, records=records)
    overrides = {"train_indices": [0, 1, 2], "validation_indices": [3, 4], "test_indices": [5, 6], "seed": None}
    result = _split_from_artifact(bundle, dataset, overrides)
    assert list(result.train_idx) == [0, 1, 2]
    assert list(result.val_idx) == [3, 4]
    assert list(result.test_idx) == [5, 6]
    assert result.seed == DEFAULT_SEED
    assert result.requested_val_size == result.requested_test_size == 0.2


# Test suite for _data_hash_warnings
def test_data_hash_warnings_no_warnings() -> None:
    """Test _data_hash_warnings with no warnings."""
    bundle = _create_mock_bundle()
    bundle.metadata = {"data_sources": []}
    dataset = Mock()
    dataset.records = []
    result = _data_hash_warnings(bundle, dataset)
    assert result == []


def test_data_hash_warnings_with_warnings() -> None:
    """Test _data_hash_warnings with hash mismatch."""
    from src.data import FileRecord

    bundle = _create_mock_bundle()
    bundle.metadata = {"data_sources": [{"role": "train", "sha256": "hash1"}]}
    dataset = Mock()
    dataset.records = [
        FileRecord(path="test.txt", role="train", sha256="hash2", rows_in=1, rows_loaded=1, duplicates_removed=0)
    ]
    result = _data_hash_warnings(bundle, dataset)
    assert len(result) > 0
    assert "hash" in result[0].lower()
    assert "differs" in result[0]


# Test suite for _length_strata
@given(st.lists(st.text(min_size=1, max_size=200), min_size=1, max_size=10))
@settings(max_examples=10)
def test_length_strata_with_hypothesis(messages: list[str]) -> None:
    """Test _length_strata with property-based input."""
    frame = pd.DataFrame({"message": messages})
    result = _length_strata(frame)
    assert "message_length_range" in result.columns
    assert all(stratum in ["1-70", "71-160", "161+"] for stratum in result["message_length_range"])


# Test suite for _repeated_group_stability
def test_repeated_group_stability() -> None:
    """Test _repeated_group_stability function."""
    dataset = _create_test_dataset()
    # Add more groups for stability test
    expanded_frame = pd.concat([dataset.frame] * 4, ignore_index=True)
    expanded_frame["group"] = [f"g{i}" for i in range(len(expanded_frame))]
    dataset = Dataset(frame=expanded_frame, records=[])

    seeds = [42, 43, 44]
    result = _repeated_group_stability(
        dataset,
        list(range(len(dataset.frame))),
        seeds=seeds,
        val_size=0.2,
        target_precision=0.95,
        min_recall=0.8,
        text_features="word",
        false_positive_cost=None,
        false_negative_cost=None,
    )
    assert isinstance(result, dict)
    assert "available" in result
    assert "seeds" in result
    assert result["seeds"] == seeds


# Test suite for _require_gated_consent_holdout
def test_require_gated_consent_holdout_none() -> None:
    """Test _require_gated_consent_holdout with None holdout."""
    _require_gated_consent_holdout(None)  # Should not raise


def test_require_gated_consent_holdout_valid() -> None:
    """Test _require_gated_consent_holdout with valid holdout."""
    dataset = _create_test_dataset()
    _require_gated_consent_holdout(dataset)  # Should not raise


# Test suite for _require_gated_consent_training_data
def test_require_gated_consent_training_data() -> None:
    """Test _require_gated_consent_training_data."""
    dataset = _create_test_dataset()
    _require_gated_consent_training_data(dataset)  # Should not raise


# Test suite for _errors
def test_errors() -> None:
    """Test _errors function."""
    dataset = _create_test_dataset()
    probabilities = [0.1, 0.9, 0.2]
    result = _errors(dataset, probabilities, 0.5)
    assert isinstance(result, list)
    # With threshold=0.5, probabilities=[0.1, 0.9, 0.2], labels=['ham', 'spam', 'ham']
    # First message: label=ham, prob=0.1 -> prediction=ham, correct (no error)
    # Second message: label=spam, prob=0.9 -> prediction=spam, correct (no error)
    # Third message: label=ham, prob=0.2 -> prediction=ham, correct (no error)
    # So result should be empty list
    assert result == []


# Test suite for _plot
def test_plot_creation() -> None:
    """Test _plot function creates plot."""
    dataset = _create_test_dataset()
    probabilities = [0.1, 0.9, 0.2]

    # Create minimal results dict
    results = {
        "threshold": 0.5,
        "test": {
            "calibration": {
                "bins": [{"count": 1, "mean_probability": 0.1, "observed_rate": 0.0}],
                "expected_calibration_error": 0.05,
            }
        },
        "model": {"probability_calibrated": False, "model_version": "test"},
        "banner": "test",
    }

    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
        tmp_path = Path(tmp.name)

    try:
        _plot(
            results=results,
            test_set=dataset,
            test_probabilities=probabilities,
            val_set=dataset,
            val_probabilities=probabilities,
            holdout=None,
            holdout_probabilities=[],
            plot_path=tmp_path,
        )
        assert tmp_path.exists()
        assert tmp_path.stat().st_size > 0
    finally:
        tmp_path.unlink()


# Test suite for evaluate function (integration)
def test_evaluate_minimal() -> None:
    """Test evaluate function with minimal inputs."""
    with tempfile.TemporaryDirectory() as tmpdir:
        tmpdir_path = Path(tmpdir)

        # Create mock model file
        model_path = tmpdir_path / "model.pkl"
        model_path.write_bytes(b"mock model")

        # Create test data file
        data_path = tmpdir_path / "data.csv"
        test_data = pd.DataFrame(
            {"message": ["Test 1", "Test 2", "Test 3"], "label": ["ham", "spam", "ham"], "group": ["g1", "g2", "g3"]}
        )
        test_data.to_csv(data_path, index=False)

        # Create test holdout file
        holdout_path = tmpdir_path / "holdout.csv"
        holdout_data = pd.DataFrame(
            {"message": ["Holdout 1", "Holdout 2"], "label": ["spam", "ham"], "group": ["h1", "h2"]}
        )
        holdout_data.to_csv(holdout_path, index=False)

        # Create plot path
        plot_path = tmpdir_path / "plot.png"

        # Create JSON output path
        json_path = tmpdir_path / "output.json"

        # Mock model loading to avoid actual model dependencies
        with patch("src.evaluate.load_model") as mock_load:
            mock_bundle = _create_mock_bundle()
            mock_load.return_value = mock_bundle

            # Mock dataset loading
            with patch("src.evaluate.load_training_dataset") as mock_load_data:
                mock_load_data.return_value = _create_test_dataset(10)

                with patch("src.evaluate.load_holdout") as mock_load_holdout:
                    mock_load_holdout.return_value = _create_test_dataset(message_prefix="Holdout message")
                    mock_bundle.pipeline.predict_proba.side_effect = lambda messages: np.tile(
                        np.array([[0.3, 0.7]]), (len(messages), 1)
                    )

                    # Run evaluation
                    result = evaluate(
                        data_path=str(data_path),
                        model_path=str(model_path),
                        holdout_path=str(holdout_path),
                        plot_path=str(plot_path),
                        json_output=str(json_path),
                        strict_supplement_paths=False,
                        strict_data=False,
                    )

        # Verify results
        assert isinstance(result, dict)
        assert "test" in result
        assert "holdout" in result
        assert json_path.exists()

        # Verify JSON contains expected structure
        with json_path.open() as f:
            json_result = json.load(f)
            assert "test" in json_result


def test_evaluate_without_holdout() -> None:
    """Test evaluate function without holdout."""
    with tempfile.TemporaryDirectory() as tmpdir:
        tmpdir_path = Path(tmpdir)

        # Create mock model file
        model_path = tmpdir_path / "model.pkl"
        model_path.write_bytes(b"mock model")

        # Create test data file
        data_path = tmpdir_path / "data.csv"
        test_data = pd.DataFrame(
            {"message": ["Test 1", "Test 2", "Test 3"], "label": ["ham", "spam", "ham"], "group": ["g1", "g2", "g3"]}
        )
        test_data.to_csv(data_path, index=False)

        # Create plot path
        plot_path = tmpdir_path / "plot.png"

        # Mock model loading
        with patch("src.evaluate.load_model") as mock_load:
            mock_bundle = _create_mock_bundle()
            mock_load.return_value = mock_bundle

            # Mock dataset loading
            with patch("src.evaluate.load_training_dataset") as mock_load_data:
                mock_load_data.return_value = _create_test_dataset(10)
                mock_bundle.pipeline.predict_proba.side_effect = lambda messages: np.tile(
                    np.array([[0.3, 0.7]]), (len(messages), 1)
                )

                # Run evaluation without holdout
                result = evaluate(
                    data_path=str(data_path),
                    model_path=str(model_path),
                    holdout_path=None,
                    plot_path=str(plot_path),
                    json_output=None,
                    strict_supplement_paths=False,
                    strict_data=False,
                )

        assert isinstance(result, dict)
        assert "test" in result
        assert "holdout" not in result
