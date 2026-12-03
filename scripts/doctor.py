#!/usr/bin/env python3
"""Repository-state doctor for the Philippine SMS spam/scam detector.

Fast (<60s), read-only checks that catch the drift this project actually
experiences: a stale checkout, untracked plan files re-appearing, dangling
model-artifact references, a served model that no metadata sidecar knows,
operations/drift telemetry from the optional local API, and docs that are not
linked from the documentation index.

Exit codes: 0 = no failures (warnings allowed), 1 = at least one failure.
Run locally with `make doctor`. It never trains, downloads, or writes. The
operations checks only read content-free telemetry endpoints and set
SMSD_DOCTOR_ENDPOINT to override the default local base URL.

Use `--repository-parity MAIN_SHA` for a Git-only JSON report. Its exit codes
are 0 for a match, 1 for findings, and 2 when a check could not be made.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request
from collections.abc import Sequence
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:  # pragma: no cover - direct script execution
    sys.path.insert(0, str(ROOT))

try:
    from scripts import check_model_card  # noqa: E402
except ImportError:  # pragma: no cover - direct script execution
    import check_model_card  # noqa: E402

OPERATIONAL_MODEL_FILES = (ROOT / "Makefile", ROOT / "docker-compose.yml", ROOT / "Dockerfile")
DOCS_INDEX = ROOT / "docs" / "README.md"
MODEL_CARD = ROOT / "docs" / "MODEL_CARD.md"
LOCAL_API = "http://127.0.0.1:8000/health"
# Opt-in override for the served-API checks; failure of the service is always
# a WARN because it is optional, never a FAIL.
OPERATIONS_API_BASE = os.environ.get("SMSD_DOCTOR_ENDPOINT", "").strip().rstrip("/") or "http://127.0.0.1:8000"
CANONICAL_MODEL_SIDECAR = ROOT / "models" / "spam_detector_v1.metadata.json"
# Drift statuses the monitor reports that need no operator attention.
DRIFT_OK_STATUSES = frozenset({"insufficient_data", "stable"})
MAX_DOCTOR_RESPONSE_BYTES = 1024 * 1024

FAILURES: list[str] = []
WARNINGS: list[str] = []


def check(name: str, ok: bool, detail: str, *, warn_only: bool = False) -> None:
    label = "OK  " if ok else ("WARN" if warn_only else "FAIL")
    print(f"{label}  {name}: {detail}" if detail else f"{label}  {name}")
    if not ok:
        (WARNINGS if warn_only else FAILURES).append(name)


def _git(*args: str) -> str:
    return subprocess.run(
        ["git", "--no-optional-locks", "-c", "core.fsmonitor=false", *args],
        cwd=ROOT,
        env=os.environ | {"GIT_NO_LAZY_FETCH": "1"},
        capture_output=True,
        text=True,
        errors="surrogateescape",
        timeout=10,
        check=True,
    ).stdout.strip()


def _worktree_counts() -> tuple[int, int]:
    entries = _git("status", "--porcelain=v1", "-z", "--untracked-files=all", "--no-renames").split("\0")
    untracked = sum(entry.startswith("?? ") for entry in entries)
    return sum(bool(entry) for entry in entries) - untracked, untracked


def repository_parity(expected_main: str) -> dict[str, Any]:
    """Compare local Git metadata with the caller's exact public main commit."""
    if not re.fullmatch(r"[0-9a-fA-F]{40}", expected_main):
        raise ValueError("An exact main commit SHA is required.")
    expected_main = expected_main.lower()
    refs = ("HEAD", "refs/heads/main", "refs/remotes/origin/main")
    starting_refs = _git("rev-parse", "--revs-only", *refs)
    head, main, upstream = starting_refs.splitlines()
    ahead, behind = map(int, _git("rev-list", "--left-right", "--count", f"{main}...{upstream}").split())
    tracked, untracked = _worktree_counts()
    if _git("rev-parse", "--revs-only", *refs) != starting_refs:
        raise ValueError("References moved during the parity check.")
    findings = [
        code
        for condition, code in (
            (upstream != expected_main, "tracking_ref_not_expected"),
            (head != expected_main, "checkout_not_expected"),
            (ahead != 0, "unpublished_main_commits"),
            (behind != 0, "main_behind_tracking_ref"),
            (tracked != 0, "tracked_changes_present"),
            (untracked != 0, "visible_untracked_entries_present"),
        )
        if condition
    ]
    return {
        "scope": "current_worktree_git_metadata",
        "status": "matched" if not findings else "findings",
        "findings": findings,
        "main_ahead": ahead,
        "main_behind": behind,
        "tracked_change_entries": tracked,
        "visible_untracked_entries": untracked,
        "ignored_artifacts_reviewed": False,
    }


