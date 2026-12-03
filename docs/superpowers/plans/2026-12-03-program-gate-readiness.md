# Program Gate Readiness Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make the 18-month program's gate state executable and auditable: a checked G0-G7 evidence index, a G1b countersign/addendum checker, and a timed, message-free backup/recovery drill — without closing any human gate or changing model/API behavior.

**Architecture:** Three stdlib-only guard scripts plus one seeded JSON index, each paired with deterministic pytest fixtures. The guards validate evidence and decisions; they never make them. A fresh worktree starts from `origin/main`, and every task leaves the tree green and committed independently.

**Tech Stack:** Python 3.11+ standard library, pytest, ruff, mypy, Make, GitHub Actions. No new dependencies.

**Spec:** `docs/PROGRAM_18M.md` (gates G0-G7, Month 2-3 preparation, human action register), `docs/ROADMAP.md` (T5.6 and guardrails), `docs/templates/g1b-signoff-slate.md` (unsigned G1b proposals), `docs/OWNER_DECISIONS.md` (D1/D3 status).

## Global Constraints

- TDD: write the failing test, run it, implement, run it green, commit. One commit per task.
- Stdlib only in the new scripts. Do not add a runtime or dev dependency.
- No production source, API, model, dataset, threshold, or dependency change.
- No real SMS, participant data, sender identifier, model artifact, network call, or private store access.
- Never invent a gate status, owner decision, signature, or date. A gate is never marked met by intention.
- `make check-g1b` is an owner/reviewer command and is expected to fail while the slate is unsigned. Do **not** add it to CI. CI runs advisory `g1b-status` only.
- `--apply` must never write `docs/templates/consented-evaluation-plan.json`; it writes only a `build/` candidate.
- The backup drill uses temp dirs only and emits counts, timings, notice version, retention days, and fixture database hashes only.
- Keep dated snapshots; append dated corrections instead of rewriting history.
- Work in a fresh worktree from `origin/main`; never push directly to `main`.
- The 5-hour hard stop is 300 minutes. If a task overruns, commit only what is green, record the remainder in the PR body, and stop.

## Time Budget

| Phase | Task | Minutes |
|---|---|---:|
| 0 | Baseline, worktree, plan commit | 10 |
| 1 | Program gate status index and checker | 80 |
| 2 | G1b decision record and checker | 70 |
| 3 | Timed synthetic backup/recovery drill | 80 |
| 4 | Dated records, verification, PR | 50 |
| - | Buffer | 10 |
| **Total** | | **300** |

## Review Focus

1. **Stale or fabricated gate closure** — a `met` gate with no dated evidence, a missing evidence path, or a manifest/doc status mismatch must fail. Pinned in Task 1.
2. **Unsigned G1b treated as decided** — pending decisions, missing owner/reviewer identity, or proposed values treated as accepted must not pass `--require-complete`. Pinned in Task 2.
3. **Template mutation or invalid values** — `--apply` touching the real template, or an out-of-range/duplicate/subgroup-invalid proposal, must fail. Pinned in Task 2.
4. **Message or identifier leakage in the drill report** — the synthetic fixture message, a 32-character submission key, or a `.sqlite3` path must not appear in the report or stdout. Pinned in Task 3.
5. **Unwired guards or orphan docs** — a new guard missing from Make/CI, or a new Markdown page missing from `docs/README.md`, must fail. Pinned in Task 1/2/3 hygiene tests and Task 4 `make check-docs-drift`.

## File Structure

- `docs/program-status.json` — machine-readable G0-G7 evidence index (new).
- `scripts/check_program_status.py` — schema/evidence/status validator (new).
- `tests/test_program_status.py` — fixture and real-repo tests (new).
- `docs/templates/g1b-decisions.json` — proposed and decided G1b fields (new).
- `scripts/check_g1b_decisions.py` — decision/readiness validator (new).
- `tests/test_g1b_decisions.py` — fixture and real-repo tests (new).
- `scripts/rehearse_donation_recovery.py` — timed drill extension (modify).
- `tests/test_donation_maintenance.py` — drill report tests (modify).
- `docs/benchmarks/backup-recovery-drill-20261203.json` — generated message-free report (new).
- `docs/benchmarks/backup-recovery-drill-20261203.md` — indexable summary (new).
- `Makefile`, `.github/workflows/ci.yml`, `tests/test_repo_hygiene.py` — wiring and pins (modify).
- `docs/PROGRAM_18M.md`, `docs/ROADMAP.md`, `docs/IMPROVEMENT_EXECUTION.md`, `docs/OWNER_DECISIONS.md`, `docs/README.md` — dated records (modify).

---

### Task 0: Baseline, worktree, and plan commit

**Files:**
- Create: `docs/superpowers/plans/2026-12-03-program-gate-readiness.md` (copy of this approved plan)

**Interfaces:**
- Produces: a clean worktree on branch `chore/18m-program-gate-readiness-20261203` based on the current `origin/main`, plus a recorded baseline.

- [ ] **Step 1: Fetch and create the isolated worktree**

~~~bash
git fetch origin
git worktree add ../program-gate-readiness-20261203 \
  -b chore/18m-program-gate-readiness-20261203 origin/main
~~~

Use a path outside the main checkout (for example the harness temp directory). Symlink the existing `.venv` and `node_modules` into the worktree, or install them if the symlinks are not usable.

- [ ] **Step 2: Record the baseline before changing anything**

