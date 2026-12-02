from __future__ import annotations

import hashlib
import json
import sqlite3
from contextlib import closing
from datetime import UTC, datetime, timedelta

import pytest

from api.donations import DonationConflict, create_donation, delete_donation, export_donations
from src.donation_recovery import main, reconcile_restored_store
from src.review_reconciliation import donation_record_digest


def _donate(database, key):
    return create_donation(
        database,
        message="Fictional isolated recovery fixture",
        label_hint=None,
        language="en",
        notice_version="fixture",
        review_consent=True,
        authorized_to_share=True,
        submission_key=key,
    )


def _register(path, digests, **overrides):
    path.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "as_of_utc": datetime.now(UTC).isoformat(),
                "complete": True,
                "active_record_digests": digests,
                **overrides,
            }
        ),
        encoding="utf-8",
    )
    path.chmod(0o600)
    return path


def test_recovery_preserves_approved_and_tombstones_revoked_retry(tmp_path):
    source = tmp_path / "original.sqlite3"
    restored = tmp_path / "restored.sqlite3"
    revoked = _donate(source, "a" * 32)
    retained = _donate(source, "b" * 32)
    with closing(sqlite3.connect(source)) as original, closing(sqlite3.connect(restored)) as backup:
        original.backup(backup)
    restored.chmod(0o600)
    assert delete_donation(source, revoked)
    register = _register(tmp_path / "current.json", [donation_record_digest(retained)])
    result = reconcile_restored_store(restored, register, isolated=True)
    assert result["unapproved_tombstoned"] == 1
    assert result["approved_retained"] == 1
    assert result["approved_missing_or_ineligible"] == 0
    assert result["service_reopened"] is False
    assert revoked not in str(result) and retained not in str(result)
    with closing(sqlite3.connect(restored)) as connection:
        assert connection.execute(
            "SELECT message, label_hint, language FROM donations WHERE record_id=?", (revoked,)
        ).fetchone() == ("", None, None)
    with pytest.raises(DonationConflict):
        _donate(restored, "a" * 32)
    assert export_donations(restored, tmp_path / "review.csv")["exported"] == 1
    assert reconcile_restored_store(restored, register, isolated=True)["unapproved_tombstoned"] == 0


@pytest.mark.parametrize(
    "overrides",
    [
        {"complete": False},
        {"schema_version": True},
        {"as_of_utc": "2020-01-01T00:00:00+00:00"},
        {"as_of_utc": "2026-01-01T00:00:00"},
        {"active_record_digests": ["not-a-digest"]},
        {"active_record_digests": ["a" * 64, "a" * 64]},
    ],
)
def test_bad_register_leaves_store_unchanged(tmp_path, capsys, overrides):
    database = tmp_path / "restored.sqlite3"
    receipt = _donate(database, "a" * 32)
    register = _register(tmp_path / "current.json", [], **overrides)
    args = ["--database", str(database), "--current-register", str(register), "--confirm-isolated-restore"]
    assert main(args) == 2
    assert json.loads(capsys.readouterr().err) == {"status": "recovery_refused"}
    with closing(sqlite3.connect(database)) as connection:
        assert connection.execute("SELECT withdrawn_at FROM donations WHERE record_id=?", (receipt,)).fetchone() == (
            None,
        )


def test_missing_approved_records_reported_without_resurrection(tmp_path, capsys):
    database = tmp_path / "restored.sqlite3"
    revoked = _donate(database, "a" * 32)
    assert delete_donation(database, revoked)
    register = _register(tmp_path / "current.json", [donation_record_digest(revoked), "c" * 64])
    args = ["--database", str(database), "--current-register", str(register)]
    assert main(args) == 2
    capsys.readouterr()
    assert main([*args, "--confirm-isolated-restore"]) == 1
    report = json.loads(capsys.readouterr().out)
    assert report["approved_missing_or_ineligible"] == 2
    assert report["approved_retained"] == 0
    assert report["service_reopened"] is False


