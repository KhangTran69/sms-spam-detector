"""API behavior tests for api.main.

The tests use in-memory scikit-learn pipelines wrapped in the real
``src.predict.ModelBundle``; no ``models/`` artifact and no training run is
needed. ``api.main.get_model`` / ``api.main._model`` stay injectable, which is
how each test swaps in a deterministic or real model.
"""

from __future__ import annotations

import hashlib
import json
import threading
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path

import joblib
import numpy as np
import pytest
from fastapi.testclient import TestClient
from sklearn.base import BaseEstimator, ClassifierMixin

import api.main as api_main
import api.routes as api_routes
from api.rate_limiter import RedisRateLimiter
from src import monitor as monitor_module
from src.features import FEATURE_VERSION, make_model, messages_to_frame
from src.monitor import PredictionMonitor
from src.predict import ModelBundle, analyze_message, load_model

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
    """Deterministic classifier so API tests never depend on learned weights."""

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
            "feature_version": "2.0.0",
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
    """Run the app with an injected model provider, restoring globals afterwards."""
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
def bundle() -> ModelBundle:
    return make_bundle()


@pytest.fixture()
def client(bundle):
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


@pytest.fixture()
def corrupt_model_client(tmp_path):
    corrupt_path = tmp_path / "corrupt.pkl"
    corrupt_path.write_bytes(b"this is definitely not a joblib artifact")
    with patched_client(lambda: load_model(corrupt_path), None) as test_client:
        yield test_client


# ---------------------------------------------------------------------------
# /health and /ready
# ---------------------------------------------------------------------------
def test_health_reports_loaded_model(client):
    response = client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"status", "model_loaded", "model_version"}
    assert body["status"] == "ok"
    assert body["model_loaded"] is True
    assert body["model_version"] == MODEL_VERSION


def test_health_never_503_when_model_missing(missing_model_client):
    response = missing_model_client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["model_loaded"] is False
    assert body["model_version"] is None


def test_ready_loads_model(client):
    response = client.get("/ready")
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"status", "model_loaded", "model_version"}
    assert body["status"] == "ready"
    assert body["model_loaded"] is True
    assert body["model_version"] == MODEL_VERSION


def test_production_rejects_legacy_artifact_unless_explicitly_allowed(monkeypatch):
    legacy = ModelBundle(pipeline=fixed_pipeline(), legacy=True, metadata={"model_version": "legacy-test"})
    monkeypatch.setattr(api_main, "SMSD_ENV", "production")
    monkeypatch.setattr(api_main, "ALLOW_LEGACY_MODEL", False)
    monkeypatch.setattr(api_main, "_model", None)
    monkeypatch.setattr(api_main, "load_model", lambda: legacy)
    with TestClient(api_main.app) as test_client:
        response = test_client.get("/ready")
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "model_unavailable"
    assert "temporarily unavailable" in response.json()["error"]["message"]


def test_explicit_legacy_override_allows_production_readiness(monkeypatch):
    legacy = ModelBundle(pipeline=fixed_pipeline(), legacy=True, metadata={"model_version": "legacy-test"})
    monkeypatch.setattr(api_main, "SMSD_ENV", "production")
    monkeypatch.setattr(api_main, "ALLOW_LEGACY_MODEL", True)
    monkeypatch.setattr(api_main, "_model", None)
    monkeypatch.setattr(api_main, "load_model", lambda: legacy)
    with TestClient(api_main.app) as test_client:
        response = test_client.get("/ready")
    assert response.status_code == 200


def test_ready_503_when_model_missing(missing_model_client):
    response = missing_model_client.get("/ready")
    assert response.status_code == 503
    error = response.json()["error"]
    assert set(error) == {"code", "message", "details"}
    assert error["code"] == "model_unavailable"
    assert "src.train" in error["message"]


def test_corrupt_artifact_returns_503_everywhere(corrupt_model_client):
    for method, path in (
        ("get", "/ready"),
        ("get", "/model-info"),
        ("post", "/predict"),
        ("post", "/analyze"),
        ("post", "/analyze/batch"),
    ):
        kwargs = {"json": {"message": "hello"}} if path in {"/predict", "/analyze"} else {}
        if path == "/analyze/batch":
            kwargs = {"json": {"messages": ["hello"]}}
        response = getattr(corrupt_model_client, method)(path, **kwargs)
        assert response.status_code == 503, (path, response.text)
        error = response.json()["error"]
        assert error["code"] == "model_unavailable"
        assert "src.train" in error["message"]


def test_missing_model_returns_503_for_prediction_endpoints(missing_model_client):
    responses = [
        missing_model_client.post("/predict", json={"message": "hello"}),
        missing_model_client.post("/analyze", json={"message": "hello"}),
        missing_model_client.post("/analyze/batch", json={"messages": ["hello"]}),
        missing_model_client.get("/model-info"),
    ]
    for response in responses:
        assert response.status_code == 503
        assert response.json()["error"]["code"] == "model_unavailable"


def test_feedback_is_disabled_by_default(client, monkeypatch):
    monkeypatch.setattr(api_main, "FEEDBACK_ENABLED", False)
    response = client.post(
        "/feedback",
        json={
            "model_version": MODEL_VERSION,
            "predicted_label": "spam",
            "expected_label": "ham",
            "category": "otp",
        },
    )
    assert response.status_code == 404
    assert "disabled" in response.json()["error"]["message"]


def test_feedback_stays_disabled_in_production_even_if_flag_is_set(client, monkeypatch):
    monkeypatch.setattr(api_main, "SMSD_ENV", "production")
    monkeypatch.setattr(api_main, "FEEDBACK_ENABLED", True)
    response = client.post(
        "/feedback",
        json={
            "model_version": MODEL_VERSION,
            "predicted_label": "spam",
            "expected_label": "ham",
        },
    )
    assert response.status_code == 404


def test_feedback_is_disabled_when_transformer_route_cannot_be_attributed(client, monkeypatch, tmp_path):
    report_path = tmp_path / "feedback.jsonl"
    monkeypatch.setattr(api_main, "SMSD_ENV", "development")
    monkeypatch.setattr(api_main, "FEEDBACK_ENABLED", True)
    monkeypatch.setattr(api_main, "TRANSFORMER_MODEL_PATH", tmp_path / "optional-transformer")
    monkeypatch.setattr(api_main, "FEEDBACK_PATH", report_path)

    model_info = client.get("/model-info").json()
    response = client.post(
        "/feedback",
        json={
            "model_version": MODEL_VERSION,
            "predicted_label": "spam",
            "expected_label": "ham",
        },
    )

    assert model_info["feedback_enabled"] is False
    assert model_info["feedback_disabled_for_ensemble"] is True
    assert response.status_code == 404
    assert "route cannot be attributed" in response.json()["error"]["message"]
    assert not report_path.exists()


def test_feedback_persists_only_explicit_non_message_metadata(client, tmp_path, monkeypatch):
    report_path = tmp_path / "feedback" / "reports.jsonl"
    monkeypatch.setattr(api_main, "FEEDBACK_ENABLED", True)
    monkeypatch.setattr(api_main, "FEEDBACK_PATH", report_path)
    response = client.post(
        "/feedback",
        json={
            "model_version": MODEL_VERSION,
            "predicted_label": "spam",
            "expected_label": "ham",
            "category": "otp",
        },
    )
    assert response.status_code == 200
    assert response.json()["status"] == "received"
    stored = json.loads(report_path.read_text(encoding="utf-8"))
    assert stored["model_version"] == MODEL_VERSION
    assert stored["server_model_version"] == MODEL_VERSION
    assert stored["predicted_label"] == "spam"
    assert stored["expected_label"] == "ham"
    assert stored["category"] == "otp"
    assert not ({"message", "text", "sms", "body"} & set(stored))


def test_feedback_rejects_message_content_and_correct_predictions(client, tmp_path, monkeypatch):
    monkeypatch.setattr(api_main, "FEEDBACK_ENABLED", True)
    monkeypatch.setattr(api_main, "FEEDBACK_PATH", tmp_path / "feedback.jsonl")
    with_text = client.post(
        "/feedback",
        json={
            "model_version": MODEL_VERSION,
            "predicted_label": "spam",
            "expected_label": "ham",
            "category": "otp",
            "message": "private SMS must not be submitted",
        },
    )
    same_label = client.post(
        "/feedback",
        json={
            "model_version": MODEL_VERSION,
            "predicted_label": "spam",
            "expected_label": "spam",
        },
    )
    assert with_text.status_code == 422
    assert "private SMS" not in with_text.text
    assert same_label.status_code == 422
    assert not (tmp_path / "feedback.jsonl").exists()