Run: `pytest -q 2>&1 | tail -20`

Expected: record the exact pass/fail/skip counts. If any tests fail, run the same full suite on a clean `origin/main` worktree and record whether the failures are pre-existing. Do not fix unrelated failures in this plan.

- [ ] **Step 3: Commit the plan document first**

~~~bash
mkdir -p docs/superpowers/plans
cp /Users/khangtran/.opencode/plan/2026-12-03-program-gate-readiness.md \
  docs/superpowers/plans/2026-12-03-program-gate-readiness.md
git add docs/superpowers/plans/2026-12-03-program-gate-readiness.md
git commit -m "docs: plan the program gate readiness slice"
~~~

- [ ] **Step 4: Confirm a clean tree**

Run: `git status --porcelain`

Expected: no output.

---

### Task 1: Program gate status index and checker

**Files:**
- Create: `docs/program-status.json`
- Create: `scripts/check_program_status.py`
- Create: `tests/test_program_status.py`
- Modify: `Makefile`
- Modify: `.github/workflows/ci.yml`
- Modify: `tests/test_repo_hygiene.py`
- Modify: `docs/PROGRAM_18M.md`

**Interfaces:**
- Produces:
  - `load_manifest(path: Path) -> dict[str, Any]`
  - `validate_manifest(manifest: dict[str, Any], repo_root: Path) -> list[str]`
  - `parse_program_gate_statuses(program_text: str) -> dict[str, str]`
  - `compare_with_program(manifest: dict[str, Any], program_text: str) -> list[str]`
  - `format_status_table(gates: list[dict[str, Any]]) -> str`
  - `main(argv: list[str] | None = None) -> int`
- CLI: `python scripts/check_program_status.py [--manifest PATH] [--program PATH] [--json]`
- Exit 0 when the manifest and program doc agree; exit 1 on any finding; argparse exits 2 on usage errors.
- Output is a table of gate id, status, target, last reviewed, and evidence count. Findings go to stderr prefixed `program-status:` and never include file contents or evidence notes.

- [ ] **Step 1: Write the failing tests**

Create `tests/test_program_status.py`. Use a fixture helper that writes a minimal docs tree:

~~~python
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
~~~

Add parametrized cases for: duplicate gate ids, unknown status, invalid target date, invalid last-reviewed date, empty signer, and a malformed gate table with no rows. Each must return a finding with a stable prefix; never assert on file contents.

- [ ] **Step 2: Run the tests to verify they fail**

Run: `pytest tests/test_program_status.py -q --no-cov`

Expected: FAIL with `ModuleNotFoundError: No module named 'scripts.check_program_status'`.

- [ ] **Step 3: Implement the checker**

Create `scripts/check_program_status.py` with the signatures above. Key rules:

- Gate ids must be exactly `G0, G1, G1b, G2, G3, G4, G5, G6, G7`, in that order, with no duplicates.
- Allowed statuses: `met`, `open`, `blocked`.
- `met`: at least one evidence entry; every evidence path exists, is a regular file, is relative, and starts with `docs/`; every evidence date is an ISO date; `blocker` empty; `next_action` empty.
- `blocked`: non-empty `blocker`; `signer` non-empty; at least one evidence entry.
- `open`: non-empty `next_action`; `blocker` empty.
- Every gate: non-empty `name` and `signer`; valid `target` and `last_reviewed` ISO dates.
- `parse_program_gate_statuses` matches rows shaped like `| G0 - Repository parity | **met** | ... |`. Normalize `open, partially prepared` and `open (owner date)` to `open`. Reject a table with zero rows or duplicate gate ids.
- `compare_with_program` reports `program_gate_set_mismatch: missing=... extra=...` and `gate_status_mismatch: G1 manifest=blocked program=open`.
- `format_status_table` prints one line per gate: id, status, target, last_reviewed, evidence count. No notes or file contents.
- `main` loads `docs/program-status.json` and `docs/PROGRAM_18M.md` by default, runs both validators, prints findings to stderr, and prints the table to stdout only when there are no findings. `--json` prints `{"gates": [{"id": ..., "status": ...}]}`.

- [ ] **Step 4: Seed `docs/program-status.json`**

Use this exact seed (evidence paths already exist; later tasks add their own evidence):

