from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import check_model_card  # noqa: E402

from src.features import FEATURE_VERSION  # noqa: E402
from src.predict import ARTIFACT_SCHEMA_VERSION  # noqa: E402

CARD = """# Model Card

Reviewed model: `spam_detector_v1-2026-11-28` (feature version 2.2.0; artifact schema 2).
"""


def test_parse_reviewed_model():
    parsed = check_model_card.parse_reviewed_model(CARD)

    assert parsed == check_model_card.ReviewedModel("spam_detector_v1-2026-11-28", "2.2.0", 2)


def test_missing_reviewed_model_line_is_reported():
    findings = check_model_card.model_card_findings(
        "# Model Card\n",
        expected_feature_version="2.2.0",
        expected_artifact_schema_version=2,
    )

    assert findings and "no reviewed-model line" in findings[0]


def test_feature_version_mismatch_is_reported():
    findings = check_model_card.model_card_findings(
        CARD,
        expected_feature_version="9.9.9",
        expected_artifact_schema_version=2,
    )

    assert any("feature version" in finding for finding in findings)


def test_artifact_schema_mismatch_is_reported():
    findings = check_model_card.model_card_findings(
        CARD,
        expected_feature_version="2.2.0",
        expected_artifact_schema_version=99,
    )

    assert any("artifact schema" in finding for finding in findings)


def test_served_version_is_optional():
    findings = check_model_card.model_card_findings(
        CARD,
        expected_feature_version="2.2.0",
        expected_artifact_schema_version=2,
        served_version=None,
    )

    assert findings == []


def test_matching_served_version_passes():
    findings = check_model_card.model_card_findings(
        CARD,
        expected_feature_version="2.2.0",
        expected_artifact_schema_version=2,
        served_version="spam_detector_v1-2026-11-28",
    )

    assert findings == []


def test_served_version_mismatch_is_reported():
    findings = check_model_card.model_card_findings(
        CARD,
        expected_feature_version="2.2.0",
        expected_artifact_schema_version=2,
        served_version="other-model",
    )

    assert any("served model_version" in finding for finding in findings)


def test_cli_fails_on_served_mismatch(tmp_path, capsys):
    card = tmp_path / "MODEL_CARD.md"
    card.write_text(CARD, encoding="utf-8")

    assert check_model_card.main(["--card", str(card), "--served-version", "other-model"]) == 1
    assert "served model_version" in capsys.readouterr().err


def test_current_card_matches_code():
    text = (check_model_card.ROOT / "docs" / "MODEL_CARD.md").read_text(encoding="utf-8")

    assert (
        check_model_card.model_card_findings(
            text,
            expected_feature_version=FEATURE_VERSION,
            expected_artifact_schema_version=ARTIFACT_SCHEMA_VERSION,
        )
        == []
    )
