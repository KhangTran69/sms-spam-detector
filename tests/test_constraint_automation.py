from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

from scripts import update_constraints


def test_compile_command_covers_one_tier_with_dev_and_redis_extras(tmp_path):
    output = tmp_path / "py3.12.txt"

    command = update_constraints.compile_command("/usr/local/bin/uv", "3.12", output, upgrade=True)

    assert command == [
        "/usr/local/bin/uv",
        "pip",
        "compile",
        "pyproject.toml",
        "--extra",
        "dev",
        "--extra",
        "redis",
        "--python-version",
        "3.12",
        "--python-platform",
        "linux",
        "--upgrade",
        "-o",
        str(output),
    ]


def test_update_regenerates_all_tiers_without_the_upgrade_flag(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setenv("CONSTRAINTS_TEST_SENTINEL", "preserved")

    def fake_run(command, *, cwd, check, env):
        calls.append((command, cwd, check, env))
        (cwd / command[-1]).write_text("generated\n", encoding="utf-8")
        return subprocess.CompletedProcess(command, 0)

    assert update_constraints.update_constraints(root=tmp_path, uv="uv", run=fake_run) == []

    assert [call[0][call[0].index("--python-version") + 1] for call in calls] == list(update_constraints.PYTHON_TIERS)
    assert all("--upgrade" not in call[0] for call in calls)
    assert all(call[1] == tmp_path and call[2] is True for call in calls)
    assert all(call[3]["CONSTRAINTS_TEST_SENTINEL"] == "preserved" for call in calls)
    assert all(call[3] is not os.environ for call in calls)
    assert all(Path(call[0][-1]).is_relative_to(tmp_path) for call in calls)
    assert [path.read_text(encoding="utf-8") for path in sorted((tmp_path / "constraints").iterdir())] == [
        "generated\n"
    ] * 3


def test_check_reports_stale_tiers_and_writes_nothing(tmp_path):
    constraints = tmp_path / "constraints"
    constraints.mkdir()
    current = constraints / "py3.11.txt"
    current.write_text("old pins\n", encoding="utf-8")

    def fake_run(command, *, cwd, check, env):
        output = Path(command[-1])
        output.write_text("# " + str(output) + "\nfresh pins\n", encoding="utf-8")
        return subprocess.CompletedProcess(command, 0)

    stale = update_constraints.update_constraints(root=tmp_path, uv="uv", check=True, run=fake_run)

    assert stale == [current, constraints / "py3.12.txt", constraints / "py3.13.txt"]
    assert current.read_text(encoding="utf-8") == "old pins\n"
    assert not (constraints / "py3.12.txt").exists()


def test_check_accepts_a_matching_temporary_generation(tmp_path):
    constraints = tmp_path / "constraints"
    constraints.mkdir()
    destination = constraints / "py3.11.txt"

    def generated_for(output: Path) -> str:
        return f"# command: {output}\nfresh pins\n"

    destination.write_text(generated_for(destination), encoding="utf-8")
    for version in ("3.12", "3.13"):
        (constraints / f"py{version}.txt").write_text("same\n", encoding="utf-8")

    def fake_run(command, *, cwd, check, env):
        output = Path(command[-1])
        output.write_text(generated_for(output) if output.name == "py3.11.txt" else "same\n", encoding="utf-8")
        return subprocess.CompletedProcess(command, 0)

    assert update_constraints.update_constraints(root=tmp_path, uv="uv", check=True, run=fake_run) == []


@pytest.mark.parametrize(
    ("argv", "expected_upgrade", "expected_check"),
    [([], False, False), (["--upgrade"], True, False), (["--check"], False, True)],
)
def test_cli_modes(monkeypatch, capsys, argv, expected_upgrade, expected_check):
    monkeypatch.setattr(update_constraints.shutil, "which", lambda name: "/usr/local/bin/uv")
    calls = []

    def fake_update(**kwargs):
        calls.append(kwargs)
        return []

    monkeypatch.setattr(update_constraints, "update_constraints", fake_update)

    assert update_constraints.main(argv) == 0

    assert calls[0]["uv"] == "/usr/local/bin/uv"
    assert calls[0]["upgrade"] is expected_upgrade
    assert calls[0]["check"] is expected_check
    assert capsys.readouterr().out.strip() == (
        "Constraint tiers are current." if expected_check else "Regenerated all constraint tiers."
    )


def test_cli_requires_uv_without_running(monkeypatch, capsys):
    monkeypatch.setattr(update_constraints.shutil, "which", lambda name: None)
    run = update_constraints.subprocess.run
    monkeypatch.setattr(
        update_constraints.subprocess,
        "run",
        lambda *args, **kwargs: pytest.fail("must not invoke uv when it is absent"),
    )

    assert update_constraints.main([]) == 2

    assert "uv is required" in capsys.readouterr().err
    monkeypatch.setattr(update_constraints.subprocess, "run", run)


def test_cli_reports_stale_tiers(monkeypatch, capsys):
    monkeypatch.setattr(update_constraints.shutil, "which", lambda name: "/usr/local/bin/uv")
    monkeypatch.setattr(
        update_constraints,
        "update_constraints",
        lambda **kwargs: [update_constraints.ROOT / "constraints" / "py3.11.txt"],
    )

    assert update_constraints.main(["--check"]) == 1

    captured = capsys.readouterr()
    assert captured.out == ""
    assert "constraints/py3.11.txt" in captured.err
    assert "make upgrade-constraints" in captured.err


def test_cli_reports_uv_failure_without_a_traceback(monkeypatch, capsys):
    monkeypatch.setattr(update_constraints.shutil, "which", lambda name: "/usr/local/bin/uv")

    def fail(**kwargs):
        raise subprocess.CalledProcessError(1, ["uv", "pip", "compile"])

    monkeypatch.setattr(update_constraints, "update_constraints", fail)

    assert update_constraints.main([]) == 2

    assert "constraint regeneration failed" in capsys.readouterr().err