def test_feedback_rejects_stale_model_version(client, tmp_path, monkeypatch):
    monkeypatch.setattr(api_main, "FEEDBACK_ENABLED", True)
    report_path = tmp_path / "feedback.jsonl"
    monkeypatch.setattr(api_main, "FEEDBACK_PATH", report_path)
    response = client.post(
        "/feedback",
        json={
            "model_version": "old-model-version",
            "predicted_label": "spam",
            "expected_label": "ham",
            "category": "otp",
        },
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "conflict"
    assert not report_path.exists()


def test_accepted_feedback_increments_correction_counter_only(client, tmp_path, monkeypatch):
    from api.ops_metrics import operations_monitor

    report_path = tmp_path / "feedback.jsonl"
    monkeypatch.setattr(api_main, "FEEDBACK_ENABLED", True)
    monkeypatch.setattr(api_main, "FEEDBACK_PATH", report_path)
    operations_monitor.clear()
    try:
        payload = {
            "model_version": MODEL_VERSION,
            "predicted_label": "spam",
            "expected_label": "ham",
            "category": "otp",
        }
        assert client.post("/feedback", json=payload).status_code == 200
        assert client.get("/metrics/operations").json()["feedback_reports_total"] == 1
        assert "smsd_feedback_reports_total 1" in client.get("/metrics").text

        # Refusals must not count: disabled route, stale model version, queue full.
        monkeypatch.setattr(api_main, "FEEDBACK_ENABLED", False)
        assert client.post("/feedback", json=payload).status_code == 404
        monkeypatch.setattr(api_main, "FEEDBACK_ENABLED", True)
        stale = dict(payload, model_version="old-model-version")
        assert client.post("/feedback", json=stale).status_code == 409
        full = report_path
        full.write_bytes(b"x" * (api_main.MAX_FEEDBACK_BYTES + 1))
        assert client.post("/feedback", json=payload).status_code == 503
        report = client.get("/metrics/operations").json()
        assert report["feedback_reports_total"] == 1
        assert "smsd_feedback_reports_total 1" in client.get("/metrics").text
    finally:
        operations_monitor.clear()


def test_streamed_request_without_content_length_is_limited(client):
    chunks = iter([b'{"message":"', b"x" * api_main.MAX_REQUEST_BYTES, b'"}'])
    response = client.post("/analyze", content=chunks, headers={"content-type": "application/json"})
    assert response.status_code == 413
    assert "content-length" not in response.request.headers
    assert response.json()["error"]["code"] == "payload_too_large"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert "x" * 100 not in response.text


# ---------------------------------------------------------------------------
# Model lifecycle
# ---------------------------------------------------------------------------
def test_get_model_is_lazy_and_reused(monkeypatch, bundle):
    calls: list[int] = []

    def fake_load():
        calls.append(1)
        return bundle

    monkeypatch.setattr(api_main, "load_model", fake_load)
    monkeypatch.setattr(api_main, "_model", None)
    assert api_main.get_model() is bundle
    assert api_main.get_model() is bundle
    assert len(calls) == 1


# ---------------------------------------------------------------------------
# /predict
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "spam_probability,threshold,prediction,class_probability",
    [
        (0.93, 0.80, "spam", 0.93),
        (0.20, 0.80, "ham", 0.80),
        (0.75, 0.80, "ham", 0.25),
    ],
)
def test_predict_uses_bundle_threshold(spam_probability, threshold, prediction, class_probability):
    test_bundle = make_bundle(fixed_pipeline(spam_probability), threshold=threshold)
    with patched_client(lambda: test_bundle, test_bundle) as client:
        response = client.post("/predict", json={"message": "Claim ₱1,000,000 now! Call 09171234567"})
    assert response.status_code == 200, response.text
    body = response.json()
    assert set(body) == {
        "prediction",
        "probability",
        "probability_calibrated",
        "flags",
        "decision_threshold",
        "model_version",
        "model_path",
    }
    assert body["prediction"] == prediction
    assert body["probability"] == pytest.approx(class_probability)
    assert body["probability_calibrated"] is False
    assert body["decision_threshold"] == pytest.approx(threshold)
    assert body["model_version"] == MODEL_VERSION
    assert body["model_path"] == "linear"
    assert isinstance(body["flags"], list)


def test_predict_flags_only_known_indicators(client):
    body = client.post("/predict", json={"message": "Claim ₱1,000,000 now! Call 09171234567"}).json()
    assert {"has_phone", "has_money", "has_urgency"} <= set(body["flags"])


# ---------------------------------------------------------------------------
# /analyze
# ---------------------------------------------------------------------------
ANALYZE_KEYS = {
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
}


def test_analyze_returns_full_contract_payload(client):
    message = "BDO: account locked! Verify http://bit.ly/fake or call 09171234567"
    body = client.post("/analyze", json={"message": message}).json()
    assert set(body) == ANALYZE_KEYS
    assert body["message"] == message
    assert body["prediction"] == "spam"
    assert body["spam_probability"] == pytest.approx(0.93)
    assert body["probability_calibrated"] is False
    assert body["probability"] == pytest.approx(0.93)
    assert body["decision_threshold"] == pytest.approx(DECISION_THRESHOLD)
    assert body["suspicious_threshold"] == pytest.approx(0.4)
    assert body["margin"] == pytest.approx(abs(0.93 - DECISION_THRESHOLD))
    assert body["confidence"] == "medium"
    assert body["risk_band"] == "likely_scam"
    assert body["model_version"] == MODEL_VERSION
    assert body["model_path"] == "linear"
    assert {"has_url", "has_phone"} <= set(body["flags"])
    assert "bdo" in body["brands"]


def test_analyze_match_offsets_slice_the_message(client):
    message = "Verify at http://bit.ly/fake agad"
    body = client.post("/analyze", json={"message": message}).json()
    assert body["matches"], "expected highlighted signal spans"
    for match in body["matches"]:
        assert set(match) == {"type", "text", "start", "end"}
        assert 0 <= match["start"] < match["end"] <= len(message)
        assert message[match["start"] : match["end"]] == match["text"]


@pytest.mark.parametrize(
    "spam_probability,threshold,expected_band,expected_confidence",
    [
        (0.95, 0.80, "likely_scam", "medium"),
        (0.75, 0.80, "suspicious", "low"),
        (0.10, 0.80, "looks_safe", "high"),
        (0.99, 0.50, "likely_scam", "high"),
    ],
)
def test_analyze_risk_band_and_confidence(spam_probability, threshold, expected_band, expected_confidence):
    test_bundle = make_bundle(fixed_pipeline(spam_probability), threshold=threshold)
    with patched_client(lambda: test_bundle, test_bundle) as client:
        body = client.post("/analyze", json={"message": "hello there"}).json()
    assert body["risk_band"] == expected_band
    assert body["confidence"] == expected_confidence
    assert body["margin"] == pytest.approx(abs(spam_probability - threshold))


def test_analyze_with_real_sklearn_pipeline():
    from sklearn.naive_bayes import MultinomialNB

    pipeline = make_model(MultinomialNB())
    pipeline.fit(messages_to_frame(MESSAGES), LABELS)
    test_bundle = make_bundle(pipeline, threshold=0.70, suspicious_threshold=0.30)
    with patched_client(lambda: test_bundle, test_bundle) as client:
        response = client.post("/analyze", json={"message": "Your OTP is 123456. Do not share."})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["prediction"] in {"ham", "spam"}
    assert 0.0 <= body["spam_probability"] <= 1.0
    assert body["decision_threshold"] == pytest.approx(0.70)
    assert body["suspicious_threshold"] == pytest.approx(0.30)


# ---------------------------------------------------------------------------
# Validation + stable error schema (no message echo)
# ---------------------------------------------------------------------------
def assert_error_schema(response, status_code: int, code: str):
    assert response.status_code == status_code, response.text
    body = response.json()
    assert set(body) == {"error"}
    error = body["error"]
    assert set(error) == {"code", "message", "details"}
    assert error["code"] == code
    assert isinstance(error["message"], str) and error["message"]
    assert error["details"] is None or isinstance(error["details"], list)


@pytest.mark.parametrize("message", ["", "   ", "\n\t ", "a" * 10001])
def test_analyze_rejects_invalid_messages(client, message):
    response = client.post("/analyze", json={"message": message})
    assert_error_schema(response, 422, "validation_error")


def test_predict_rejects_missing_field(client):
    response = client.post("/predict", json={})
    assert_error_schema(response, 422, "validation_error")
    assert ["body", "message"] in [detail["loc"] for detail in response.json()["error"]["details"]]


def test_openapi_explains_score_fields(client):
    schemas = client.get("/openapi.json").json()["components"]["schemas"]
    predict = schemas["PredictResponse"]["properties"]
    analyze = schemas["AnalyzeResponse"]["properties"]
    assert "returned prediction label" in predict["probability"]["description"]
    assert "training labels" in predict["probability_calibrated"]["description"]
    assert "does not estimate probability of fraud" in analyze["spam_probability"]["description"]
    assert "not probability calibration" in analyze["confidence"]["description"]
    assert "used for this result" in analyze["model_path"]["description"]
    assert (
        "results[0]"
        in client.get("/openapi.json").json()["components"]["schemas"]["BatchResponse"]["properties"]["metadata_scope"][
            "description"
        ]
    )


def test_transformer_model_failure_returns_stable_503_without_internal_path(monkeypatch, tmp_path):
    from api import routes
    from src.ensemble import TransformerModelError

    monkeypatch.setattr(api_main, "TRANSFORMER_MODEL_PATH", tmp_path / "missing-private-checkpoint")
    monkeypatch.setattr(api_main, "TRANSFORMER_CONFIDENCE_BAND", 0.1)

    def fail_when_routed(message, *, model, transformer_model_path=None, confidence_band=0.1):
        raise TransformerModelError(f"Transformer model path {transformer_model_path} is unavailable")

    monkeypatch.setattr(routes, "analyze_message", fail_when_routed)
    test_bundle = make_bundle(fixed_pipeline(0.5))
    with patched_client(lambda: test_bundle, test_bundle) as test_client:
        response = test_client.post("/analyze", json={"message": "Synthetic service fixture"})

    assert_error_schema(response, 503, "model_unavailable")
    assert str(tmp_path) not in response.text


def test_predict_rejects_non_string_message(client):
    assert_error_schema(client.post("/predict", json={"message": 123}), 422, "validation_error")


def test_validation_errors_never_echo_message_contents(client):
    secret = "TOPSECRET-CUSTOMER-TEXT"
    responses = [
        client.post("/predict", json={"message": secret + "a" * 10001}),
        client.post("/analyze", json={"message": "   "}),
        client.post("/analyze/batch", json={"messages": [secret + "a" * 10001]}),
        client.post("/analyze/batch", json={"messages": ["hello", "   "]}),
        client.post(
            "/predict",
            content=('{"message": "' + secret).encode(),
            headers={"Content-Type": "application/json"},
        ),
    ]
    for response in responses:
        assert response.status_code == 422, response.text
        assert "TOPSECRET" not in response.text
        assert_error_schema(response, 422, "validation_error")


def test_max_allowed_message_length_accepted(client):
    response = client.post("/analyze", json={"message": "a" * 10000})
    assert response.status_code == 200, response.text


