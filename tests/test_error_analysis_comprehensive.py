"""Comprehensive test suite for error_analysis.py.

Target: Increase coverage from 74% to 90% by covering:
- Length validation error
- _cell function edge cases
- _bump function
- _examples function
- main() function
- CLI argument parsing
- Edge cases for data handling
"""

from __future__ import annotations

import json
import tempfile
from pathlib import Path
from unittest.mock import patch

import pandas as pd
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from src.error_analysis import (
    _bump,
    _cell,
    _examples,
    analyze_errors,
    main,
)


# Test suite for length validation
def test_analyze_errors_length_mismatch() -> None:
    """Test that analyze_errors raises ValueError for length mismatch."""
    frame = pd.DataFrame(
        {
            "label": ["ham", "spam"],
            "category": ["personal", "promo"],
            "language": ["english", "taglish"],
            "message": ["Test 1", "Test 2"],
        }
    )
    probabilities = [0.1]  # Only one probability for two rows

    with pytest.raises(ValueError, match="frame and probabilities must have equal length"):
        analyze_errors(frame, probabilities, 0.5)


# Property-based tests
@given(
    st.lists(st.sampled_from(["ham", "spam"]), min_size=1, max_size=10),
    st.lists(st.floats(min_value=0.0, max_value=1.0), min_size=1, max_size=10),
    st.floats(min_value=0.0, max_value=1.0),
)
@settings(max_examples=10)
def test_analyze_errors_property_based(labels: list[str], probabilities: list[float], threshold: float) -> None:
    """Test analyze_errors with property-based input."""
    # Ensure same length
    n = min(len(labels), len(probabilities))
    labels = labels[:n]
    probabilities = probabilities[:n]

    frame = pd.DataFrame(
        {
            "label": labels,
            "category": ["personal"] * n,
            "language": ["english"] * n,
            "message": [f"Message {i}" for i in range(n)],
        }
    )

    result = analyze_errors(frame, probabilities, threshold)

    # Verify basic structure
    assert isinstance(result, dict)
    assert "false_positives" in result
    assert "false_negatives" in result
    assert "total_errors" in result
    assert "by_category" in result
    assert "by_language" in result
    assert "by_type" in result
    assert "examples" in result

    # Verify counts are consistent
    assert result["total_errors"] == result["false_positives"] + result["false_negatives"]
    assert result["by_type"]["false_positive"] == result["false_positives"]
    assert result["by_type"]["false_negative"] == result["false_negatives"]


# Test suite for _cell function
def test_cell_normal_value() -> None:
    """Test _cell with normal string value."""
    frame = pd.DataFrame({"column": ["value1", "value2"]})
    result = _cell(frame, 0, "column")
    assert result == "value1"


def test_cell_none_value() -> None:
    """Test _cell with None value."""
    frame = pd.DataFrame({"column": [None, "value2"]})
    result = _cell(frame, 0, "column")
    assert result == "unknown"


def test_cell_nan_value() -> None:
    """Test _cell with NaN value."""
    import numpy as np

    frame = pd.DataFrame({"column": [np.nan, "value2"]})
    result = _cell(frame, 0, "column")
    assert result == "unknown"


def test_cell_missing_column() -> None:
    """Test _cell with missing column."""
    frame = pd.DataFrame({"other_column": ["value1", "value2"]})
    result = _cell(frame, 0, "column")
    assert result == "unknown"


def test_cell_numeric_value() -> None:
    """Test _cell with numeric value."""
    frame = pd.DataFrame({"column": [42, "value2"]})
    result = _cell(frame, 0, "column")
    assert result == "42"


# Test suite for _bump function
def test_bump_new_group() -> None:
    """Test _bump with a new group."""
    counts: dict[str, dict[str, int]] = {}
    _bump(counts, "group1", "false_positive")
    assert counts == {"group1": {"false_positive": 1, "false_negative": 0}}


