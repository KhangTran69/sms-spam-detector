from __future__ import annotations

import copy
import json
from pathlib import Path

from scripts.check_g1b_decisions import (
    apply_decisions,
    format_status,
    main,
    validate_decisions,
)

FIELDS = [
    "minimum_valid_cluster_fraction",
    "minimum_cluster_lower_bound.precision",
    "minimum_cluster_lower_bound.recall",
    "minimum_cluster_lower_bound.f1",
    "maximum_cluster_upper_bound.false_positive_rate",
    "maximum_cluster_upper_bound.false_negative_rate",
    "subgroup_error_gates",
    "annotation_quality_gates.spam_label",
    "annotation_quality_gates.scam_assessment",
]

PROPOSED_ANNOTATIONS = {
    "annotation_quality_gates.spam_label": {
        "minimum_pairs": 200,
        "minimum_agreement": 0.9,
        "minimum_kappa": 0.8,
        "rationale": "Two hundred double-labeled pairs with 0.90 agreement and 0.80 kappa.",
    },
    "annotation_quality_gates.scam_assessment": {
        "minimum_pairs": 200,
        "minimum_agreement": 0.85,
        "minimum_kappa": 0.7,
        "rationale": "Two hundred scam-assessment pairs with 0.85 agreement and 0.70 kappa.",
    },
}

PROPOSED_SUBGROUPS = [
    {
        "dimension": "language",
        "code": "en",
        "metric": "false_negative_rate",
        "minimum_groups": 4,
        "maximum_upper_bound": 0.2,
        "maximum_interval_width": 0.15,
    },
    {
        "dimension": "language",
        "code": "tl",
        "metric": "false_negative_rate",
        "minimum_groups": 4,
        "maximum_upper_bound": 0.2,
        "maximum_interval_width": 0.15,
    },
    {
        "dimension": "language",
        "code": "tl-en",
        "metric": "false_negative_rate",
        "minimum_groups": 4,
        "maximum_upper_bound": 0.2,
        "maximum_interval_width": 0.15,
    },
    {
        "dimension": "category",
        "code": "otp",
        "metric": "false_positive_rate",
        "minimum_groups": 4,
        "maximum_upper_bound": 0.08,
        "maximum_interval_width": 0.1,
    },
    {
        "dimension": "category",
        "code": "bank_alert",
        "metric": "false_positive_rate",
        "minimum_groups": 4,
        "maximum_upper_bound": 0.08,
        "maximum_interval_width": 0.1,
    },
    {
        "dimension": "category",
        "code": "delivery",
        "metric": "false_positive_rate",
        "minimum_groups": 4,
        "maximum_upper_bound": 0.08,
        "maximum_interval_width": 0.1,
    },
]

PROPOSED = {
    "minimum_valid_cluster_fraction": 0.8,
    "minimum_cluster_lower_bound.precision": 0.85,
    "minimum_cluster_lower_bound.recall": 0.8,
    "minimum_cluster_lower_bound.f1": 0.8,
    "maximum_cluster_upper_bound.false_positive_rate": 0.08,
    "maximum_cluster_upper_bound.false_negative_rate": 0.2,
    "subgroup_error_gates": PROPOSED_SUBGROUPS,
}


def _write(path: Path, payload: dict) -> Path:
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def _template() -> dict:
    return {
        "minimum_valid_cluster_fraction": None,
        "minimum_cluster_lower_bound": {"precision": None, "recall": None, "f1": None},
        "maximum_cluster_upper_bound": {"false_positive_rate": None, "false_negative_rate": None},
        "subgroup_error_gates": [
            {
                "dimension": "language",
                "code": "",
                "metric": "false_negative_rate",
                "minimum_groups": None,
                "maximum_upper_bound": None,
                "maximum_interval_width": None,
            },
            {
                "dimension": "category",
                "code": "",
                "metric": "false_positive_rate",
                "minimum_groups": None,
                "maximum_upper_bound": None,
                "maximum_interval_width": None,
            },
        ],
        "annotation_quality_gates": {
            "spam_label": {"minimum_pairs": None, "minimum_agreement": None, "minimum_kappa": None, "rationale": ""},
            "scam_assessment": {
                "minimum_pairs": None,
                "minimum_agreement": None,
                "minimum_kappa": None,
                "rationale": "",
            },
        },
    }


def _decisions() -> dict:
    decisions = []
    for field in FIELDS:
        proposed = copy.deepcopy(PROPOSED.get(field, PROPOSED_ANNOTATIONS.get(field)))
        decisions.append({"field": field, "proposed": proposed, "decision": None, "value": None, "reason": ""})
    return {
        "schema_version": 1,
        "as_of": "2026-12-03",
        "source_slate": "docs/templates/g1b-signoff-slate.md",
        "template": "docs/templates/consented-evaluation-plan.json",
        "owner": {"name": "", "date": None},
        "reviewer": {"name": "", "date": None},
        "decisions": decisions,
    }


def test_pending_real_record_is_valid_but_not_complete() -> None:
    root = Path(__file__).resolve().parents[1]
    assert main(["--decisions", str(root / "docs/templates/g1b-decisions.json")]) == 0
    assert (
        main(
            [
                "--decisions",
                str(root / "docs/templates/g1b-decisions.json"),
                "--require-complete",
            ]
        )
        == 1
    )


