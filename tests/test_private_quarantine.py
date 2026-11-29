from __future__ import annotations

import json

import pytest

from src.privacy import quarantine


def test_quarantine_moves_whole_workspace_without_opening_or_deleting(tmp_path, capsys):
    workspace = tmp_path / "interrupted"
    workspace.mkdir(mode=0o700)
    (workspace / ".split-orphan").write_bytes(b"fictional staged data")
    (workspace / "existing.csv").write_bytes(b"fictional complete output")
    target = tmp_path / "quarantine"
    args = ["--workspace", str(workspace), "--quarantine-root", str(target)]
    assert quarantine.main(args) == 2
    capsys.readouterr()
    assert quarantine.main([*args, "--confirm-isolated-workspace"]) == 0
    raw = capsys.readouterr().out
    assert json.loads(raw)["safe_for_reuse"] is False
    assert "interrupted" not in raw and "existing.csv" not in raw
    assert not workspace.exists()
    payload = next(target.iterdir()) / "payload"
    assert (payload / ".split-orphan").read_bytes() == b"fictional staged data"
    assert (payload / "existing.csv").read_bytes() == b"fictional complete output"


def test_quarantine_refuses_nested_destination_and_symlink(tmp_path):
    workspace = tmp_path / "workspace"
    workspace.mkdir(mode=0o700)
    with pytest.raises(ValueError, match="separate"):
        quarantine.quarantine_workspace(workspace, workspace / "nested", isolated=True)
    alias = tmp_path / "alias"
    alias.symlink_to(workspace, target_is_directory=True)
    with pytest.raises(ValueError, match="real existing"):
        quarantine.quarantine_workspace(alias, tmp_path / "quarantine", isolated=True)
    assert workspace.exists()


def test_quarantine_sync_failure_does_not_restore_or_delete_payload(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    workspace.mkdir(mode=0o700)
    (workspace / "fixture").write_bytes(b"fictional")
    target = tmp_path / "quarantine"

    def fail(_directory):
        raise OSError("fictional sync failure")

    monkeypatch.setattr(quarantine, "sync_private_directory", fail)
    report = quarantine.quarantine_workspace(workspace, target, isolated=True)
    assert report["status"] == "quarantine_sync_uncertain"
    assert not workspace.exists()
    assert (next(target.iterdir()) / "payload" / "fixture").read_bytes() == b"fictional"