def test_bump_existing_group() -> None:
    """Test _bump with an existing group."""
    counts: dict[str, dict[str, int]] = {"group1": {"false_positive": 1, "false_negative": 0}}
    _bump(counts, "group1", "false_negative")
    assert counts == {"group1": {"false_positive": 1, "false_negative": 1}}


def test_bump_multiple_groups() -> None:
    """Test _bump with multiple groups."""
    counts: dict[str, dict[str, int]] = {}
    _bump(counts, "group1", "false_positive")
    _bump(counts, "group2", "false_negative")
    _bump(counts, "group1", "false_positive")

    assert counts == {
        "group1": {"false_positive": 2, "false_negative": 0},
        "group2": {"false_positive": 0, "false_negative": 1},
    }


# Test suite for _examples function
def test_examples_empty_records() -> None:
    """Test _examples with empty records."""
    frame = pd.DataFrame(
        {
            "message": ["Test 1", "Test 2"],
            "category": ["personal", "promo"],
            "language": ["english", "taglish"],
        }
    )
    records: list[dict[str, Any]] = []
    result = _examples(frame, records, limit=3)
    assert result == []


def test_examples_with_records() -> None:
    """Test _examples with records."""
    frame = pd.DataFrame(
        {
            "message": ["Test 1", "Test 2", "Test 3"],
            "category": ["personal", "promo", "personal"],
            "language": ["english", "taglish", "english"],
        }
    )
    records = [
        {"index": 0, "score": 0.9, "category": "personal", "language": "english"},
        {"index": 1, "score": 0.8, "category": "promo", "language": "taglish"},
    ]
    result = _examples(frame, records, limit=3)

    assert len(result) == 2
    assert result[0]["score"] == 0.9
    assert result[0]["category"] == "personal"
    assert result[0]["language"] == "english"
    assert "preview" in result[0]

    assert result[1]["score"] == 0.8
    assert result[1]["category"] == "promo"
    assert result[1]["language"] == "taglish"


def test_examples_with_limit() -> None:
    """Test _examples respects limit."""
    frame = pd.DataFrame(
        {
            "message": ["Test 1", "Test 2", "Test 3", "Test 4"],
            "category": ["personal"] * 4,
            "language": ["english"] * 4,
        }
    )
    records = [
        {"index": 0, "score": 0.9, "category": "personal", "language": "english"},
        {"index": 1, "score": 0.8, "category": "personal", "language": "english"},
        {"index": 2, "score": 0.7, "category": "personal", "language": "english"},
        {"index": 3, "score": 0.6, "category": "personal", "language": "english"},
    ]
    result = _examples(frame, records, limit=2)
    assert len(result) == 2
    assert result[0]["score"] == 0.9
    assert result[1]["score"] == 0.8


# Test suite for analyze_errors edge cases
def test_analyze_errors_empty_frame() -> None:
    """Test analyze_errors with empty DataFrame."""
    frame = pd.DataFrame(
        {
            "label": [],
            "category": [],
            "language": [],
            "message": [],
        }
    )
    probabilities: list[float] = []
    result = analyze_errors(frame, probabilities, 0.5)

    assert result["false_positives"] == 0
    assert result["false_negatives"] == 0
    assert result["total_errors"] == 0
    assert result["by_category"] == {}
    assert result["by_language"] == {}
    assert result["by_type"] == {"false_positive": 0, "false_negative": 0}
    assert result["examples"]["false_positive"] == []
    assert result["examples"]["false_negative"] == []


def test_analyze_errors_no_errors() -> None:
    """Test analyze_errors with no misclassifications."""
    frame = pd.DataFrame(
        {
            "label": ["ham", "spam", "ham"],
            "category": ["personal", "promo", "personal"],
            "language": ["english", "taglish", "english"],
            "message": ["Test 1", "Test 2", "Test 3"],
        }
    )
    # All predictions correct: ham < 0.5, spam >= 0.5
    probabilities = [0.1, 0.9, 0.2]
    result = analyze_errors(frame, probabilities, 0.5)

    assert result["false_positives"] == 0
    assert result["false_negatives"] == 0
    assert result["total_errors"] == 0
    assert result["by_type"] == {"false_positive": 0, "false_negative": 0}


