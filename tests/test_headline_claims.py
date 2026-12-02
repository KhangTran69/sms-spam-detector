from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import check_headline_claims  # noqa: E402


def test_guard_flags_unsupported_headline_without_echoing_it(tmp_path, capsys):
    headline = "DO_NOT_ECHO_SMS: 99% accurate Philippine scam detector"
    document = tmp_path / "README.md"
    document.write_text(f"# {headline}\n", encoding="utf-8")

    status = check_headline_claims.main([str(document)])

    captured = capsys.readouterr()
    assert status == 1
    assert "unsupported performance claim" in captured.err
    assert str(document) in captured.err
    assert headline not in captured.out + captured.err
    assert "DO_NOT_ECHO_SMS" not in captured.out + captured.err


def test_guard_allows_explicit_evidence_limit_headlines(tmp_path):
    document = tmp_path / "MODEL_CARD.md"
    document.write_text("# No real-world accuracy is established\n", encoding="utf-8")

    assert check_headline_claims.main([str(document)]) == 0


def test_unrelated_negation_does_not_hide_accuracy_claim(tmp_path, capsys):
    document = tmp_path / "README.md"
    document.write_text("# No setup needed: 99% accurate detector\n", encoding="utf-8")

    assert check_headline_claims.main([str(document)]) == 1
    assert "unsupported performance claim" in capsys.readouterr().err


def test_explicit_disclaimer_does_not_hide_second_claim_in_same_headline(tmp_path, capsys):
    document = tmp_path / "README.md"
    document.write_text("# No real-world accuracy is established; 99% accurate detector\n", encoding="utf-8")

    assert check_headline_claims.main([str(document)]) == 1
    assert "unsupported performance claim" in capsys.readouterr().err


def test_guard_flags_unqualified_accurate_detector_claim(tmp_path, capsys):
    document = tmp_path / "README.md"
    document.write_text("# Highly accurate SMS detector\n", encoding="utf-8")

    assert check_headline_claims.main([str(document)]) == 1
    assert "unsupported performance claim" in capsys.readouterr().err


def test_guard_allows_directly_disclaimed_generic_accuracy_claim(tmp_path):
    document = tmp_path / "MODEL_CARD.md"
    document.write_text("# Not a highly accurate SMS detector\n", encoding="utf-8")

    assert check_headline_claims.main([str(document)]) == 0


def test_current_public_headlines_pass_guard(capsys):
    assert check_headline_claims.main([]) == 0
    assert "claim" not in capsys.readouterr().err.lower()


def test_prose_accuracy_claim_is_flagged(tmp_path, capsys):
    document = tmp_path / "README.md"
    document.write_text(
        "# Project\n\nThe detector is 99% accurate.\n",
        encoding="utf-8",
    )

    assert check_headline_claims.main([str(document)]) == 1
    assert "unsupported performance claim" in capsys.readouterr().err


def test_unrelated_negation_does_not_hide_prose_claim(tmp_path, capsys):
    document = tmp_path / "README.md"
    document.write_text(
        "# Project\n\nThere is no setup step; the detector has high accuracy.\n",
        encoding="utf-8",
    )

    assert check_headline_claims.main([str(document)]) == 1
    assert "unsupported performance claim" in capsys.readouterr().err


def test_disclaimer_for_one_claim_does_not_hide_another(tmp_path, capsys):
    document = tmp_path / "README.md"
    document.write_text(
        "# Project\n\nThe score is not a fraud probability, and the detector is 99% accurate.\n",
        encoding="utf-8",
    )

    assert check_headline_claims.main([str(document)]) == 1
    assert "unsupported performance claim" in capsys.readouterr().err


def test_list_item_disclaimer_does_not_hide_next_item_claim(tmp_path, capsys):
    document = tmp_path / "README.md"
    document.write_text(
        "# Project\n\n- The score is not a fraud probability.\n- The detector is 99% accurate.\n",
        encoding="utf-8",
    )

    assert check_headline_claims.main([str(document)]) == 1
    assert "unsupported performance claim" in capsys.readouterr().err


def test_narrow_prose_disclaimers_pass(tmp_path):
    for sentence in (
        "Not a fraud probability.",
        "Neither is real-world Philippine accuracy.",
        "This cannot establish representative Philippine performance.",
        "No number is ever a fraud probability.",
    ):
        document = tmp_path / "README.md"
        document.write_text(f"# Project\n\n{sentence}\n", encoding="utf-8")

        assert check_headline_claims.main([str(document)]) == 0, sentence


def test_html_h2_claim_is_flagged(tmp_path, capsys):
    document = tmp_path / "index.html"
    document.write_text(
        "<html><body><h2>99% accurate SMS detector</h2></body></html>",
        encoding="utf-8",
    )

    assert check_headline_claims.main([str(document)]) == 1
    assert "unsupported performance claim" in capsys.readouterr().err


def test_html_meta_description_claim_is_flagged(tmp_path, capsys):
    document = tmp_path / "index.html"
    document.write_text(
        '<html><head><meta name="description" content="99% accurate SMS detector"></head></html>',
        encoding="utf-8",
    )

    assert check_headline_claims.main([str(document)]) == 1
    assert "unsupported performance claim" in capsys.readouterr().err


def test_fenced_heading_is_not_a_claim(tmp_path):
    document = tmp_path / "README.md"
    document.write_text(
        "# Project\n\n" + chr(96) * 3 + "\n# 99% accurate SMS detector\n" + chr(96) * 3 + "\n",
        encoding="utf-8",
    )

    assert check_headline_claims.main([str(document)]) == 0


def test_table_row_is_not_scanned_as_prose(tmp_path):
    document = tmp_path / "README.md"
    document.write_text(
        "# Project\n\n| Detector | 99% accurate |\n|---|---|\n",
        encoding="utf-8",
    )

    assert check_headline_claims.main([str(document)]) == 0


def test_html_script_text_is_not_scanned(tmp_path):
    document = tmp_path / "index.html"
    document.write_text(
        '<html><body><script>const copy = "99% accurate SMS detector";</script></body></html>',
        encoding="utf-8",
    )

    assert check_headline_claims.main([str(document)]) == 0
