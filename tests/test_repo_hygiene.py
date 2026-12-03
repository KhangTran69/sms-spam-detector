"""Repository hygiene checks for deployment, dependencies, CI, docs, and secrets.

Fast and deterministic: no training, no network, no base data, and no model
artifact are required. These tests verify that the files added alongside the
model/service stay consistent with each other (bounded dependencies, non-root
container, CI quality gates, no committed secrets) and that the documentation
keeps the synthetic-only evidence caveat.

They verify evidence wording and repository links without asserting measured
metrics, which change whenever the artifact is retrained.
"""

from __future__ import annotations

import fnmatch
import json
import re
import sys
import tomllib
from pathlib import Path

import pytest
from packaging.specifiers import SpecifierSet
from packaging.version import Version

ROOT = Path(__file__).resolve().parents[1]

REQUIRED_FILES = [
    "README.md",
    "Dockerfile",
    ".dockerignore",
    "docker-compose.yml",
    "Makefile",
    "pyproject.toml",
    "requirements.txt",
    "requirements-dev.txt",
    "constraints.txt",
    ".github/workflows/ci.yml",
    "docs/README.md",
    "docs/DATA_COLLECTION.md",
    "docs/DONATION_INTAKE.md",
    "docs/DATASET_INVENTORY.md",
    "docs/evaluation.md",
    "docs/DEPLOYMENT.md",
    "docs/MODEL_CARD.md",
    "docs/RETRAINING.md",
    "docs/PRIVACY.md",
    "docs/HUMAN_REVIEW.md",
    "tests/test_repo_hygiene.py",
]

MAKEFILE_TARGETS = [
    "install",
    "dev-install",
    "test",
    "lint",
    "format",
    "typecheck",
    "train",
    "evaluate",
    "datasets",
    "eval",
    "rehearse-consented",
    "serve",
    "docker-build",
    "docker-run",
    "clean",
    "pilot-preflight",
]

SECRET_PATTERNS = {
    "AWS access key id": re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    "private key block": re.compile(r"-----BEGIN (?:RSA |EC |DSA |OPENSSH )?PRIVATE KEY-----"),
    "GitHub token": re.compile(r"\bgh[pousr]_[A-Za-z0-9]{36,}\b"),
    "Google API key": re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b"),
    "Slack token": re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b"),
}

TEXT_SUFFIXES = {
    ".py",
    ".md",
    ".txt",
    ".toml",
    ".yml",
    ".yaml",
    ".json",
    ".cfg",
    ".ini",
    ".sh",
    ".html",
    ".css",
    ".js",
}
TEXT_NAMES = {"Dockerfile", "Makefile", ".dockerignore", ".gitignore"}
SKIP_DIRS = {
    ".git",
    ".venv",
    "venv",
    "__pycache__",
    ".pytest_cache",
    ".ruff_cache",
    ".mypy_cache",
    "models",
    "data",
    "notebooks",
    ".zwork",
    "htmlcov",
}


def _doc(relative_path: str) -> str:
    """Read a Markdown doc with line-wrapping normalized to single spaces."""
    return " ".join(_text(relative_path).split())


def _text(relative_path: str) -> str:
    return (ROOT / relative_path).read_text(encoding="utf-8", errors="replace")


def _requirement_specs(relative_path: str) -> dict[str, str]:
    """Map package name -> version specifier string for a requirements file."""
    specs: dict[str, str] = {}
    for raw in _text(relative_path).splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line or line.startswith("-"):
            continue
        match = re.match(r"^(?P<name>[A-Za-z0-9][A-Za-z0-9._-]*)(?:\[[^\]]+\])?\s*(?P<specs>.*)$", line)
        assert match, f"{relative_path}: unparseable requirement line: {raw!r}"
        specs[match.group("name").lower()] = match.group("specs").strip()
    return specs


def _gitignore_lines() -> list[str]:
    return [
        line.strip() for line in _text(".gitignore").splitlines() if line.strip() and not line.strip().startswith("#")
    ]


def _is_git_ignored(relative_path: str) -> bool:
    rel = relative_path.replace("\\", "/")
    basename = Path(rel).name
    ignored = False
    for raw_pattern in _gitignore_lines():
        negated = raw_pattern.startswith("!")
        pattern = raw_pattern[1:] if negated else raw_pattern
        pattern = pattern.rstrip("/")
        matches = fnmatch.fnmatch(rel, pattern) or fnmatch.fnmatch(basename, pattern)
        matches = matches or ("/" not in pattern and (rel == pattern or rel.startswith(pattern + "/")))
        if matches:
            ignored = not negated
    return ignored


def _iter_text_files() -> list[Path]:
    files: list[Path] = []
    for path in ROOT.rglob("*"):
        if not path.is_file():
            continue
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        if path.suffix.lower() in TEXT_SUFFIXES or path.name in TEXT_NAMES:
            files.append(path)
    return files