def test_recovery_purges_expired_and_rolls_back_on_malformed_retention(tmp_path):
    database = tmp_path / "restored.sqlite3"
    expired = _donate(database, "a" * 32)
    malformed = _donate(database, "b" * 32)
    with closing(sqlite3.connect(database)) as connection, connection:
        connection.execute(
            "UPDATE donations SET expires_at=? WHERE record_id=?",
            ((datetime.now(UTC) - timedelta(days=1)).isoformat(timespec="seconds"), expired),
        )
        connection.execute("UPDATE donations SET expires_at='invalid' WHERE record_id=?", (malformed,))
    register = _register(tmp_path / "current.json", [])
    with pytest.raises(ValueError):
        reconcile_restored_store(database, register, isolated=True)
    with closing(sqlite3.connect(database)) as connection, connection:
        assert connection.execute("SELECT COUNT(*) FROM donations").fetchone() == (2,)
        connection.execute("DELETE FROM donations WHERE record_id=?", (malformed,))
    assert reconcile_restored_store(database, register, isolated=True)["expired_purged"] == 1


def test_recovery_membership_only_register_cannot_restore_research_scope(tmp_path):
    database = tmp_path / "restored.sqlite3"
    receipt = _donate(database, "a" * 32)
    with closing(sqlite3.connect(database)) as connection, connection:
        connection.execute("UPDATE donations SET model_research_consent=1 WHERE record_id=?", (receipt,))
    register = _register(tmp_path / "current.json", [donation_record_digest(receipt)])
    result = reconcile_restored_store(database, register, isolated=True)
    assert result["research_permissions_downgraded"] == 1
    with closing(sqlite3.connect(database)) as connection:
        assert connection.execute("SELECT model_research_consent FROM donations").fetchone() == (0,)


def test_recovery_scope_register_never_grants_new_permission(tmp_path):
    database = tmp_path / "restored.sqlite3"
    revoked_scope = _donate(database, "a" * 32)
    never_granted = _donate(database, "b" * 32)
    retained_scope = _donate(database, "c" * 32)
    with closing(sqlite3.connect(database)) as connection, connection:
        connection.execute(
            "UPDATE donations SET model_research_consent=1 WHERE record_id IN (?, ?)",
            (revoked_scope, retained_scope),
        )
    register = tmp_path / "current.json"
    register.write_text(
        json.dumps(
            {
                "schema_version": 2,
                "as_of_utc": datetime.now(UTC).isoformat(),
                "complete": True,
                "active_records": {
                    donation_record_digest(revoked_scope): False,
                    donation_record_digest(never_granted): True,
                    donation_record_digest(retained_scope): True,
                },
            }
        ),
        encoding="utf-8",
    )
    register.chmod(0o600)
    with pytest.raises(ValueError, match="approved register fingerprint"):
        reconcile_restored_store(database, register, isolated=True)
    with pytest.raises(ValueError, match="fingerprint mismatch"):
        reconcile_restored_store(database, register, isolated=True, expected_sha256="0" * 64)
    digest = hashlib.sha256(register.read_bytes()).hexdigest()
    result = reconcile_restored_store(database, register, isolated=True, expected_sha256=digest)
    assert result["research_permissions_downgraded"] == 1
    assert result["approved_research_scope_missing"] == 1
    assert result["register_fingerprint_matched"] is True
    assert result["register_authenticity_verified"] is False
    with closing(sqlite3.connect(database)) as connection:
        permissions = dict(connection.execute("SELECT record_id, model_research_consent FROM donations"))
    assert permissions == {revoked_scope: 0, never_granted: 0, retained_scope: 1}


def test_recovery_scrubs_inconsistent_tombstone_and_refuses_extended_retention(tmp_path):
    database = tmp_path / "restored.sqlite3"
    receipt = _donate(database, "a" * 32)
    assert delete_donation(database, receipt)
    with closing(sqlite3.connect(database)) as connection, connection:
        connection.execute("UPDATE donations SET message='Fictional residual content' WHERE record_id=?", (receipt,))
    register = _register(tmp_path / "current.json", [])
    assert reconcile_restored_store(database, register, isolated=True)["withdrawn_content_scrubbed"] == 1
    with closing(sqlite3.connect(database)) as connection, connection:
        assert connection.execute("SELECT message FROM donations").fetchone() == ("",)
        connection.execute(
            "UPDATE donations SET expires_at=? WHERE record_id=?",
            ((datetime.now(UTC) + timedelta(days=91)).isoformat(timespec="seconds"), receipt),
        )
    with pytest.raises(ValueError, match="retention policy"):
        reconcile_restored_store(database, register, isolated=True)


