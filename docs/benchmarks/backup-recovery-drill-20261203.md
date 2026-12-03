# Synthetic backup/recovery drill - 2026-12-03

Synthetic fixtures only; no real store, message, identifier, or model was
accessed. Timings are local checkout measurements, not a service SLA.

- Two backup cycles: pre-withdrawal (2 active rows) and post-withdrawal
  (1 active row), each fingerprinted by the existing backup helper.
- Restore from the stale pre-withdrawal snapshot reconciled the withdrawn row
  before export, blocked replay, and downgraded unapproved research permission.
- Retention: 90 days; the expired fixture row was purged.
- Both fixture backups were deleted; restore refused the removed snapshot.
- Full field-level result: [backup-recovery-drill-20261203.json](backup-recovery-drill-20261203.json).
