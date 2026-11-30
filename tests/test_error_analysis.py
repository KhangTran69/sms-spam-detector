"""Privacy-safe error analysis over misclassification records.

Error counts are always aggregates; the only message fragments retained are
redacted previews produced by src.preprocess.redact_message.
"""

import json

import pandas as pd

from src.error_analysis import analyze_errors


def test_error_analysis_counts_and_redacts():
    frame = pd.DataFrame(
        {
            "label": ["ham", "spam", "ham", "spam"],
            "category": ["otp", "prize", "otp", "prize"],
            "language": ["english", "taglish", "english", "taglish"],
            "message": ["OTP 123456", "Win 1000", "OTP 654321", "Win 2000"],
        }
    )
    result = analyze_errors(frame, [0.9, 0.8, 0.1, 0.2], 0.5)
    assert result["false_positives"] == 1
    assert result["false_negatives"] == 1
    assert "123456" not in json.dumps(result)
    assert "654321" not in json.dumps(result)
    assert "Win 1000" not in json.dumps(result)


def test_error_analysis_groups_by_category_language_and_error_type():
    frame = pd.DataFrame(
        {
            "label": ["ham", "ham", "spam", "spam", "spam"],
            "category": ["otp", "otp", "prize", "prize", "prize"],
            "language": ["english", "english", "taglish", "english", "taglish"],
            "message": ["OTP 111111", "OTP 222222", "Win 100", "Win 200", "Win 300"],
        }
    )
    result = analyze_errors(frame, [0.9, 0.8, 0.1, 0.2, 0.1], 0.5)
    assert result["by_category"]["otp"]["false_positive"] == 2
    assert result["by_category"]["prize"]["false_negative"] == 3
    assert result["by_language"]["taglish"]["false_negative"] == 2
    assert result["by_language"]["english"]["false_negative"] == 1
    assert result["by_type"]["false_positive"] == 2
    assert result["by_type"]["false_negative"] == 3
    assert "111111" not in json.dumps(result)
    assert "222222" not in json.dumps(result)
