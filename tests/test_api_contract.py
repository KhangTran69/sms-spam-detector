"""Live wire-contract pin for the HTTP API.

Locks the success envelopes, the per-route success key sets (against the
public pydantic schemas), the {error:{code,message,details}} envelope for
every declared HTTP error code, and the stable error messages. Uses the same
in-memory ModelBundle fixtures as tests/test_api.py (replicated here because
this repo has no tests/conftest.py and test modules do not import each other).
No model artifact or training run is needed.
"""

from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient
from sklearn.base import BaseEstimator, ClassifierMixin

import api.main as api_main
from api.schemas import (
    AnalyzeResponse,
    BatchResponse,
    HealthResponse,
    PredictResponse,
    ReadinessResponse,
)
from src.features import FEATURE_VERSION, make_model, messages_to_frame
from src.predict import ModelBundle

MESSAGES = [
    "Claim ₱1,000,000 now! Call 09171234567",
    "BDO: account locked, verify http://bit.ly/fake",
    "Thanks, see you at lunch tomorrow",
    "Your OTP is 123456. Do not share.",
]
LABELS = ["spam", "spam", "ham", "ham"]
DATA_NOTE = "Trained on synthetic Philippine template data; this is not proof of real-world accuracy."
MODEL_VERSION = "test-bundle-1.0"
DECISION_THRESHOLD = 0.80
SUSPICIOUS_THRESHOLD = 0.40


class FixedClassifier(ClassifierMixin, BaseEstimator):
    """Deterministic classifier so contract tests never depend on learned weights."""

    def __init__(self, spam_probability: float = 0.93):
        self.spam_probability = spam_probability

    def fit(self, X, y=None):
        self.classes_ = np.array(["ham", "spam"])
        self.n_features_in_ = X.shape[1]
        return self

    def predict_proba(self, X):
        probability = float(self.spam_probability)
        return np.tile(np.array([1.0 - probability, probability]), (len(X), 1))


def fixed_pipeline(spam_probability: float = 0.93):
    pipeline = make_model(FixedClassifier(spam_probability))
    pipeline.fit(messages_to_frame(MESSAGES), LABELS)
    return pipeline


def make_bundle(
    pipeline=None,
    *,
    threshold: float = DECISION_THRESHOLD,
    suspicious_threshold: float = SUSPICIOUS_THRESHOLD,
    version: str = MODEL_VERSION,
) -> ModelBundle:
    return ModelBundle(
        pipeline=pipeline if pipeline is not None else fixed_pipeline(),
        threshold=threshold,
        suspicious_threshold=suspicious_threshold,
        metadata={
            "artifact_schema_version": 2,
            "model_version": version,
            "feature_version": FEATURE_VERSION,
            "trained_at": "2026-10-19T00:00:00+00:00",
            "data_sources": [{"path": "data/raw/ph_supplement.csv", "sha256": "test"}],
            "synthetic_training_data": True,
            "data_note": DATA_NOTE,
            "metrics": {"spam_precision": 1.0, "spam_recall": 0.5},
            "warnings": [],
        },
        path=Path("tests/fixtures/test-bundle.pkl"),
        legacy=False,
    )


@contextmanager
def patched_client(get_model_impl, model=None, *, raise_server_exceptions: bool = True):
    original_get_model = api_main.get_model
    original_model = api_main._model
    api_main.get_model = get_model_impl
    api_main._model = model
    try:
        with TestClient(api_main.app, raise_server_exceptions=raise_server_exceptions) as client:
            yield client
    finally:
        api_main.get_model = original_get_model
        api_main._model = original_model


@pytest.fixture()
def client():
    bundle = make_bundle()
    with patched_client(lambda: bundle, bundle) as test_client:
        yield test_client


@pytest.fixture()
def missing_model_client():
    def missing_model():
        raise FileNotFoundError(
            "Model artifact not found at models/spam_detector_v1.pkl. Train it first with: python -m src.train"
        )

    with patched_client(missing_model, None) as test_client:
        yield test_client