@pytest.mark.parametrize("relative_path", REQUIRED_FILES)
def test_required_files_exist(relative_path: str) -> None:
    path = ROOT / relative_path
    assert path.is_file(), f"required file is missing: {relative_path}"
    assert path.stat().st_size > 0, f"required file is empty: {relative_path}"


def test_requirements_are_bounded() -> None:
    runtime = _requirement_specs("requirements.txt")
    expected = {
        "numpy",
        "pandas",
        "scikit-learn",
        "joblib",
        "fastapi",
        "uvicorn",
        "pydantic",
        "matplotlib",
    }
    assert expected <= set(runtime), f"missing runtime dependencies: {sorted(expected - set(runtime))}"
    for name, specs in runtime.items():
        assert ">=" in specs, f"{name} needs a lower bound in requirements.txt: {specs!r}"
        assert "<" in specs, f"{name} needs an upper bound in requirements.txt: {specs!r}"

    dev = _requirement_specs("requirements-dev.txt")
    assert {"ruff", "mypy", "pytest", "httpx"} <= set(dev)
    for name, specs in dev.items():
        assert ">=" in specs and "<" in specs, f"{name} must be bounded in requirements-dev.txt: {specs!r}"


def test_requirements_files_do_not_drift_from_pyproject() -> None:
    project = tomllib.loads(_text("pyproject.toml"))["project"]
    runtime = _requirement_specs("requirements.txt")
    development = _requirement_specs("requirements-dev.txt")

    def project_specs(requirements: list[str]) -> dict[str, str]:
        parsed: dict[str, str] = {}
        for requirement in requirements:
            match = re.match(r"^(?P<name>[A-Za-z0-9][A-Za-z0-9._-]*)(?:\[[^\]]+\])?\s*(?P<specs>.*)$", requirement)
            assert match, f"unparseable pyproject requirement: {requirement!r}"
            parsed[match.group("name").lower()] = match.group("specs").strip()
        return parsed

    assert runtime == project_specs(project["dependencies"])
    assert development == project_specs(project["optional-dependencies"]["dev"])


def test_constraints_match_bounded_ranges() -> None:
    constraints_text = _text("constraints.txt")
    assert "pip freeze" in constraints_text
    assert "3.13" in constraints_text, "constraints.txt must state it is the tester's Python 3.13 environment"

    pins: dict[str, str] = {}
    for raw in constraints_text.splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        assert "==" in line, f"constraints.txt should contain exact == pins, got {raw!r}"
        name, version = line.split("==", 1)
        pins[name.strip().lower()] = version.strip()

    assert len(pins) >= 20, "constraints.txt looks incomplete for a full pip freeze"
    for name, specs in _requirement_specs("requirements.txt").items():
        assert name in pins, f"constraints.txt is missing the {name} pin"
        assert Version(pins[name]) in SpecifierSet(specs), (
            f"pinned {name}=={pins[name]} does not satisfy requirements.txt range {specs!r}"
        )


def test_pyproject_configures_pytest_ruff_and_mypy() -> None:
    config = tomllib.loads(_text("pyproject.toml"))

    project = config["project"]
    assert project["requires-python"] == ">=3.11"
    assert str(project["version"])

    pytest_options = config["tool"]["pytest"]["ini_options"]
    assert pytest_options["testpaths"] == ["tests"]
    assert pytest_options["addopts"] == "-ra --cov=src --cov=api --cov-report=term-missing --cov-fail-under=92"

    ruff = config["tool"]["ruff"]
    assert ruff["target-version"] == "py311"
    assert ruff["line-length"] == 120
    selected = set(ruff["lint"]["select"])
    assert {"E", "F", "I", "UP", "B", "SIM"} <= selected
    assert ruff["lint"]["isort"]["known-first-party"] == ["src", "api", "scripts"]

    mypy = config["tool"]["mypy"]
    assert mypy["python_version"] == "3.11"
    assert mypy["files"] == ["src", "api"]
    assert mypy["ignore_missing_imports"] is True
    assert mypy["warn_unused_ignores"] is True


def test_readme_preserves_evidence_limit_and_required_sections() -> None:
    readme = _text("README.md")
    assert len(readme.splitlines()) <= 160

    expected = (
        "**Evidence limit:** every Philippine message tracked in this repository is synthetic, and the public UCI corpus is English. "
        "A public one-person Philippine inbox has been evaluated in a group-isolated internal test split (1,664 normalized rows; 10 ham and 228 spam test examples), but it is not an independent corpus holdout, consented data, or representative. "
        "This diagnostic is not real-world accuracy. The tool is assistive only: do not block, report, or penalize anyone based on a prediction. "
        "Full limitations: [docs/MODEL_CARD.md §4](docs/MODEL_CARD.md#4-evaluation-and-the-synthetic-only-caveat)."
    )
    quote_lines: list[str] = []
    in_evidence_quote = False
    for line in readme.splitlines():
        if line.startswith("> **Evidence limit:**"):
            in_evidence_quote = True
        if in_evidence_quote:
            if not line.startswith(">"):
                break
            quote_lines.append(line[2:] if line.startswith("> ") else line[1:])
    assert quote_lines
    assert " ".join(" ".join(quote_lines).split()) == " ".join(expected.split())

    for required in ("## Quickstart", "## API", "## Evaluation", "docs/README.md"):
        assert required in readme


