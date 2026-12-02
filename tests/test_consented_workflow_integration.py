"""
Integration tests for consented data workflow: end-to-end consent data flow,
schema validation, data split integrity, and recovery scenarios.
"""

from __future__ import annotations

import json
import sqlite3
import string
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pandas as pd
import pytest

from api.donations import create_donation, delete_donation, export_donations
from src.consented_data import validate_csv
from src.consented_split import split_consented_dataset
from src.dataset_schema import make_group_key
from src.donation_recovery import reconcile_restored_store
from src.review_reconciliation import donation_record_digest


def create_consented_fixture(
    tmp_path: Path, row_count: int = 30, include_donation_linkage: bool = False
) -> tuple[Path, Path | None, Path | None]:
    """Create a synthetic consented dataset for testing."""
    today = datetime.now(UTC).date()
    rows = []
    receipt_ids = []
    
    # Create donations if linkage requested
    database = tmp_path / "donations.sqlite3" if include_donation_linkage else None
    export = tmp_path / "review.csv" if include_donation_linkage else None
    
    if include_donation_linkage and database and export:
        with closing(sqlite3.connect(database)) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS donations (
                    record_id TEXT PRIMARY KEY,
                    message TEXT NOT NULL,
                    label_hint TEXT,
                    language TEXT,
                    notice_version TEXT NOT NULL,
                    review_consent INTEGER NOT NULL,
                    authorized_to_share INTEGER NOT NULL,
                    model_research_consent INTEGER NOT NULL,
                    consented_at TEXT NOT NULL,
                    expires_at TEXT NOT NULL,
                    withdrawn_at TEXT,
                    created_at TEXT NOT NULL
                )
            """)
            conn.commit()
    
    for index in range(row_count):
        label = "ham" if index % 2 == 0 else "spam"
        scam = "not_suspected" if label == "ham" else "suspected"
        token = f"msg{index:03d}"
        
        # Use approach similar to existing tests
        token = f"{string.ascii_lowercase[index // 26]}{string.ascii_lowercase[index % 26]}"
        message = f"Synthetic {token} integration test message category {label}"
        
        row = {
            "label": label,
            "scam_assessment": scam,
            "message": message,
            "data_kind": "consented",
            "source": "test_batch_01",
            "category": "otp_legit" if label == "ham" else "phishing",
            "language": "fil" if index % 3 == 0 else "en",
            "group": f"campaign_{index:03d}",  # Unique group for each message
            "consent_record_id": f"consent_{index:06d}",
            "consent_verified": "true",
            "consent_active": "true",
            "review_consent": "true",
            "model_research_consent": "true",
            "authorized_to_share": "true",
            "consent_scope": "model_research",
            "consent_version": "test_v1",
            "consent_date": today.isoformat(),
            "retention_until": (today + timedelta(days=90)).isoformat(),
            "reviewer_a_id": "reviewer_a",
            "reviewer_a_label": label,
            "reviewer_a_scam_assessment": scam,
            "reviewer_a_label_confidence": "high",
            "reviewer_b_id": "reviewer_b",
            "reviewer_b_label": label,
            "reviewer_b_scam_assessment": scam,
            "reviewer_b_label_confidence": "high",
            "adjudicator_id": "",
            "adjudicated_label": label,
            "adjudicated_scam_assessment": scam,
            "adjudicated_label_confidence": "high",
            "review_status": "adjudicated",
            "received_at": f"{(today - timedelta(days=row_count - index)).isoformat()}T12:00:00Z",
        }
        
        # Add donation linkage if requested
        if include_donation_linkage and database and export:
            receipt = create_donation(
                database,
                message=message,
                label_hint=None,
                language=row["language"],
                notice_version="test_v1",
                review_consent=True,
                authorized_to_share=True,
                model_research_consent=True,
                consented_at=datetime.now(UTC),
            )
            row["donation_record_digest"] = donation_record_digest(receipt)
            receipt_ids.append(receipt)
        
        rows.append(row)
    
    # Write CSV
    source = tmp_path / "consented_batch.csv"
    df = pd.DataFrame(rows)
    df.to_csv(source, index=False)
    
    # Export donations if needed
    if include_donation_linkage and database and export:
        export_donations(database, export)
    
    return source, database, export


class TestConsentedWorkflowIntegration:
    """End-to-end integration tests for consented data workflow."""
    
    def test_preflight_validates_schema_and_consent_fields(self, tmp_path):
        """Test that preflight validates all required columns and consent fields."""
        source, _, _ = create_consented_fixture(tmp_path, row_count=10)
        
        report = validate_csv(source)
        
        assert report.valid is True
        assert report.rows == 10
        assert "ham" in report.labels
        assert "spam" in report.labels
    
    def test_preflight_rejects_invalid_consent_status(self, tmp_path):
        """Test that preflight rejects datasets with invalid consent status."""
        source, _, _ = create_consented_fixture(tmp_path, row_count=5)
        
        # Modify one row to have inactive consent
        df = pd.read_csv(source, dtype=str, keep_default_na=False)
        df.loc[0, "consent_active"] = "false"
        df.to_csv(source, index=False)
        
        report = validate_csv(source)
        
        assert report.valid is False
        assert len(report.findings) > 0
    
    def test_preflight_detects_missing_required_columns(self, tmp_path):
        """Test that preflight detects missing required columns."""
        source, _, _ = create_consented_fixture(tmp_path, row_count=5)
        
        # Remove a required column
        df = pd.read_csv(source)
        df = df.drop(columns=["consent_record_id"])
        df.to_csv(source, index=False)
        
        with pytest.raises(ValueError, match="Missing required intake columns"):
            validate_csv(source)
    
    def test_split_workflow_with_valid_consented_data(self, tmp_path):
        """Test complete split workflow with valid consented data."""
        source, _, _ = create_consented_fixture(tmp_path, row_count=20)
        
        development_dir = tmp_path / "development-private"
        evaluation_dir = tmp_path / "sealed-private"
        
        result = split_consented_dataset(
            source,
            development_output_dir=development_dir,
            evaluation_output_dir=evaluation_dir,
        )
        
        assert result["status"] == "split"
        assert result["split_method"] == "chronological_group_holdout"
        assert result["development"]["rows"] > 0
        assert result["sealed_evaluation"]["rows"] > 0
        
        # Verify files exist
        dev_file = development_dir / result["development"]["filename"]
        eval_file = evaluation_dir / result["sealed_evaluation"]["filename"]
        manifest_file = development_dir / result["manifest"]
        
        assert dev_file.exists()
        assert eval_file.exists()
        assert manifest_file.exists()
        
        # Verify manifest content
        manifest = json.loads(manifest_file.read_text())
        assert manifest["split"]["group_leakage"] == 0
        assert manifest["sealed_evaluation"]["sealed"] is True
    
    def test_split_rejects_duplicate_messages(self, tmp_path):
        """Test that splitter rejects datasets with duplicate messages."""
        source, _, _ = create_consented_fixture(tmp_path, row_count=5)
        
        # Create duplicate message
        df = pd.read_csv(source)
        df.loc[1, "message"] = df.loc[0, "message"]
        df.to_csv(source, index=False)
        
        development_dir = tmp_path / "development-private"
        evaluation_dir = tmp_path / "sealed-private"
        
        with pytest.raises(ValueError, match="duplicate_message_before_split"):
            split_consented_dataset(
                source,
                development_output_dir=development_dir,
                evaluation_output_dir=evaluation_dir,
            )
    
    def test_split_with_donation_linkage_integration(self, tmp_path):
        """Test split workflow with donation database linkage."""
        source, database, export = create_consented_fixture(
            tmp_path, row_count=15, include_donation_linkage=True
        )
        
        development_dir = tmp_path / "development-private"
        evaluation_dir = tmp_path / "sealed-private"
        
        # Should fail without current database
        with pytest.raises(ValueError, match="reconciliation"):
            split_consented_dataset(
                source,
                development_output_dir=development_dir,
                evaluation_output_dir=evaluation_dir,
            )
        
        # Should succeed with current database and export
        result = split_consented_dataset(
            source,
            development_output_dir=development_dir,
            evaluation_output_dir=evaluation_dir,
            current_database=database,
            review_export=export,
        )
        
        assert result["status"] == "split"
        
        # Verify manifest includes linkage info
        manifest_file = development_dir / result["manifest"]
        manifest = json.loads(manifest_file.read_text())
        assert manifest["split"]["current_donation_reconciliation_required"] is True
    
    def test_donation_recovery_workflow_integration(self, tmp_path):
        """Test donation recovery reconciliation workflow."""
        # Create a test database with some donations
        database = tmp_path / "test.db"
        export = tmp_path / "register.json"
        
        # Create test donations
        with closing(sqlite3.connect(database)) as conn:
            conn.execute("""
                CREATE TABLE donations (
                    record_id TEXT PRIMARY KEY,
                    message TEXT NOT NULL,
                    label_hint TEXT,
                    language TEXT,
                    notice_version TEXT NOT NULL,
                    review_consent INTEGER NOT NULL,
                    authorized_to_share INTEGER NOT NULL,
                    model_research_consent INTEGER NOT NULL,
                    consented_at TEXT NOT NULL,
                    expires_at TEXT NOT NULL,
                    withdrawn_at TEXT,
                    created_at TEXT NOT NULL
                )
            """)
            
            now = datetime.now(UTC)
            for i in range(5):
                conn.execute(
                    """
                    INSERT INTO donations VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        f"receipt_{i}",
                        f"Test message {i}",
                        None,
                        "en",
                        "test_v1",
                        1,  # review_consent
                        1,  # authorized_to_share
                        1,  # model_research_consent
                        now.isoformat(),
                        (now + timedelta(days=90)).isoformat(),
                        None,
                        now.isoformat(),
                    ),
                )
            conn.commit()
        
        # Create recovery register
        register_data = {
            "schema_version": 1,
            "as_of_utc": datetime.now(UTC).isoformat(),
            "complete": True,
            "active_record_digests": ["a" * 64, "b" * 64],  # Simulated digests
        }
        export.write_text(json.dumps(register_data))
        
        # Test recovery reconciliation
        with pytest.raises(ValueError):  # Should fail due to schema mismatch
            reconcile_restored_store(
                database,
                export,
                isolated=True,
            )
    
    def test_consented_data_validation_workflow(self, tmp_path):
        """Test comprehensive data validation workflow."""
        source, _, _ = create_consented_fixture(tmp_path, row_count=25)
        
        # Step 1: Preflight validation
        preflight_report = validate_csv(source)
        assert preflight_report.valid is True
        
        # Step 2: Schema validation through split
        development_dir = tmp_path / "development-private"
        evaluation_dir = tmp_path / "sealed-private"
        
        result = split_consented_dataset(
            source,
            development_output_dir=development_dir,
            evaluation_output_dir=evaluation_dir,
        )
        
        assert result["status"] == "split"
        
        # Step 3: Verify data integrity
        dev_file = development_dir / result["development"]["filename"]
        eval_file = evaluation_dir / result["sealed_evaluation"]["filename"]
        
        dev_df = pd.read_csv(dev_file)
        eval_df = pd.read_csv(eval_file)
        
        # Verify no message overlap
        dev_messages = set(dev_df["message"].astype(str))
        eval_messages = set(eval_df["message"].astype(str))
        assert dev_messages.isdisjoint(eval_messages)
        
        # Verify group separation
        dev_groups = set(dev_df["group"].astype(str))
        eval_groups = set(eval_df["group"].astype(str))
        assert dev_groups.isdisjoint(eval_groups)
    
    def test_error_handling_in_consented_workflow(self, tmp_path):
        """Test error handling and recovery in consented workflow."""
        # Create invalid dataset (missing consent field)
        source, _, _ = create_consented_fixture(tmp_path, row_count=5)
        df = pd.read_csv(source)
        df = df.drop(columns=["consent_verified"])
        df.to_csv(source, index=False)
        
        # Should fail preflight
        with pytest.raises(ValueError, match="Missing required intake columns"):
            validate_csv(source)
        
        # Should also fail split attempt
        development_dir = tmp_path / "development-private"
        evaluation_dir = tmp_path / "sealed-private"
        
        with pytest.raises(ValueError):
            split_consented_dataset(
                source,
                development_output_dir=development_dir,
                evaluation_output_dir=evaluation_dir,
            )
    
    def test_temporal_split_integrity(self, tmp_path):
        """Test that temporal split maintains chronological integrity."""
        source, _, _ = create_consented_fixture(tmp_path, row_count=30)
        
        development_dir = tmp_path / "development-private"
        evaluation_dir = tmp_path / "sealed-private"
        
        result = split_consented_dataset(
            source,
            development_output_dir=development_dir,
            evaluation_output_dir=evaluation_dir,
        )
        
        # Load split data
        dev_file = development_dir / result["development"]["filename"]
        eval_file = evaluation_dir / result["sealed_evaluation"]["filename"]
        
        dev_df = pd.read_csv(dev_file)
        eval_df = pd.read_csv(eval_file)
        
        # Verify chronological split
        dev_max_date = pd.to_datetime(dev_df["received_at"]).max()
        eval_min_date = pd.to_datetime(eval_df["received_at"]).min()
        
        assert dev_max_date < eval_min_date
    
    def test_group_key_generation_consistency(self, tmp_path):
        """Test that group key generation is consistent across workflow."""
        source, _, _ = create_consented_fixture(tmp_path, row_count=10)
        
        df = pd.read_csv(source)
        
        # Generate group keys for all messages
        group_keys = []
        for _, row in df.iterrows():
            key = make_group_key(
                row["message"],
                category=row["category"],
                source=row["source"]
            )
            group_keys.append(key)
        
        # Verify keys are generated without error
        assert len(group_keys) == len(df)
        assert all(isinstance(key, str) for key in group_keys)
        assert all(len(key) > 0 for key in group_keys)
    
    def test_consent_withdrawal_scenario(self, tmp_path):
        """Test workflow handling of consent withdrawal scenarios."""
        source, database, export = create_consented_fixture(
            tmp_path, row_count=10, include_donation_linkage=True
        )
        
        # Withdraw one donation
        df = pd.read_csv(source)
        first_digest = df.loc[0, "donation_record_digest"]
        
        # Simulate withdrawal by deleting from database
        with closing(sqlite3.connect(database)) as conn:
            # Find and delete the corresponding record
            cursor = conn.execute("SELECT record_id FROM donations")
            records = cursor.fetchall()
            if records:
                delete_donation(database, records[0][0])
        
        # Re-export donations
        export_donations(database, export)
        
        development_dir = tmp_path / "development-private"
        evaluation_dir = tmp_path / "sealed-private"
        
        # Split should fail due to withdrawn consent
        with pytest.raises(ValueError, match="reconciliation"):
            split_consented_dataset(
                source,
                development_output_dir=development_dir,
                evaluation_output_dir=evaluation_dir,
                current_database=database,
                review_export=export,
            )
    
    def test_multi_batch_consistency(self, tmp_path):
        """Test consistency when processing multiple batches."""
        # Create two batches
        batch1, _, _ = create_consented_fixture(tmp_path / "batch1", row_count=10)
        batch2, _, _ = create_consented_fixture(tmp_path / "batch2", row_count=10)
        
        # Process both through preflight
        report1 = validate_batch(batch1, print_results=False)
        report2 = validate_batch(batch2, print_results=False)
        
        assert report1["status"] == "preflight_passed"
        assert report2["status"] == "preflight_passed"
        
        # Verify consistent schema validation
        assert report1["schema"]["required_columns_present"] is True
        assert report2["schema"]["required_columns_present"] is True
    
    def test_edge_cases_in_consented_workflow(self, tmp_path):
        """Test edge cases in consented workflow."""
        # Test with minimal valid dataset
        source, _, _ = create_consented_fixture(tmp_path, row_count=2)
        
        report = validate_csv(source)
        assert report.valid is True
        
        # Test with mixed consent scopes
        df = pd.read_csv(source)
        df.loc[0, "consent_scope"] = "training"
        df.to_csv(source, index=False)
        
        report = validate_csv(source)
        # Should still pass preflight but split may handle differently
        assert report["status"] == "preflight_passed"
    
    def test_workflow_rollback_on_failure(self, tmp_path):
        """Test that workflow properly rolls back on intermediate failures."""
        source, _, _ = create_consented_fixture(tmp_path, row_count=10)
        
        # Create a scenario where split fails midway
        # We'll test this by having the fixture create a file that will cause failure
        development_dir = tmp_path / "development-private"
        evaluation_dir = tmp_path / "sealed-private"
        
        # Pre-create a file in output directory to simulate conflict
        development_dir.mkdir()
        conflict_file = development_dir / "conflict.csv"
        conflict_file.write_text("conflict")
        
        # Split should fail and not leave partial outputs
        with pytest.raises(ValueError):
            split_consented_dataset(
                source,
                development_output_dir=development_dir,
                evaluation_output_dir=evaluation_dir,
            )
        
        # Should not have created new files besides the conflict we made
        files = list(development_dir.iterdir())
        assert len(files) == 1  # Only our conflict file
        assert files[0].name == "conflict.csv"