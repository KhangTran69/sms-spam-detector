"""Check the machine-readable program gate index against the program document.

The 18-month program records gate state in two places: the prose gate table
in docs/PROGRAM_18M.md and the machine-readable index docs/program-status.json.
This guard verifies that a gate marked met cites dated evidence that exists
under docs/, that the index's statuses agree with the document's table, and
that the gate set is exactly G0-G7. It records evidence; it never marks a gate
met by intention.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:  # pragma: no cover - guard against odd cwd
    sys.path.insert(0, str(ROOT))

GATES = ["G0", "G1", "G1b", "G2", "G3", "G4", "G5", "G6", "G7"]
ALLOWED_STATUSES = {"met", "open", "blocked"}
_STATUS_PATTERN = re.compile(r"^\| (?P<id>G[0-9]+b?) - [^|]* \| \*\*(?P<status>[^*]+)\*\* \|")
_FINDING_PREFIX = "program-status:"


def _is_iso_date(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    try:
        date.fromisoformat(value)
    except ValueError:
        return False
    return True


def load_manifest(path: Path) -> dict[str, Any]:
    """Load and return the manifest as a plain dict."""
    return json.loads(path.read_text(encoding="utf-8"))


def validate_manifest(manifest: dict[str, Any], repo_root: Path) -> list[str]:
    """Validate the manifest's gate set and per-gate invariants.

    Returns findings (""), each with a stable prefix. Evidence contents are
    never read; only paths and dates are checked.
    """
    findings: list[str] = []
    gates = manifest.get("gates")
    if not isinstance(gates, list):
        return ["missing_gates: manifest must contain a gates list"]

    ids = [gate.get("id") for gate in gates if isinstance(gate, dict)]
    if ids != GATES:
        findings.append(f"gate_set_mismatch: manifest={ids!r} expected={GATES!r}")
    seen: set[str] = set()
    for gate in gates:
        if not isinstance(gate, dict):
            findings.append("malformed_gate: gate must be an object")
            continue
        gate_id = gate.get("id", "<missing>")
        if gate_id in seen:
            findings.append(f"duplicate_gate_id: {gate_id}")
        seen.add(gate_id)

        name = gate.get("name")
        if not isinstance(name, str) or not name.strip():
            findings.append(f"empty_name: {gate_id}")
        signer = gate.get("signer")
        if not isinstance(signer, str) or not signer.strip():
            findings.append(f"empty_signer: {gate_id}")
        target = gate.get("target")
        if not _is_iso_date(target):
            findings.append(f"invalid_target_date: {gate_id}")
        reviewed = gate.get("last_reviewed")
        if not _is_iso_date(reviewed):
            findings.append(f"invalid_review_date: {gate_id}")

        status = gate.get("status")
        if status not in ALLOWED_STATUSES:
            findings.append(f"unknown_status: {gate_id} status={status!r}")
            continue

        evidence = gate.get("evidence")
        if not isinstance(evidence, list) or not evidence:
            findings.append(f"met_without_evidence: {gate_id}" if status == "met" else f"no_evidence: {gate_id}")

        blocker = gate.get("blocker")
        next_action = gate.get("next_action")
        if status == "met":
            if blocker:
                findings.append(f"met_with_blocker: {gate_id}")
            if next_action:
                findings.append(f"met_with_next_action: {gate_id}")
        elif status == "blocked":
            if not isinstance(blocker, str) or not blocker.strip():
                findings.append(f"blocked_without_blocker: {gate_id}")
            if next_action:
                findings.append(f"blocked_with_next_action: {gate_id}")
        elif status == "open":
            if blocker:
                findings.append(f"open_with_blocker: {gate_id}")
            if not isinstance(next_action, str) or not next_action.strip():
                findings.append(f"open_without_next_action: {gate_id}")

        if isinstance(evidence, list):
            for entry in evidence:
                if not isinstance(entry, dict):
                    findings.append(f"malformed_evidence: {gate_id}")
                    continue
                path_value = entry.get("path")
                date_value = entry.get("date")
                if not isinstance(path_value, str) or not path_value.strip():
                    findings.append(f"evidence_invalid_path: {gate_id}")
                    continue
                if not _is_iso_date(date_value):
                    findings.append(f"evidence_invalid_date: {gate_id}")
                resolved = (repo_root / path_value).resolve()
                docs_root = (repo_root / "docs").resolve()
                if not path_value.startswith("docs/") or not resolved.is_relative_to(docs_root):
                    findings.append(f"evidence_unsafe_path: {path_value} ({gate_id})")
                elif not resolved.is_file():
                    findings.append(f"evidence_missing: {path_value} ({gate_id})")
    return findings


def parse_program_gate_statuses(program_text: str) -> dict[str, str]:
    """Extract gate id -> normalized status from the program document's table."""
    statuses: dict[str, str] = {}
    for line in program_text.splitlines():
        match = _STATUS_PATTERN.match(line)
        if not match:
            continue
        gate_id = match.group("id")
        if gate_id in statuses:
            return {}
        status = match.group("status").strip()
        if status.startswith("open"):
            status = "open"
        statuses[gate_id] = status
    return statuses