def test_readme_local_file_links_resolve() -> None:
    readme = _text("README.md")
    for target in re.findall(r"\]\(([^)]+)\)", readme):
        if target.startswith(("https://", "http://", "mailto:")):
            continue
        local_path = target.split("#", 1)[0]
        if local_path:
            assert (ROOT / local_path).is_file(), f"README link target is missing: {local_path}"


def test_project_declares_mit_license_and_dataset_terms() -> None:
    config = tomllib.loads(_text("pyproject.toml"))
    assert config["project"]["license"] == "MIT"
    assert config["project"]["license-files"] == ["LICENSE"]
    assert "License :: OSI Approved :: MIT License" not in config["project"].get("classifiers", [])
    assert any(requirement.startswith("setuptools>=77") for requirement in config["build-system"]["requires"])

    license_text = _text("LICENSE")
    assert license_text.startswith("MIT License")
    assert "Permission is hereby granted, free of charge" in license_text
    assert 'THE SOFTWARE IS PROVIDED "AS IS"' in license_text

    notice = "Licensed under the MIT License; see [LICENSE](LICENSE). Bundled datasets retain their own licenses"
    assert notice in _text("README.md")
    assert notice in _text("CONTRIBUTING.md")


def test_dockerfile_is_nonroot_and_has_stdlib_healthcheck() -> None:
    dockerfile = _text("Dockerfile")

    # Pinned slim runtime base (the ARG is overridable, default 3.12).
    assert re.search(r"(?m)^ARG PYTHON_VERSION=3\.12$", dockerfile)
    assert re.search(r"(?m)^FROM python:\$\{PYTHON_VERSION\}-slim", dockerfile)

    users = re.findall(r"(?m)^USER\s+(\S+)", dockerfile)
    assert users, "Dockerfile must switch to a non-root USER"
    assert users[-1] not in {"root", "0", "0:0"}, f"final USER is root: {users[-1]}"
    assert not users[-1].startswith("root")

    assert re.search(r"(?m)^HEALTHCHECK\b", dockerfile)
    assert "/health" in dockerfile
    assert "urllib.request" in dockerfile, "healthcheck must use the Python stdlib (curl is absent in slim)"
    assert "EXPOSE 8000" in dockerfile
    assert "uvicorn" in dockerfile and "api.main:app" in dockerfile
    assert "org.opencontainers.image.title" in dockerfile

    # The artifact/data must never be copied into the image; they are mounted.
    copy_lines = [line for line in dockerfile.splitlines() if line.strip().upper().startswith("COPY")]
    for line in copy_lines:
        assert "models/" not in line and " data/" not in line, f"artifact/data copied into image: {line!r}"


def test_dockerignore_excludes_data_models_and_secrets() -> None:
    entries = [
        line.strip()
        for line in _text(".dockerignore").splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]
    for expected in (".git", ".venv", "data/", "models/", ".env"):
        assert expected in entries, f".dockerignore must exclude {expected}"
    assert "*.pkl" in entries
    assert "*.joblib" in entries


def test_compose_mounts_model_read_only_and_sets_env() -> None:
    compose = _text("docker-compose.yml")
    assert "8000" in compose
    assert "./models:/app/models:ro" in compose
    assert "SMSD_MODEL_PATH" in compose
    assert "SMSD_CORS_ORIGINS" in compose
    assert "healthcheck:" in compose
    assert "restart:" in compose
    assert "cap_drop:" in compose
    assert "no-new-privileges" in compose
    assert "pids:" in compose or "pids_limit:" in compose
    assert "read_only: true" in compose
    assert "tmpfs:" in compose


def test_ci_runs_quality_gates_on_supported_versions() -> None:
    workflow = _text(".github/workflows/ci.yml")
    assert '"3.11"' in workflow and '"3.12"' in workflow
    assert "matrix:" in workflow
    assert "pip install -r requirements.txt -r requirements-dev.txt" in workflow
    assert "ruff check ." in workflow
    assert "ruff format --check ." in workflow
    assert "mypy src api" in workflow
    assert "pytest -q" in workflow
    assert "npm run lint:js" in workflow, "CI must run the JS/UI linter"
    assert "npm run test:modules" in workflow, "CI must run the UI module boundary tests"
    assert "docker build" in workflow and "deployment-smoke" in workflow
    assert "permissions:" in workflow and "contents: read" in workflow
    assert "secrets." not in workflow, "CI must not reference repository secrets"