def test_register_replacement_rolls_back_reconciliation(tmp_path, monkeypatch):
    from src import donation_recovery

    database = tmp_path / "restored.sqlite3"
    receipt = _donate(database, "a" * 32)
    register = _register(tmp_path / "current.json", [])
    original = donation_recovery._register_bytes
    reads = 0

    def changed(path):
        nonlocal reads
        reads += 1
        if reads == 2:
            _register(path, [donation_record_digest(receipt)])
        return original(path)

    monkeypatch.setattr(donation_recovery, "_register_bytes", changed)
    with pytest.raises(ValueError, match="changed during reconciliation"):
        reconcile_restored_store(database, register, isolated=True)
    with closing(sqlite3.connect(database)) as connection:
        assert connection.execute("SELECT withdrawn_at FROM donations").fetchone() == (None,)


def test_recovery_register_freshness_boundaries():
    from src.donation_recovery import REGISTER_MAX_AGE, _read_register

    now = datetime.now(UTC)
    for age, allowed in (
        (timedelta(0), True),
        (REGISTER_MAX_AGE, True),
        (REGISTER_MAX_AGE + timedelta(microseconds=1), False),
        (timedelta(microseconds=-1), False),
    ):
        content = json.dumps(
            {
                "schema_version": 1,
                "as_of_utc": (now - age).isoformat(),
                "complete": True,
                "active_record_digests": [],
            }
        ).encode()
        if allowed:
            assert _read_register(content, now=now, expected_sha256=None)[0] == now - age
        else:
            with pytest.raises(ValueError, match="current UTC evidence"):
                _read_register(content, now=now, expected_sha256=None)


def test_recovery_cli_reports_missing_approved_scope_without_escalation(tmp_path, capsys):
    database = tmp_path / "restored.sqlite3"
    receipt = _donate(database, "a" * 32)
    register = tmp_path / "current.json"
    register.write_text(
        json.dumps(
            {
                "schema_version": 2,
                "complete": True,
                "as_of_utc": datetime.now(UTC).isoformat(),
                "active_records": {donation_record_digest(receipt): True},
            }
        )
    )
    register.chmod(0o600)
    assert (
        main(
            [
                "--database",
                str(database),
                "--current-register",
                str(register),
                "--approved-register-sha256",
                hashlib.sha256(register.read_bytes()).hexdigest(),
                "--confirm-isolated-restore",
            ]
        )
        == 1
    )
    report = json.loads(capsys.readouterr().out)
    assert report["approved_missing_or_ineligible"] == 0
    assert report["approved_research_scope_missing"] == 1
    assert receipt not in str(report)
    with closing(sqlite3.connect(database)) as connection:
        assert connection.execute("SELECT model_research_consent FROM donations").fetchone() == (0,)


def test_recovery_refuses_future_consent_and_rolls_back(tmp_path):
    database = tmp_path / "restored.sqlite3"
    receipt = _donate(database, "a" * 32)
    register = _register(tmp_path / "current.json", [])
    future = datetime.now(UTC) + timedelta(minutes=6)
    with closing(sqlite3.connect(database)) as connection, connection:
        connection.execute(
            "UPDATE donations SET consented_at=? WHERE record_id=?",
            (
                future.isoformat(timespec="seconds"),
                receipt,
            ),
        )
    with pytest.raises(ValueError, match="future consent"):
        reconcile_restored_store(database, register, isolated=True)
    with closing(sqlite3.connect(database)) as connection:
        assert connection.execute("SELECT withdrawn_at FROM donations").fetchone() == (None,)