# ---------------------------------------------------------------------------
# /analyze/batch
# ---------------------------------------------------------------------------
def test_batch_returns_aligned_results(client):
    messages = [
        "Claim ₱1,000,000 prize now! Call 09171234567",
        "Thanks, see you at lunch tomorrow",
    ]
    response = client.post("/analyze/batch", json={"messages": messages})
    assert response.status_code == 200, response.text
    body = response.json()
    assert set(body) == {"count", "results", "model_version", "decision_threshold", "metadata_scope"}
    assert body["count"] == 2
    assert body["metadata_scope"] == "first_result"
    assert body["decision_threshold"] == pytest.approx(DECISION_THRESHOLD)
    assert body["model_version"] == MODEL_VERSION
    assert [item["message"] for item in body["results"]] == messages
    for item in body["results"]:
        assert set(item) == ANALYZE_KEYS
        assert item["model_path"] == "linear"


def test_mixed_route_batch_marks_top_level_metadata_as_first_result(monkeypatch, tmp_path):
    from api import routes

    linear = analyze_message("Synthetic linear fixture", model=make_bundle())
    transformer = {
        **linear,
        "message": "Synthetic transformer fixture",
        "model_path": "ensemble",
        "model_version": "transformer-a1b2c3d4e5f6",
        "decision_threshold": 0.72,
        "probability_calibrated": False,
    }
    monkeypatch.setattr(routes, "analyze_batch", lambda messages, **_kwargs: [linear, transformer])
    test_bundle = make_bundle()

    with patched_client(lambda: test_bundle, test_bundle) as client:
        response = client.post("/analyze/batch", json={"messages": ["first", "second"]})

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["metadata_scope"] == "first_result"
    assert body["model_version"] == linear["model_version"]
    assert body["decision_threshold"] == pytest.approx(linear["decision_threshold"])
    assert body["results"][0]["model_path"] == "linear"
    assert body["results"][1]["model_path"] == "ensemble"
    assert body["results"][1]["model_version"] == "transformer-a1b2c3d4e5f6"
    assert body["results"][1]["decision_threshold"] == pytest.approx(0.72)


def test_predict_reports_configured_ensemble_path_and_local_artifact(monkeypatch, tmp_path):
    from api import routes

    expected_model_path = tmp_path / "local-transformer"
    expected_band = 0.07
    observed: dict[str, object] = {}
    original_analyze = routes.analyze_message

    def capture_configuration(message, *, model, transformer_model_path=None, confidence_band=0.1):
        observed["model_path"] = transformer_model_path
        observed["confidence_band"] = confidence_band
        result = original_analyze(message, model=model)
        result["model_path"] = "ensemble"
        return result

    monkeypatch.setattr(api_main, "TRANSFORMER_MODEL_PATH", expected_model_path)
    monkeypatch.setattr(api_main, "TRANSFORMER_CONFIDENCE_BAND", expected_band)
    monkeypatch.setattr(routes, "analyze_message", capture_configuration)
    test_bundle = make_bundle()

    with patched_client(lambda: test_bundle, test_bundle) as client:
        response = client.post("/predict", json={"message": "Synthetic fixture link https://example.test/code"})

    assert response.status_code == 200
    assert response.json()["model_path"] == "ensemble"
    assert observed == {"model_path": expected_model_path, "confidence_band": expected_band}


@pytest.mark.parametrize(
    "payload",
    [
        {"messages": []},
        {"messages": ["hello"] * 51},
        {"messages": ["hello", "   "]},
        {"messages": ["a" * 10001]},
        {"messages": ["a" * 10000] * 21},  # 210,000 characters > 200,000
    ],
)
def test_batch_rejects_invalid_payloads(client, payload):
    response = client.post("/analyze/batch", json=payload)
    assert_error_schema(response, 422, "validation_error")


def test_batch_total_character_boundary_accepted(client):
    messages = ["a" * 10000] * 20  # exactly 200,000 characters
    response = client.post("/analyze/batch", json={"messages": messages})
    assert response.status_code == 200, response.text
    assert response.json()["count"] == 20


# ---------------------------------------------------------------------------
# /model-info
# ---------------------------------------------------------------------------
MODEL_INFO_KEYS = {
    "model_version",
    "artifact_schema_version",
    "classes",
    "decision_threshold",
    "suspicious_threshold",
    "bands",
    "trained_at",
    "training_data",
    "synthetic_training_data",
    "probability_calibrated",
    "data_note",
    "feedback_enabled",
    "metrics",
    "legacy_artifact",
    "warnings",
    "ensemble_configured",
    "feedback_disabled_for_ensemble",
    "ensemble_checkpoint_directory_available",
    "ensemble_confidence_band",
}


def test_model_info_exposes_thresholds_and_provenance(client):
    response = client.get("/model-info")
    assert response.status_code == 200, response.text
    body = response.json()
    assert set(body) >= MODEL_INFO_KEYS
    assert body["model_version"] == MODEL_VERSION
    assert body["decision_threshold"] == pytest.approx(DECISION_THRESHOLD)
    assert body["suspicious_threshold"] == pytest.approx(SUSPICIOUS_THRESHOLD)
    assert body["probability_calibrated"] is False
    assert body["feedback_enabled"] is False
    assert body["ensemble_configured"] is False
    assert body["feedback_disabled_for_ensemble"] is False
    assert body["ensemble_checkpoint_directory_available"] is False
    assert body["ensemble_confidence_band"] is None
    assert body["bands"] == {
        "likely_scam": pytest.approx(DECISION_THRESHOLD),
        "suspicious": pytest.approx(SUSPICIOUS_THRESHOLD),
        "looks_safe": pytest.approx(0.0),
    }
    assert body["classes"] == ["ham", "spam"]
    assert body["synthetic_training_data"] is True
    assert body["data_note"] == DATA_NOTE
    assert body["legacy_artifact"] is False
    json.dumps(body)  # must be JSON-safe


def test_model_info_reports_transformer_configuration_without_local_path(monkeypatch, tmp_path):
    transformer_path = tmp_path / "private-checkpoint"
    transformer_path.mkdir()
    monkeypatch.setattr(api_main, "TRANSFORMER_MODEL_PATH", transformer_path)
    monkeypatch.setattr(api_main, "TRANSFORMER_CONFIDENCE_BAND", 0.07)
    test_bundle = make_bundle()
    with patched_client(lambda: test_bundle, test_bundle) as test_client:
        response = test_client.get("/model-info")

    assert response.status_code == 200
    body = response.json()
    assert body["ensemble_configured"] is True
    assert body["feedback_disabled_for_ensemble"] is False
    assert body["ensemble_checkpoint_directory_available"] is True
    assert body["ensemble_confidence_band"] == pytest.approx(0.07)
    assert str(transformer_path) not in json.dumps(body)


def test_prometheus_metrics_are_content_free(client):
    response = client.get("/metrics")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/plain")
    body = response.text
    assert "smsd_requests_total" in body
    assert "smsd_latency_p95_ms" in body
    assert "smsd_drift_status" in body
    assert "smsd_rejected_scores" in body
    assert "message" not in body.lower()


def test_prometheus_metrics_include_route_status_and_model_version(client):
    from api.ops_metrics import operations_monitor

    operations_monitor.clear()
    client.get("/health")
    body = client.get("/metrics").text
    assert 'smsd_route_requests_total{route_group="status"}' in body
    assert 'smsd_route_requests_total{route_group="prediction"} 0' in body
    assert 'smsd_status_responses_total{class="2xx"}' in body
    assert 'smsd_model_info{version="test-bundle-1.0"} 1' in body
    assert "message" not in body.lower()


def test_prometheus_metrics_survive_a_missing_model(missing_model_client):
    response = missing_model_client.get("/metrics")
    assert response.status_code == 200
    assert 'smsd_model_info{version="unknown"} 1' in response.text


def test_prometheus_scrape_does_not_trigger_a_cold_model_load(missing_model_client, monkeypatch):
    def unexpected_load():
        pytest.fail("scrapes must leave a cold model unloaded")

    monkeypatch.setattr(api_main, "get_model", unexpected_load)
    response = missing_model_client.get("/metrics")
    assert response.status_code == 200
    assert 'smsd_model_info{version="unknown"} 1' in response.text
    assert not missing_model_client.get("/health").json()["model_loaded"]


def test_prometheus_window_stays_with_its_model_during_reload(client, monkeypatch):
    monitor = PredictionMonitor()
    monitor.record(0.95, "spam")
    summarize = monitor.get_metrics
    summarizing = threading.Event()
    release_summary = threading.Event()

    def pause_summary(window=None):
        summarizing.set()
        assert release_summary.wait(timeout=5)
        return summarize(window)

    replacement = make_bundle(version="replacement-fixture")
    monkeypatch.setattr(api_main, "default_monitor", monitor)
    monkeypatch.setattr(api_main, "load_model", lambda: replacement)
    monkeypatch.setattr(api_main, "MONITOR_BASELINE_PATH", None)
    monkeypatch.setattr(monitor, "get_metrics", pause_summary)
    with ThreadPoolExecutor(max_workers=1) as executor:
        scrape = executor.submit(client.get, "/metrics")
        try:
            assert summarizing.wait(timeout=5)
            assert api_main.reload_model() == replacement.version
        finally:
            release_summary.set()
        previous = scrape.result(timeout=5).text

    assert 'smsd_model_info{version="test-bundle-1.0"} 1' in previous
    assert 'smsd_score_window_bucket{lower="0.9",upper="1.0"} 1' in previous
    current = client.get("/metrics").text
    assert 'smsd_model_info{version="replacement-fixture"} 1' in current
    assert 'smsd_score_window_bucket{lower="0.9",upper="1.0"} 0' in current


def test_prometheus_metrics_survive_a_corrupt_artifact(corrupt_model_client):
    """A scrape must never 500 when the artifact is corrupt, even if the
    loader raises an exception the app's handlers do not map."""
    response = corrupt_model_client.get("/metrics")
    assert response.status_code == 200
    assert 'smsd_model_info{version="unknown"} 1' in response.text


def test_prometheus_model_version_label_is_escaped(client, monkeypatch):
    bundle = make_bundle(version='v"1\\2\n3')
    monkeypatch.setattr(api_main, "_model", bundle)
    monkeypatch.setattr(api_main, "get_model", lambda: bundle)
    body = client.get("/metrics").text
    assert 'smsd_model_info{version="v\\"1\\\\2\\n3"} 1' in body