def test_makefile_phony_and_targets() -> None:
    makefile = _text("Makefile")
    phony_lines = [line for line in makefile.splitlines() if line.startswith(".PHONY:")]
    assert phony_lines, "Makefile needs a .PHONY declaration"
    phony = set(phony_lines[0].replace(".PHONY:", "").split())
    assert set(MAKEFILE_TARGETS) <= phony, f"missing .PHONY targets: {sorted(set(MAKEFILE_TARGETS) - phony)}"
    for target in MAKEFILE_TARGETS:
        assert re.search(rf"(?m)^{re.escape(target)}:", makefile), f"Makefile target missing: {target}"


def test_pilot_preflight_target_is_documented_in_makefile_header() -> None:
    makefile = _text("Makefile")
    lines = makefile.splitlines()
    header_end = next(index for index, line in enumerate(lines) if line.strip() and not line.startswith("#"))
    assert any(line.startswith("#   make pilot-preflight ") for line in lines[:header_end]), (
        "Makefile header must document pilot-preflight"
    )
    printed = [re.search(r"sed -n '(\d+),(\d+)p'", line) for line in lines if "sed -n" in line]
    assert printed and all(printed), "help must print the header block with a fixed sed range"
    assert all(int(match.group(2)) > header_end for match in printed), (
        "help must keep printing the complete documented header block"
    )


def test_gitignore_keeps_docs_tests_tracked_and_artifacts_ignored() -> None:
    gitignore = _text(".gitignore")
    assert "models/*.pkl" in gitignore
    assert "models/*.joblib" in gitignore
    assert "data/raw/*" in gitignore
    assert ".env" in gitignore

    for path in ("docs/README.md", "docs/DEPLOYMENT.md", "tests/test_repo_hygiene.py", "tests/test_api.py"):
        assert not _is_git_ignored(path), f".gitignore unexpectedly ignores {path}"
    for path in (
        "models/spam_detector_v1.pkl",
        "models/spam_detector_v1.joblib",
        "data/raw/spam.csv",
        "data/external/ph-spam-marketing-sms.zip",
        "data/donations/donations.sqlite3",
        "data/feedback/reports.jsonl",
        ".env",
    ):
        assert _is_git_ignored(path), f".gitignore should ignore {path}"
    assert not _is_git_ignored("data/external/README.md")
    assert not _is_git_ignored("data/templates/consented_ph_sms_template.csv")
    assert not _is_git_ignored("data/raw/ph_supplement_4.csv")
    assert not _is_git_ignored("data/raw/ph_supplement_5.csv")


def test_required_docs_are_present_and_linked_from_index() -> None:
    index = _text("docs/README.md")
    for relative_path in REQUIRED_FILES:
        if not relative_path.startswith("docs/") or relative_path == "docs/README.md":
            continue
        doc_name = Path(relative_path).name
        assert relative_path in REQUIRED_FILES
        assert doc_name in index, f"docs/README.md does not link {doc_name}"
        assert len(_text(relative_path)) > 500, f"{relative_path} looks empty"


def test_documentation_index_local_links_resolve() -> None:
    index = _text("docs/README.md")
    for target in re.findall(r"\]\(([^)]+)\)", index):
        if target.startswith(("https://", "http://", "mailto:")):
            continue
        local_path = target.split("#", 1)[0]
        if local_path:
            assert (ROOT / "docs" / local_path).is_file(), f"Documentation index link is missing: {local_path}"


def test_docs_state_synthetic_only_and_privacy_limits() -> None:
    data = _doc("docs/DATA_COLLECTION.md").lower()
    assert "synthetic" in data
    assert "consent" in data
    assert "mask" in data
    assert re.search(r"no\W+representative\W+real\W+philippine", data)

    model_card = _doc("docs/MODEL_CARD.md").lower()
    assert "synthetic" in model_card
    assert "no representative philippine performance estimate is available" in model_card
    assert "public one-person inbox diagnostic" in model_card
    assert "assistive" in model_card
    assert re.search(r"no\W+representative\W+real\W+philippine", model_card)
    assert "dataset_inventory.md" in model_card, "model card metrics source must link the dated evaluation inventory"

    privacy = _doc("docs/PRIVACY.md").lower()
    assert "prediction/analysis requests are processed in memory only" in privacy
    assert "localstorage" in privacy
    assert "opt-in" in privacy

    deployment = _doc("docs/DEPLOYMENT.md")
    assert "SMSD_MODEL_PATH" in deployment
    assert "SMSD_CORS_ORIGINS" in deployment
    assert "HEALTHCHECK" in deployment
    assert "TLS" in deployment
    assert "rollback" in deployment.lower()

    retraining = _doc("docs/RETRAINING.md").lower()
    assert "rollback" in retraining
    assert "holdout" in retraining
    assert "monitor" in retraining


