from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts.check_program_status import (
    compare_with_program,
    format_status_table,
    main,
    parse_program_gate_statuses,
    validate_manifest,
)

GATES = ["G0", "G1", "G1b", "G2", "G3", "G4", "G5", "G6", "G7"]


def _manifest(repo: Path, **overrides: object) -> dict:
    evidence = repo / "docs" / "evidence-2026-12-03.md"
    evidence.parent.mkdir(parents=True, exist_ok=True)
    evidence.write_text("fixture evidence\n", encoding="utf-8")
    gates = []
    for gate in GATES:
        status = "met" if gate == "G0" else "blocked"
        gates.append(
            {
                "id": gate,
                "name": f"Gate {gate}",
                "status": status,
                "target": "2027-01-31",
                "signer": "Owner",
                "last_reviewed": "2026-12-03",
                "evidence": [{"path": "docs/evidence-2026-12-03.md", "date": "2026-12-03"}],
                "blocker": None if status == "met" else "External signer.",
                "next_action": None,
            }
        )
    manifest = {"schema_version": 1, "as_of": "2026-12-03", "gates": gates}
    manifest.update(overrides)
    return manifest


def _program(statuses: dict[str, str]) -> str:
    rows = "\n".join(f"| {gate} - Fixture | **{statuses[gate]}** | fixture |" for gate in GATES)
    return f"### Gate status\n\n| Gate | Status | Evidence or blocker |\n|---|---|---|\n{rows}\n"


def test_valid_manifest_and_program_pass(tmp_path: Path) -> None:
    manifest = _manifest(tmp_path)
    program = _program({gate: "met" if gate == "G0" else "blocked" for gate in GATES})
    assert validate_manifest(manifest, tmp_path) == []
    assert compare_with_program(manifest, program) == []


def test_met_gate_requires_dated_existing_docs_evidence(tmp_path: Path) -> None:
    manifest = _manifest(tmp_path)
    manifest["gates"][0]["evidence"] = []
    assert "met_without_evidence: G0" in validate_manifest(manifest, tmp_path)

    manifest["gates"][0]["evidence"] = [{"path": "docs/missing.md", "date": "2026-12-03"}]
    assert "evidence_missing: docs/missing.md (G0)" in validate_manifest(manifest, tmp_path)

    manifest["gates"][0]["evidence"] = [{"path": "data/private.csv", "date": "2026-12-03"}]
    assert "evidence_unsafe_path: data/private.csv (G0)" in validate_manifest(manifest, tmp_path)

    manifest["gates"][0]["evidence"] = [{"path": "docs/evidence-2026-12-03.md", "date": "not-a-date"}]
    assert "evidence_invalid_date: G0" in validate_manifest(manifest, tmp_path)


def test_blocked_and_open_status_invariants(tmp_path: Path) -> None:
    manifest = _manifest(tmp_path)
    manifest["gates"][1]["blocker"] = ""
    assert "blocked_without_blocker: G1" in validate_manifest(manifest, tmp_path)

    manifest["gates"][2]["status"] = "open"
    manifest["gates"][2]["blocker"] = None
    manifest["gates"][2]["next_action"] = ""
    assert "open_without_next_action: G1b" in validate_manifest(manifest, tmp_path)


def test_program_status_mismatch_and_missing_gate(tmp_path: Path) -> None:
    manifest = _manifest(tmp_path)
    program = _program({gate: "met" if gate == "G0" else "blocked" for gate in GATES})
    program = program.replace("| G1 - Fixture | **blocked**", "| G1 - Fixture | **open**")
    assert "gate_status_mismatch: G1 manifest=blocked program=open" in compare_with_program(manifest, program)

    program = _program({gate: "met" if gate == "G0" else "blocked" for gate in GATES}).replace(
        "| G7 - Fixture | **blocked** | fixture |\n", ""
    )
    assert "program_gate_set_mismatch: missing=G7" in compare_with_program(manifest, program)


def test_status_output_is_message_free(tmp_path: Path) -> None:
    manifest = _manifest(tmp_path)
    table = format_status_table(manifest["gates"])
    assert "G0" in table and "met" in table
    assert "fixture evidence" not in table
    assert ".md" not in table


def test_real_repo_manifest_passes() -> None:
    root = Path(__file__).resolve().parents[1]
    manifest = json.loads((root / "docs" / "program-status.json").read_text(encoding="utf-8"))
    program = (root / "docs" / "PROGRAM_18M.md").read_text(encoding="utf-8")
    assert validate_manifest(manifest, root) == []
    assert compare_with_program(manifest, program) == []
    assert [gate["id"] for gate in manifest["gates"]] == GATES