def test_prometheus_exposition_stays_parseable_after_a_bad_score(client):
    """A non-finite score must be refused, not leak a NaN/inf token into the text."""
    from src.monitor import default_monitor

    default_monitor.clear()
    try:
        default_monitor.record(float("nan"), "ham")
        default_monitor.record(float("inf"), "spam")
        default_monitor.record(0.4, "ham")

        response = client.get("/metrics")

        assert response.status_code == 200
        body = response.text
        forbidden_tokens = {"nan", "inf", "-inf"}
        values = [line for line in body.splitlines() if line and not line.startswith("#")]
        assert values
        for line in values:
            value = line.rsplit(" ", 1)[-1]
            assert value not in forbidden_tokens, f"non-finite token in exposition: {line}"
        assert "smsd_rejected_scores 2" in body
    finally:
        default_monitor.clear()


def test_prometheus_metrics_returns_plain_text_regardless_of_accept(client):
    """The /metrics endpoint must always return text/plain even when the client prefers JSON."""
    response = client.get("/metrics", headers={"Accept": "application/json"})

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/plain")
    assert "version=0.0.4" in response.headers["content-type"]
    # Verify the body is still Prometheus text format, not JSON
    body = response.text
    assert "smsd_requests_total" in body
    assert "# HELP" in body or "# TYPE" in body
    # These should not appear in Prometheus text format
    assert body.strip().startswith("#") or any(line.startswith("smsd_") for line in body.splitlines())


def test_prometheus_metrics_are_parseable_format(client):
    """All metric lines must follow the Prometheus text exposition format."""
    response = client.get("/metrics")
    assert response.status_code == 200

    body = response.text
    lines = [line for line in body.splitlines() if line and not line.strip().startswith("#")]

    for line in lines:
        # Each metric line should have at least a metric name and a value
        parts = line.split()
        assert len(parts) >= 2, f"Metric line has insufficient parts: {line}"

        # Metric name should start with smsd_ prefix
        metric_name = parts[0]
        assert metric_name.startswith("smsd_"), f"Metric name should start with 'smsd_': {metric_name}"

        # Value should be parseable as a number
        value_part = parts[-1]
        try:
            # Prometheus supports integers and floats
            float(value_part)
        except ValueError:
            # This could be a metric with labels, e.g., smsd_metric{label="value"}
            # Extract the final value after the closing brace
            if "}" in value_part:
                actual_value = value_part.split("}")[-1]
                float(actual_value)
            else:
                raise AssertionError(f"Metric value is not a number: {value_part}") from None


def test_admin_reload_requires_token_and_swaps_model(client, monkeypatch):
    monkeypatch.setattr(api_main, "ADMIN_TOKEN", "secret")

    assert client.post("/admin/reload-model").status_code == 404
    assert client.post("/admin/reload-model", headers={"X-SMSD-Admin-Token": "wrong"}).status_code == 404

    monkeypatch.setattr(api_main, "reload_model", lambda: "test-bundle-1.0")
    response = client.post("/admin/reload-model", headers={"X-SMSD-Admin-Token": "secret"})

    assert response.status_code == 200
    assert response.json()["model_version"] == "test-bundle-1.0"


def test_production_reload_requires_one_valid_token(client, monkeypatch):
    token = "fictional-admin-token-32-characters-minimum"
    header = "X-SMSD-Admin-Token"
    monkeypatch.setattr(api_main, "SMSD_ENV", "production")
    monkeypatch.setattr(api_main, "ADMIN_TOKEN", token)

    reloads = []

    def record_reload():
        reloads.append(True)
        return MODEL_VERSION

    monkeypatch.setattr(api_main, "reload_model", record_reload)
    assert client.post("/admin/reload-model", headers=[(header, token), (header, token)]).status_code == 404
    monkeypatch.setattr(api_main, "ADMIN_TOKEN", "short")
    assert client.post("/admin/reload-model", headers={header: "short"}).status_code == 404
    assert reloads == []


def test_production_reload_refuses_reused_metrics_credential(client, monkeypatch):
    metrics_token = "fictional-read-only-metrics-token-for-test"
    admin_token = "fictional-distinct-model-admin-token-for-test"
    monkeypatch.setattr(api_main, "SMSD_ENV", "production")
    monkeypatch.setattr(api_main, "METRICS_TOKEN", metrics_token)
    monkeypatch.setattr(api_main, "ADMIN_TOKEN", metrics_token)
    reloads = []

    def record_reload():
        reloads.append(True)
        return MODEL_VERSION

    monkeypatch.setattr(api_main, "reload_model", record_reload)
    for route in ("/admin/reload-model", "/v1/admin/reload-model"):
        response = client.post(route, headers={"X-SMSD-Admin-Token": metrics_token})
        assert response.status_code == 404
        assert response.headers["cache-control"] == "no-store"
        assert metrics_token not in response.text
    assert reloads == []
    assert client.get("/metrics/operations", headers={"X-SMSD-Metrics-Token": metrics_token}).status_code == 200

    monkeypatch.setattr(api_main, "ADMIN_TOKEN", admin_token)
    assert client.post("/admin/reload-model", headers={"X-SMSD-Admin-Token": metrics_token}).status_code == 404
    response = client.post("/admin/reload-model", headers={"X-SMSD-Admin-Token": admin_token})
    assert response.status_code == 200
    assert reloads == [True]


@pytest.mark.parametrize(
    "failure", ["missing", "legacy", "sidecar", "sidecar_json", "schema", "threshold", "suspicious_threshold"]
)
def test_failed_reload_preserves_running_model_and_private_monitor(tmp_path, monkeypatch, bundle, caplog, failure):
    token = "fictional-admin-token-32-characters-minimum"
    artifact = tmp_path / "fictional-private-model-path.pkl"
    monkeypatch.setenv("SMSD_ENV", "production")
    monkeypatch.setattr(api_main, "SMSD_ENV", "production")
    monkeypatch.setattr(api_main, "ALLOW_LEGACY_MODEL", False)
    monkeypatch.setattr(api_main, "ADMIN_TOKEN", token)
    monkeypatch.setattr(api_main, "_model", bundle)
    monkeypatch.setenv("SMSD_MODEL_PATH", str(artifact))
    monkeypatch.delenv("SMSD_MODEL_SHA256", raising=False)
    monkeypatch.delenv("SMSD_MODEL_METADATA_PATH", raising=False)
    monitor = PredictionMonitor()
    monitor.record(0.1, "ham")
    monkeypatch.setattr(api_main, "default_monitor", monitor)

    if failure != "missing":
        payload = {**bundle.metadata, "feature_version": FEATURE_VERSION, "model": bundle.pipeline}
        if failure == "schema":
            payload["artifact_schema_version"] = float("inf")
        elif failure in {"threshold", "suspicious_threshold"}:
            payload[failure] = "fictional-private-invalid-metadata"
        joblib.dump(bundle.pipeline if failure == "legacy" else payload, artifact)
        digest = "0" * 64 if failure == "sidecar" else hashlib.sha256(artifact.read_bytes()).hexdigest()
        sidecar = "[" * 2000 + "]" * 2000 if failure == "sidecar_json" else json.dumps({"artifact_sha256": digest})
        artifact.with_suffix(".metadata.json").write_text(sidecar, encoding="utf-8")

    with TestClient(api_main.app) as test_client:
        response = test_client.post("/admin/reload-model", headers={"X-SMSD-Admin-Token": token})
        assert_error_schema(response, 503, "model_unavailable")
        assert response.headers["cache-control"] == "no-store"
        assert test_client.get("/ready").json()["model_version"] == bundle.version

    assert api_main.get_model() is bundle
    assert monitor.get_metrics()["samples_in_window"] == 1
    assert "fictional-private-" not in response.text
    assert "fictional-private-" not in caplog.text


def test_reload_drops_in_flight_scores_from_replaced_bundle(monkeypatch, bundle, tmp_path):
    # The version string can stay the same even when different bytes are loaded.
    replacement = make_bundle(fixed_pipeline(0.1), version=bundle.version)
    replacement.artifact_sha256 = "a" * 64
    replacement.metadata["probability_calibrated"] = True
    test_monitor = PredictionMonitor()
    token = "fictional-reload-token-for-in-flight-test"
    monkeypatch.setattr(api_main, "ADMIN_TOKEN", token)
    monkeypatch.setattr(api_main, "_model", bundle)
    monkeypatch.setattr(api_main, "MONITOR_BASELINE_PATH", tmp_path / "fictional-baseline.json")
    monkeypatch.setattr(api_main, "default_monitor", test_monitor)
    started = threading.Event()
    finish_old = threading.Event()
    validating = threading.Event()
    finish_validation = threading.Event()

    def pause_baseline_read(path, model_version, artifact_sha256):
        validating.set()
        assert finish_validation.wait(timeout=5)
        return [0.1] * 50, "synthetic_diagnostic"

    def paused_analysis(message, *, model, **kwargs):
        if message == "First fictional message":
            started.set()
            assert finish_old.wait(timeout=5)
        return analyze_message(message, model=model, **kwargs)

    monkeypatch.setattr(monitor_module, "read_artifact_baseline", pause_baseline_read)
    monkeypatch.setattr(api_main, "load_model", lambda: replacement)
    monkeypatch.setattr(api_routes, "analyze_message", paused_analysis)
    test_monitor.record(0.9, "spam")
    with TestClient(api_main.app) as test_client, ThreadPoolExecutor(max_workers=2) as executor:
        old = executor.submit(test_client.post, "/analyze", json={"message": "First fictional message"})
        try:
            assert started.wait(timeout=5)
            reload = executor.submit(test_client.post, "/admin/reload-model", headers={"X-SMSD-Admin-Token": token})
            assert validating.wait(timeout=5)
            during_reload = test_client.post("/analyze", json={"message": "Fictional message during reload"})
            assert during_reload.json()["prediction"] == "spam"
            finish_validation.set()
            assert reload.result(timeout=5).status_code == 200
            new = test_client.post("/analyze", json={"message": "Fictional message after reload"})
            assert new.json()["prediction"] == "ham"
        finally:
            finish_validation.set()
            finish_old.set()
        assert old.result(timeout=5).json()["prediction"] == "spam"
        metrics = test_client.get("/metrics/distribution").json()
        monkeypatch.setattr(api_main, "MONITOR_BASELINE_PATH", None)
        assert test_client.post("/admin/reload-model", headers={"X-SMSD-Admin-Token": token}).status_code == 200
        without_baseline = test_client.get("/metrics/distribution").json()

    assert metrics["baseline_model_version"] == replacement.version
    assert metrics["baseline_status"] == "configured"
    assert metrics["samples_in_window"] == 1
    assert metrics["score_distribution"]["mean"] == pytest.approx(0.1)
    assert without_baseline["baseline_status"] == "not_configured"
    assert without_baseline["samples_in_window"] == 0