def compare_with_program(manifest: dict[str, Any], program_text: str) -> list[str]:
    """Compare manifest gate set and statuses against the document's table."""
    findings: list[str] = []
    manifest_gates = manifest.get("gates", [])
    manifest_statuses = {gate["id"]: gate["status"] for gate in manifest_gates if isinstance(gate, dict)}
    program_statuses = parse_program_gate_statuses(program_text)
    if not program_statuses:
        findings.append("program_gate_table_missing: no gate rows parsed from the document")
        return findings
    missing = sorted(set(manifest_statuses) - set(program_statuses))
    extra = sorted(set(program_statuses) - set(manifest_statuses))
    if missing or extra:
        parts = []
        if missing:
            parts.append("missing=" + ",".join(missing))
        if extra:
            parts.append("extra=" + ",".join(extra))
        findings.append("program_gate_set_mismatch: " + " ".join(parts))
    for gate_id in sorted(set(manifest_statuses) & set(program_statuses)):
        manifest_status = manifest_statuses[gate_id]
        program_status = program_statuses[gate_id]
        if manifest_status != program_status:
            findings.append(f"gate_status_mismatch: {gate_id} manifest={manifest_status} program={program_status}")
    return findings


def format_status_table(gates: list[dict[str, Any]]) -> str:
    """Render one message-free line per gate."""
    lines = [
        f"{gate.get('id')} {gate.get('status')} target={gate.get('target')} "
        f"reviewed={gate.get('last_reviewed')} evidence={len(gate.get('evidence', []))}"
        for gate in gates
        if isinstance(gate, dict)
    ]
    return "\n".join(lines) + ("\n" if lines else "")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check the program gate index against the program document")
    parser.add_argument("--manifest", default=str(ROOT / "docs" / "program-status.json"))
    parser.add_argument("--program", default=str(ROOT / "docs" / "PROGRAM_18M.md"))
    parser.add_argument("--json", action="store_true", help="emit a compact machine-readable summary")
    args = parser.parse_args(argv)

    manifest_path = Path(args.manifest)
    program_path = Path(args.program)
    findings: list[str] = []
    try:
        manifest = load_manifest(manifest_path)
    except (OSError, json.JSONDecodeError) as exc:
        findings.append(f"manifest_unreadable: {exc}")
        manifest = {"gates": []}
    try:
        program_text = program_path.read_text(encoding="utf-8")
    except OSError as exc:
        findings.append(f"program_unreadable: {exc}")
        program_text = ""

    findings.extend(validate_manifest(manifest, manifest_path.parent.parent))
    findings.extend(compare_with_program(manifest, program_text))

    for finding in findings:
        print(f"{_FINDING_PREFIX} {finding}", file=sys.stderr)

    if args.json:
        gates = manifest.get("gates", [])
        payload = {"gates": [{"id": g.get("id"), "status": g.get("status")} for g in gates if isinstance(g, dict)]}
        print(json.dumps(payload, sort_keys=True))
    elif not findings:
        print(format_status_table(manifest.get("gates", [])), end="")
    return 1 if findings else 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
