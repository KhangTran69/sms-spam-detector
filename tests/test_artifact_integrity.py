from __future__ import annotations

import hashlib
import json

import pytest

from src.artifact_integrity import ArtifactIntegrityError, main, verify_artifact_sidecar


def test_sidecar_hash_verifies_exact_artifact_bytes(tmp_path):
    model_path = tmp_path / "model.pkl"
    model_bytes = b"synthetic fixture artifact"
    model_path.write_bytes(model_bytes)
    model_path.with_suffix(".metadata.json").write_text(
        json.dumps({"artifact_sha256": hashlib.sha256(model_bytes).hexdigest()}), encoding="utf-8"
    )

    digest, warning = verify_artifact_sidecar(model_path, model_bytes)

    assert digest == hashlib.sha256(model_bytes).hexdigest()
    assert warning is None


def test_sidecar_hash_mismatch_fails_closed(tmp_path):
    model_path = tmp_path / "model.pkl"
    model_path.write_bytes(b"synthetic fixture artifact")
    model_path.with_suffix(".metadata.json").write_text(json.dumps({"artifact_sha256": "0" * 64}))

    with pytest.raises(ArtifactIntegrityError, match="sidecar SHA-256 mismatch"):
        verify_artifact_sidecar(model_path, model_path.read_bytes())


def test_missing_legacy_hash_warns_unless_required(tmp_path):
    model_path = tmp_path / "legacy.pkl"
    model_path.write_bytes(b"synthetic fixture artifact")
    model_path.with_suffix(".metadata.json").write_text(json.dumps({"model_version": "legacy"}))

    digest, warning = verify_artifact_sidecar(model_path, model_path.read_bytes())
    assert digest == hashlib.sha256(model_path.read_bytes()).hexdigest()
    assert warning and "legacy bundle" in warning

    with pytest.raises(ArtifactIntegrityError, match="does not contain artifact_sha256"):
        verify_artifact_sidecar(model_path, model_path.read_bytes(), require_hash=True)


def test_invalid_sidecar_json_fails_closed(tmp_path):
    model_path = tmp_path / "model.pkl"
    model_bytes = b"synthetic fixture artifact"
    model_path.write_bytes(model_bytes)
    model_path.with_suffix(".metadata.json").write_text("{invalid", encoding="utf-8")

    with pytest.raises(ArtifactIntegrityError, match="not valid JSON"):
        verify_artifact_sidecar(model_path, model_bytes)


def test_non_utf8_sidecar_fails_closed(tmp_path):
    model_path = tmp_path / "model.pkl"
    model_bytes = b"synthetic fixture artifact"
    model_path.write_bytes(model_bytes)
    model_path.with_suffix(".metadata.json").write_bytes(b"\xff\xfe")

    with pytest.raises(ArtifactIntegrityError, match="UTF-8"):
        verify_artifact_sidecar(model_path, model_bytes)


def test_release_cli_requires_matching_hash_without_loading_pickle(tmp_path, capsys):
    model_path = tmp_path / "model.pkl"
    model_bytes = b"synthetic fixture artifact"
    model_path.write_bytes(model_bytes)
    model_path.with_suffix(".metadata.json").write_text(
        json.dumps({"artifact_sha256": hashlib.sha256(model_bytes).hexdigest()}), encoding="utf-8"
    )

    assert main([str(model_path)]) == 0
    assert "Verified model artifact SHA-256" in capsys.readouterr().out


def test_release_cli_refuses_missing_metadata_and_changed_bytes(tmp_path, capsys):
    artifact = tmp_path / "artifact.pkl"
    artifact.write_bytes(b"fictional bytes")
    assert main([str(artifact)]) == 2
    assert "sidecar is missing" in capsys.readouterr().err
    sidecar = tmp_path / "explicit.json"
    sidecar.write_text(json.dumps({"artifact_sha256": hashlib.sha256(artifact.read_bytes()).hexdigest()}))
    assert main([str(artifact), "--metadata", str(sidecar)]) == 0
    artifact.write_bytes(b"changed fictional bytes")
    assert main([str(artifact), "--metadata", str(sidecar)]) == 2
    assert "mismatch" in capsys.readouterr().err


def test_sidecar_missing_read_and_shape_failures_are_distinct(tmp_path, monkeypatch):
    from src import artifact_integrity

    model = tmp_path / "model.pkl"
    model.write_bytes(b"synthetic model bytes")
    digest, warning = artifact_integrity.verify_artifact_sidecar(model, model.read_bytes())
    assert digest == hashlib.sha256(model.read_bytes()).hexdigest()
    assert warning and "sidecar is missing" in warning
    with pytest.raises(ArtifactIntegrityError, match="sidecar is missing"):
        artifact_integrity.verify_artifact_sidecar(model, model.read_bytes(), require_hash=True)

    sidecar = model.with_suffix(".metadata.json")
    sidecar.write_text("[]", encoding="utf-8")
    with pytest.raises(ArtifactIntegrityError, match="JSON object"):
        artifact_integrity.verify_artifact_sidecar(model, model.read_bytes())
    for value in (123, "not-a-digest"):
        sidecar.write_text(json.dumps({"artifact_sha256": value}), encoding="utf-8")
        with pytest.raises(ArtifactIntegrityError, match="64-character hexadecimal"):
            artifact_integrity.verify_artifact_sidecar(model, model.read_bytes())
    sidecar.write_text(json.dumps({"artifact_sha256": ""}), encoding="utf-8")
    assert "legacy bundle" in artifact_integrity.verify_artifact_sidecar(model, model.read_bytes())[1]

    original = artifact_integrity.Path.read_text

    def deny(self, *args, **kwargs):
        if self == sidecar:
            raise PermissionError("synthetic denial")
        return original(self, *args, **kwargs)

    monkeypatch.setattr(artifact_integrity.Path, "read_text", deny)
    with pytest.raises(ArtifactIntegrityError, match="PermissionError"):
        artifact_integrity.verify_artifact_sidecar(model, model.read_bytes())


def test_directory_hash_is_stable_excludes_paths_and_refuses_non_directories(tmp_path):
    from src.artifact_integrity import directory_sha256

    root = tmp_path / "checkpoint"
    (root / "nested").mkdir(parents=True)
    (root / "b.bin").write_bytes(b"b")
    (root / "nested" / "a.bin").write_bytes(b"a")
    first = directory_sha256(root)
    assert first == directory_sha256(root)
    assert (
        first
        == hashlib.sha256(
            b"\x00\x00\x00\x05b.bin\x00\x00\x00\x00\x00\x00\x00\x01b"
            b"\x00\x00\x00\x0cnested/a.bin\x00\x00\x00\x00\x00\x00\x00\x01a"
        ).hexdigest()
    )
    assert (
        directory_sha256(root, excluded_paths=("b.bin",))
        == hashlib.sha256(b"\x00\x00\x00\x0cnested/a.bin\x00\x00\x00\x00\x00\x00\x00\x01a").hexdigest()
    )
    (root / "b.bin").write_bytes(b"changed")
    assert directory_sha256(root) != first
    for path in (tmp_path / "missing", root / "b.bin"):
        with pytest.raises(ArtifactIntegrityError, match="existing directory"):
            directory_sha256(path)