def assert_error_schema(response, status_code: int, code: str):
    assert response.status_code == status_code, response.text
    body = response.json()
    assert set(body) == {"error"}
    error = body["error"]
    assert set(error) == {"code", "message", "details"}
    assert error["code"] == code
    assert isinstance(error["message"], str) and error["message"]
    assert error["details"] is None or isinstance(error["details"], list)


SUCCESS_KEYS = {
    "/health": {"status", "model_loaded", "model_version"},
    "/ready": {"status", "model_loaded", "model_version"},
    "/predict": {
        "prediction",
        "probability",
        "probability_calibrated",
        "flags",
        "decision_threshold",
        "model_version",
        "model_path",
    },
    "/analyze": {
        "message",
        "prediction",
        "spam_probability",
        "probability_calibrated",
        "probability",
        "decision_threshold",
        "suspicious_threshold",
        "margin",
        "confidence",
        "risk_band",
        "flags",
        "matches",
        "brands",
        "model_version",
        "model_path",
    },
    "/analyze/batch": {"count", "results", "model_version", "decision_threshold", "metadata_scope"},
}


@pytest.mark.parametrize(
    "path,body",
    [
        ("/health", {}),
        ("/ready", {}),
        ("/predict", {"message": "Synthetic fixture message"}),
        ("/analyze", {"message": "Synthetic fixture message"}),
        ("/analyze/batch", {"messages": ["Synthetic fixture message"]}),
    ],
)
def test_success_envelope_and_keys_are_stable(client, path: str, body: dict) -> None:
    response = client.post(path, json=body) if path in {"/predict", "/analyze", "/analyze/batch"} else client.get(path)
    assert response.status_code == 200, response.text
    payload = response.json()
    assert set(payload) == SUCCESS_KEYS[path], f"success key drift on {path}"


def test_success_key_sets_match_public_schemas() -> None:
    for model, expected in (
        (HealthResponse, SUCCESS_KEYS["/health"]),
        (ReadinessResponse, SUCCESS_KEYS["/ready"]),
        (PredictResponse, SUCCESS_KEYS["/predict"]),
        (AnalyzeResponse, SUCCESS_KEYS["/analyze"]),
        (BatchResponse, SUCCESS_KEYS["/analyze/batch"]),
    ):
        assert set(model.model_fields) == expected


@pytest.mark.parametrize("status,code", sorted(api_main._HTTP_ERROR_CODES.items()))
def test_error_envelope_matrix(client, missing_model_client, status: int, code: str) -> None:
    """Every declared HTTP code must return the stable {error:{code,message,details}} envelope."""
    if status == 422:
        response = client.post("/analyze", json={"message": 123})
    elif status == 404:
        response = client.get("/fictional-missing-route")
    elif status == 405:
        response = client.put("/analyze", json={"message": "x"})
    elif status == 413:
        response = client.post("/analyze", json={"message": "x" * 1_000_001})
    elif status == 429:
        api_main.RATE_LIMIT = 1
        api_main.RATE_LIMIT_WINDOW = 60
        try:
            client.post("/analyze", json={"message": "x"})  # warm the limiter
            response = client.post("/analyze", json={"message": "x"})
        finally:
            api_main.RATE_LIMIT = 0
            api_main.RATE_LIMIT_WINDOW = 60
    elif status == 503:
        response = missing_model_client.post("/analyze", json={"message": "Synthetic fixture message"})
    else:
        pytest.skip(f"status {status} is not produced by a deterministic TestClient path")
    assert_error_schema(response, status, code)


def test_stable_error_messages(client) -> None:
    assert client.get("/fictional-missing-route").json()["error"]["message"] == "Not Found"
    assert (
        client.post("/analyze", json={"message": 123})
        .json()["error"]["message"]
        .startswith("Request validation failed.")
    )


def test_model_unavailable_uses_stable_503_envelope(missing_model_client) -> None:
    response = missing_model_client.post("/analyze", json={"message": "Synthetic fixture message"})
    assert_error_schema(response, 503, "model_unavailable")