def test_consent_study_handoff_has_roles_and_no_invented_sample_target() -> None:
    handoff = _doc("docs/DATA_COLLECTION.md").lower()
    for role in (
        "project owner",
        "qualified privacy/legal reviewer",
        "data steward",
        "two independent labelers",
        "sealed-test custodian",
    ):
        assert role in handoff
    assert "does not prove contributors are independent" in handoff
    assert "before any sealed test is opened" in handoff

    execution = _doc("docs/IMPROVEMENT_EXECUTION.md").lower()
    assert "this project sets no sample-size target" in execution
    assert not re.search(r"\b5\s*[–-]\s*8\b", execution)


def test_public_kaggle_evaluation_is_attributed_and_explicitly_limited() -> None:
    evaluation = _doc("docs/evaluation.md").lower()
    assert "scottleechua/ph-spam-marketing-sms-w-timestamps" in evaluation
    assert "cc by 4.0" in evaluation
    assert "single inbox" in evaluation
    assert "not representative" in evaluation
    assert "onzero0/tagalog-sms" in evaluation
    assert "cc0" in evaluation
    assert "sender field" in evaluation
    assert "bwandoWando".lower() in evaluation
    assert "notanne1305" in evaluation
    assert "data103_filipino_spam_detection" in evaluation
    assert "blocked" in evaluation
    assert "cc by-nc-sa 4.0" in evaluation
    assert "bsd 3-clause" in evaluation
    assert "downstream license compatibility" in evaluation
    assert "make datasets" in evaluation
    assert "make eval" in evaluation
    assert "reports/eval/" in evaluation

    external = _doc("data/external/README.md").lower()
    assert "scott lee chua" in external
    assert "one person's inbox" in external
    assert "tagalog-sms" in external
    assert "intentionally discards the sender field" in external
    assert "root has no license file" in external
    assert "blocked" in external
    assert "cc by-nc-sa 4.0" in external
    assert "bsd 3-clause" in external
    assert "space-level mit" in external

    readme = _doc("README.md").lower()
    assert "docs/evaluation.md" in readme
    assert "docs/dataset_inventory.md" in readme
    assert "cc by 4.0" in evaluation
    assert "dataset=tagalog-sms" in evaluation
    model_card = _doc("docs/MODEL_CARD.md").lower()
    assert "kaggle" in model_card
    assert "group-isolated internal split diagnostic" in model_card
    # The Tagalog-SMS corpus was fetched and diagnosed on 2026-11-28; the model
    # card must state that outcome and the bwandowando stop, never a stale
    # "not fetched" claim.
    assert "tagalog-sms was fetched and diagnosed on 2026-11-28" in model_card
    assert "bwandowando philippine spam/scam corpus is **blocked**" in model_card
    assert "real personal data beyond sms text" in model_card
    assert "no version bump and no release were made" in model_card
    assert "uncalibrated model score" in model_card
    assert "onzero0/tagalog-sms" in model_card
    assert "cc0" in model_card
    assert "raw local downloads must still be treated as sensitive" in model_card


def test_donation_collection_docs_cover_consent_retention_privacy_and_dpa() -> None:
    collection = _doc("docs/DONATION_INTAKE.md").lower()
    for term in (
        "smsd_donations_enabled",
        "smsd_donations_operator_contact",
        "2026-11-01-v4",
        "90 days",
        "withdraw",
        "pending_review",
        "eligible_for_modeling",
        "data privacy act of 2012",
        "public availability is not consent",
        "scraping public pages is not automatically exempt",
        "data103_filipino_spam_detection",
    ):
        assert term in collection
    assert "privacy-notice.md" in collection
    assert "make export-donations" in collection
    assert "outside the repository" in collection

    notice = _doc("docs/privacy-notice.md").lower()
    assert "2026-11-01-v4" in notice
    assert "90 days" in notice
    assert "withdrawal" in notice
    assert "optional" in notice

    privacy = _doc("docs/PRIVACY.md").lower()
    assert "prediction and analysis endpoints" in privacy
    assert "optional, consent-gated donation" in privacy


def test_no_obvious_secrets_committed() -> None:
    findings: list[str] = []
    for path in _iter_text_files():
        try:
            content = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for label, pattern in SECRET_PATTERNS.items():
            if pattern.search(content):
                findings.append(f"{path.relative_to(ROOT)}: possible {label}")
    assert not findings, "possible secrets committed:\n" + "\n".join(findings)


