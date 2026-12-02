"""Verify the MODEL_CARD reviewed-model line against the code and a served model.

The card's machine-readable line records the reviewed artifact, feature
version, and artifact schema. The CLI compares those against the src
constants and an optional served model version. Output prints file and
line-level findings only, never message data.
"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:  # pragma: no cover - guard against odd cwd
    sys.path.insert(0, str(ROOT))

from src.features import FEATURE_VERSION  # noqa: E402
from src.predict import ARTIFACT_SCHEMA_VERSION  # noqa: E402

REVIEWED_MODEL_RE = re.compile(
    r"^Reviewed model:\s*`(?P<model_version>[^`]+)`\s*"
    r"\(feature version (?P<feature_version>[^;)]+);\s*artifact schema (?P<artifact_schema_version>\d+)\)\.?\s*$",
    re.MULTILINE,
)


@dataclass(frozen=True)
class ReviewedModel:
    model_version: str
    feature_version: str
    artifact_schema_version: int


def parse_reviewed_model(card_text: str) -> ReviewedModel | None:
    match = REVIEWED_MODEL_RE.search(card_text)
    if match is None:
        return None
    return ReviewedModel(
        model_version=match.group("model_version"),
        feature_version=match.group("feature_version"),
        artifact_schema_version=int(match.group("artifact_schema_version")),
    )


def model_card_findings(
    card_text: str,
    *,
    expected_feature_version: str,
    expected_artifact_schema_version: int,
    served_version: str | None = None,
) -> list[str]:
    parsed = parse_reviewed_model(card_text)
    if parsed is None:
        return ["no reviewed-model line in docs/MODEL_CARD.md"]
    findings: list[str] = []
    if parsed.feature_version != expected_feature_version:
        findings.append(
            f"reviewed feature version is {parsed.feature_version!r}, expected {expected_feature_version!r}"
        )
    if parsed.artifact_schema_version != expected_artifact_schema_version:
        findings.append(
            f"reviewed artifact schema is {parsed.artifact_schema_version}, expected {expected_artifact_schema_version}"
        )
    if served_version is not None and parsed.model_version != served_version:
        findings.append(f"served model_version is {served_version!r}, reviewed model is {parsed.model_version!r}")
    return findings


def current_card_findings(card_text: str, *, served_version: str | None = None) -> list[str]:
    return model_card_findings(
        card_text,
        expected_feature_version=FEATURE_VERSION,
        expected_artifact_schema_version=ARTIFACT_SCHEMA_VERSION,
        served_version=served_version,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--card", type=Path, default=ROOT / "docs" / "MODEL_CARD.md")
    parser.add_argument("--served-version", default=None, help="model version served by a running API")
    parser.add_argument("--expected-feature-version", default=FEATURE_VERSION)
    parser.add_argument("--expected-artifact-schema-version", type=int, default=ARTIFACT_SCHEMA_VERSION)
    args = parser.parse_args(argv)
    try:
        card_text = args.card.read_text(encoding="utf-8")
    except OSError as exc:
        print(f"error: cannot read model card ({type(exc).__name__}): {args.card}", file=sys.stderr)
        return 2
    findings = model_card_findings(
        card_text,
        expected_feature_version=args.expected_feature_version,
        expected_artifact_schema_version=args.expected_artifact_schema_version,
        served_version=args.served_version,
    )
    for finding in findings:
        print(f"model card finding: {finding}", file=sys.stderr)
    if findings:
        return 1
    print("Model card consistency check passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