def check_python_constraints() -> None:
    version = f"{sys.version_info.major}.{sys.version_info.minor}"
    constraint = ROOT / "constraints" / f"py{version}.txt"
    check(
        "python-constraints",
        constraint.is_file(),
        f"venv Python {version}; constraints/py{version}.txt {'found' if constraint.is_file() else 'MISSING'}",
    )


def check_git_state() -> None:
    try:
        behind = int(_git("rev-list", "--count", "main..origin/main") or 0)
        ahead = int(_git("rev-list", "--count", "origin/main..main") or 0)
        _, untracked = _worktree_counts()
    except (OSError, subprocess.SubprocessError, ValueError):
        check("git-state", False, "could not compare main with origin/main", warn_only=True)
        return
    if behind:
        check(
            "git-ff",
            False,
            f"main is {behind} commit(s) behind origin/main; run: git merge --ff-only origin/main",
            warn_only=True,
        )
    else:
        check("git-ff", True, "main is up to date with origin/main")
    if ahead:
        check("git-unpushed", False, f"main has {ahead} unpushed commit(s); push when ready", warn_only=True)
    else:
        check("git-unpushed", True, "no unpushed main commits")
    if untracked:
        check("plan-archive", False, f"{untracked} visible untracked file(s) present", warn_only=True)
    else:
        check("plan-archive", True, "no untracked plan files or stale directories")


REGENERATION_HINTS = (
    ("demo", "run: make demo"),
    ("train", "run: make train"),
)


def check_artifact_references() -> None:
    referenced: set[Path] = set()
    for source in OPERATIONAL_MODEL_FILES:
        for token in source.read_text(encoding="utf-8").split():
            # Globs in comments (.gitignore examples) are not concrete artifacts.
            if (
                token.startswith("models/")
                and "*" not in token
                and (token.endswith(".pkl") or token.endswith(".joblib"))
            ):
                referenced.add(ROOT / token)
    missing: list[str] = []
    for path in sorted(referenced):
        if path.exists():
            continue
        name = path.name
        hint = next(
            (command for needle, command in REGENERATION_HINTS if needle in name), "retrain or rebuild the artifact"
        )
        missing.append(f"{path.relative_to(ROOT)} ({hint})")
    if missing:
        check("artifact-refs", False, f"referenced artifacts not on disk yet: {missing}", warn_only=True)
    else:
        check("artifact-refs", True, f"all {len(referenced)} referenced model artifacts exist")


def _known_model_versions() -> set[str]:
    versions: set[str] = set()
    for metadata in ROOT.glob("models/*.metadata.json"):
        try:
            value = json.loads(metadata.read_text(encoding="utf-8")).get("model_version")
        except (OSError, json.JSONDecodeError):
            continue
        if isinstance(value, str) and value:
            versions.add(value)
    return versions


def check_model_card_static() -> None:
    try:
        text = MODEL_CARD.read_text(encoding="utf-8")
    except OSError:
        check("model-card", False, "cannot read docs/MODEL_CARD.md")
        return
    findings = check_model_card.current_card_findings(text)
    if findings:
        check("model-card", False, findings[0])
    else:
        check("model-card", True, "reviewed model, feature version and artifact schema match the code")