@pytest.mark.parametrize(
    "prefix", ["duplicate_gate_id:", "unknown_status:", "invalid_target_date:", "invalid_review_date:", "empty_signer:"]
)
def test_manifest_parametrized_invariants(tmp_path: Path, prefix: str) -> None:
    manifest = _manifest(tmp_path)
    if prefix == "duplicate_gate_id:":
        manifest["gates"].append(dict(manifest["gates"][0]))
    elif prefix == "unknown_status:":
        manifest["gates"][0]["status"] = "unknown"
    elif prefix == "invalid_target_date:":
        manifest["gates"][0]["target"] = "not-a-date"
    elif prefix == "invalid_review_date:":
        manifest["gates"][0]["last_reviewed"] = "not-a-date"
    elif prefix == "empty_signer:":
        manifest["gates"][0]["signer"] = ""
    findings = validate_manifest(manifest, tmp_path)
    assert any(item.startswith(prefix) for item in findings)


def test_parse_program_gate_statuses_rejects_empty_and_duplicate_rows() -> None:
    assert (
        parse_program_gate_statuses("### Gate status\n\n| Gate | Status | Evidence or blocker |\n|---|---|---|\n") == {}
    )
    assert (
        parse_program_gate_statuses(
            "### Gate status\n\n| Gate | Status | Evidence or blocker |\n|---|---|---|\n| G0 - A | **met** | x |\n| G0 - B | **open** | x |\n"
        )
        == {}
    )


def test_parse_normalizes_status_variants() -> None:
    program = "### Gate status\n\n| Gate | Status | Evidence or blocker |\n|---|---|---|\n| G1b - A | **open, partially prepared** | x |\n| G7 - B | **open (owner date)** | x |\n| G2 - C | **blocked** | x |\n"
    parsed = parse_program_gate_statuses(program)
    assert parsed == {"G1b": "open", "G7": "open", "G2": "blocked"}


def test_main_exits_1_on_finding_and_prints_to_stderr(tmp_path: Path, capsys) -> None:
    manifest = _manifest(tmp_path)
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    program = _program({gate: "met" if gate == "G0" else "blocked" for gate in GATES})
    program_path = tmp_path / "program.md"
    program_path.write_text(
        program.replace("| G1 - Fixture | **blocked**", "| G1 - Fixture | **open**"), encoding="utf-8"
    )
    assert main(["--manifest", str(manifest_path), "--program", str(program_path)]) == 1
    captured = capsys.readouterr()
    assert "program-status:" in captured.err
    assert "gate_status_mismatch" in captured.err
    assert captured.out == ""


def test_evidence_path_cannot_escape_docs_via_traversal(tmp_path: Path) -> None:
    manifest = _manifest(tmp_path)
    private = tmp_path / "data" / "private.csv"
    private.parent.mkdir(parents=True, exist_ok=True)
    private.write_text("private\n", encoding="utf-8")
    manifest["gates"][0]["evidence"] = [{"path": "docs/../data/private.csv", "date": "2026-12-03"}]
    assert "evidence_unsafe_path: docs/../data/private.csv (G0)" in validate_manifest(manifest, tmp_path)


@pytest.mark.parametrize(
    ("gate_id", "prerequisites"), [("G3", ("G1", "G1b", "G2")), ("G4", ("G3",)), ("G5", ("G4",)), ("G6", ("G5",))]
)
def test_field_gate_cannot_close_before_prerequisites(tmp_path, gate_id, prerequisites):
    manifest = _manifest(tmp_path)
    gate = next(item for item in manifest["gates"] if item["id"] == gate_id)
    gate["status"] = "met"
    gate["blocker"] = None
    findings = validate_manifest(manifest, tmp_path)
    assert all(f"unmet_prerequisite: {gate_id} requires {prerequisite}" in findings for prerequisite in prerequisites)


def test_manifest_requires_canonical_dates_and_evidence_available_at_review(tmp_path):
    manifest = _manifest(tmp_path, schema_version=True, as_of="20261203")
    gate = manifest["gates"][0]
    gate["last_reviewed"] = "2026-12-02"
    assert "invalid_schema_version" in validate_manifest(manifest, tmp_path)
    assert "invalid_as_of_date" in validate_manifest(manifest, tmp_path)
    assert "evidence_after_review: G0" in validate_manifest(manifest, tmp_path)
    manifest["as_of"] = "2026-12-01"
    assert "review_after_as_of: G0" in validate_manifest(manifest, tmp_path)


@pytest.mark.parametrize(
    "raw", ["[]", "null", '{"gates": [], "gates": []}', '{"gates": null}', '{"gates": [{"id": []}]}']
)
def test_cli_reports_malformed_manifest_as_invalid_not_a_traceback(tmp_path, capsys, raw):
    path = tmp_path / "private-manifest.json"
    path.write_text(raw, encoding="utf-8")
    program = tmp_path / "program.md"
    program.write_text("", encoding="utf-8")
    assert main(["--manifest", str(path), "--program", str(program), "--json"]) == 1
    captured = capsys.readouterr()
    assert json.loads(captured.out)["valid"] is False
    assert "Traceback" not in captured.err
