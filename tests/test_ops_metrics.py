"""Tests for bounded operational telemetry."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

from api.ops_metrics import OperationsMonitor


def test_aggregates_counts_latency_without_request_identifiers():
    monitor = OperationsMonitor(window_size=3)
    monitor.record("POST", "/predict", 200, 10)
    monitor.record("POST", "/v1/predict", 429, 20)
    monitor.record("POST", "/secret-fixture-SMS", 503, 30)
    monitor.record("GET", "/health", 200, 40)
    snapshot = monitor.snapshot()
    assert snapshot["request_count"] == 4
    assert snapshot["route_groups"]["prediction"] == 2
    assert snapshot["route_groups"]["other"] == 1
    assert snapshot["status_classes"] == {"2xx": 2, "4xx": 1, "5xx": 1}
    assert snapshot["latency_window_samples"] == 3
    assert snapshot["latency_p50_ms"] == 30
    assert "secret-fixture-SMS" not in str(snapshot)
    assert "/predict" not in str(snapshot)


def test_concurrent_updates_and_reset():
    monitor = OperationsMonitor(window_size=12)
    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(lambda i: monitor.record("POST", "/analyze", 200, i), range(100)))
    snapshot = monitor.snapshot()
    assert snapshot["request_count"] == 100
    assert snapshot["latency_window_samples"] == 12
    monitor.clear()
    assert monitor.snapshot()["request_count"] == 0
    assert monitor.snapshot()["latency_p95_ms"] is None


def test_admission_gauges_and_fixed_outcomes_are_content_free():
    monitor = OperationsMonitor()
    monitor.write_started()
    monitor.write_started()
    monitor.record("POST", "/predict", 503, 0, "service_busy")
    monitor.record("POST", "/predict", 503, 1, "private-fixture")
    monitor.write_finished()
    report = monitor.snapshot()
    assert report["active_writes"] == 1
    assert report["peak_active_writes"] == 2
    assert report["outcomes"] == {"service_busy": 1, "other": 1}
    monitor.clear()
    assert monitor.snapshot()["active_writes"] == 1
    assert monitor.snapshot()["peak_active_writes"] == 1
    monitor.write_finished()
    assert monitor.snapshot()["active_writes"] == 0


def test_feedback_reports_are_counted_and_reset():
    monitor = OperationsMonitor()
    assert monitor.snapshot()["feedback_reports_total"] == 0
    monitor.record_feedback()
    monitor.record_feedback()
    assert monitor.snapshot()["feedback_reports_total"] == 2
    monitor.clear()
    assert monitor.snapshot()["feedback_reports_total"] == 0
