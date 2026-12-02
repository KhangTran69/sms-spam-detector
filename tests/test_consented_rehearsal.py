from __future__ import annotations

import json

import pytest

from src.consented_rehearsal import run_synthetic_rehearsal


def test_synthetic_rehearsal_exercises_the_governed_path_and_cleans_all_inputs():
    report = run_synthetic_rehearsal()

    serialized = json.dumps(report, sort_keys=True)
    assert report["status"] == "completed"
    assert report["evidence_class"] == "synthetic_rehearsal"
    assert report["intake"]["explicit_consent"] is True
    assert report["intake"]["reserved_example_url_rejected"] is True
    assert report["intake"]["current_export_matched"] is True
    assert report["intake"]["withdrawn_export_blocked"] is True
    assert report["intake"]["withdrawn_linked_intake_blocked"] is True
    assert report["intake"]["withdrawn_reviewer_handoff_blocked"] is True
    assert report["intake"]["distributed_worksheet_reconciliation_blocked"] is True
    assert report["intake"]["stale_reviewer_workspaces_quarantined"] is True
    assert report["intake"]["review_only_excluded_from_research"] is True
    assert report["review"]["withdrawal_credentials_in_reviewer_inputs"] is False
    assert report["review"]["reviewer_count"] == 2
    assert report["review"]["blind"] is True
    assert report["review"]["donor_hints_used_as_labels"] is False
    assert report["review"]["model_results_exposed_to_reviewers"] is False
    assert report["review"]["adjudications"] >= 1
    assert report["preflight"]["training_valid"] is True
    assert report["preflight"]["evaluation_valid"] is True
    assert report["split"]["method"] == "chronological_group_holdout"
    assert report["split"]["campaign_group_overlap"] == 0
    assert report["training"]["threshold_source"] == "development_validation_only"
    assert report["evaluation"]["status"] == "evaluated"
    assert report["evaluation"]["attempts"] == 1
    assert report["evaluation"]["reported_data_kind"] == "synthetic_rehearsal"
    assert report["cleanup"]["temporary_workspace_removed"] is True
    assert "Synthetic campaign" not in serialized
    assert "reviewer-two-disagreement" not in serialized
    assert "https://sms-link.example" not in serialized
    assert "not consented participant data" in serialized.lower()
    assert "real-world accuracy estimate" in serialized.lower()


def test_rehearsal_helpers_reject_unblinded_mismatched_and_expired_reviews():
    from datetime import date

    from src.consented_data import REQUIRED_COLUMNS
    from src.consented_rehearsal import RehearsalError, _combine_reviews, _consent_controls_pass

    today = date(2026, 12, 2)
    record_id = "a" * 32
    from src.review_reconciliation import reviewer_record_id

    staged = [{"record_id": record_id, "message": "Synthetic bulletin", "language": "en"}]
    review = {
        "record_id": reviewer_record_id(record_id),
        "message": "Synthetic bulletin",
        "language": "en",
        "label": "ham",
        "category": "bank_alert",
        "scam_assessment": "not_suspected",
        "label_confidence": "high",
    }
    created = {record_id: {"campaign_index": 0, "expected_label": "ham", "received_at": "2026-11-01T12:00:00Z"}}
    consent = {
        record_id: {
            "notice_version": "fixture-v1",
            "consent_date": "2026-11-01",
            "retention_until": "2027-01-30",
            "review_consent": True,
            "model_research_consent": True,
            "authorized_to_share": True,
            "consent_scope": "model_research",
            "active": True,
        }
    }
    frame, adjudications = _combine_reviews(staged, [review], [dict(review)], created, consent, today=today)
    assert adjudications == 0
    assert list(frame.columns) == [*REQUIRED_COLUMNS, "received_at"]
    assert _consent_controls_pass(frame, today=today) == {
        "missing_blocks": True,
        "withdrawn_blocks": True,
        "expired_blocks": True,
        "insufficient_scope_blocks": True,
    }

    with pytest.raises(RehearsalError, match="independent_review"):
        _combine_reviews(staged, [review, dict(review)], [dict(review)], created, consent, today=today)
    with pytest.raises(RehearsalError, match="independent_review"):
        _combine_reviews(staged, [{**review, "message": "Changed"}], [dict(review)], created, consent, today=today)
    with pytest.raises(RehearsalError, match="independent_review"):
        _combine_reviews(staged, [{**review, "model_score": "0.5"}], [dict(review)], created, consent, today=today)
    with pytest.raises(RehearsalError, match="consent_preflight"):
        _combine_reviews(staged, [review], [dict(review)], created, {}, today=today)
    with pytest.raises(RehearsalError, match="consent_preflight"):
        _combine_reviews(
            staged,
            [review],
            [dict(review)],
            created,
            {record_id: {**consent[record_id], "model_research_consent": False}},
            today=today,
        )
    with pytest.raises(RehearsalError, match="consent_preflight"):
        _combine_reviews(
            staged,
            [review],
            [dict(review)],
            created,
            {record_id: {**consent[record_id], "retention_until": "2026-12-01"}},
            today=today,
        )


def test_rehearsal_main_reports_only_failed_stage(monkeypatch, capsys):
    from src import consented_rehearsal

    def fail_stage():
        raise consented_rehearsal.RehearsalError("synthetic_fixture")

    monkeypatch.setattr(consented_rehearsal, "run_synthetic_rehearsal", fail_stage)
    assert consented_rehearsal.main([]) == 2
    assert json.loads(capsys.readouterr().out) == {"status": "failed", "stage": "synthetic_fixture"}

    monkeypatch.setattr(
        consented_rehearsal,
        "run_synthetic_rehearsal",
        lambda: {"status": "completed", "limitations": ["synthetic only"]},
    )
    assert consented_rehearsal.main([]) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "completed"