def test_per_python_constraints_pin_runtime_dependencies() -> None:
    runtime = {"numpy", "pandas", "scikit-learn", "joblib", "fastapi", "uvicorn", "pydantic", "matplotlib"}
    for version in ("3.11", "3.12", "3.13"):
        text = (ROOT / "constraints" / f"py{version}.txt").read_text(encoding="utf-8")
        assert f"--python-version {version}" in text
        pinned = {line.split("==")[0].split("[")[0].strip().lower() for line in text.splitlines() if "==" in line}
        assert runtime <= pinned, (version, runtime - pinned)


def test_web_assets_are_packaged_with_api() -> None:
    import api.main

    assert api.main.WEB_DIR == ROOT / "api" / "web"
    assert (api.main.WEB_DIR / "index.html").is_file()
    assert '"web/*"' in (ROOT / "pyproject.toml").read_text(encoding="utf-8")


def test_field_evaluation_readiness_is_not_misrepresented_as_results() -> None:
    protocol = _doc("docs/PH_FIELD_EVALUATION_READINESS.md").lower()
    assert "methodology only" in protocol
    assert "no new datasets" in protocol
    assert "independent campaigns" in protocol
    assert "chronological" in protocol
    assert "acceptance gates" in protocol
    assert "not performed with real sms" in protocol
    assert "make rehearse-consented" in protocol
    index = _text("docs/README.md")
    assert "PH_FIELD_EVALUATION_READINESS.md" in index
    assert "OPERATIONAL_AND_ACCESSIBILITY_REVIEW.md" in index


def test_owner_decisions_record_ratification() -> None:
    text = (ROOT / "docs" / "OWNER_DECISIONS.md").read_text(encoding="utf-8")
    assert text.count("Decided 2026-11-28") == 6
    assert text.count("pending qualified-reviewer countersign") == 2
    assert text.count("Pending") == 0, "no decision row may remain Pending"


def test_evaluation_plan_template_prefills_registration_fields() -> None:
    template = json.loads((ROOT / "docs" / "templates" / "consented-evaluation-plan.json").read_text(encoding="utf-8"))
    widths = template["maximum_cluster_interval_width"]
    assert widths == {
        "precision": 0.10,
        "recall": 0.15,
        "f1": 0.12,
        "false_positive_rate": 0.10,
        "false_negative_rate": 0.15,
    }
    assert template["minimum_campaign_groups"] == 12
    assert template["minimum_coverage"]["language"] == {"en": 100, "tl": 100, "tl-en": 100}
    assert template["minimum_coverage"]["category"] == {
        "otp": 150,
        "bank_alert": 150,
        "delivery": 150,
        "spam_top3": 300,
    }
    assert template["registered_at"] is None, "registration happens at sealed-test setup, not before"


def test_tagalog_sms_attempt_is_recorded() -> None:
    record = (ROOT / "docs" / "benchmarks" / "tagalog-sms-attempt-20261128.md").read_text(encoding="utf-8")
    assert "make datasets DATASET=tagalog-sms" in record
    assert "2026-11-28" in record
    assert "Kaggle credentials are required" in record or "normalized" in record.lower()
    inventory = (ROOT / "docs" / "DATASET_INVENTORY.md").read_text(encoding="utf-8")
    assert "fetched + normalized 2026-11-28" in inventory


def test_human_task_kits_exist_and_are_ready_to_run() -> None:
    script = (ROOT / "docs" / "templates" / "comprehension-session-script.md").read_text(encoding="utf-8")
    assert script.count("| ") >= 12, "fixture table with 12 rows"
    assert "low score" in script and "guarantee" in script, "guarantee probe required"
    worksheet = (ROOT / "docs" / "templates" / "labeling-worksheet.md").read_text(encoding="utf-8")
    for column in ("record_id", "labeler_1_label", "labeler_2_label", "adjudicated_label", "adjudicator"):
        assert column in worksheet
    draft = (ROOT / "docs" / "templates" / "pilot-recruitment-draft.md").read_text(encoding="utf-8")
    assert "2026-11-01-v4" in draft and "withdraw" in draft


def test_architecture_docs_do_not_describe_unimplemented_behavior() -> None:
    architecture = _doc("docs/ARCHITECTURE.md")
    for stale in (
        "deduplication.py",
        "HistGradientBoosting",
        "RandomForest",
        "max_length=1600",
        "sms_spam_model.joblib",
        "masked text, confidence, consent",
        "Generate candidate retraining batch",
    ):
        assert stale not in architecture, f"stale architecture claim: {stale}"


def test_security_workflow_and_dependabot_exist() -> None:
    workflow = _text(".github/workflows/security.yml")
    assert "pip-audit" in workflow or "pip_audit" in workflow
    assert "permissions:" in workflow
    assert "contents: read" in workflow
    assert "npm audit" in workflow
    dependabot = _text(".github/dependabot.yml")
    assert "pip" in dependabot and "npm" in dependabot


