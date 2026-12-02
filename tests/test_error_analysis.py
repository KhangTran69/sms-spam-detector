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


def test_error_analysis_rejects_misaligned_probabilities():
    frame = pd.DataFrame({"label": ["ham"], "message": ["Fictional only"]})

    try:
        analyze_errors(frame, [], 0.5)
    except ValueError as error:
        assert str(error) == "frame and probabilities must have equal length"
    else:
        raise AssertionError("misaligned probabilities must be rejected")


def test_error_analysis_uses_unknown_for_missing_metadata_and_honors_example_limit():
    frame = pd.DataFrame(
        {
            "label": ["ham", "spam", "ham"],
            "message": ["Fictional one", "Fictional two", "Fictional three"],
            "category": [None, "prize", float("nan")],
            "language": [None, "en", float("nan")],
        }
    )

    result = analyze_errors(frame, [0.9, 0.1, 0.8], 0.5, max_examples_per_group=1)

    assert result["by_category"]["unknown"] == {"false_positive": 2, "false_negative": 0}
    assert result["by_language"]["unknown"] == {"false_positive": 2, "false_negative": 0}
    assert len(result["examples"]["false_positive"]) == 1
    assert result["examples"]["false_negative"] == [
        {"score": 0.1, "category": "prize", "language": "en", "preview": "Fictional two"}
    ]


def test_error_analysis_cli_creates_message_free_report(tmp_path):
    from src.error_analysis import main

    secret = "Fictional OTP 493821"
    data = tmp_path / "errors.csv"
    probabilities = tmp_path / "scores.json"
    output = tmp_path / "nested" / "report.json"
    pd.DataFrame(
        {
            "label": ["ham", "spam"],
            "message": [secret, "Fictional prize"],
            "category": ["otp", "prize"],
            "language": ["en", "tl"],
        }
    ).to_csv(data, index=False)
    probabilities.write_text("[0.9, 0.2]", encoding="utf-8")

    assert (
        main(
            [
                "--data",
                str(data),
                "--probabilities-json",
                str(probabilities),
                "--threshold",
                "0.5",
                "--output",
                str(output),
            ]
        )
        is None
    )

    report = json.loads(output.read_text(encoding="utf-8"))
    assert report["false_positives"] == 1
    assert report["false_negatives"] == 1
    assert secret not in json.dumps(report)
    assert "493821" not in json.dumps(report)