def test_monitor_uses_spam_probability_for_both_classes(monkeypatch, bundle):
    monitor = PredictionMonitor()
    monkeypatch.setattr(api_main, "_model", bundle)
    monkeypatch.setattr(api_main, "default_monitor", monitor)
    api_routes._record_linear_monitor(
        bundle,
        [
            {"spam_probability": 0.10, "probability": 0.90, "prediction": "ham", "model_path": "linear"},
            {"spam_probability": 0.80, "probability": 0.80, "prediction": "spam", "model_path": "linear"},
        ],
    )
    metrics = monitor.get_metrics()
    assert metrics["samples_in_window"] == 2
    assert metrics["spam_ratio"] == pytest.approx(0.5)
    assert metrics["score_distribution"]["mean"] == pytest.approx(0.45)
    assert metrics["score_distribution"]["min"] == pytest.approx(0.1)
    assert metrics["score_distribution"]["max"] == pytest.approx(0.8)


def test_monitor_keeps_uncalibrated_ensemble_scores_out_of_linear_distribution(monkeypatch, bundle):
    monitor = PredictionMonitor()
    monkeypatch.setattr(api_main, "_model", bundle)
    monkeypatch.setattr(api_main, "default_monitor", monitor)
    api_routes._record_linear_monitor(
        bundle,
        [
            {"probability": 0.9, "prediction": "spam", "model_path": "ensemble"},
            {"spam_probability": 0.8, "prediction": "spam", "model_path": "linear"},
        ],
    )
    assert monitor.get_metrics()["samples_in_window"] == 1


# ---------------------------------------------------------------------------
# Error schema for generic HTTP errors, oversize bodies, internal errors
# ---------------------------------------------------------------------------
def test_unknown_route_uses_error_schema(client):
    response = client.get("/does-not-exist")
    assert_error_schema(response, 404, "not_found")


def test_method_not_allowed_uses_error_schema(client):
    response = client.get("/predict")
    assert_error_schema(response, 405, "method_not_allowed")


def test_oversized_request_body_returns_413(client):
    body = b'{"message": "' + b"a" * 1_000_001 + b'"}'
    response = client.post("/predict", content=body, headers={"Content-Type": "application/json"})
    assert_error_schema(response, 413, "payload_too_large")
    assert "aaaa" not in response.text


def test_unhandled_exception_returns_generic_500():
    def explode():
        raise RuntimeError("boom with internal detail")

    with patched_client(explode, None, raise_server_exceptions=False) as client:
        response = client.get("/model-info")
    assert_error_schema(response, 500, "internal_error")
    assert "boom" not in response.text
    assert "Traceback" not in response.text
    assert "RuntimeError" not in response.text


def test_security_headers_on_success_and_error(client):
    for response in (
        client.get("/health"),
        client.post("/predict", json={}),
        client.get("/does-not-exist"),
    ):
        assert response.headers["X-Content-Type-Options"] == "nosniff"
        assert response.headers["X-Frame-Options"] == "DENY"
        assert response.headers["Referrer-Policy"] == "no-referrer"
        assert "default-src 'self'" in response.headers["Content-Security-Policy"]
        assert "script-src 'self';" in response.headers["Content-Security-Policy"]
        assert "Permissions-Policy" in response.headers
        assert "X-Request-ID" in response.headers


def test_request_id_header_preserved(client):
    custom_id = "test-custom-request-id-12345"
    response = client.get("/health", headers={"X-Request-ID": custom_id})
    assert response.headers["X-Request-ID"] == custom_id


def test_rate_limiting_enforced(client, monkeypatch):
    monkeypatch.setattr(api_main, "RATE_LIMIT", 3)
    monkeypatch.setattr(api_main, "RATE_LIMIT_WINDOW", 60)
    api_main._reset_rate_limits()

    try:
        # First 3 requests to /predict should succeed
        for _ in range(3):
            resp = client.post("/predict", json={"message": "Safe test message"})
            assert resp.status_code == 200

        # 4th request must be rate-limited (429)
        throttled = client.post("/predict", json={"message": "Safe test message"})
        assert throttled.status_code == 429
        assert_error_schema(throttled, 429, "rate_limited")
        assert "Retry-After" in throttled.headers
        assert int(throttled.headers["Retry-After"]) > 0
    finally:
        api_main._reset_rate_limits()


def test_client_ip_ignores_untrusted_forwarded_header():
    scope = {
        "headers": [(b"x-forwarded-for", b"203.0.113.45\nforged-log-entry")],
        "client": ("192.0.2.10", 4321),
    }

    assert api_main._client_ip(scope) == "192.0.2.10"


def test_trusted_proxy_uses_forwarded_client_identity(monkeypatch):
    import ipaddress

    monkeypatch.setattr(api_main, "TRUSTED_PROXIES", (ipaddress.ip_network("127.0.0.1/32"),))
    scope = {
        "client": ("127.0.0.1", 1234),
        "headers": [(b"x-forwarded-for", b"203.0.113.9, 127.0.0.1")],
    }

    assert api_main._client_ip(scope) == "203.0.113.9"


def test_trusted_proxy_ignores_forged_chain_when_peer_is_untrusted(monkeypatch):
    import ipaddress

    monkeypatch.setattr(api_main, "TRUSTED_PROXIES", (ipaddress.ip_network("127.0.0.1/32"),))
    scope = {
        "client": ("192.0.2.55", 1234),
        "headers": [(b"x-forwarded-for", b"203.0.113.9, 127.0.0.1")],
    }

    assert api_main._client_ip(scope) == "192.0.2.55"


@pytest.mark.parametrize(
    ("forwarded", "identity"),
    [
        ([b"203.0.113.2, 198.51.100.10, 192.0.2.11"], "198.51.100.10"),
        ([b"2001:db8::1, 192.0.2.11"], "2001:db8::1"),
        ([b"198.51.100.10", b"192.0.2.11"], "192.0.2.10"),
        ([b"192.0.2.11"], "192.0.2.10"),
        ([b"unknown"], "192.0.2.10"),
    ],
)
def test_trusted_proxy_uses_the_nearest_untrusted_hop(monkeypatch, forwarded, identity):
    import ipaddress

    monkeypatch.setattr(api_main, "TRUSTED_PROXIES", (ipaddress.ip_network("192.0.2.0/24"),))
    scope = {
        "client": ("192.0.2.10", 1234),
        "headers": [(b"x-forwarded-for", value) for value in forwarded],
    }
    assert api_main._client_ip(scope) == identity


def test_request_id_rejects_log_control_characters():
    scope = {"headers": [(b"x-request-id", b"trusted-id\nforged-log-entry")]}

    request_id = api_main._request_id(scope)

    assert request_id != "trusted-id\nforged-log-entry"
    assert len(request_id) == 32
    assert request_id.isascii() and request_id.isalnum()


def test_rate_limiting_ignores_exempt_endpoints(client, monkeypatch):
    monkeypatch.setattr(api_main, "RATE_LIMIT", 1)
    monkeypatch.setattr(api_main, "RATE_LIMIT_WINDOW", 60)
    api_main._reset_rate_limits()

    try:
        # Health check is not rate limited
        r1 = client.get("/health")
        r2 = client.get("/health")
        assert r1.status_code == 200
        assert r2.status_code == 200
    finally:
        api_main._reset_rate_limits()


def test_redis_rate_limiter_preserves_prediction_429_contract(client, monkeypatch):
    class CountingRedisStub:
        def __init__(self):
            self.counts: dict[str, int] = {}

        def eval(self, _script, _key_count, key, _window_ms, _limit, _member):
            self.counts[key] = self.counts.get(key, 0) + 1
            return (1, 0) if self.counts[key] == 1 else (0, 30)

    monkeypatch.setattr(api_main, "PREDICTION_RATE_LIMIT", 1)
    monkeypatch.setattr(api_main, "RATE_LIMIT", 0)
    monkeypatch.setattr(api_main, "RATE_LIMITER", RedisRateLimiter(CountingRedisStub()))

    first = client.post("/predict", json={"message": "Synthetic test message"})
    second = client.post("/v1/predict", json={"message": "Synthetic test message"})

    assert first.status_code == 200
    assert_error_schema(second, 429, "rate_limited")
    assert second.headers["Retry-After"] == "30"
    assert second.headers["X-Request-ID"]
    from api.ops_metrics import operations_monitor

    assert operations_monitor.snapshot()["status_classes"].get("4xx", 0) >= 1


def test_structured_logging_records_requests(client, caplog):
    import logging

    with caplog.at_level(logging.INFO, logger="api.main"):
        resp = client.get("/health", headers={"X-Request-ID": "logging-req-id-99"})
        assert resp.status_code == 200
        assert any(
            "logging-req-id-99" in record.message and "request_completed" in record.message for record in caplog.records
        )
        assert all(
            "client_ip" not in record.message for record in caplog.records if "request_completed" in record.message
        )


def test_unknown_user_path_is_never_logged_raw(client, caplog):
    import logging

    with caplog.at_level(logging.INFO, logger="api.main"):
        response = client.get("/fictional-private-code-123456")
    assert response.status_code == 404
    logged = "\\n".join(record.message for record in caplog.records)
    assert "/unmatched" in logged
    assert "fictional-private-code-123456" not in logged


