from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from scripts import check_evaluation_plan
from src import public_evaluation


def _draft() -> dict:
    rationale = "Fictional test rationale without study approval."
    subgroup_gate = {
        "minimum_groups": 2,
        "maximum_upper_bound": 1.0,
        "maximum_interval_width": 0.99,
    }
    annotation_gate = {
        "minimum_pairs": 2,
        "minimum_agreement": 0.0,
        "minimum_kappa": 0.0,
        "rationale": rationale,
    }
    return {
        "schema_version": 2,
        "intended_use": "Fictional test only.",
        "registered_at": None,
        "campaign_overlap_checked": False,
        "test_split_sealed": False,
        "split_method": "chronological_campaign_holdout",
        "minimum_campaign_groups": 2,
        "coverage_rationale": rationale,
        "uncertainty_rationale": rationale,
        "performance_rationale": rationale,
        "minimum_coverage": {"language": {"en": 1}, "category": {"otp": 1}},
        "maximum_cluster_interval_width": dict.fromkeys(
            ("precision", "recall", "f1", "false_positive_rate", "false_negative_rate"), 0.99
        ),
        "minimum_valid_cluster_fraction": 0.5,
        "minimum_cluster_lower_bound": dict.fromkeys(("precision", "recall", "f1"), 0.0),
        "maximum_cluster_upper_bound": dict.fromkeys(("false_positive_rate", "false_negative_rate"), 1.0),
        "subgroup_error_gates": [
            {**subgroup_gate, "dimension": "language", "code": "en", "metric": "false_negative_rate"},
            {**subgroup_gate, "dimension": "category", "code": "otp", "metric": "false_positive_rate"},
        ],
        "annotation_quality_gates": {
            "spam_label": annotation_gate,
            "scam_assessment": {**annotation_gate, "minimum_kappa": None},
        },
    }


@pytest.mark.parametrize("source", ["--template", "--plan"])
def test_cli_reads_only_selected_plan_and_never_reports_its_values(tmp_path, capsys, monkeypatch, source):
    private = "fictional-private-plan-marker"
    selected = tmp_path / f"{private}.json"
    draft = _draft()
    draft["intended_use"] = private
    draft["dataset_path"] = str(tmp_path / "untouched-rows.csv")
    draft["model_path"] = str(tmp_path / "untouched-artifact.pkl")
    selected.write_text(json.dumps(draft), encoding="utf-8")
    monkeypatch.setattr(check_evaluation_plan, "TEMPLATE_PATH", selected)

    open_file = Path.open
    opened = []

    def selected_file_only(path, *args, **kwargs):
        assert path == selected
        opened.append(path)
        return open_file(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", selected_file_only)
    args = [source] if source == "--template" else [source, str(selected)]
    assert check_evaluation_plan.main(args) == 0
    output = capsys.readouterr()
    assert not output.err
    assert json.loads(output.out) == {"status": "valid_draft_rules", "scope": "draft_plan_rules", "blockers": []}
    assert private not in output.out
    assert opened == [selected]
    assert list(tmp_path.iterdir()) == [selected]


def test_draft_pass_does_not_satisfy_sealed_evaluation_binding_checks(tmp_path, capsys):
    selected = tmp_path / "draft.json"
    selected.write_text(json.dumps(_draft()), encoding="utf-8")
    assert check_evaluation_plan.main(["--plan", str(selected)]) == 0
    capsys.readouterr()

    validated, blockers = public_evaluation._validate_consent_evaluation_plan(
        selected,
        dataset_sha256="a" * 64,
        training_sha256="b" * 64,
        training_membership_sha256="c" * 64,
        test_membership_sha256="d" * 64,
        model_sha256="e" * 64,
        model_version="fictional-test",
        threshold=0.5,
    )
    assert validated is None
    assert blockers == [
        "evaluation_plan_campaign_overlap_not_verified",
        "evaluation_plan_dataset_hash_mismatch",
        "evaluation_plan_model_hash_mismatch",
        "evaluation_plan_model_version_mismatch",
        "evaluation_plan_registration_time_invalid",
        "evaluation_plan_test_membership_mismatch",
        "evaluation_plan_test_set_not_sealed",
        "evaluation_plan_threshold_mismatch",
        "evaluation_plan_training_hash_mismatch",
        "evaluation_plan_training_membership_mismatch",
    ]
    assert list(tmp_path.iterdir()) == [selected]


def test_draft_reports_stable_blockers_for_invalid_rules(tmp_path, capsys):
    selected = tmp_path / "draft.json"
    draft = _draft()
    draft["coverage_rationale"] = ""
    draft["annotation_quality_gates"]["spam_label"]["minimum_kappa"] = None
    draft["maximum_cluster_interval_width"]["recall"] = 10**500
    selected.write_text(json.dumps(draft), encoding="utf-8")

    assert check_evaluation_plan.main(["--plan", str(selected)]) == 2
    assert json.loads(capsys.readouterr().out) == {
        "status": "blocked",
        "scope": "draft_plan_rules",
        "blockers": [
            "evaluation_plan_acceptance_rationale_missing",
            "evaluation_plan_annotation_gates_invalid",
            "evaluation_plan_uncertainty_requirements_invalid",
        ],
    }


@pytest.mark.parametrize(
    "contents,code",
    [
        (None, "evaluation_plan_unavailable"),
        (b"{invalid fictional metadata", "evaluation_plan_unavailable"),
        (b"\xff", "evaluation_plan_unavailable"),
        (b'{"schema_version":1}', "evaluation_plan_invalid"),
        (b'{"schema_version":2.0}', "evaluation_plan_invalid"),
        (b'{"schema_version":2,"schema_version":2}', "evaluation_plan_unavailable"),
        (b'{"schema_version":2,"minimum_coverage":{"language":{},"language":{}}}', "evaluation_plan_unavailable"),
        (b" " * (check_evaluation_plan.MAX_PLAN_BYTES + 1), "evaluation_plan_metadata_too_large"),
    ],
    ids=[
        "absent",
        "malformed-json",
        "malformed-encoding",
        "wrong-schema",
        "noninteger-schema",
        "duplicate-schema",
        "duplicate-nested-key",
        "oversize",
    ],
)
def test_read_failure_does_not_echo_private_path_or_content(tmp_path, capsys, contents, code):
    selected = tmp_path / "fictional-private-plan-marker.json"
    if contents is not None:
        selected.write_bytes(contents)

    assert check_evaluation_plan.main(["--plan", str(selected)]) == 2
    output = capsys.readouterr()
    assert not output.err
    assert json.loads(output.out) == {"status": "blocked", "scope": "draft_plan_rules", "blockers": [code]}


def test_cli_runs_without_training_dependencies(tmp_path):
    selected = tmp_path / "draft.json"
    selected.write_text(json.dumps(_draft()), encoding="utf-8")
    result = subprocess.run(
        [sys.executable, "-S", "-m", "scripts.check_evaluation_plan", "--plan", str(selected)],
        cwd=Path(__file__).resolve().parents[1],
        capture_output=True,
        text=True,
        check=True,
    )
    assert json.loads(result.stdout)["status"] == "valid_draft_rules"
    assert result.stderr == ""