def check_served_model() -> None:
    try:
        with urllib.request.urlopen(LOCAL_API, timeout=2) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (OSError, ValueError):
        check(
            "served-model",
            False,
            f"no local API answering at {LOCAL_API} (optional; start with make serve)",
            warn_only=True,
        )
        return
    served = payload.get("model_version") if isinstance(payload, dict) else None
    known = _known_model_versions()
    if served in known:
        check("served-model", True, f"server reports {served!r}, which has a metadata sidecar in models/")
    else:
        check(
            "served-model",
            False,
            f"server reports {served!r}, which matches no models/*.metadata.json "
            f"(known: {sorted(known) or 'none'}); rebuild via make demo or retrain",
        )


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Do not forward operator credentials to redirected destinations."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _fetch_json(url: str) -> Any:
    parsed = urlsplit(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError("Invalid doctor endpoint.")
    if parsed.query or parsed.fragment:
        raise ValueError("Doctor endpoint must not contain a query or fragment.")
    headers = {"Accept": "application/json"}
    token = os.environ.get("SMSD_METRICS_TOKEN", "").strip()
    if token and parsed.path.endswith(("/metrics/operations", "/metrics/distribution")):
        if parsed.scheme != "https" and parsed.hostname not in {"127.0.0.1", "::1", "localhost"}:
            raise ValueError("Metrics credentials require HTTPS or a loopback HTTP endpoint.")
        headers["X-SMSD-Metrics-Token"] = token
    request = urllib.request.Request(url, headers=headers)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())
    with opener.open(request, timeout=2) as response:
        content = response.read(MAX_DOCTOR_RESPONSE_BYTES + 1)
    if len(content) > MAX_DOCTOR_RESPONSE_BYTES:
        raise ValueError("Doctor response exceeds the JSON size limit.")
    return json.loads(content.decode("utf-8"))


def _expected_sidecar() -> Path:
    """Sidecar of the artifact the local API is expected to serve.

    ``SMSD_MODEL_PATH`` (the serving override used by docker/rollback drills)
    wins; otherwise the canonical ``make train`` output slot is expected.
    """
    override = os.environ.get("SMSD_MODEL_PATH", "").strip()
    if not override:
        return CANONICAL_MODEL_SIDECAR
    path = Path(override)
    if not path.is_absolute():
        path = ROOT / path
    return path.with_suffix(".metadata.json")