def test_v1_versioned_routes(client):
    health = client.get("/v1/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    model_info = client.get("/v1/model-info")
    assert model_info.status_code == 200

    predict = client.post("/v1/predict", json={"message": "Safe check message"})
    assert predict.status_code == 200
    assert predict.json()["prediction"] in {"ham", "spam"}

    analyze = client.post("/v1/analyze", json={"message": "Safe check message"})
    assert analyze.status_code == 200
    assert "risk_band" in analyze.json()


def test_distribution_metrics_endpoint(client, monkeypatch):
    monkeypatch.setattr(api_main, "default_monitor", PredictionMonitor())
    assert client.post("/predict", json={"message": "Fictional metrics sample"}).status_code == 200

    res_root = client.get("/metrics/distribution")
    assert res_root.status_code == 200
    data_root = res_root.json()
    assert "score_distribution" in data_root
    assert "spam_ratio" in data_root
    assert data_root["samples_in_window"] == 1

    res_v1 = client.get("/v1/metrics/distribution")
    assert res_v1.status_code == 200
    assert res_v1.json() == data_root


def test_operations_metrics_report_coarse_counts_without_sensitive_text(client):
    from api.ops_metrics import operations_monitor

    operations_monitor.clear()
    try:
        body = "FICTIONAL-PRIVATE-SMS-123456"
        client.post("/predict", json={"message": body})
        client.post("/predict", content="{malformed", headers={"Content-Type": "application/json"})
        response = client.get("/metrics/operations")
        assert response.status_code == 200
        report = response.json()
        assert report["request_count"] >= 2
        assert report["route_groups"]["prediction"] >= 2
        assert report["status_classes"]["4xx"] >= 1
        assert report["latency_p95_ms"] is not None
        assert body not in response.text
        assert "/predict" not in response.text
        assert client.get("/v1/metrics/operations").status_code == 200
    finally:
        operations_monitor.clear()


def test_metrics_routes_are_private_in_production(client, monkeypatch):
    monkeypatch.setattr(api_main, "SMSD_ENV", "production")
    monkeypatch.setattr(api_main, "METRICS_TOKEN", "fictional-operator-metrics-token-for-test")
    for route in ("/metrics/distribution", "/metrics/operations", "/v1/metrics/operations"):
        assert client.get(route).status_code == 404
        assert client.get(route, headers={"X-SMSD-Metrics-Token": "wrong"}).status_code == 404
        malformed = client.get(route, headers=[(b"x-smsd-metrics-token", b"\xff")])
        assert malformed.status_code == 404
        assert malformed.headers["cache-control"] == "no-store"
        allowed = client.get(route, headers={"X-SMSD-Metrics-Token": "fictional-operator-metrics-token-for-test"})
        assert allowed.status_code == 200
        assert allowed.headers["cache-control"] == "no-store"
    monkeypatch.setattr(api_main, "METRICS_TOKEN", "")
    assert (
        client.get(
            "/metrics/operations", headers={"X-SMSD-Metrics-Token": "fictional-operator-metrics-token-for-test"}
        ).status_code
        == 404
    )


def test_rate_limit_runtime_outage_returns_safe_503(client, monkeypatch):
    from api.rate_limiter import RateLimiterUnavailable

    class BrokenLimiter:
        def check(self, *args, **kwargs):
            raise RateLimiterUnavailable("backend secret must not leak")

        def reset(self):
            pass

    monkeypatch.setattr(api_main, "RATE_LIMITER", BrokenLimiter())
    response = client.post("/predict", json={"message": "Fictional SMS fixture"})
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "rate_limiter_unavailable"
    assert response.headers["retry-after"] == "30"
    assert response.headers["x-request-id"]
    from api.ops_metrics import operations_monitor

    assert operations_monitor.snapshot()["status_classes"].get("5xx", 0) >= 1
    assert "backend secret" not in response.text
    assert client.get("/health").status_code == 200


def test_readiness_rejects_unavailable_shared_limiter(client, monkeypatch):
    from api.rate_limiter import UnavailableRateLimiter

    monkeypatch.setattr(api_main, "RATE_LIMITER", UnavailableRateLimiter())
    assert client.get("/health").status_code == 200
    failed = client.get("/ready")
    assert failed.status_code == 503
    assert failed.json()["error"]["code"] == "rate_limiter_unavailable"


def test_operator_metrics_track_readiness_failures_and_binned_scores(client, monkeypatch):
    from api.ops_metrics import OperationsMonitor
    from api.rate_limiter import UnavailableRateLimiter

    limiter = api_main.RATE_LIMITER
    token = "fictional-operator-token-32-characters"
    monkeypatch.setattr(api_main, "SMSD_ENV", "production")
    monkeypatch.setattr(api_main, "METRICS_TOKEN", token)
    monkeypatch.setattr(api_main, "operations_monitor", OperationsMonitor())
    monkeypatch.setattr(api_main, "default_monitor", PredictionMonitor())
    assert client.post("/v1/predict", json={"message": "Fictional score fixture"}).status_code == 200

    monkeypatch.setattr(api_main, "RATE_LIMITER", UnavailableRateLimiter())
    assert_error_schema(client.get("/ready"), 503, "rate_limiter_unavailable")

    def missing_model():
        raise FileNotFoundError("fictional-private-model-path")

    monkeypatch.setattr(api_main, "RATE_LIMITER", limiter)
    monkeypatch.setattr(api_main, "get_model", missing_model)
    assert_error_schema(client.get("/v1/ready"), 503, "model_unavailable")

    headers = {"X-SMSD-Metrics-Token": token}
    scrape = client.get("/metrics", headers=headers)
    assert scrape.status_code == 200 and scrape.headers["cache-control"] == "no-store"
    assert 'smsd_status_responses_total{class="5xx"} 2' in scrape.text
    assert 'smsd_route_requests_total{route_group="prediction"} 1' in scrape.text
    assert 'smsd_request_outcomes_total{outcome="rate_limiter_unavailable"} 1' in scrape.text
    assert 'smsd_request_outcomes_total{outcome="model_unavailable"} 1' in scrape.text
    assert 'smsd_score_window_bucket{lower="0.9",upper="1.0"} 1' in scrape.text
    assert "smsd_peak_active_writes 1" in scrape.text
    assert all(value not in scrape.text for value in (token, "fictional-private-model-path", "Fictional score"))

    operations = client.get("/v1/metrics/operations", headers=headers).json()
    assert operations["outcomes"]["rate_limiter_unavailable"] == operations["outcomes"]["model_unavailable"] == 1


def test_strict_redis_readiness_detects_runtime_failure_and_recovery(client, monkeypatch):
    class ProbeStub:
        available = True
        writable = True

        def ping(self):
            if not self.available:
                raise OSError("private backend details")
            return True

        def eval(self, *args):
            if not self.writable:
                raise OSError("private write-path details")
            return (1, 0)

    backend = ProbeStub()
    monkeypatch.setattr(api_main, "RATE_LIMITER", RedisRateLimiter(backend, fail_closed=True))
    assert client.get("/ready").status_code == 200
    backend.available = False
    assert client.get("/health").status_code == 200
    failed = client.get("/v1/ready")
    assert failed.status_code == 503
    assert failed.json()["error"]["code"] == "rate_limiter_unavailable"
    assert failed.headers["retry-after"] == "30"
    assert "private backend details" not in failed.text
    backend.available = True
    assert client.get("/ready").status_code == 200
    backend.writable = False
    assert client.get("/ready").json()["error"]["code"] == "rate_limiter_unavailable"
    backend.writable = True
    assert client.get("/ready").status_code == 200


# ---------------------------------------------------------------------------
# CORS defaults
# ---------------------------------------------------------------------------
def test_legacy_rate_limit_wrappers():
    """The legacy global-limit wrappers reset and check limiter state."""
    api_main._reset_rate_limits()
    verdict, retry_after = api_main._check_rate_limit("127.0.0.1")
    assert isinstance(verdict, bool) and retry_after >= 0


def test_cors_defaults_are_not_wildcard():
    assert "*" not in api_main.CORS_ORIGINS
    assert "http://127.0.0.1:8000" in api_main.CORS_ORIGINS
    assert "http://localhost:8000" in api_main.CORS_ORIGINS

    cors_middleware = [
        middleware
        for middleware in api_main.app.user_middleware
        if "CORSMiddleware" in str(getattr(middleware, "cls", ""))
    ]
    assert cors_middleware, "CORS middleware must be installed"
    options = getattr(cors_middleware[0], "kwargs", {})
    assert "*" not in options.get("allow_origins", [])
    assert options.get("allow_credentials") is False
    assert set(options.get("allow_methods", [])) == {"GET", "POST", "DELETE"}
    assert "Content-Type" in options.get("allow_headers", [])


def test_cors_env_parsing(monkeypatch):
    assert api_main.cors_origins("http://a.test, http://b.test/") == ["http://a.test", "http://b.test"]
    assert api_main.cors_origins("*") == list(api_main.DEFAULT_CORS_ORIGINS)
    assert api_main.cors_origins("") == list(api_main.DEFAULT_CORS_ORIGINS)
    assert api_main.cors_origins("*,http://c.test") == ["http://c.test"]
    monkeypatch.setenv("SMSD_CORS_ORIGINS", "http://example.test")
    assert api_main.cors_origins() == ["http://example.test"]


def test_cors_preflight_allows_local_origin(client):
    response = client.options(
        "/analyze",
        headers={
            "Origin": "http://localhost:8000",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:8000"


# ---------------------------------------------------------------------------
# Bundled web UI is served
# ---------------------------------------------------------------------------
def test_index_and_static_files_are_served(client):
    index = client.get("/")
    assert index.status_code == 200
    assert "text/html" in index.headers["content-type"]
    assert "PH SMS Scam Detector" in index.text
    assert index.headers["cache-control"] == "no-cache"

    script = client.get("/static/app.js")
    assert script.status_code == 200
    assert "javascript" in script.headers["content-type"]
    assert script.headers["cache-control"] == "no-cache"

    head = client.head("/static/app.js")
    assert head.status_code == 200
    assert head.content == b""
    assert head.headers["content-length"] == str(len(script.content))
    assert head.headers["cache-control"] == "no-cache"

    for module in ("api-client.js", "i18n.js", "privacy-preview.js", "demo-examples.js", "theme-init.js"):
        response = client.get(f"/static/{module}")
        assert response.status_code == 200
        assert "javascript" in response.headers["content-type"]
        assert response.headers["cache-control"] == "no-cache"

    styles = client.get("/static/styles.css")
    assert styles.status_code == 200
    assert "text/css" in styles.headers["content-type"]

    manifest = client.get("/manifest.webmanifest")
    assert manifest.status_code == 200
    assert "application/manifest+json" in manifest.headers["content-type"]

    worker = client.get("/sw.js")
    assert worker.status_code == 200
    assert "text/javascript" in worker.headers["content-type"]
    assert worker.headers["service-worker-allowed"] == "/"

    missing_script = client.get("/static/not-a-bundled-file.js")
    assert_error_schema(missing_script, 404, "not_found")

    traversal = client.get("/static/%2e%2e%2fmain.py")
    assert_error_schema(traversal, 404, "not_found")


def test_missing_static_directory_returns_safe_error_and_api_stays_healthy(client, monkeypatch, tmp_path):
    monkeypatch.setattr(api_main, "WEB_DIR", tmp_path / "missing-static")

    asset = client.get("/static/app.js")
    assert asset.status_code == 503
    assert_error_schema(asset, 503, "ui_unavailable")
    assert str(tmp_path) not in asset.text
    assert client.get("/health").status_code == 200
    assert client.post("/predict", json={"message": "fictional test message"}).status_code == 200


def test_removed_static_asset_after_startup_returns_safe_error(client, monkeypatch, tmp_path):
    web_dir = tmp_path / "web"
    web_dir.mkdir()
    script = web_dir / "app.js"
    script.write_text("/* fictional fixture asset */", encoding="utf-8")
    monkeypatch.setattr(api_main, "WEB_DIR", web_dir)
    assert client.get("/static/app.js").status_code == 200

    script.unlink()
    response = client.get("/static/app.js")

    assert response.status_code == 503
    assert_error_schema(response, 503, "ui_unavailable")
    assert str(tmp_path) not in response.text


def test_unreadable_static_asset_returns_safe_error(client, monkeypatch, tmp_path):
    web_dir = tmp_path / "web"
    web_dir.mkdir()
    script = web_dir / "styles.css"
    script.write_text("/* fictional fixture asset */", encoding="utf-8")
    monkeypatch.setattr(api_main, "WEB_DIR", web_dir)
    original_read_bytes = Path.read_bytes

    def read_bytes(path):
        if path == script:
            raise PermissionError("private filesystem detail")
        return original_read_bytes(path)

    monkeypatch.setattr(Path, "read_bytes", read_bytes)
    response = client.get("/static/styles.css")

    assert response.status_code == 503
    assert_error_schema(response, 503, "ui_unavailable")
    assert "private filesystem detail" not in response.text


@pytest.mark.parametrize("path", ["/", "/manifest.webmanifest", "/sw.js"])
def test_missing_ui_entry_asset_returns_clear_service_error(client, monkeypatch, tmp_path, path):
    monkeypatch.setattr(api_main, "WEB_DIR", tmp_path / "missing-web-package")

    response = client.get(path)

    assert response.status_code == 503
    assert_error_schema(response, 503, "ui_unavailable")
    assert "bundled web interface is unavailable" in response.json()["error"]["message"].lower()
    assert str(tmp_path) not in response.text


def test_lazy_model_load_initializes_version_bound_monitor(tmp_path, monkeypatch, bundle):
    from src.monitor import BASELINE_SCORE_SEMANTICS

    bundle.artifact_sha256 = "a" * 64
    bundle.metadata["probability_calibrated"] = True
    baseline = tmp_path / "baseline.json"
    baseline.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "model_version": bundle.version,
                "artifact_sha256": bundle.artifact_sha256,
                "score_semantics": BASELINE_SCORE_SEMANTICS,
                "source_kind": "synthetic_diagnostic",
                "scores": [0.1] * 50,
            }
        ),
        encoding="utf-8",
    )
    monitor = PredictionMonitor()
    monkeypatch.setattr(api_main, "default_monitor", monitor)
    monkeypatch.setattr(api_main, "MONITOR_BASELINE_PATH", baseline)
    monkeypatch.setattr(api_main, "TRANSFORMER_MODEL_PATH", None)
    monkeypatch.setattr(api_main, "_model", None)
    monkeypatch.setattr(api_main, "load_model", lambda: bundle)
    assert api_main.get_model() is bundle
    assert monitor.get_metrics()["baseline_samples"] == 50
    monitor.record(0.1, "ham")
    assert api_main.get_model() is bundle
    assert monitor.get_metrics()["samples_in_window"] == 1


