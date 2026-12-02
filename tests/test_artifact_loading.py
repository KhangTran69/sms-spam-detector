"""Focused artifact-loading failure contract tests."""

from __future__ import annotations

from pathlib import Path

import joblib
import pytest

from src.predict import ModelArtifactError, load_model


def test_load_model_rejects_directory_path(tmp_path: Path):
    with pytest.raises(ModelArtifactError, match="is a directory"):
        load_model(tmp_path)


def test_load_model_rejects_invalid_artifact_schema_type(tmp_path: Path):
    path = tmp_path / "invalid-schema.pkl"
    joblib.dump({"artifact_schema_version": "not-a-number", "model": object()}, path)

    with pytest.raises(ModelArtifactError, match="Invalid artifact_schema_version"):
        load_model(path)


def test_load_model_rejects_schema_without_model(tmp_path: Path):
    path = tmp_path / "missing-model.pkl"
    joblib.dump({"artifact_schema_version": 2}, path)

    with pytest.raises(ModelArtifactError, match="no model/pipeline entry"):
        load_model(path)


def test_load_model_rejects_unsupported_serialized_object(tmp_path: Path):
    path = tmp_path / "unsupported.pkl"
    joblib.dump(["not", "a", "model"], path)

    with pytest.raises(ModelArtifactError, match="unsupported object"):
        load_model(path)