def test_complete_record_requires_applied_template(tmp_path: Path) -> None:
    decisions = _decisions()
    for decision in decisions["decisions"]:
        decision["decision"] = "accept"
        decision["value"] = None
    decisions["owner"] = {"name": "Owner", "date": "2026-12-03"}
    decisions["reviewer"] = {"name": "Reviewer", "date": "2026-12-03"}

    template = _template()
    assert validate_decisions(decisions, template) == []
    findings = validate_decisions(decisions, template, require_complete=True)
    assert any(item.startswith("template_not_applied:") for item in findings)

    applied = apply_decisions(template, decisions)
    assert validate_decisions(decisions, applied, require_complete=True) == []


def test_malformed_fields_fail(tmp_path: Path) -> None:
    decisions = _decisions()
    decisions["decisions"][0]["field"] = "unknown.field"
    assert any(item.startswith("unknown_field:") for item in validate_decisions(decisions, _template()))

    decisions = _decisions()
    decisions["decisions"].append(dict(decisions["decisions"][0]))
    assert any(item.startswith("duplicate_field:") for item in validate_decisions(decisions, _template()))


def test_invalid_proposals_fail() -> None:
    decisions = _decisions()
    decisions["decisions"][0]["proposed"] = 0
    assert any(item.startswith("invalid_fraction:") for item in validate_decisions(decisions, _template()))

    decisions = _decisions()
    decisions["decisions"][-2]["proposed"]["minimum_kappa"] = None
    assert any(item.startswith("invalid_annotation_gates:") for item in validate_decisions(decisions, _template()))

    decisions = _decisions()
    decisions["decisions"][-1]["proposed"]["rationale"] = "short"
    assert any(item.startswith("invalid_annotation_gates:") for item in validate_decisions(decisions, _template()))


def test_amend_and_decline_require_reasons() -> None:
    decisions = _decisions()
    decisions["decisions"][0]["decision"] = "amend"
    decisions["decisions"][0]["value"] = 0.75
    decisions["decisions"][0]["reason"] = ""
    assert any(item.startswith("amend_without_reason:") for item in validate_decisions(decisions, _template()))

    decisions = _decisions()
    decisions["decisions"][0]["decision"] = "decline"
    decisions["decisions"][0]["reason"] = ""
    assert any(item.startswith("decline_without_reason:") for item in validate_decisions(decisions, _template()))


def test_apply_never_modifies_the_source_template(tmp_path: Path) -> None:
    template_path = tmp_path / "plan.json"
    template_path.write_text(json.dumps(_template()), encoding="utf-8")
    before = template_path.read_bytes()
    decisions = _decisions()
    for decision in decisions["decisions"]:
        decision["decision"] = "accept"
    decisions["owner"] = {"name": "Owner", "date": "2026-12-03"}
    decisions["reviewer"] = {"name": "Reviewer", "date": "2026-12-03"}
    output = tmp_path / "candidate.json"
    assert (
        main(
            [
                "--decisions",
                str(_write(tmp_path / "decisions.json", decisions)),
                "--template",
                str(template_path),
                "--apply",
                str(output),
            ]
        )
        == 0
    )
    assert template_path.read_bytes() == before
    assert json.loads(output.read_text(encoding="utf-8"))["minimum_valid_cluster_fraction"] == 0.8


def test_status_never_prints_rationale_text() -> None:
    decisions = _decisions()
    rendered = format_status(decisions, _template())
    assert "Two hundred" not in rendered
    assert "minimum_valid_cluster_fraction" in rendered


def test_apply_refuses_to_overwrite_the_source_template(tmp_path: Path) -> None:
    template_path = tmp_path / "plan.json"
    template_path.write_text(json.dumps(_template()), encoding="utf-8")
    before = template_path.read_bytes()
    decisions = _decisions()
    for decision in decisions["decisions"]:
        decision["decision"] = "accept"
    decisions["owner"] = {"name": "Owner", "date": "2026-12-03"}
    decisions["reviewer"] = {"name": "Reviewer", "date": "2026-12-03"}
    assert (
        main(
            [
                "--decisions",
                str(_write(tmp_path / "decisions.json", decisions)),
                "--template",
                str(template_path),
                "--apply",
                str(template_path),
            ]
        )
        == 2
    )
    assert template_path.read_bytes() == before


def test_template_prefilled_without_decision_is_a_finding(tmp_path: Path) -> None:
    decisions = _decisions()
    template = _template()
    template["minimum_valid_cluster_fraction"] = 0.8
    findings = validate_decisions(decisions, template)
    assert any(
        item.startswith("template_prefilled_without_decision: minimum_valid_cluster_fraction") for item in findings
    )


def test_declined_complete_record_passes_require_complete(tmp_path: Path, capsys) -> None:
    decisions = _decisions()
    for index, decision in enumerate(decisions["decisions"]):
        if index == 0:
            decision["decision"] = "decline"
            decision["reason"] = "No bound on this dimension for this gate."
        else:
            decision["decision"] = "accept"
    decisions["owner"] = {"name": "Owner", "date": "2026-12-03"}
    decisions["reviewer"] = {"name": "Reviewer", "date": "2026-12-03"}
    applied = apply_decisions(_template(), decisions)
    assert (
        main(
            [
                "--decisions",
                str(_write(tmp_path / "decisions.json", decisions)),
                "--template",
                str(_write(tmp_path / "template.json", applied)),
                "--require-complete",
            ]
        )
        == 0
    )
    assert "decline_requires_evaluator_check" in capsys.readouterr().err