~~~json
{
  "schema_version": 1,
  "as_of": "2026-12-03",
  "source": "docs/PROGRAM_18M.md",
  "gates": [
    {
      "id": "G0",
      "name": "Repository parity",
      "status": "met",
      "target": "2026-12-11",
      "signer": "Agent + owner",
      "last_reviewed": "2026-12-03",
      "evidence": [
        {"path": "docs/benchmarks/g0-readiness-20261201.md", "date": "2026-12-01"},
        {"path": "docs/benchmarks/g0-matrix-reproduction-20261201.md", "date": "2026-12-01"},
        {"path": "docs/benchmarks/repository-parity-20261130.md", "date": "2026-11-30"}
      ],
      "blocker": null,
      "next_action": null
    },
    {
      "id": "G1",
      "name": "Consent authorization",
      "status": "blocked",
      "target": "2027-01-31",
      "signer": "Qualified privacy/legal reviewer",
      "last_reviewed": "2026-12-03",
      "evidence": [
        {"path": "docs/OWNER_DECISIONS.md", "date": "2026-12-03"},
        {"path": "docs/templates/countersign-packet.md", "date": "2026-12-03"}
      ],
      "blocker": "D1/D3 countersign requires the qualified reviewer; O1 is open.",
      "next_action": null
    },
    {
      "id": "G1b",
      "name": "Gate completion",
      "status": "open",
      "target": "2027-01-31",
      "signer": "Owner + reviewer",
      "last_reviewed": "2026-12-03",
      "evidence": [
        {"path": "docs/templates/g1b-signoff-slate.md", "date": "2026-12-01"},
        {"path": "docs/templates/g1b-plan-completion-proposal.md", "date": "2026-12-01"}
      ],
      "blocker": null,
      "next_action": "The reviewer decides the nine G1b fields; the owner applies the accepted values."
    },
    {
      "id": "G2",
      "name": "Pilot readiness",
      "status": "blocked",
      "target": "2027-02-28",
      "signer": "Owner",
      "last_reviewed": "2026-12-03",
      "evidence": [
        {"path": "docs/PROGRAM_18M.md", "date": "2026-12-03"},
        {"path": "docs/templates/owner-gate-dossier.md", "date": "2026-12-03"},
        {"path": "docs/templates/pilot-recruitment-draft.md", "date": "2026-12-03"}
      ],
      "blocker": "Recruitment kit not approved; labeling reviewer not onboarded; steward, labelers, adjudicator and custodian unnamed.",
      "next_action": null
    },
    {
      "id": "G3",
      "name": "Development coverage",
      "status": "blocked",
      "target": "2027-05-31",
      "signer": "Steward + owner",
      "last_reviewed": "2026-12-03",
      "evidence": [{"path": "docs/PROGRAM_18M.md", "date": "2026-12-03"}],
      "blocker": "Zero consented rows; blocked behind G1/G1b.",
      "next_action": null
    },
    {
      "id": "G4",
      "name": "Preregistration and freeze",
      "status": "blocked",
      "target": "2027-08-31",
      "signer": "Owner + reviewer + custodian",
      "last_reviewed": "2026-12-03",
      "evidence": [{"path": "docs/PROGRAM_18M.md", "date": "2026-12-03"}],
      "blocker": "No registered plan, hashes or custodian; blocked behind G3.",
      "next_action": null
    },
    {
      "id": "G5",
      "name": "Single evaluation",
      "status": "blocked",
      "target": "2027-11-30",
      "signer": "Custodian",
      "last_reviewed": "2026-12-03",
      "evidence": [{"path": "docs/PROGRAM_18M.md", "date": "2026-12-03"}],
      "blocker": "Blocked behind G4; the one-shot marker is unspent.",
      "next_action": null
    },
    {
      "id": "G6",
      "name": "Release decision",
      "status": "blocked",
      "target": "2027-12-15",
      "signer": "Owner",
      "last_reviewed": "2026-12-03",
      "evidence": [{"path": "docs/PROGRAM_18M.md", "date": "2026-12-03"}],
      "blocker": "Blocked behind G5.",
      "next_action": null
    },
    {
      "id": "G7",
      "name": "Deployment scope",
      "status": "open",
      "target": "2027-11-28",
      "signer": "Owner",
      "last_reviewed": "2026-12-03",
      "evidence": [
        {"path": "docs/OWNER_DECISIONS.md", "date": "2026-12-03"},
        {"path": "docs/PROGRAM_18M.md", "date": "2026-12-03"}
      ],
      "blocker": null,
      "next_action": "D5 review is scheduled for 2027-11-28; local-only stands."
    }
  ]
}
~~~

- [ ] **Step 5: Add the pointer in the program doc**

In `docs/PROGRAM_18M.md`, immediately under the `### Gate status` table, add one line:

~~~markdown
Machine-readable index: [program-status.json](program-status.json). Run
`make check-program-status`; a `met` gate must cite dated evidence under
`docs/` and the index must agree with the table above.
~~~

Do not change any gate status.

- [ ] **Step 6: Run the tests and the real check**

Run: `pytest tests/test_program_status.py -q --no-cov`

Expected: PASS.

Run: `python scripts/check_program_status.py`

Expected: a nine-row table, exit 0.

- [ ] **Step 7: Wire Make, CI, and the hygiene pin**

Makefile: add a help line within the header, add `program-status check-program-status` to `.PHONY`, bump the `help` sed range if needed, and add:

~~~make
program-status check-program-status:
	$(PYTHON) scripts/check_program_status.py
~~~

CI quality job: after the model-card guard, add:

~~~yaml
      - name: Program gate index guard
        run: python scripts/check_program_status.py
~~~

Append to `tests/test_repo_hygiene.py`:

~~~python
def test_program_status_guard_is_wired_into_make_and_ci() -> None:
    makefile = _text("Makefile")
    phony = next(line for line in makefile.splitlines() if line.startswith(".PHONY:"))
    for target in ("program-status", "check-program-status"):
        assert target in phony.split(), f"{target} must be declared .PHONY"
        assert f"\n{target}:" in makefile or f" {target}:" in makefile
    assert "check_program_status.py" in makefile
    ci = _text(".github/workflows/ci.yml")
    assert "python scripts/check_program_status.py" in ci
    manifest = json.loads(_text("docs/program-status.json"))
    assert [gate["id"] for gate in manifest["gates"]] == ["G0", "G1", "G1b", "G2", "G3", "G4", "G5", "G6", "G7"]
~~~

- [ ] **Step 8: Run the focused suites and commit**