def _sidecar_model_version(sidecar: Path) -> str | None:
    try:
        payload = json.loads(sidecar.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    value = payload.get("model_version") if isinstance(payload, dict) else None
    return value if isinstance(value, str) and value else None


def _display_path(path: Path) -> str:
    try:
        return str(path.relative_to(ROOT))
    except ValueError:
        return str(path)


def check_operations_baseline() -> None:
    """Report the served model's content-free operations and drift signals.

    The local API is optional, so every outcome here stays warn_only. All
    reported values are monitor aggregates (counts, latencies, drift status,
    score summary) -- never message text or sender data -- and nothing is
    acted on automatically.
    """
    try:
        operations = _fetch_json(f"{OPERATIONS_API_BASE}/metrics/operations")
        distribution = _fetch_json(f"{OPERATIONS_API_BASE}/metrics/distribution")
        model_info = _fetch_json(f"{OPERATIONS_API_BASE}/model-info")
    except urllib.error.HTTPError as exc:
        detail = (
            "metrics unavailable or authorization rejected; check SMSD_METRICS_TOKEN and endpoint configuration"
            if exc.code in {401, 403, 404}
            else f"operator endpoint returned HTTP {exc.code}; inspect service health"
        )
        check("ops-baseline", False, detail, warn_only=True)
        return
    except ValueError:
        check("ops-baseline", False, "invalid endpoint, unsafe credential transport or JSON response", warn_only=True)
        return
    except OSError:
        check(
            "ops-baseline",
            False,
            "no local API answering at the configured endpoint (optional; start with make serve)",
            warn_only=True,
        )
        return

    snapshot = operations if isinstance(operations, dict) else {}
    check(
        "ops-metrics",
        snapshot.get("request_count") is not None,
        f"request_count={snapshot.get('request_count')} latency_p50_ms={snapshot.get('latency_p50_ms')} "
        f"latency_p95_ms={snapshot.get('latency_p95_ms')} (content-free /metrics/operations)",
        warn_only=True,
    )

    served = model_info.get("model_version") if isinstance(model_info, dict) else None
    try:
        card_text = MODEL_CARD.read_text(encoding="utf-8")
    except OSError:
        card_text = None
    if card_text is not None and served is not None:
        findings = check_model_card.current_card_findings(card_text, served_version=served)
        check(
            "model-card-served",
            not findings,
            findings[0] if findings else f"served model_version is {served!r}, matching MODEL_CARD.md",
            warn_only=True,
        )
    sidecar = _expected_sidecar()
    expected = _sidecar_model_version(sidecar)
    sidecar_label = _display_path(sidecar)
    if expected is None:
        check(
            "ops-served-version",
            False,
            f"served model_version is {served!r}; expected sidecar {sidecar_label} is missing or records none",
            warn_only=True,
        )
    elif served == expected:
        check("ops-served-version", True, f"served model_version is {served!r}, matching {sidecar_label}")
    else:
        check(
            "ops-served-version",
            False,
            f"served model_version is {served!r} but the expected sidecar {sidecar_label} records {expected!r}",
            warn_only=True,
        )

    payload = distribution if isinstance(distribution, dict) else {}
    drift = payload.get("drift")
    drift = drift if isinstance(drift, dict) else {}
    summary = payload.get("score_distribution")
    summary = summary if isinstance(summary, dict) else {}
    percentiles = summary.get("percentiles")
    percentiles = percentiles if isinstance(percentiles, dict) else {}
    status = drift.get("drift_status")
    measured = (
        f"psi={drift.get('psi')} window_samples={payload.get('samples_in_window')} "
        f"score mean={summary.get('mean')} p50={percentiles.get('p50')} p90={percentiles.get('p90')}"
    )
    if status == "no_baseline_configured":
        check(
            "ops-drift",
            False,
            f"monitor reports drift_status=no_baseline_configured "
            f"(baseline_status={payload.get('baseline_status')!r}; {measured}); "
            f"export a reference with python -m src.train --monitor-baseline-output <new private file> "
            "--monitor-baseline-source synthetic_diagnostic|approved_development and "
            "serve it via SMSD_MONITOR_BASELINE_PATH",
            warn_only=True,
        )
    elif status in DRIFT_OK_STATUSES:
        check("ops-drift", True, f"drift_status={status!r} ({measured})")
    else:
        check(
            "ops-drift",
            False,
            f"drift_status={status!r} reported for review ({measured}); measured values only, never auto-act",
            warn_only=True,
        )


def check_docs_index() -> None:
    if not DOCS_INDEX.is_file():
        check("docs-index", False, f"{DOCS_INDEX.relative_to(ROOT)} is missing")
        return
    index = DOCS_INDEX.read_text(encoding="utf-8")
    unlinked = sorted(
        doc.name for doc in ROOT.glob("docs/*.md") if doc.name != DOCS_INDEX.name and f"({doc.name})" not in index
    )
    if unlinked:
        check("docs-index", False, f"docs not linked from docs/README.md: {unlinked}")
    else:
        check("docs-index", True, "every docs/*.md is linked from the documentation index")


def main(argv: Sequence[str] = ()) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository-parity", metavar="MAIN_SHA", help="Report checkout parity using local Git only.")
    args = parser.parse_args(argv)
    if args.repository_parity is not None:
        try:
            report = repository_parity(args.repository_parity)
        except (OSError, subprocess.SubprocessError, ValueError):
            print(json.dumps({"status": "parity_check_unavailable"}), file=sys.stderr)
            return 2
        print(json.dumps(report, sort_keys=True))
        return 0 if report["status"] == "matched" else 1
    check_python_constraints()
    check_git_state()
    check_artifact_references()
    check_model_card_static()
    check_served_model()
    check_operations_baseline()
    check_docs_index()
    print()
    if FAILURES:
        print(f"doctor: {len(FAILURES)} failure(s): {FAILURES}")
        return 1
    print(f"doctor: passed with {len(WARNINGS)} warning(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