def test_recovery_rechecks_expiry_before_commit(tmp_path, monkeypatch):
    from src import donation_recovery

    database = tmp_path / "restored.sqlite3"
    receipt = _donate(database, "a" * 32)
    base = datetime.now(UTC).replace(microsecond=0)
    expiry = base + timedelta(seconds=5)
    with closing(sqlite3.connect(database)) as connection, connection:
        connection.execute("UPDATE donations SET expires_at=? WHERE record_id=?", (expiry.isoformat(), receipt))
    register = _register(tmp_path / "register.json", [donation_record_digest(receipt)], as_of_utc=base.isoformat())
    now = base
    original = donation_recovery._register_bytes
    reads = 0

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return now

    def advance(path):
        nonlocal reads, now
        reads += 1
        if reads == 2:
            now = expiry
        return original(path)

    monkeypatch.setattr(donation_recovery, "datetime", Clock)
    monkeypatch.setattr(donation_recovery, "_register_bytes", advance)
    result = reconcile_restored_store(database, register, isolated=True)
    assert result["expired_purged"] == 1
    assert result["approved_retained"] == 0
    assert result["approved_missing_or_ineligible"] == 1
    with closing(sqlite3.connect(database)) as connection:
        assert connection.execute("SELECT COUNT(*) FROM donations").fetchone() == (0,)


def test_recovery_register_shape_and_duplicate_key_rejections(tmp_path):
    from src.donation_recovery import _read_register

    now = datetime.now(UTC)
    malformed = [
        b'{"schema_version": 1, "complete": true, "complete": false}',
        (b'{"schema_version": 1, "complete": true, "as_of_utc": "' + now.isoformat().encode() + b'"}'),
        (
            b'{"schema_version": 1, "complete": true, "as_of_utc": "'
            + now.isoformat().encode()
            + b'", "active_record_digests": [1]}'
        ),
    ]
    expected = ["Duplicate recovery register key", "schema invalid", "invalid linkage"]
    for content, message in zip(malformed, expected, strict=True):
        with pytest.raises(ValueError, match=message):
            _read_register(content, now=now, expected_sha256=None)

    bad_scope = json.dumps(
        {
            "schema_version": 2,
            "complete": True,
            "as_of_utc": now.isoformat(),
            "active_records": {"not-a-digest": True},
        }
    ).encode()
    digest = hashlib.sha256(bad_scope).hexdigest()
    with pytest.raises(ValueError, match="invalid scope"):
        _read_register(bad_scope, now=now, expected_sha256=digest)


def test_recovery_store_preconditions_and_row_budget_leave_rows_unchanged(tmp_path, monkeypatch):
    from src import donation_recovery

    database = tmp_path / "restored.sqlite3"
    _donate(database, "a" * 32)
    register = _register(tmp_path / "current.json", [])
    with pytest.raises(ValueError, match="separate"):
        reconcile_restored_store(database, database, isolated=True)

    with closing(sqlite3.connect(database)) as connection:
        connection.execute("PRAGMA journal_mode=WAL")
    with pytest.raises(ValueError, match="DELETE"):
        reconcile_restored_store(database, register, isolated=True)
    with closing(sqlite3.connect(database)) as connection:
        connection.execute("PRAGMA journal_mode=DELETE")
        connection.execute("PRAGMA user_version=999")
    with pytest.raises(ValueError, match="schema"):
        reconcile_restored_store(database, register, isolated=True)
    with closing(sqlite3.connect(database)) as connection, connection:
        connection.execute("PRAGMA user_version=3")
        connection.execute("UPDATE donations SET expires_at='invalid'")
    with pytest.raises(ValueError, match="Invalid isoformat string"):
        reconcile_restored_store(database, register, isolated=True)

    monkeypatch.setattr(donation_recovery, "MAX_RECOVERY_RECORDS", 0)
    with pytest.raises(ValueError, match="row budget"):
        reconcile_restored_store(database, register, isolated=True)
    monkeypatch.undo()
    with closing(sqlite3.connect(database)) as connection:
        assert connection.execute("SELECT COUNT(*) FROM donations").fetchone() == (1,)
