from __future__ import annotations

import pytest

from src.privacy.scrub import detect_pii, redact


@pytest.mark.parametrize(
    "message, expected",
    [
        ("Call 09171234567 now", "09171234567"),
        ("Call +63 917 123 4567 now", "+63 917 123 4567"),
        ("Call 0917-123-4567 now", "0917-123-4567"),
    ],
)
def test_detects_ph_mobile_formats(message, expected):
    spans = detect_pii(message)
    assert [(span.category, span.value) for span in spans] == [("phone", expected)]


@pytest.mark.parametrize("number", ["12345678901", "123456789012", "123-456-78901"])
def test_strict_mode_flags_long_numeric_runs(number):
    spans = detect_pii(f"Reference {number}")
    assert len(spans) == 1
    assert spans[0].category == "numeric_id"
    assert spans[0].value == number


def test_otp_code_is_personal_even_when_short():
    spans = detect_pii("Your OTP is 493821. Do not share it.")
    assert [(span.category, span.value) for span in spans] == [("otp", "493821")]


def test_detects_email_urls_and_short_links_but_redaction_preserves_urls():
    message = "Contact khang@example.ph or click https://bit.ly/claim-now."
    spans = detect_pii(message)

    assert [(span.category, span.value) for span in spans] == [
        ("email", "khang@example.ph"),
        ("url", "https://bit.ly/claim-now"),
    ]
    assert redact(message) == "Contact [REDACTED] or click https://bit.ly/claim-now."


def test_detects_government_id_and_account_number_context():
    message = "SSS No: 12-3456789-0; GCash account: 1234567890"
    spans = detect_pii(message)
    assert [(span.category, span.value) for span in spans] == [
        ("government_id", "12-3456789-0"),
        ("account_number", "1234567890"),
    ]


def test_overlapping_phone_and_numeric_matches_coalesce_to_one_phone_span():
    spans = detect_pii("09171234567")
    assert len(spans) == 1
    assert spans[0].category == "phone"
    assert spans[0].value == "09171234567"


def test_strictness_controls_unlabeled_long_numeric_runs():
    assert detect_pii("Order 12345678901", strict=False) == []
    assert detect_pii("Account no 12345678901", strict=False)[0].category == "account_number"


def test_span_offsets_and_non_pii_controls():
    message = "OTP: 493821; due 2026-11-01; pay ₱500"
    span = detect_pii(message)[0]
    assert message[span.start : span.end] == span.value == "493821"
    assert detect_pii("Meet me at 5pm; total is ₱500 on 2026-11-01") == []


def test_non_string_empty_and_placeholders_are_safe_controls():
    assert detect_pii("") == []
    assert detect_pii(None) == []  # type: ignore[arg-type]
    assert detect_pii("Example placeholder 00000000000") == []
    assert detect_pii("Sample 111-111-11111") == []
    assert detect_pii("00000000000", strict=False) == []


@pytest.mark.parametrize(
    "message,expected,category",
    [
        ("https://example.com/a,", "https://example.com/a", "url"),
        ("+63 917 123 4567", "+63 917 123 4567", "phone"),
        ("639171234567", "639171234567", "phone"),
        ("Call 09171234567 ref 12345678901", "09171234567", "phone"),
        ("Call 09171234567 ref 12345678901", "12345678901", "numeric_id"),
    ],
)
def test_detection_boundaries_preserve_exact_values(message, expected, category):
    spans = detect_pii(message)
    match = next(span for span in spans if span.category == category)
    assert message[match.start : match.end] == match.value == expected


def test_partial_overlap_coalescing_and_redaction(monkeypatch):
    import re

    from src import privacy

    monkeypatch.setattr(privacy.scrub, "GOVERNMENT_ID_RE", re.compile(r"AAA(?P<value>\d{3})"))
    monkeypatch.setattr(privacy.scrub, "SHORT_NUMERIC_RE", re.compile(r"\d{5}"))
    monkeypatch.setattr(privacy.scrub, "OTP_CONTEXT_RE", re.compile(r"OTP"))
    spans = privacy.scrub.detect_pii("xAAA12345 OTP", strict=False)
    assert [(span.category, span.value) for span in spans] == [("otp", "12345")]
    assert privacy.scrub.redact("xAAA12345 OTP", strict=False) == "xAAA[REDACTED] OTP"


def test_partial_overlap_merges_fragment_categories(monkeypatch):
    import re

    from src import privacy

    monkeypatch.setattr(privacy.scrub, "GOVERNMENT_ID_RE", re.compile(r"(?P<value>abcd)"))
    monkeypatch.setattr(privacy.scrub, "SHORT_NUMERIC_RE", re.compile(r"cdef"))
    monkeypatch.setattr(privacy.scrub, "OTP_CONTEXT_RE", re.compile(r"OTP"))
    spans = privacy.scrub.detect_pii("abcdef OTP", strict=False)
    assert [(span.category, span.start, span.end, span.value) for span in spans] == [("government_id", 0, 6, "abcdef")]
    assert privacy.scrub.redact("abcdef OTP", strict=False) == "[REDACTED] OTP"