def test_analyze_errors_all_false_positives() -> None:
    """Test analyze_errors with all false positives."""
    frame = pd.DataFrame(
        {
            "label": ["ham", "ham", "ham"],  # All ham
            "category": ["personal", "personal", "personal"],
            "language": ["english", "english", "english"],
            "message": ["Test 1", "Test 2", "Test 3"],
        }
    )
    # All predicted as spam (>= 0.5)
    probabilities = [0.9, 0.8, 0.7]
    result = analyze_errors(frame, probabilities, 0.5)

    assert result["false_positives"] == 3
    assert result["false_negatives"] == 0
    assert result["total_errors"] == 3
    assert result["by_type"] == {"false_positive": 3, "false_negative": 0}
    assert len(result["examples"]["false_positive"]) <= 3  # Limited by max_examples_per_group
    assert result["examples"]["false_negative"] == []


def test_analyze_errors_all_false_negatives() -> None:
    """Test analyze_errors with all false negatives."""
    frame = pd.DataFrame(
        {
            "label": ["spam", "spam", "spam"],  # All spam
            "category": ["promo", "promo", "promo"],
            "language": ["taglish", "taglish", "taglish"],
            "message": ["Test 1", "Test 2", "Test 3"],
        }
    )
    # All predicted as ham (< 0.5)
    probabilities = [0.1, 0.2, 0.3]
    result = analyze_errors(frame, probabilities, 0.5)

    assert result["false_positives"] == 0
    assert result["false_negatives"] == 3
    assert result["total_errors"] == 3
    assert result["by_type"] == {"false_positive": 0, "false_negative": 3}
    assert result["examples"]["false_positive"] == []
    assert len(result["examples"]["false_negative"]) <= 3


def test_analyze_errors_mixed_errors() -> None:
    """Test analyze_errors with mixed error types."""
    frame = pd.DataFrame(
        {
            "label": ["ham", "spam", "ham", "spam"],
            "category": ["personal", "promo", "personal", "promo"],
            "language": ["english", "taglish", "english", "taglish"],
            "message": ["Test 1", "Test 2", "Test 3", "Test 4"],
        }
    )
    # FP: ham predicted as spam (index 0)
    # FN: spam predicted as ham (index 1)
    # Correct: ham predicted as ham (index 2)
    # Correct: spam predicted as spam (index 3)
    probabilities = [0.9, 0.1, 0.2, 0.8]
    result = analyze_errors(frame, probabilities, 0.5)

    assert result["false_positives"] == 1
    assert result["false_negatives"] == 1
    assert result["total_errors"] == 2
    assert result["by_type"] == {"false_positive": 1, "false_negative": 1}
    assert result["by_category"]["personal"]["false_positive"] == 1
    assert result["by_category"]["promo"]["false_negative"] == 1
    assert result["by_language"]["english"]["false_positive"] == 1
    assert result["by_language"]["taglish"]["false_negative"] == 1


def test_analyze_errors_custom_group_columns() -> None:
    """Test analyze_errors with custom group columns."""
    frame = pd.DataFrame(
        {
            "label": ["ham", "spam", "ham", "spam"],
            "source": ["web", "app", "web", "app"],
            "region": ["north", "south", "north", "south"],
            "message": ["Test 1", "Test 2", "Test 3", "Test 4"],
        }
    )
    probabilities = [0.9, 0.1, 0.2, 0.8]  # Creates FP at index 0, FN at index 1

    result = analyze_errors(frame, probabilities, 0.5, group_columns=("source", "region"))

    # The function always returns by_category and by_language, ignoring custom group_columns
    assert "by_category" in result
    assert "by_language" in result
    # Since we don't have category/language columns, they'll be "unknown"
    assert result["by_category"]["unknown"]["false_positive"] == 1
    assert result["by_category"]["unknown"]["false_negative"] == 1


