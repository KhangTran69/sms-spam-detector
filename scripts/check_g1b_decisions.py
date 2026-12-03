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
import os
import sys
from datetime import date
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:  # pragma: no cover - guard against odd cwd
    sys.path.insert(0, str(ROOT))

from src.evaluation_plan import draft_rule_blockers, valid_annotation_gates, valid_subgroup_gates  # noqa: E402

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


MAX_RECORD_BYTES = 256 * 1024


def _unique_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate decision field")
        result[key] = value
    return result


def load_decisions(path: Path) -> dict[str, Any]:
    """Read bounded, unambiguous decision metadata, never a dataset."""
    if not path.is_file():
        raise ValueError("Expected regular file")
    with path.open("rb") as handle:
        raw = handle.read(MAX_RECORD_BYTES + 1)
    if len(raw) > MAX_RECORD_BYTES:
        raise ValueError("Decision metadata exceeds limit")
    result = json.loads(raw, object_pairs_hook=_unique_keys)
    if not isinstance(result, dict):
        raise ValueError("Expected decision object")
    return result


def _signature_valid(identity: Any) -> bool:
    if not isinstance(identity, dict):
        return False
    name, signed_at = identity.get("name"), identity.get("date")
    if not isinstance(name, str) or not name.strip() or not isinstance(signed_at, str):
        return False
    try:
        return date.fromisoformat(signed_at).isoformat() == signed_at
    except ValueError:
        return False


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
    return valid_annotation_gates(merged)


def _valid_subgroup_record(gates: Any) -> bool:
    """Delegate to the evaluator's own subgroup-gate validator."""
    return valid_subgroup_gates(gates)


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

    rows = decisions.get("decisions")
    if type(decisions.get("schema_version")) is not int or decisions["schema_version"] != 1:
        findings.append("invalid_decision_schema")
    if not isinstance(rows, list) or any(
        not isinstance(row, dict) or not isinstance(row.get("field"), str) for row in rows
    ):
        return [*findings, "malformed_decision_rows"]
    record_fields = [decision.get("field") for decision in rows]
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
    if decided_any and not _signature_valid(owner):
        findings.append("owner_unsigned: decisions exist without an owner signature")
    for identity, label in ((owner, "owner"), (reviewer, "reviewer")):
        if not isinstance(identity, dict):
            findings.append(f"invalid_{label}_block")
            continue
        if (identity.get("name") or identity.get("date")) and not _signature_valid(identity):
            findings.append(f"partial_{label}_block: invalid name or date")
    if (
        _signature_valid(owner)
        and _signature_valid(reviewer)
        and owner["name"].strip().casefold() == reviewer["name"].strip().casefold()
    ):
        findings.append("reviewer_not_independent")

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

        if decision_state is not None and (
            not isinstance(decision_state, str) or decision_state not in DECISION_STATES
        ):
            findings.append(f"invalid_decision_state: {field}")
            continue

        if proposed is not None:
            valid, prefix = _value_valid(field, proposed)
            if not valid:
                findings.append(f"{prefix}: {field} proposed value fails the evaluator's rules")

        if decision_state is None:
            continue

        if decision_state == "accept":
            if proposed is None:
                findings.append(f"accept_without_proposal: {field}")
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
        if not _signature_valid(owner):
            findings.append("owner_unsigned: completion requires an owner signature")
        if not _signature_valid(reviewer):
            findings.append("reviewer_unsigned: completion requires a reviewer signature")
        for decision in decisions.get("decisions", []):
            field = decision.get("field")
            state = decision.get("decision")
            if state == "decline":
                findings.append(f"decline_requires_evaluator_check: {field}")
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
    except (OSError, ValueError, RecursionError):
        print(f"{_FINDING_PREFIX} decisions_unreadable", file=sys.stderr)
        return 1
    try:
        template = load_decisions(Path(args.template))
    except (OSError, ValueError, RecursionError):
        print(f"{_FINDING_PREFIX} template_unreadable", file=sys.stderr)
        return 1

    findings.extend(validate_decisions(decisions, template, require_complete=args.require_complete and not args.apply))

    if args.apply and not findings:
        # Do not edit or clone an already registered or sealed evaluation plan.
        if (
            type(template.get("schema_version")) is not int
            or template["schema_version"] != 2
            or template.get("registered_at") is not None
            or template.get("test_split_sealed", False) is not False
            or template.get("campaign_overlap_checked", False) is not False
            or any(
                template.get(key)
                for key in (
                    "dataset_sha256",
                    "training_dataset_sha256",
                    "training_membership_sha256",
                    "test_membership_sha256",
                    "model_sha256",
                    "model_version",
                )
            )
            or template.get("decision_threshold") is not None
        ):
            print(f"{_FINDING_PREFIX} apply_refused_registered_or_invalid_template", file=sys.stderr)
            return 1
        # A candidate output is not a signed registration. Require the completed
        # record and the same numerical draft rules as the sealed evaluator.
        try:
            applied = apply_decisions(template, decisions)
        except (KeyError, TypeError, AttributeError):
            findings.append("apply_refused_invalid_template")
        else:
            findings.extend(validate_decisions(decisions, applied, require_complete=True))
            findings.extend(draft_rule_blockers(applied))
            output_path = Path(args.apply)
            try:
                resolved = output_path.resolve()
                if resolved == Path(args.template).resolve() or resolved.is_relative_to(ROOT):
                    findings.append("apply_refused_unsafe_path")
                if resolved == Path(args.decisions).resolve():
                    findings.append("apply_refused_unsafe_path")
                if not findings:
                    # Exclusive creation protects other plans, decisions and
                    # existing symlinks. The operator supplies a private directory.
                    encoded = (json.dumps(applied, indent=2, sort_keys=True, allow_nan=False) + "\n").encode("utf-8")
                    descriptor = os.open(output_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                    try:
                        with os.fdopen(descriptor, "wb") as handle:
                            handle.write(encoded)
                            handle.flush()
                            os.fsync(handle.fileno())
                    except OSError:
                        output_path.unlink(missing_ok=True)
                        raise
                    print("candidate_draft_written")
                    return 0
            except (OSError, ValueError, RuntimeError):
                findings.append("apply_refused_output_unavailable")
    elif args.require_complete and not findings:
        if type(template.get("schema_version")) is not int or template["schema_version"] != 2:
            findings.append("invalid_template_schema")
        findings.extend(draft_rule_blockers(template))

    for finding in findings:
        print(f"{_FINDING_PREFIX} {finding}", file=sys.stderr)
    if args.apply:
        return 2 if any("unsafe" in finding for finding in findings) else 1
    if not findings:
        print(format_status(decisions, template))
    return 1 if findings else 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
