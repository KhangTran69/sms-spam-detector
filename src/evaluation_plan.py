"""Draft consented evaluation plan checks shared with the sealed evaluator."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

INTERVAL_METRICS = frozenset({"precision", "recall", "f1", "false_positive_rate", "false_negative_rate"})
SAFE_CODE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,31}")


class PlanReadError(ValueError):
    """A fixed blocker code for unreadable or invalid plan metadata."""


def _unique_plan_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate evaluation plan field")
        result[key] = value
    return result


def read_evaluation_plan(path: str | Path, *, max_bytes: int | None = None) -> tuple[dict[str, Any], bytes]:
    """Read the selected plan and retain its exact bytes for evaluator provenance."""
    try:
        path = Path(path).expanduser()
        if not path.is_file():
            raise OSError
        with path.open("rb") as handle:
            raw = handle.read(max_bytes + 1 if max_bytes is not None else -1)
    except (OSError, ValueError, RuntimeError):
        raise PlanReadError("evaluation_plan_unavailable") from None
    if max_bytes is not None and len(raw) > max_bytes:
        raise PlanReadError("evaluation_plan_metadata_too_large")
    try:
        plan = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_plan_keys)
    except (ValueError, RecursionError):
        raise PlanReadError("evaluation_plan_unavailable") from None
    if not isinstance(plan, dict) or type(plan.get("schema_version")) is not int or plan["schema_version"] != 2:
        raise PlanReadError("evaluation_plan_invalid")
    return plan, raw


def valid_annotation_gates(gates: Any) -> bool:
    if not isinstance(gates, dict) or set(gates) != {"spam_label", "scam_assessment"}:
        return False
    for name, gate in gates.items():
        if not isinstance(gate, dict) or set(gate) != {
            "minimum_pairs",
            "minimum_agreement",
            "minimum_kappa",
            "rationale",
        }:
            return False
        pairs = gate["minimum_pairs"]
        agreement = gate["minimum_agreement"]
        kappa = gate["minimum_kappa"]
        rationale = gate["rationale"]
        if not isinstance(pairs, int) or isinstance(pairs, bool) or pairs < 2:
            return False
        if type(agreement) not in (int, float) or not 0 <= agreement <= 1:
            return False
        if kappa is None:
            if name == "spam_label":
                return False
        elif type(kappa) not in (int, float) or not 0 <= kappa <= 1:
            return False
        if not isinstance(rationale, str) or len(rationale.strip()) < 20:
            return False
    return True


def valid_subgroup_gates(gates: Any) -> bool:
    if not isinstance(gates, list) or not 2 <= len(gates) <= 50:
        return False
    seen: set[tuple[str, str, str]] = set()
    for gate in gates:
        if not isinstance(gate, dict) or set(gate) != {
            "dimension",
            "code",
            "metric",
            "minimum_groups",
            "maximum_upper_bound",
            "maximum_interval_width",
        }:
            return False
        dimension, code, metric = (gate[key] for key in ("dimension", "code", "metric"))
        if (
            dimension not in ("language", "category")
            or not isinstance(code, str)
            or not SAFE_CODE.fullmatch(code)
            or code.lower() == "unknown"
            or metric not in ("false_positive_rate", "false_negative_rate")
        ):
            return False
        minimum = gate["minimum_groups"]
        if not isinstance(minimum, int) or isinstance(minimum, bool) or minimum < 2:
            return False
        for key in ("maximum_upper_bound", "maximum_interval_width"):
            value = gate[key]
            if not isinstance(value, (int, float)) or isinstance(value, bool) or not 0 <= value <= 1:
                return False
        if gate["maximum_interval_width"] == 0:
            return False
        identity = (dimension, code, metric)
        if identity in seen:
            return False
        seen.add(identity)
    return {identity[0] for identity in seen} == {"language", "category"}


def _valid_bounds(bounds: Any, names: set[str]) -> bool:
    return (
        isinstance(bounds, dict)
        and set(bounds) == names
        and all(type(value) in (int, float) and 0.0 <= value <= 1.0 for value in bounds.values())
    )


def draft_rule_blockers(plan: dict[str, Any]) -> list[str]:
    """Validate plan rules before a registration, model, or dataset is available."""
    blockers: list[str] = []
    if not isinstance(plan.get("intended_use"), str) or not plan["intended_use"].strip():
        blockers.append("evaluation_plan_intended_use_missing")
    for field in ("coverage_rationale", "uncertainty_rationale", "performance_rationale"):
        value = plan.get(field)
        if not isinstance(value, str) or len(value.strip()) < 20:
            blockers.append("evaluation_plan_acceptance_rationale_missing")
            break
    if plan.get("split_method") != "chronological_campaign_holdout":
        blockers.append("evaluation_plan_campaign_time_split_required")

    minimum_groups = plan.get("minimum_campaign_groups")
    if type(minimum_groups) is not int or minimum_groups < 2:
        blockers.append("evaluation_plan_campaign_group_minimum_invalid")
    coverage = plan.get("minimum_coverage")
    if not isinstance(coverage, dict):
        blockers.append("evaluation_plan_coverage_requirements_invalid")
    else:
        for dimension in ("language", "category"):
            values = coverage.get(dimension)
            if (
                not isinstance(values, dict)
                or not values
                or any(
                    not isinstance(code, str) or not SAFE_CODE.fullmatch(code) or type(count) is not int or count < 1
                    for code, count in values.items()
                )
            ):
                blockers.append("evaluation_plan_coverage_requirements_invalid")
                break
    widths = plan.get("maximum_cluster_interval_width")
    if (
        not isinstance(widths, dict)
        or not INTERVAL_METRICS.issubset(widths)
        or any(type(widths[name]) not in (int, float) or not 0.0 < widths[name] < 1.0 for name in INTERVAL_METRICS)
    ):
        blockers.append("evaluation_plan_uncertainty_requirements_invalid")
    fraction = plan.get("minimum_valid_cluster_fraction")
    if isinstance(fraction, bool) or not isinstance(fraction, (int, float)) or not 0.0 < fraction <= 1.0:
        blockers.append("evaluation_plan_valid_replicate_fraction_invalid")
    if not _valid_bounds(plan.get("minimum_cluster_lower_bound"), {"precision", "recall", "f1"}) or not _valid_bounds(
        plan.get("maximum_cluster_upper_bound"), {"false_positive_rate", "false_negative_rate"}
    ):
        blockers.append("evaluation_plan_performance_bounds_invalid")
    if not valid_annotation_gates(plan.get("annotation_quality_gates")):
        blockers.append("evaluation_plan_annotation_gates_invalid")
    if not valid_subgroup_gates(plan.get("subgroup_error_gates")):
        blockers.append("evaluation_plan_subgroup_gates_invalid")
    return sorted(blockers)
