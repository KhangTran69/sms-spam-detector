from __future__ import annotations

import json
import subprocess

import pytest

from scripts import doctor


@pytest.fixture()
def checkout(tmp_path, monkeypatch):
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=tmp_path, text=True, stderr=subprocess.PIPE).strip()

    git("init", "-b", "main", "--template=")
    git("config", "user.email", "parity-fixture@example.invalid")
    git("config", "user.name", "Parity fixture")
    git("config", "commit.gpgsign", "false")
    (tmp_path / "tracked.txt").write_text("fixture", encoding="utf-8")
    (tmp_path / ".gitignore").write_text("archived/\n", encoding="utf-8")
    git("add", ".")
    git("commit", "-m", "Base fixture")
    base = git("rev-parse", "HEAD")
    git("update-ref", "refs/remotes/origin/main", base)
    monkeypatch.setattr(doctor, "ROOT", tmp_path)
    return tmp_path, git, base


def test_clean_worktree_reports_parity_without_checking_archives_or_service(checkout, monkeypatch, capsys):
    root, git, base = checkout
    (root / "archived").mkdir()
    (root / "archived" / "fixture.txt").write_text("archive", encoding="utf-8")

    def unexpected_service_check():
        pytest.fail("Repository parity must be independent of the service")

    monkeypatch.setattr(doctor, "check_served_model", unexpected_service_check)
    assert doctor.main(["--repository-parity", base]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["status"] == "matched"
    assert report["findings"] == []
    assert report["ignored_artifacts_reviewed"] is False
    assert git("status", "--porcelain") == ""


def test_reports_divergence_and_change_counts_without_echoing_local_names(checkout, capsys):
    root, git, base = checkout
    git("commit", "--allow-empty", "-m", "Private fixture commit")
    private_sha = git("rev-parse", "HEAD")
    git("switch", "--detach", base)
    git("commit", "--allow-empty", "-m", "Remote fixture advance")
    upstream = git("rev-parse", "HEAD")
    git("update-ref", "refs/remotes/origin/main", upstream)
    git("switch", "main")
    (root / "tracked.txt").write_text("private-fixture-body", encoding="utf-8")
    (root / "private-fixture\nname.txt").touch()

    assert doctor.main(["--repository-parity", upstream]) == 1
    stdout = capsys.readouterr().out
    report = json.loads(stdout)
    assert report["main_ahead"] == report["main_behind"] == 1
    assert report["tracked_change_entries"] == report["visible_untracked_entries"] == 1
    assert report["findings"] == [
        "checkout_not_expected",
        "unpublished_main_commits",
        "main_behind_tracking_ref",
        "tracked_changes_present",
        "visible_untracked_entries_present",
    ]
    assert not any(value in stdout for value in ("private-fixture", "tracked.txt", private_sha))


def test_stale_tracking_ref_and_unavailable_git_data_do_not_pass(checkout, capsys):
    _, git, _ = checkout
    assert doctor.main(["--repository-parity", "a" * 40]) == 1
    assert "tracking_ref_not_expected" in json.loads(capsys.readouterr().out)["findings"]
    git("update-ref", "-d", "refs/remotes/origin/main")
    assert doctor.main(["--repository-parity", "a" * 40]) == 2
    assert json.loads(capsys.readouterr().err) == {"status": "parity_check_unavailable"}
