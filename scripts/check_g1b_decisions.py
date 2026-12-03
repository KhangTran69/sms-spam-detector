"""Check the G1b decision record against the consented evaluation plan.

The G1b gate closes when the owner and reviewer decide every numerical field
of the consented evaluation plan and the accepted values are written into the
template. This guard validates the decision record (proposals, amendments,
declines, signatures) against the evaluator's own value rules. It records
decisions; it never makes them.
"""

from __future__ import annotations

import argparse
import copy
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:  # pragma: no cover - guard against odd cwd
    sys.path.insert(0, str(ROOT))

from src.public_evaluation import _valid_annotation_gates, _valid_subgroup_gates  # noqa: E402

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
DECISION_STATES = {None, "accept", "amend", "decline"}
_FINDING_PREFIX = "g1b:"


def load_decisions(path: Path) -> dict[str, Any]:
    """Load the decision record as a plain dict."""
    return json.loads(path.read_text(encoding="utf-8"))


def _is_fraction(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and 0 <= value <= 1


def _valid_annotation_record(gates: Any) -> bool:
    """Delegate to the evaluator's own annotation-gate validator.

    The decision record stores one gate per field; the evaluator validates a
    two-gate dict. Merge the single gate with an empty placeholder for the
    other field so the evaluator's own rules decide the outcome.
    """
    placeholder = {
        "minimum_pairs": 2,
        "minimum_agreement": 0.0,
        "minimum_kappa": 0.0,
        "rationale": "neutral placeholder gate",
    }
    merged: dict[str, Any] = {}
    for name in ("spam_label", "scam_assessment"):
        merged[name] = gates.get(name, placeholder)
    return _valid_annotation_gates(merged)


def _valid_subgroup_record(gates: Any) -> bool:
    """Delegate to the evaluator's own subgroup-gate validator."""
    return _valid_subgroup_gates(gates)


def _value_valid(field: str, value: Any) -> tuple[bool, str]:
    """Validate a proposed or amended value against the evaluator's rules."""
    if field == "minimum_valid_cluster_fraction":
        return _is_fraction(value) and value > 0, "invalid_fraction"
    if field.startswith("minimum_cluster_lower_bound."):
        return _is_fraction(value), "invalid_lower_bound"
    if field.startswith("maximum_cluster_upper_bound."):
        return _is_fraction(value), "invalid_upper_bound"
    if field == "subgroup_error_gates":
        return _valid_subgroup_record(value), "invalid_subgroup_gates"
    if field == "annotation_quality_gates.spam_label":
        return _valid_annotation_record({"spam_label": value}), "invalid_annotation_gates"
    if field == "annotation_quality_gates.scam_assessment":
        return _valid_annotation_record({"scam_assessment": value}), "invalid_annotation_gates"
    return False, "unknown_field"


def _template_field_empty(field: str, value: Any) -> bool:
    """A field is empty while a decision is pending."""
    if value is None or value == "":
        return True
    if isinstance(value, list) and field == "subgroup_error_gates":
        return all(
            isinstance(row, dict)
            and row.get("code") == ""
            and row.get("minimum_groups") is None
            and row.get("maximum_upper_bound") is None
            and row.get("maximum_interval_width") is None
            for row in value
        )
    if isinstance(value, dict) and field.startswith("annotation_quality_gates."):
        return value.get("minimum_pairs") is None and value.get("rationale") == ""
    return False


def _lookup_template(template: dict[str, Any], dotted: str) -> Any:
    """Read a dotted path from the template (e.g. minimum_cluster_lower_bound.precision)."""
    current: Any = template
    for part in dotted.split("."):
        if not isinstance(current, dict) or part not in current:
            return None
        current = current[part]
    return current


def validate_decisions(
    decisions: dict[str, Any],
    template: dict[str, Any],
    *,
    require_complete: bool = False,
) -> list[str]:
    """Validate the decision record. Findings carry stable prefixes."""
    findings: list[str] = []

    record_fields = [decision.get("field") for decision in decisions.get("decisions", [])]
    seen: set[str] = set()
    for field in record_fields:
        if field in seen:
            findings.append(f"duplicate_field: {field}")
        seen.add(field)
    if set(record_fields) != set(FIELDS):
        missing = sorted(set(FIELDS) - set(record_fields))
        extra = sorted(set(record_fields) - set(FIELDS))
        if missing:
            findings.append(f"missing_field: {','.join(missing)}")
        if extra:
            findings.append(f"unknown_field: {','.join(extra)}")

    decided_any = any(decision.get("decision") is not None for decision in decisions.get("decisions", []))
    owner = decisions.get("owner", {})
    reviewer = decisions.get("reviewer", {})
    if decided_any and (not isinstance(owner, dict) or not owner.get("name") or not owner.get("date")):
        findings.append("owner_unsigned: decisions exist without an owner signature")
    for identity, label in ((owner, "owner"), (reviewer, "reviewer")):
        if not isinstance(identity, dict):
            continue
        name = identity.get("name")
        date_value = identity.get("date")
        if (name is None) != (date_value is None) and name != "":
            findings.append(f"partial_{label}_block: name or date set without the other")

    for decision in decisions.get("decisions", []):
        field = decision.get("field")
        if field not in FIELDS:
            continue
        if decision.get("decision") is None:
            template_value = _lookup_template(template, field)
            if not _template_field_empty(field, template_value):
                findings.append(f"template_prefilled_without_decision: {field}")
        proposed = decision.get("proposed")
        decision_state = decision.get("decision")
        value = decision.get("value")
        reason = decision.get("reason")

        if decision_state not in DECISION_STATES:
            findings.append(f"invalid_decision_state: {field} state={decision_state!r}")
            continue

        if proposed is not None:
            valid, prefix = _value_valid(field, proposed)
            if not valid:
                findings.append(f"{prefix}: {field} proposed value fails the evaluator's rules")

        if decision_state is None:
            continue

        if decision_state == "accept":
            if value is not None:
                findings.append(f"accept_with_value: {field}")
        elif decision_state == "amend":
            if value is None:
                findings.append(f"amend_without_value: {field}")
            else:
                valid, prefix = _value_valid(field, value)
                if not valid:
                    findings.append(f"{prefix}: {field} amended value fails the evaluator's rules")
            if not isinstance(reason, str) or not reason.strip():
                findings.append(f"amend_without_reason: {field}")
        elif decision_state == "decline":
            if value is not None:
                findings.append(f"decline_with_value: {field}")
            if not isinstance(reason, str) or not reason.strip():
                findings.append(f"decline_without_reason: {field}")

    if require_complete:
        for decision in decisions.get("decisions", []):
            field = decision.get("field")
            if decision.get("decision") is None:
                findings.append(f"pending_field: {field}")
        if not isinstance(owner, dict) or not owner.get("name") or not owner.get("date"):
            findings.append("owner_unsigned: completion requires an owner signature")
        if not isinstance(reviewer, dict) or not reviewer.get("name") or not reviewer.get("date"):
            findings.append("reviewer_unsigned: completion requires a reviewer signature")
        for decision in decisions.get("decisions", []):
            field = decision.get("field")
            state = decision.get("decision")
            if state not in ("accept", "amend"):
                continue
            effective = effective_value(decision)
            if effective != _lookup_template(template, field):
                findings.append(f"template_not_applied: {field}")
    return findings


def effective_value(decision: dict[str, Any]) -> Any:
    """The value a decision takes effect on: proposed for accept, value for amend."""
    state = decision.get("decision")
    if state == "amend":
        return decision.get("value")
    if state == "accept":
        return decision.get("proposed")
    return None


def apply_decisions(template: dict[str, Any], decisions: dict[str, Any]) -> dict[str, Any]:
    """Deep-copy the template and write accepted/amended values into it."""
    applied = copy.deepcopy(template)
    for decision in decisions.get("decisions", []):
        state = decision.get("decision")
        if state not in ("accept", "amend"):
            continue
        field = decision.get("field")
        value = effective_value(decision)
        if value is None:
            continue
        parts = field.split(".")
        current = applied
        for part in parts[:-1]:
            current = current[part]
        current[parts[-1]] = value
    return applied


def format_status(decisions: dict[str, Any], template: dict[str, Any]) -> str:
    """Render a message-free readiness summary."""
    decided = [decision for decision in decisions.get("decisions", []) if decision.get("decision") is not None]
    pending = [
        decision.get("field", "<missing>")
        for decision in decisions.get("decisions", [])
        if decision.get("decision") is None
    ]
    lines = [f"G1b: {len(decided)}/{len(decisions.get('decisions', []))} decided"]
    if pending:
        lines.append("pending: " + ",".join(pending))
    owner = decisions.get("owner", {})
    reviewer = decisions.get("reviewer", {})
    lines.append(f"owner_signed={bool(owner.get('name'))} reviewer_signed={bool(reviewer.get('name'))}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check the G1b decision record against the evaluation plan")
    parser.add_argument("--decisions", default=str(ROOT / "docs" / "templates" / "g1b-decisions.json"))
    parser.add_argument("--template", default=str(ROOT / "docs" / "templates" / "consented-evaluation-plan.json"))
    parser.add_argument("--require-complete", action="store_true", help="refuse while any field is pending")
    parser.add_argument("--apply", metavar="PATH", help="write a completed candidate plan to PATH")
    args = parser.parse_args(argv)

    findings: list[str] = []
    try:
        decisions = load_decisions(Path(args.decisions))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"{_FINDING_PREFIX} decisions_unreadable: {exc}", file=sys.stderr)
        return 1
    try:
        template = load_decisions(Path(args.template))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"{_FINDING_PREFIX} template_unreadable: {exc}", file=sys.stderr)
        return 1

    findings.extend(validate_decisions(decisions, template, require_complete=args.require_complete))

    if args.apply:
        if any(decision.get("decision") is None for decision in decisions.get("decisions", [])):
            findings.append("apply_refused: pending decisions remain")
        output_path = Path(args.apply).resolve()
        template_path_resolved = Path(args.template).resolve()
        if output_path == template_path_resolved or output_path.is_relative_to((ROOT / "docs" / "templates").resolve()):
            findings.append("apply_refused_unsafe_path: refuses to write the source template")
        if not findings:
            applied = apply_decisions(template, decisions)
            output_path.write_text(json.dumps(applied, indent=2, sort_keys=True) + "\n", encoding="utf-8")
            print(str(output_path))
            return 0
        for finding in findings:
            print(f"{_FINDING_PREFIX} {finding}", file=sys.stderr)
        return 2 if any("unsafe" in f for f in findings) else 1

    for finding in findings:
        print(f"{_FINDING_PREFIX} {finding}", file=sys.stderr)
    warnings = [
        f"decline_requires_evaluator_check: {decision.get('field')}"
        for decision in decisions.get("decisions", [])
        if decision.get("decision") == "decline"
    ]
    for warning in warnings:
        print(f"{_FINDING_PREFIX} {warning}", file=sys.stderr)
    if not findings:
        print(format_status(decisions, template))
    return 1 if findings else 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