def test_constraint_tiers_are_regenerated_together() -> None:
    script = _text("scripts/update_constraints.py")
    assert 'PYTHON_TIERS = ("3.11", "3.12", "3.13")' in script
    assert '"--extra", "dev", "--extra", "redis"' in script
    assert '"--python-platform",' in script
    makefile = _text("Makefile")
    for target in ("constraints:", "check-constraints:", "upgrade-constraints:"):
        assert target in makefile
    assert "$(PYTHON) scripts/update_constraints.py --check" in makefile
    assert "$(PYTHON) scripts/update_constraints.py --upgrade" in makefile


def test_model_artifact_pin_is_wired_into_ci() -> None:
    # The model bundle's metadata sidecar travels with the artifact, so it
    # is a self-consistency check rather than an independent trust anchor. This
    # test keeps the independent pin in git and the drift-fail CI gate that uses
    # it, so a re-serialized or drifting bundle cannot silently change the
    # model whose verdict is served. The bundle itself stays git-ignored.
    pin_file = ROOT / "models" / "MODEL_PINS.sha256"
    assert pin_file.is_file(), "missing independent model artifact pin file"
    assert not _is_git_ignored("models/MODEL_PINS.sha256"), "pin must be tracked"

    verifier = ROOT / "scripts" / "verify_model_pin.py"
    assert verifier.is_file(), "missing model pin verifier"
    assert not _is_git_ignored("scripts/verify_model_pin.py")

    ci = _text(".github/workflows/ci.yml")
    assert "model-pin:" in ci
    assert "verify_model_pin.py" in ci

    release = _text(".github/workflows/release-provenance.yml")
    assert "verify_model_pin.py" in release

    security = _text(".github/workflows/security.yml")
    assert "requirements-dev.txt" in security
    assert "pip_audit" in security

    # Every pin line must be a well-formed `<64-hex-sha256>  <path>` reference.
    pin_lines = [
        line
        for line in pin_file.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]
    assert pin_lines, "pin file must contain at least one bundle digest"
    for line in pin_lines:
        assert re.fullmatch(r"[0-9a-fA-F]{64}[ \t]+\S+", line), f"malformed pin line: {line!r}"


def test_feedback_targets_are_wired() -> None:
    makefile = _text("Makefile")
    assert "feedback-summary:" in makefile
    assert "triage-feedback:" in makefile
    pyproject = _text("pyproject.toml")
    assert 'smsd-feedback = "src.feedback:_main"' in pyproject
    assert 'smsd-triage = "src.active_learning:main"' in pyproject


def test_dockerfile_disables_uvicorn_access_log() -> None:
    dockerfile = _text("Dockerfile")
    cmd_lines = [line for line in dockerfile.splitlines() if line.strip().startswith("CMD ")]
    assert cmd_lines, "Dockerfile must declare a CMD"
    assert any("--no-access-log" in line for line in cmd_lines), (
        "container deployments must not emit Uvicorn access logs with client IPs"
    )


def test_dockerfile_does_not_trust_forwarded_headers() -> None:
    dockerfile = _text("Dockerfile")
    cmd_lines = [line for line in dockerfile.splitlines() if line.strip().startswith("CMD ")]
    assert cmd_lines, "Dockerfile must declare a CMD"
    assert any("--no-proxy-headers" in line for line in cmd_lines), (
        "container deployments must not trust client-supplied forwarding headers"
    )


def test_model_card_records_reviewed_model_consistent_with_code() -> None:
    sys.path.insert(0, str(ROOT / "scripts"))
    import check_model_card

    text = (ROOT / "docs" / "MODEL_CARD.md").read_text(encoding="utf-8")
    assert check_model_card.current_card_findings(text) == []


def test_documentation_drift_guards_are_wired_into_make_and_ci() -> None:
    """The three docs guards must stay reachable from one make target and run in CI.

    Each guard script is unit-tested on its own; this pins the wiring so a
    renamed target or a dropped CI step cannot silently disable a guard.
    """
    makefile = _text("Makefile")
    phony = next(line for line in makefile.splitlines() if line.startswith(".PHONY:"))
    for target in ("check-headlines", "check-docs", "check-model-card", "check-docs-drift"):
        assert target in phony.split(), f"{target} must be declared .PHONY"
        assert f"\n{target}:" in makefile, f"{target} must be a make target"
    aggregate = makefile.split("\ncheck-docs-drift:", 1)[1].split("\n\n", 1)[0]
    assert "check-headlines check-docs check-model-card" in aggregate, (
        "check-docs-drift must depend on all three guards"
    )
    for target, script in (
        ("check-headlines", "check_headline_claims.py"),
        ("check-docs", "check_docs_index.py"),
        ("check-model-card", "check_model_card.py"),
    ):
        recipe = makefile.split(f"\n{target}:", 1)[1].split("\n\n", 1)[0]
        assert script in recipe, f"{target} must run {script}"
        assert (ROOT / "scripts" / script).is_file(), f"{script} must exist"
    workflow = _text(".github/workflows/ci.yml")
    for script in ("check_headline_claims.py", "check_docs_index.py", "check_model_card.py"):
        assert script in workflow, f"CI must run {script}"