Run: `pytest tests/test_program_status.py tests/test_repo_hygiene.py -q --no-cov`

Expected: PASS.

Run: `make check-program-status`

Expected: exit 0.

~~~bash
git add docs/program-status.json scripts/check_program_status.py \
  tests/test_program_status.py tests/test_repo_hygiene.py Makefile \
  .github/workflows/ci.yml docs/PROGRAM_18M.md
git commit -m "chore: add a checked program gate status index"
~~~

---

### Task 2: G1b decision record and checker

**Files:**
- Create: `docs/templates/g1b-decisions.json`
- Create: `scripts/check_g1b_decisions.py`
- Create: `tests/test_g1b_decisions.py`
- Modify: `Makefile`
- Modify: `.github/workflows/ci.yml`
- Modify: `tests/test_repo_hygiene.py`
- Modify: `docs/templates/g1b-signoff-slate.md`
- Modify: `docs/program-status.json`

**Interfaces:**
- Produces:
  - `load_decisions(path: Path) -> dict[str, Any]`
  - `validate_decisions(decisions: dict[str, Any], template: dict[str, Any], *, require_complete: bool = False) -> list[str]`
  - `effective_value(decision: dict[str, Any]) -> Any`
  - `apply_decisions(template: dict[str, Any], decisions: dict[str, Any]) -> dict[str, Any]`
  - `format_status(decisions: dict[str, Any], template: dict[str, Any]) -> str`
  - `main(argv: list[str] | None = None) -> int`
- CLI: `python scripts/check_g1b_decisions.py [--decisions PATH] [--template PATH] [--require-complete] [--apply PATH]`
- Exit 0 for a structurally valid record (pending allowed); exit 1 for a malformed record or an unmet `--require-complete`; argparse exits 2 on usage errors.
- The status output names fields and decision states only. It never prints rationale text.

- [ ] **Step 1: Write the failing tests**

Create `tests/test_g1b_decisions.py`. Core fixtures and assertions:

~~~python
from __future__ import annotations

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
    decisions["decisions"][-1]["proposed"]["minimum_kappa"] = None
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
~~~

Provide `_template()`, `_decisions()`, and `_write()` helpers based on the real files; keep the assertions exact.

- [ ] **Step 2: Run the tests to verify they fail**

Run: `pytest tests/test_g1b_decisions.py -q --no-cov`

Expected: FAIL with `ModuleNotFoundError: No module named 'scripts.check_g1b_decisions'`.

- [ ] **Step 3: Seed `docs/templates/g1b-decisions.json`**

Use these proposed values copied from the unsigned slate; every `decision`, `value`, and `reason` is empty, and owner/reviewer are blank:

~~~json
{
  "schema_version": 1,
  "as_of": "2026-12-03",
  "source_slate": "docs/templates/g1b-signoff-slate.md",
  "template": "docs/templates/consented-evaluation-plan.json",
  "owner": {"name": "", "date": null},
  "reviewer": {"name": "", "date": null},
  "decisions": [
    {"field": "minimum_valid_cluster_fraction", "proposed": 0.8, "decision": null, "value": null, "reason": ""},
    {"field": "minimum_cluster_lower_bound.precision", "proposed": 0.85, "decision": null, "value": null, "reason": ""},
    {"field": "minimum_cluster_lower_bound.recall", "proposed": 0.8, "decision": null, "value": null, "reason": ""},
    {"field": "minimum_cluster_lower_bound.f1", "proposed": 0.8, "decision": null, "value": null, "reason": ""},
    {"field": "maximum_cluster_upper_bound.false_positive_rate", "proposed": 0.08, "decision": null, "value": null, "reason": ""},
    {"field": "maximum_cluster_upper_bound.false_negative_rate", "proposed": 0.2, "decision": null, "value": null, "reason": ""},
    {
      "field": "subgroup_error_gates",
      "proposed": [
        {"dimension": "language", "code": "en", "metric": "false_negative_rate", "minimum_groups": 4, "maximum_upper_bound": 0.2, "maximum_interval_width": 0.15},
        {"dimension": "language", "code": "tl", "metric": "false_negative_rate", "minimum_groups": 4, "maximum_upper_bound": 0.2, "maximum_interval_width": 0.15},
        {"dimension": "language", "code": "tl-en", "metric": "false_negative_rate", "minimum_groups": 4, "maximum_upper_bound": 0.2, "maximum_interval_width": 0.15},
        {"dimension": "category", "code": "otp", "metric": "false_positive_rate", "minimum_groups": 4, "maximum_upper_bound": 0.08, "maximum_interval_width": 0.1},
        {"dimension": "category", "code": "bank_alert", "metric": "false_positive_rate", "minimum_groups": 4, "maximum_upper_bound": 0.08, "maximum_interval_width": 0.1},
        {"dimension": "category", "code": "delivery", "metric": "false_positive_rate", "minimum_groups": 4, "maximum_upper_bound": 0.08, "maximum_interval_width": 0.1}
      ],
      "decision": null,
      "value": null,
      "reason": ""
    },
    {
      "field": "annotation_quality_gates.spam_label",
      "proposed": {"minimum_pairs": 200, "minimum_agreement": 0.9, "minimum_kappa": 0.8, "rationale": "Two hundred double-labeled pairs with 0.90 agreement and 0.80 kappa."},
      "decision": null,
      "value": null,
      "reason": ""
    },
    {
      "field": "annotation_quality_gates.scam_assessment",
      "proposed": {"minimum_pairs": 200, "minimum_agreement": 0.85, "minimum_kappa": 0.7, "rationale": "Two hundred scam-assessment pairs with 0.85 agreement and 0.70 kappa."},
      "decision": null,
      "value": null,
      "reason": ""
    }
  ]
}
~~~

