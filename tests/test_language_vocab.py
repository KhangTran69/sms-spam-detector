"""The canonical language vocabulary and the status-report seam it closes.

Synthetic codes only; no message text is involved. These tests pin the one
thing the repository previously had four of: the meaning of a language label.
"""

from __future__ import annotations

import json

import pytest

from src.language_vocab import (
    DEFAULT_CANONICAL_LANGUAGE,
    LANGUAGE_EQUIVALENTS,
    NORMALIZABLE_CODES,
    PLAN_LANGUAGES,
    canonical_language,
)


def test_plan_languages_are_fixed_points() -> None:
    for code in PLAN_LANGUAGES:
        assert canonical_language(code) == code


@pytest.mark.parametrize(
    ("code", "expected"),
    [
        ("fil", "tl"),
        ("Filipino", "tl"),
        ("TAGALOG", "tl"),
        ("taglish", "tl-en"),
        ("Eng", "en"),
        ("english", "en"),
    ],
)
def test_equivalents_fold_case_insensitively(code: str, expected: str) -> None:
    assert canonical_language(code) == expected


def test_every_equivalent_targets_a_plan_language() -> None:
    assert set(LANGUAGE_EQUIVALENTS.values()) == set(PLAN_LANGUAGES)


def test_normalizable_codes_are_the_non_canonical_spellings() -> None:
    assert "fil" in NORMALIZABLE_CODES
    assert "taglish" in NORMALIZABLE_CODES
    for code in NORMALIZABLE_CODES:
        assert code not in PLAN_LANGUAGES
        assert LANGUAGE_EQUIVALENTS[code] in PLAN_LANGUAGES


def test_unseen_codes_stay_visible_instead_of_being_guessed() -> None:
    assert canonical_language("ceb") == "ceb"
    assert canonical_language("other_or_unknown") == "other_or_unknown"
    assert canonical_language(None) == ""
    assert canonical_language("  ") == ""
    assert canonical_language("TL-EN") == "tl-en"


def test_blank_and_whitespace_codes_are_not_silently_mapped() -> None:
    assert canonical_language("  En  ") == "en"
    assert canonical_language("") == ""


def test_default_is_the_ratified_plan_vocabulary() -> None:
    assert DEFAULT_CANONICAL_LANGUAGE in PLAN_LANGUAGES


def test_mapping_is_json_serialisable_for_the_run_manifest() -> None:
    payload = json.dumps({"mapping": LANGUAGE_EQUIVALENTS, "canonical": DEFAULT_CANONICAL_LANGUAGE})
    assert "taglish" in payload


def _load_pilot_status():
    import importlib.util
    import sys
    from pathlib import Path

    script = Path(__file__).resolve().parents[1] / "scripts" / "pilot_status.py"
    spec = importlib.util.spec_from_file_location("pilot_status_under_test", script)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_normalization_preview_folds_alternate_spellings_into_plan_cells() -> None:
    module = _load_pilot_status()
    # fil folds into tl, taglish into tl-en. Folded totals: tl = 5 + 1 = 6
    # (minimum 10, still short), tl-en = 12 + 3 = 15 (minimum 10, met).
    preview = module._normalization_preview(
        {"en": 5, "fil": 1, "tl": 5, "taglish": 12, "tl-en": 3},
        {"en": 10, "tl": 10, "tl-en": 10},
    )
    assert preview["folded"] == {"tl": 1, "tl-en": 12}
    assert preview["would_meet"] == ["tl-en"]
    assert preview["would_still_need"]["tl"] == 4
    assert "en" in preview["would_still_need"]


def test_normalization_preview_is_empty_when_no_alternate_spellings_exist() -> None:
    module = _load_pilot_status()
    preview = module._normalization_preview({"en": 5, "tl": 5}, {"en": 10, "tl": 10})
    assert preview["folded"] == {}
    assert preview["would_meet"] == []

