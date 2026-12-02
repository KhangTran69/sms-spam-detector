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


def test_quarantine_refuses_repository_workspace(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    workspace.mkdir(mode=0o700)
    monkeypatch.setattr(quarantine, "ROOT", tmp_path)

    with pytest.raises(ValueError, match="outside the repository"):
        quarantine.quarantine_workspace(workspace, tmp_path / "quarantine", isolated=True)

    assert workspace.exists()
    assert not (tmp_path / "quarantine").exists()


def test_quarantine_refuses_cross_filesystem_target(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    workspace.mkdir(mode=0o700)
    target = tmp_path / "quarantine"
    real_stat = type(workspace).stat

    def different_devices(self, *args, **kwargs):
        result = real_stat(self, *args, **kwargs)
        if self == target:
            return type("StatResult", (), {"st_dev": result.st_dev + 1, "st_mode": result.st_mode})()
        return result

    monkeypatch.setattr(type(workspace), "stat", different_devices)

    with pytest.raises(ValueError, match="same filesystem"):
        quarantine.quarantine_workspace(workspace, target, isolated=True)

    assert workspace.exists()


def test_quarantine_rename_failure_cleans_empty_container(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    workspace.mkdir(mode=0o700)
    target = tmp_path / "quarantine"

    def refuse_rename(_source, _destination):
        raise OSError("simulated rename failure")

    monkeypatch.setattr(quarantine.os, "rename", refuse_rename)

    with pytest.raises(OSError, match="simulated rename failure"):
        quarantine.quarantine_workspace(workspace, target, isolated=True)

    assert workspace.exists()
    assert list(target.iterdir()) == []


def test_quarantine_module_entrypoint(tmp_path, monkeypatch):
    import runpy
    import sys

    workspace = tmp_path / "workspace"
    workspace.mkdir(mode=0o700)
    target = tmp_path / "quarantine"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "quarantine",
            "--workspace",
            str(workspace),
            "--quarantine-root",
            str(target),
            "--confirm-isolated-workspace",
        ],
    )

    import warnings

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        with pytest.raises(SystemExit) as raised:
            runpy.run_module("src.privacy.quarantine", run_name="__main__")

    assert raised.value.code == 0