These are proposals, not decisions. Do not mark any decision.

- [ ] **Step 4: Implement the checker**

Create `scripts/check_g1b_decisions.py` with the signatures above. Key rules:

- Load the template and decision record as JSON. A missing/unreadable file is a finding.
- The decision fields must be exactly the nine fields above; unknown, duplicate, or missing fields are findings.
- The template's corresponding fields must still be empty (`None`, empty string, or the two placeholder subgroup rows). A field filled before a recorded decision is `template_prefilled_without_decision`.
- Validate every proposed and amended value with the evaluator's own rules:
  - Import `_valid_annotation_gates` and `_valid_subgroup_gates` from `src.public_evaluation`; do not duplicate their logic.
  - `minimum_valid_cluster_fraction` must be a non-bool number in `(0, 1]`.
  - Lower bounds must be a dict with exactly `precision`, `recall`, `f1`, each in `[0, 1]`.
  - Upper bounds must be a dict with exactly `false_positive_rate`, `false_negative_rate`, each in `[0, 1]`.
  - Annotation gates must pass `_valid_annotation_gates` (including the 20-character rationale and the non-null `spam_label` kappa).
  - Subgroup gates must pass `_valid_subgroup_gates` (2-50 entries, both dimensions, unique identities, non-empty codes).
- Decision states: `null`, `accept`, `amend`, `decline`.
  - `accept`: `value` null; use `proposed`.
  - `amend`: `value` present; `reason` non-empty; validate `value`.
  - `decline`: `value` null; `reason` non-empty; mark `decline_requires_evaluator_check` as a warning.
  - Any other state is invalid.
- If any decision is non-null, `owner.name` and `owner.date` must be present; a partially filled owner or reviewer block is a finding.
- `--require-complete`: every decision non-null; owner and reviewer name/date present; every accepted/amended field must equal the value in the template (`template_not_applied: <field>` otherwise). A decline is complete but emits the evaluator warning.
- `--apply PATH`: refuse while any decision is pending; deep-copy the template, set accepted/amended fields, write the candidate JSON to `PATH` only, and print just the path. Never write the source template.
- `format_status` prints `G1b: <n>/9 decided`, a comma-separated pending list, and the signed identity state. It never prints rationale text or full values.
- Default mode exits 0 with pending decisions; it only fails on malformed records.

- [ ] **Step 5: Add the slate pointer and program-status evidence**

In `docs/templates/g1b-signoff-slate.md`, under the status line, add:

~~~markdown
Machine-readable record: [g1b-decisions.json](g1b-decisions.json). Run
`make g1b-status` for the message-free readiness report; `make check-g1b`
must pass before the gate closes. Proposed values are not decisions.
~~~

In `docs/program-status.json`, add `{"path": "docs/templates/g1b-decisions.json", "date": "2026-12-03"}` to the G1b evidence list. Keep the G1b status `open`.

- [ ] **Step 6: Run the tests and the real status**

Run: `pytest tests/test_g1b_decisions.py -q --no-cov`

Expected: PASS.

Run: `python scripts/check_g1b_decisions.py`

Expected: `G1b: 0/9 decided` plus the nine pending field names, exit 0.

Run: `python scripts/check_g1b_decisions.py --require-complete; echo $?`

Expected: exit 1 with the pending list. This is the correct unsigned state.

- [ ] **Step 7: Wire Make, CI, and the hygiene pin**

Makefile: add help lines, add `g1b-status check-g1b apply-g1b` to `.PHONY`, bump the help sed range if needed, and add:

~~~make
g1b-status:
	$(PYTHON) scripts/check_g1b_decisions.py

check-g1b:
	$(PYTHON) scripts/check_g1b_decisions.py --require-complete

apply-g1b:
	$(PYTHON) scripts/check_g1b_decisions.py --apply build/g1b-completed-plan.json
~~~

CI quality job: add the advisory step only:

~~~yaml
      - name: G1b decision readiness
        run: python scripts/check_g1b_decisions.py
~~~

Do not add `check-g1b` to CI.

Append to `tests/test_repo_hygiene.py`:

~~~python
def test_g1b_decision_guard_is_wired_into_make_and_ci() -> None:
    makefile = _text("Makefile")
    phony = next(line for line in makefile.splitlines() if line.startswith(".PHONY:"))
    for target in ("g1b-status", "check-g1b", "apply-g1b"):
        assert target in phony.split(), f"{target} must be declared .PHONY"
    assert "check_g1b_decisions.py" in makefile
    ci = _text(".github/workflows/ci.yml")
    assert "python scripts/check_g1b_decisions.py" in ci
    assert "--require-complete" not in ci, "check-g1b must stay an owner command, not a CI gate"
~~~

- [ ] **Step 8: Run the focused suites and commit**

Run: `pytest tests/test_g1b_decisions.py tests/test_repo_hygiene.py -q --no-cov`

Expected: PASS.