def test_production_errors_and_request_ids_do_not_expose_private_details(monkeypatch, caplog):
    import logging

    monkeypatch.setattr(api_main, "SMSD_ENV", "production")
    private = "fictional-private-path-or-token"

    def missing():
        raise FileNotFoundError(private)

    with caplog.at_level(logging.INFO, logger="api.main"), patched_client(missing) as test_client:
        response = test_client.get("/ready", headers={"X-Request-ID": private})
    assert_error_schema(response, 503, "model_unavailable")
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["x-request-id"] != private
    assert response.headers["x-request-id"] in caplog.text
    assert private not in response.text
    assert private not in caplog.text

    def explode():
        raise RuntimeError(private)

    with patched_client(explode) as test_client:
        failure = test_client.get("/model-info")
    assert_error_schema(failure, 500, "internal_error")
    assert failure.headers["x-request-id"]
    assert private not in failure.text


def test_analysis_and_rejected_writes_are_not_cacheable(client):
    response = client.post("/analyze", json={"message": "fictional test message"})
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert client.post("/analyze", json={}).headers["cache-control"] == "no-store"


def test_unknown_feedback_field_name_is_not_echoed(client, monkeypatch):
    monkeypatch.setattr(api_main, "FEEDBACK_ENABLED", True)
    response = client.post("/feedback", json={"private-fixture-field-name": "fictional"})
    assert response.status_code == 422
    assert "private-fixture-field-name" not in response.text


def test_write_admission_rejects_concurrent_work_and_recovers(monkeypatch):
    import asyncio
    import threading

    monkeypatch.setattr(api_main, "REQUEST_ADMISSION", threading.BoundedSemaphore(1))

    async def exercise():
        entered = asyncio.Event()
        release = asyncio.Event()
        calls = []

        async def downstream(scope, receive, send):
            calls.append(scope["method"])
            if scope["method"] == "POST":
                entered.set()
                await release.wait()
            await send({"type": "http.response.start", "status": 200, "headers": []})

        middleware = api_main.WriteAdmissionMiddleware(downstream)

        async def request(method):
            messages = []

            async def receive():
                pytest.fail("admission must not consume request bodies")

            async def send(message):
                messages.append(message)

            await middleware({"type": "http", "method": method, "path": "/predict"}, receive, send)
            return messages

        first = asyncio.create_task(request("POST"))
        await asyncio.wait_for(entered.wait(), timeout=1)
        try:
            for _ in range(20):
                rejected = await request("POST")
                assert rejected[0]["status"] == 503
                headers = dict(rejected[0]["headers"])
                assert headers[b"retry-after"] == b"5"
                assert headers[b"cache-control"] == b"no-store"
                assert json.loads(rejected[1]["body"])["error"]["code"] == "service_busy"
            assert (await request("GET"))[0]["status"] == 200
            assert calls == ["POST", "GET"]
        finally:
            release.set()
            await first
        assert (await request("POST"))[0]["status"] == 200

    asyncio.run(exercise())


def test_body_deadline_and_invalid_length_fail_without_dispatch(monkeypatch):
    import asyncio

    monkeypatch.setattr(api_main, "REQUEST_BODY_TIMEOUT_SECONDS", 0.01)
    monkeypatch.setattr(api_main, "RATE_LIMIT", 0)

    async def exercise(headers, *, slow):
        sent = []

        async def downstream(scope, receive, send):
            pytest.fail("invalid or timed-out body must never reach inference")

        async def receive():
            if slow:
                await asyncio.Event().wait()
            pytest.fail("invalid framing must be rejected before reading")

        async def send(message):
            sent.append(message)

        await api_main.RequestBodyLimitMiddleware(downstream)(
            {"type": "http", "method": "POST", "path": "/predict", "headers": headers}, receive, send
        )
        return sent

    expired = asyncio.run(exercise([], slow=True))
    assert expired[0]["status"] == 408
    assert json.loads(expired[1]["body"])["error"]["code"] == "request_timeout"
    for headers in (
        [(b"content-length", b"-1")],
        [(b"content-length", b"bad")],
        [(b"content-length", b"1"), (b"content-length", b"2")],
        [(b"content-length", b"1"), (b"transfer-encoding", b"chunked")],
    ):
        invalid = asyncio.run(exercise(headers, slow=False))
        assert invalid[0]["status"] == 400


def test_default_admission_capacity_under_repeated_concurrent_waves(monkeypatch):
    import asyncio
    import threading

    from api.ops_metrics import OperationsMonitor

    capacity = 16
    monitor = OperationsMonitor()
    monkeypatch.setattr(api_main, "REQUEST_ADMISSION", threading.BoundedSemaphore(capacity))
    monkeypatch.setattr(api_main, "operations_monitor", monitor)

    async def wave():
        release = asyncio.Event()
        full = asyncio.Event()
        admitted = 0

        async def downstream(scope, receive, send):
            nonlocal admitted
            admitted += 1
            if admitted == capacity:
                full.set()
            await release.wait()
            await send({"type": "http.response.start", "status": 200, "headers": []})

        middleware = api_main.WriteAdmissionMiddleware(downstream)

        async def request():
            sent = []

            async def send(message):
                sent.append(message)

            await middleware({"type": "http", "method": "POST", "path": "/predict"}, None, send)
            return sent[0]["status"]

        active = [asyncio.create_task(request()) for _ in range(capacity)]
        try:
            await asyncio.wait_for(full.wait(), timeout=2)
            assert await asyncio.gather(*(request() for _ in range(8))) == [503] * 8
            assert monitor.snapshot()["active_writes"] == capacity
        finally:
            release.set()
            assert await asyncio.gather(*active) == [200] * capacity
        assert monitor.snapshot()["active_writes"] == 0

    async def exercise():
        for _ in range(3):
            await wave()

    asyncio.run(exercise())
    snapshot = monitor.snapshot()
    assert snapshot["peak_active_writes"] == capacity
    assert snapshot["outcomes"]["service_busy"] == 24


