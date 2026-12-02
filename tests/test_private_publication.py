from __future__ import annotations

import os

import pytest

from src.privacy import storage


def _stage(path):
    path.write_bytes(b"fictional private staged data")
    path.chmod(0o600)
    return path


def test_exclusive_durable_publication_removes_staging(tmp_path):
    stage = _stage(tmp_path / ".stage")
    output = tmp_path / "output.csv"
    storage.publish_private_file(stage, output)
    assert not stage.exists()
    assert output.read_bytes() == b"fictional private staged data"
    assert output.stat().st_nlink == 1


def test_publication_never_overwrites_an_existing_destination(tmp_path):
    stage = _stage(tmp_path / ".stage")
    output = tmp_path / "output.csv"
    output.write_bytes(b"existing")
    with pytest.raises(FileExistsError):
        storage.publish_private_file(stage, output)
    assert stage.exists()
    assert output.read_bytes() == b"existing"


def test_directory_sync_failure_rolls_back_our_publication(tmp_path, monkeypatch):
    stage = _stage(tmp_path / ".stage")
    output = tmp_path / "output.csv"

    def fail(_directory):
        raise OSError("fictional sync failure")

    monkeypatch.setattr(storage, "sync_private_directory", fail)
    with pytest.raises(OSError):
        storage.publish_private_file(stage, output)
    assert not output.exists()
    assert not stage.exists()


def test_shared_stage_refused(tmp_path):
    stage = _stage(tmp_path / ".stage")
    os.link(stage, tmp_path / ".alias")
    with pytest.raises(ValueError, match="unshared"):
        storage.publish_private_file(stage, tmp_path / "output.csv")
    assert not (tmp_path / "output.csv").exists()


@pytest.mark.skipif(os.name != "posix", reason="POSIX permission semantics")
def test_permissive_existing_directory_is_rejected_without_chmod(tmp_path):
    directory = tmp_path / "private"
    directory.mkdir(mode=0o755)
    directory.chmod(0o755)

    with pytest.raises(ValueError, match="restrictive permissions"):
        storage.ensure_private_directory(directory)

    assert directory.stat().st_mode & 0o777 == 0o755, "existing directories must not be chmodded"


def test_staging_and_destination_must_share_a_directory(tmp_path):
    stage = _stage(tmp_path / ".stage")
    other = tmp_path / "other"
    other.mkdir(mode=0o700)

    with pytest.raises(ValueError, match="share a directory"):
        storage.publish_private_file(stage, other / "output.csv")

    assert stage.exists()
    assert not (other / "output.csv").exists()


@pytest.mark.skipif(os.name != "posix", reason="POSIX permission semantics")
def test_permissive_staging_file_is_rejected(tmp_path):
    stage = _stage(tmp_path / ".stage")
    stage.chmod(0o644)

    with pytest.raises(ValueError, match="permissions are required"):
        storage.publish_private_file(stage, tmp_path / "output.csv")

    assert stage.exists()
    assert not (tmp_path / "output.csv").exists()