~~~bash
git add docs/templates/g1b-decisions.json scripts/check_g1b_decisions.py \
  tests/test_g1b_decisions.py tests/test_repo_hygiene.py Makefile \
  .github/workflows/ci.yml docs/templates/g1b-signoff-slate.md \
  docs/program-status.json
git commit -m "chore: add a G1b decision readiness checker"
~~~

---

### Task 3: Timed synthetic backup/recovery drill

**Files:**
- Modify: `scripts/rehearse_donation_recovery.py`
- Modify: `tests/test_donation_maintenance.py`
- Create: `docs/benchmarks/backup-recovery-drill-20261203.json` (generated)
- Create: `docs/benchmarks/backup-recovery-drill-20261203.md`
- Modify: `docs/README.md`
- Modify: `Makefile`
- Modify: `.github/workflows/ci.yml`
- Modify: `tests/test_repo_hygiene.py`
- Modify: `docs/program-status.json`
- Modify: `docs/PROGRAM_18M.md`

**Interfaces:**
- Produces: `rehearse() -> dict[str, object]` with the fields below; `main(argv: list[str] | None = None) -> int` accepts `--output PATH`.
- New report fields (keep every existing field):
  - `backup_cycles` (int, `2`)
  - `pre_withdrawal_backup_sha256`, `post_withdrawal_backup_sha256`
  - `pre_withdrawal_backup_active_rows` (`2`), `post_withdrawal_backup_active_rows` (`1`)
  - `post_withdrawal_backup_seconds`
  - `fixture_backups_removed` (`2`)
- `--output PATH` writes `json.dumps(report, sort_keys=True, indent=2) + "\n"` and prints nothing. Refuse a path under `data/` or `models/` with `{"status": "unsafe_output_path"}` on stderr and exit 2.

- [ ] **Step 1: Write the failing test**

Extend `tests/test_donation_maintenance.py`:

~~~python
def test_disposable_recovery_rehearsal_reports_two_backup_cycles(capsys):
    assert recovery_rehearsal() == 0
    output = capsys.readouterr().out
    report = json.loads(output)
    assert report["backup_cycles"] == 2
    assert report["pre_withdrawal_backup_active_rows"] == 2
    assert report["post_withdrawal_backup_active_rows"] == 1
    assert report["post_withdrawal_backup_seconds"] >= 0
    assert report["fixture_backups_removed"] == 2
    assert report["backup_seconds"] >= 0
    assert report["restore_seconds"] >= 0
    assert report["notice_version"] == "2026-11-01-v4"
    assert report["retention_days"] == 90
    assert report["real_restore_verified"] is False
    assert "Synthetic recovery fixture" not in output
    assert "Synthetic retained fixture" not in output
    assert "a" * 32 not in output
    assert ".sqlite3" not in output


def test_recovery_rehearsal_writes_a_message_free_report(tmp_path, capsys):
    output_path = tmp_path / "drill.json"
    assert recovery_rehearsal(["--output", str(output_path)]) == 0
    assert capsys.readouterr().out == ""
    report = json.loads(output_path.read_text(encoding="utf-8"))
    assert report["purpose"] == "synthetic_recovery_rehearsal_only"
    assert "Synthetic" not in output_path.read_text(encoding="utf-8")


def test_recovery_rehearsal_refuses_private_output_dirs(tmp_path, capsys):
    root = Path(__file__).resolve().parents[1]
    assert recovery_rehearsal(["--output", str(root / "data" / "drill.json")]) == 2
    assert json.loads(capsys.readouterr().err) == {"status": "unsafe_output_path"}
~~~

- [ ] **Step 2: Run the test to verify it fails**

Run: `pytest tests/test_donation_maintenance.py -q --no-cov`

Expected: FAIL with `KeyError: 'backup_cycles'` (or an argparse error for `--output`).

- [ ] **Step 3: Implement the second backup cycle and `--output`**

In `scripts/rehearse_donation_recovery.py`:

1. Keep the existing flow and all existing fields.
2. After withdrawing the first donation and inspecting the pre-withdrawal backup's stale active count, create a second backup to a different temp path with `create_private_backup(source, second_backup, authorized=True)`; time it.
3. Inspect the second backup read-only and record `post_withdrawal_backup_active_rows == 1`.
4. Keep restoring from the **pre-withdrawal** stale backup to prove reconciliation; do not change that path.
5. At the end, delete both fixture backups and record `fixture_backups_removed == 2`; keep the existing `stale_fixture_backup_removed` true and the existing restore-refusal check.
6. Add `argparse` with `--output`; when set, write the JSON report to that path and print nothing. Use `ROOT = Path(__file__).resolve().parents[1]` and refuse a resolved output under `ROOT/data` or `ROOT/models`.
7. Add the new fields to the returned report; do not add any path, message, identifier, or key.

- [ ] **Step 4: Run the tests and generate the report**

Run: `pytest tests/test_donation_maintenance.py -q --no-cov`

Expected: PASS.

Run:

~~~bash
python -m scripts.rehearse_donation_recovery \
  --output docs/benchmarks/backup-recovery-drill-20261203.json
~~~

Expected: exit 0, no stdout, a JSON report with two backup cycles, timings, retention 90, and no message text.

- [ ] **Step 5: Write the message-free summary and index it**

Create `docs/benchmarks/backup-recovery-drill-20261203.md`:

~~~markdown
# Synthetic backup/recovery drill - 2026-12-03

Synthetic fixtures only; no real store, message, identifier, or model was
accessed. Timings are local checkout measurements, not a service SLA.