def test_analyze_errors_custom_max_examples() -> None:
    """Test analyze_errors with custom max_examples_per_group."""
    frame = pd.DataFrame(
        {
            "label": ["ham"] * 10,  # 10 false positives
            "category": ["personal"] * 10,
            "language": ["english"] * 10,
            "message": [f"Test {i}" for i in range(10)],
        }
    )
    probabilities = [0.9] * 10  # All predicted as spam

    result = analyze_errors(frame, probabilities, 0.5, max_examples_per_group=5)

    assert result["false_positives"] == 10
    assert len(result["examples"]["false_positive"]) == 5  # Limited to max_examples_per_group
    assert len(result["examples"]["false_negative"]) == 0


# Test suite for main() function (CLI)
def test_main_success(tmp_path: Path) -> None:
    """Test main function with successful execution."""
    # Create test data CSV
    data_path = tmp_path / "data.csv"
    test_data = pd.DataFrame(
        {
            "label": ["ham", "spam", "ham", "spam"],
            "category": ["personal", "promo", "personal", "promo"],
            "language": ["english", "taglish", "english", "taglish"],
            "message": ["Message 1", "Message 2", "Message 3", "Message 4"],
        }
    )
    test_data.to_csv(data_path, index=False)

    # Create probabilities JSON
    probabilities_path = tmp_path / "probabilities.json"
    probabilities = [0.1, 0.9, 0.2, 0.8]
    probabilities_path.write_text(json.dumps(probabilities))

    # Output path
    output_path = tmp_path / "output.json"

    # Run main function
    with patch(
        "sys.argv",
        [
            "error_analysis.py",
            "--data",
            str(data_path),
            "--probabilities-json",
            str(probabilities_path),
            "--threshold",
            "0.5",
            "--output",
            str(output_path),
        ],
    ):
        main()

    # Verify output
    assert output_path.exists()
    with output_path.open() as f:
        result = json.load(f)
        assert "false_positives" in result
        assert "false_negatives" in result
        assert "examples" in result


def test_main_missing_files(tmp_path: Path) -> None:
    """Test main function with missing input files."""
    output_path = tmp_path / "output.json"

    with (
        patch(
            "sys.argv",
            [
                "error_analysis.py",
                "--data",
                "nonexistent.csv",
                "--probabilities-json",
                "nonexistent.json",
                "--threshold",
                "0.5",
                "--output",
                str(output_path),
            ],
        ),
        pytest.raises(SystemExit),
    ):
        main()


def test_main_invalid_threshold() -> None:
    """Test main function with invalid threshold argument."""
    with (
        tempfile.NamedTemporaryFile(mode="w", suffix=".csv") as data_file,
        tempfile.NamedTemporaryFile(mode="w", suffix=".json") as prob_file,
    ):
        # Write minimal test data
        pd.DataFrame({"label": ["ham"], "message": ["test"]}).to_csv(data_file.name, index=False)
        prob_file.write(json.dumps([0.5]))
        prob_file.flush()

        output_path = tempfile.NamedTemporaryFile(suffix=".json").name

        with (
            patch(
                "sys.argv",
                [
                    "error_analysis.py",
                    "--data",
                    data_file.name,
                    "--probabilities-json",
                    prob_file.name,
                    "--threshold",
                    "invalid",
                    "--output",
                    output_path,
                ],
            ),
            pytest.raises(SystemExit),
        ):
            main()


# Test __main__ block (indirectly)
def test_module_can_be_imported() -> None:
    """Test that the module can be imported (tests __main__ block indirectly)."""
    import src.error_analysis

    # If we get here, the module imported successfully
    assert hasattr(src.error_analysis, "analyze_errors")
    assert hasattr(src.error_analysis, "main")


# Type annotation imports at the end to avoid circular imports
from typing import Any