@pytest.mark.parametrize("path", ["/metrics", "/v1/metrics", "/metrics/operations", "/v1/metrics/distribution"])
def test_production_metrics_refuse_duplicate_tokens(client, monkeypatch, path):
    monkeypatch.setattr(api_main, "SMSD_ENV", "production")
    monkeypatch.setattr(api_main, "METRICS_TOKEN", "fictional-operator-token-for-duplicate-test")
    token = ("X-SMSD-Metrics-Token", "fictional-operator-token-for-duplicate-test")
    rejected = client.get(path, headers=[token, token])
    assert rejected.status_code == 404
    assert rejected.headers["cache-control"] == "no-store"
    assert "fictional-operator-token-for-duplicate-test" not in rejected.text
    assert client.get(path, headers={token[0]: token[1]}).status_code == 200


@pytest.mark.parametrize("score", [float("nan"), float("inf"), -0.1, 1.1])
def test_invalid_classifier_scores_fail_closed(monkeypatch, caplog, score):
    monkeypatch.setattr(api_main, "SMSD_ENV", "production")
    broken = make_bundle(fixed_pipeline(score))
    with patched_client(lambda: broken, broken) as broken_client:
        response = broken_client.post("/analyze", json={"message": "Fictional private marker"})
        assert response.status_code == 503
        assert response.json()["error"]["code"] == "model_unavailable"
        assert "Fictional private marker" not in response.text
        assert "Fictional private marker" not in caplog.text
        assert broken_client.get("/health").status_code == 200


@pytest.mark.parametrize(
    "value",
    [
        "",
        "a" * 261,
        "has space.example",
        "/path.example",
        "back\\slash.example",
        "query?.example",
        "fragment#.example",
        "user@example.test",
        "percent%2e.example",
        "*.example.test",
        "comma,example.test",
        "example.test:",
        "-leading.example",
        "trailing-.example",
        "double..dot",
        "under_score.example",
        "127.0.0.1:0",
        "[::1",
        "[2001:0db8:0:0:0:0:0:1]",
        "example.test:00080",
    ],
)
def test_trusted_authority_rejects_ambiguous_or_malformed_values(value):
    from api.request_boundary import normalize_authority

    with pytest.raises(ValueError, match="Invalid trusted authority"):
        normalize_authority(value)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("EXAMPLE.test", "example.test"),
        ("example.test:443", "example.test:443"),
        ("127.0.0.1:8000", "127.0.0.1:8000"),
        ("[2001:db8::1]", "[2001:db8::1]"),
        ("example.test:80", "example.test:80"),
    ],
)
def test_trusted_authority_normalizes_canonical_hosts(value, expected):
    from api.request_boundary import normalize_authority

    assert normalize_authority(value) == expected


@pytest.mark.parametrize(
    "value",
    [
        "http://example.test",
        "https://example.test/path",
        "https://",
        "https:///path",
        "https://example.test?query",
        "https://example.test#fragment",
        "https://exa mple.test",
        "https://*.example.test",
    ],
)
def test_public_origin_rejects_non_https_ambiguous_or_non_origin_values(value):
    from api.request_boundary import normalize_origin

    with pytest.raises(ValueError, match="Invalid public browser origin"):
        normalize_origin(value)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("", frozenset()),
        (" , ", frozenset()),
        ("ONE.example, two.example:443", frozenset({"one.example", "two.example:443"})),
    ],
)
def test_trusted_authorities_parse_comma_separated_configuration(raw, expected):
    from api.request_boundary import trusted_authorities

    assert trusted_authorities(raw) == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("", frozenset()),
        (" , ", frozenset()),
        (
            "https://one.example, https://two.example:443",
            frozenset({"https://one.example", "https://two.example"}),
        ),
    ],
)
def test_public_origins_parse_and_canonicalize_configuration(raw, expected):
    from api.request_boundary import public_origins

    assert public_origins(raw) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("a" * 32, True),
        ("!" * 32, True),
        ("a" * 512, True),
        ("a" * 513, False),
        ("a" * 31, False),
        ("a" * 31 + " b", False),
        ("a" * 31 + ",", False),
        ("a" * 31 + "\x7f", False),
    ],
)
def test_operator_token_requires_printable_ascii_without_delimiters(value, expected):
    from api.request_boundary import valid_operator_token

    assert valid_operator_token(value) is expected


def test_boundary_status_bypasses_checks_without_configured_authorities():
    from api.request_boundary import boundary_status

    assert boundary_status([(b"host", b"anything.invalid")], "POST", frozenset(), frozenset()) is None


def test_boundary_status_rejects_non_ascii_host_with_fixed_failure():
    from api.request_boundary import boundary_status

    headers = [(b"host", b"fixture.example\xff")]
    assert boundary_status(headers, "GET", frozenset({"fixture.example"}), frozenset()) == 400


def test_explicit_boundary_rejects_forged_host_and_browser_origin_before_admission(client, monkeypatch, caplog):
    monkeypatch.setattr(api_main, "SMSD_ENV", "production")
    monkeypatch.setattr(api_main, "TRUSTED_AUTHORITIES", frozenset({"testserver"}))
    monkeypatch.setattr(api_main, "BOUNDARY_ORIGINS", frozenset({"https://fixture.example.test"}))

    class NoAdmission:
        def check(self, *args, **kwargs):
            pytest.fail("Rejected authority or origin reached rate limiter.")

    monkeypatch.setattr(api_main, "RATE_LIMITER", NoAdmission())
    for headers, status in (
        ({"Host": "private-rejected-host.test", "X-Forwarded-Host": "testserver"}, 400),
        ([("Host", "testserver"), ("Host", "testserver")], 400),
        ({"Origin": "null"}, 403),
        ({"Sec-Fetch-Site": "cross-site"}, 403),
        ({"Sec-Fetch-Site": "same-site"}, 403),
        ([("Sec-Fetch-Site", "same-origin"), ("Sec-Fetch-Site", "cross-site")], 403),
        ({"Origin": "https://other.example.test"}, 403),
        ([("Origin", "https://fixture.example.test"), ("Origin", "https://fixture.example.test")], 403),
    ):
        response = client.post("/predict", json={"message": "Fictional private fixture"}, headers=headers)
        assert response.status_code == status
        assert response.headers["cache-control"] == "no-store"
        assert response.headers["x-content-type-options"] == "nosniff"
        assert "private-rejected-host" not in response.text
    assert "private-rejected-host" not in caplog.text
    assert client.get("/health", headers={"Host": "testserver"}).status_code == 200


def test_explicit_boundary_accepts_approved_browser_and_direct_api_clients(client, monkeypatch):
    monkeypatch.setattr(api_main, "TRUSTED_AUTHORITIES", frozenset({"testserver"}))
    monkeypatch.setattr(api_main, "BOUNDARY_ORIGINS", frozenset({"https://fixture.example.test"}))
    for headers in (
        {},
        {"Sec-Fetch-Site": "same-origin"},
        {"Origin": "https://fixture.example.test", "Sec-Fetch-Site": "cross-site"},
    ):
        assert client.post("/predict", json={"message": "Fictional direct fixture"}, headers=headers).status_code == 200


@pytest.mark.parametrize("token", ["short", "a" * 513, " " + "a" * 32, "a" * 32 + ",b"])
def test_invalid_configured_operator_token_never_authorizes(client, monkeypatch, token):
    monkeypatch.setattr(api_main, "SMSD_ENV", "production")
    monkeypatch.setattr(api_main, "METRICS_TOKEN", token)
    assert client.get("/metrics/operations", headers={"X-SMSD-Metrics-Token": token}).status_code == 404


# ---------------------------------------------------------------------------
# Malformed JSON and input validation tests for /analyze endpoint
# ---------------------------------------------------------------------------
def test_analyze_rejects_invalid_json():
    """Test that invalid JSON returns 422 status."""
    with patched_client(lambda: make_bundle(), make_bundle()) as client:
        # Send malformed JSON (missing closing brace)
        response = client.post(
            "/analyze",
            content='{"message": "test message"',
            headers={"Content-Type": "application/json"},
        )
        assert_error_schema(response, 422, "validation_error")

        # Send invalid JSON syntax
        response = client.post(
            "/analyze",
            content='message": "test"}',
            headers={"Content-Type": "application/json"},
        )
        assert_error_schema(response, 422, "validation_error")

        # Send JSON with trailing comma
        response = client.post(
            "/analyze",
            content='{"message": "test",}',
            headers={"Content-Type": "application/json"},
        )
        assert_error_schema(response, 422, "validation_error")


def test_analyze_requires_message_field():
    """Test that missing 'message' field fails validation."""
    with patched_client(lambda: make_bundle(), make_bundle()) as client:
        # Empty JSON object
        response = client.post("/analyze", json={})
        assert_error_schema(response, 422, "validation_error")
        error = response.json()["error"]
        assert error["details"] is not None
        # Check that the error indicates missing message field
        locs = [detail.get("loc") for detail in error["details"]]
        assert any("message" in loc for loc in locs)

        # JSON with wrong field name
        response = client.post("/analyze", json={"text": "test message"})
        assert_error_schema(response, 422, "validation_error")
        error = response.json()["error"]
        assert error["details"] is not None
        locs = [detail.get("loc") for detail in error["details"]]
        assert any("message" in loc for loc in locs)


def test_analyze_handles_text_plain_content_type():
    """Test that text/plain requests are handled gracefully (422)."""
    with patched_client(lambda: make_bundle(), make_bundle()) as client:
        # Send text/plain content type instead of application/json
        # FastAPI attempts to parse and returns 422 for validation error
        response = client.post(
            "/analyze",
            content="test message",
            headers={"Content-Type": "text/plain"},
        )
        assert_error_schema(response, 422, "validation_error")