def test_month1_state_refresh_points_to_authoritative_decisions() -> None:
    """Historical snapshots must not be read as the current owner/gate state."""
    roadmap = _text("docs/ROADMAP.md")
    assert "### State refresh (2026-12-02, no new measurements)" in roadmap
    assert 'snapshot\'s "never fetched" row' in roadmap
    assert "D1 as **decided 2026-11-28**" in roadmap
    assert "**85% target as decided**" in roadmap
    assert "The draft program authorizes no collection, evaluation, release, or deployment" in roadmap
    assert 'supersede its "all remain undecided" wording' in roadmap

    execution = _text("docs/IMPROVEMENT_EXECUTION.md")
    assert "refreshed\n> 2026-12-02" in execution
    assert "D6's coverage target is also decided" in execution

    readiness = _text("docs/PH_FIELD_EVALUATION_READINESS.md")
    assert "**State pointer (2026-12-02, no new measurements):**" in readiness
    assert "D3 also remains pending the\nqualified-reviewer countersign" in readiness
    assert "no authorized consented corpus exists" in readiness


def test_api_contract_guard_is_wired_into_make_and_ci() -> None:
    """The API contract guard must stay reachable from one make target and run in CI.

    Renaming the target or dropping the CI step would silently disable the
    wire-contract pin; this test refuses that.
    """
    makefile = _text("Makefile")
    phony = next(line for line in makefile.splitlines() if line.startswith(".PHONY:"))
    assert "check-api-contract" in phony.split(), "check-api-contract must be declared .PHONY"
    assert "\ncheck-api-contract:" in makefile, "check-api-contract must be a make target"
    ci = _text(".github/workflows/ci.yml")
    assert "python scripts/check_api_contract.py" in ci, "CI must run the API contract guard"


def test_program_status_guard_is_wired_into_make_and_ci() -> None:
    """The program gate index guard must stay reachable and enforced.

    Renaming the target, dropping the CI step, or editing the manifest's gate
    set would silently weaken the program gate audit trail; this test refuses
    that.
    """
    makefile = _text("Makefile")
    phony = next(line for line in makefile.splitlines() if line.startswith(".PHONY:"))
    for target in ("program-status", "check-program-status"):
        assert target in phony.split(), f"{target} must be declared .PHONY"
        assert f"\n{target}:" in makefile or f" {target}:" in makefile
    assert "check_program_status.py" in makefile
    ci = _text(".github/workflows/ci.yml")
    assert "python scripts/check_program_status.py" in ci
    manifest = json.loads(_text("docs/program-status.json"))
    assert [gate["id"] for gate in manifest["gates"]] == [
        "G0", "G1", "G1b", "G2", "G3", "G4", "G5", "G6", "G7"
    ]
def test_g1b_decision_guard_is_wired_into_make_and_ci() -> None:
    """The G1b decision guard must stay reachable and advisory.
    Renaming a target, dropping the CI step, or turning the completion
    check into a CI gate would silently break the G1b audit trail or
    make an unsigned slate red in CI; this test refuses that.
    """
    makefile = _text("Makefile")
    phony = next(line for line in makefile.splitlines() if line.startswith(".PHONY:"))
    for target in ("g1b-status", "check-g1b", "apply-g1b"):
        assert target in phony.split(), f"{target} must be declared .PHONY"
    assert "check_g1b_decisions.py" in makefile
    ci = _text(".github/workflows/ci.yml")
    assert "python scripts/check_g1b_decisions.py" in ci
    assert "--require-complete" not in ci, "check-g1b must stay an owner command, not a CI gate"


def test_synthetic_backup_drill_is_wired_into_make_and_ci() -> None:
    """The timed synthetic backup/recovery drill must stay reachable and enforced.

    Renaming the target, dropping the CI step, or deleting the generated report
    would silently weaken the G2 backup drill evidence; this test refuses that.
    """
    makefile = _text("Makefile")
    phony = next(line for line in makefile.splitlines() if line.startswith(".PHONY:"))
    assert "rehearse-backup" in phony.split()
    assert "scripts.rehearse_donation_recovery" in makefile
    ci = _text(".github/workflows/ci.yml")
    assert "python -m scripts.rehearse_donation_recovery" in ci
    report = json.loads(_text("docs/benchmarks/backup-recovery-drill-20261203.json"))
    assert report["backup_cycles"] == 2
    assert report["real_restore_verified"] is False