- Two backup cycles: pre-withdrawal (2 active rows) and post-withdrawal
  (1 active row), each fingerprinted by the existing backup helper.
- Restore from the stale pre-withdrawal snapshot reconciled the withdrawn row
  before export, blocked replay, and downgraded unapproved research permission.
- Retention: 90 days; the expired fixture row was purged.
- Both fixture backups were deleted; restore refused the removed snapshot.
- Full field-level result: [backup-recovery-drill-20261203.json](backup-recovery-drill-20261203.json).
~~~

Add this row to `docs/README.md` near the existing benchmark rows:

~~~markdown
| [benchmarks/backup-recovery-drill-20261203.md](benchmarks/backup-recovery-drill-20261203.md) | Synthetic timed backup/restore drill: two backup cycles across a withdrawal, stale-snapshot reconciliation before export, retention purge, and refusal after deletion. No real store or message accessed. |
~~~

- [ ] **Step 6: Wire Make, CI, and the hygiene pin**

Makefile: add a help line, add `rehearse-backup` to `.PHONY`, bump the help sed range if needed, and add:

~~~make
rehearse-backup:
	$(PYTHON) -m scripts.rehearse_donation_recovery
~~~

CI quality job: add:

~~~yaml
      - name: Synthetic backup/recovery drill
        run: python -m scripts.rehearse_donation_recovery
~~~

Append to `tests/test_repo_hygiene.py`:

~~~python
def test_synthetic_backup_drill_is_wired_into_make_and_ci() -> None:
    makefile = _text("Makefile")
    phony = next(line for line in makefile.splitlines() if line.startswith(".PHONY:"))
    assert "rehearse-backup" in phony.split()
    assert "scripts.rehearse_donation_recovery" in makefile
    ci = _text(".github/workflows/ci.yml")
    assert "python -m scripts.rehearse_donation_recovery" in ci
    report = json.loads(_text("docs/benchmarks/backup-recovery-drill-20261203.json"))
    assert report["backup_cycles"] == 2
    assert report["real_restore_verified"] is False
~~~

- [ ] **Step 7: Update the program index and gate evidence**

In `docs/program-status.json`, add
`{"path": "docs/benchmarks/backup-recovery-drill-20261203.json", "date": "2026-12-03"}`
to the G2 evidence list. Keep G2 `blocked`.

In `docs/PROGRAM_18M.md`, in the G2 evidence cell, replace the sentence
`Retention/withdrawal/backup-deletion drill: not run (operator).` with
`Synthetic backup/recovery drill: passes ([report](benchmarks/backup-recovery-drill-20261203.md)); the operator's actual schedule, named roles, and recruitment-kit approval remain open.`

- [ ] **Step 8: Run the focused suites and commit**

Run: `pytest tests/test_donation_maintenance.py tests/test_repo_hygiene.py -q --no-cov`

Expected: PASS.

Run: `make rehearse-backup`

Expected: exit 0, JSON on stdout with no message text.

~~~bash
git add scripts/rehearse_donation_recovery.py tests/test_donation_maintenance.py \
  tests/test_repo_hygiene.py Makefile .github/workflows/ci.yml \
  docs/benchmarks/backup-recovery-drill-20261203.json \
  docs/benchmarks/backup-recovery-drill-20261203.md docs/README.md \
  docs/program-status.json docs/PROGRAM_18M.md
git commit -m "test: add a timed synthetic backup/recovery drill"
~~~

---

### Task 4: Dated records, full verification, and PR

**Files:**
- Modify: `docs/ROADMAP.md`
- Modify: `docs/IMPROVEMENT_EXECUTION.md`
- Modify: `docs/OWNER_DECISIONS.md`
- Modify: `docs/PROGRAM_18M.md` (only if a measured baseline note is added)

- [ ] **Step 1: Add the dated roadmap progress entry**

Append to `docs/ROADMAP.md` under the progress log:

~~~markdown
### 2026-12-03 - Program gate readiness tooling

- Added a checked G0-G7 evidence index ([program-status.json](program-status.json))
  and `scripts/check_program_status.py`. A `met` gate must cite dated, existing
  `docs/` evidence; the checker also refuses a manifest/doc status mismatch.
  Wired into `make check-program-status` and the Python quality CI legs.
- Added the unsigned G1b decision record
  ([templates/g1b-decisions.json](templates/g1b-decisions.json)) and
  `scripts/check_g1b_decisions.py`. `make g1b-status` reports the nine pending
  fields and exits 0; `make check-g1b` refuses until the owner and reviewer
  decide and apply them. No value was accepted by this work.
- Extended the disposable recovery rehearsal to two backup cycles and a
  message-free report:
  [benchmarks/backup-recovery-drill-20261203.md](benchmarks/backup-recovery-drill-20261203.md).
  The stale pre-withdrawal snapshot was reconciled before export; the
  post-withdrawal snapshot had one active row; both fixture backups were
  removed and restore refused the removed snapshot.
- No gate status, owner decision, model, dataset, API contract, release, or
  deployment changed.
~~~

- [ ] **Step 2: Add the improvement-execution record**

Append a new section at the end of `docs/IMPROVEMENT_EXECUTION.md` (next number after the current last section):

~~~markdown
## 21. 2026-12-03 - Program gate readiness tooling

The 18-month program now has a machine-checkable gate index rather than only a
prose table. `docs/program-status.json` records G0-G7, their status, target,
signer, review date, and evidence paths; `scripts/check_program_status.py`
requires a `met` gate to cite dated evidence that exists under `docs/`, rejects
missing/duplicate/unknown gates, and compares the manifest with the gate table
in `PROGRAM_18M.md`. `make check-program-status` runs it locally and in the
Python quality CI legs.

The unsigned G1b slate now has a machine-readable companion,
`docs/templates/g1b-decisions.json`, seeded with the same proposed values and
no decisions. `scripts/check_g1b_decisions.py` validates every proposal and
amendment against the evaluator's own rules, reports the nine pending fields,
and refuses to treat a proposed value as decided. `make g1b-status` is the
advisory check; `make check-g1b` is the owner/reviewer completion check and is
deliberately not a CI gate while the slate is unsigned. `--apply` writes only a
candidate under `build/` and never rewrites the evaluation template.

The disposable recovery rehearsal now runs two backup cycles across a
withdrawal, records both fixture fingerprints and timings, demonstrates that
the stale pre-withdrawal snapshot is reconciled before export, and writes a
message-free report. The report is indexed at
`docs/benchmarks/backup-recovery-drill-20261203.md`. No real store, message,
identifier, model, or participant data was used.

Verification: [record the measured pytest counts, coverage, ruff, format, mypy,
the three guards, the API contract guard, and the Node module tests here.] No
gate status, countersign, model artifact, dataset, API contract, threshold,
dependency, release, or deployment changed.
~~~

- [ ] **Step 3: Correct the stale owner-decision context**

Append a dated correction to `docs/OWNER_DECISIONS.md` under its "Current state" section; do not rewrite the old line:

~~~markdown
**Current state (2026-12-03 correction).** The engineering baseline has advanced
since the paragraph above: the suite currently records the measured count in
the same-day improvement record, the enforced per-PR coverage floor is 92%,
and the gate-readiness checks are described in PROGRAM_18M.md. No consented
corpus exists; every evidence limit above still applies.
~~~

Do not add a new performance number or claim.

- [ ] **Step 4: Run the full verification matrix**

Run each command and record the exact result in the improvement record:

~~~bash
pytest -q
ruff check .
ruff format --check .
mypy src api
make check-program-status
make g1b-status
make check-g1b; test $? -eq 1
make rehearse-backup
make check-api-contract
make check-docs-drift
npm run test:modules
~~~

Expected:
- `pytest -q`: all pass except any recorded pre-existing order-dependent failures; the new suites pass.
- `ruff` and `mypy`: clean.
- `check-program-status`: exit 0.
- `g1b-status`: exit 0 with 9 pending.
- `check-g1b`: exit 1 with the pending list; this is expected and must not be in CI.
- `rehearse-backup`: exit 0, message-free JSON.
- `check-api-contract`, `check-docs-drift`, `npm run test:modules`: pass.

If the full suite reveals a new failure in a file this plan touched, fix it before committing. If it reveals a pre-existing failure in an unrelated file, record it and do not fix it here.

- [ ] **Step 5: Commit the records and open the PR**

~~~bash
git add docs/ROADMAP.md docs/IMPROVEMENT_EXECUTION.md docs/OWNER_DECISIONS.md docs/PROGRAM_18M.md
git commit -m "docs: record the program gate readiness slice"
git push -u origin chore/18m-program-gate-readiness-20261203
gh pr create --base main --head chore/18m-program-gate-readiness-20261203 \
  --title "chore: add program gate readiness checks" \
  --body "Adds a checked G0-G7 evidence index and checker, an unsigned G1b decision record and readiness checker, and a two-cycle message-free backup/recovery drill. No gate status is upgraded, no decision is made, and no model/API/dataset behavior changes. Verification: [paste the measured matrix from Step 4]."
~~~

- [ ] **Step 6: Monitor CI and the gate expectations**

Run: `gh pr checks --watch`

Expected: the Python 3.11/3.12/3.13 legs, the advisory G1b step, and the backup drill pass. `check-g1b` is not a CI step and is not expected to pass.

## Definition of Done

- `docs/program-status.json` exists, covers exactly G0-G7, and passes `make check-program-status`.
- `make check-program-status` is wired into Make and the Python quality CI legs and pinned by a hygiene test.
- `docs/templates/g1b-decisions.json` exists with nine pending proposals and no decisions.
- `make g1b-status` exits 0 with nine pending; `make check-g1b` exits 1 until signed and applied; `--apply` never touches the source template.
- The G1b checker is wired into Make and advisory CI; `check-g1b` is not a CI gate.
- The recovery rehearsal reports two backup cycles, both active-row counts, both fingerprints, timings, retention, deletion, and refusal after removal; the report is message-free and indexed.
- Dated records exist in ROADMAP, IMPROVEMENT_EXECUTION, OWNER_DECISIONS, and PROGRAM_18M.
- Full verification matrix is green except the explicitly recorded pre-existing failures and the deliberately failing `make check-g1b` while the slate is unsigned.
- The branch is pushed and a PR is open against `main`.

## Execution Handoff

Recommended: **subagent-driven** for Tasks 1-3 (each has a crisp, independently testable deliverable and a fresh reviewer can reject one without blocking the others), then a native whole-branch verification and PR pass. The task interfaces are explicit, so a fresh implementer can start from the Files/Interfaces blocks without re-reading this conversation.
