# Known regressions blocking promotion of the v2.1.0 candidate

**Recorded 2026-11-30. Message-free: no SMS text, sender identifier or corpus
row is quoted here.** Every figure below is copied from a committed
message-free benchmark record; nothing was re-run to produce this page.

This is a disposition record, not a new evaluation. It exists so the defects
found on 2026-11-28 are tracked as *work items with reproduction commands*
instead of living only in a gate report that is already closed. No gate is
relaxed and no candidate is promoted by this page.

## Why these are blockers

The v2.1.0 candidate failed the preregistered real-data gates
([`v2-1-0-gates-not-met-20261128.md`](v2-1-0-gates-not-met-20261128.md)), so the
released artifact remains `v2.0.0`. A later promotion decision needs the defects
below either fixed or explicitly accepted in an owner decision. Recording them
is not the same as fixing them, and this page makes no accuracy claim of any
kind.

## Blockers

| # | Defect | Measured | Where measured | Blocks |
|---|---|---|---|---|
| B1 | Synthetic `bank_phishing` recall regression | Candidate false-negative rate 54.2% (13 of 24) against the incumbent's 0% on the tracked synthetic holdout | `v2-1-0-gates-not-met-20261128.md`, "Measured comparison" note 3 | Any promotion: a candidate that misses half of a synthetic phishing family needs review before it replaces an artifact that missed none |
| B2 | Real-data OTP false positives | 7.0% point rate (4 of 57), Wilson 95% upper 16.7%, against a gate of 5% point and 8% upper | Same record, per-category table | The gate itself. No sample size rescues a 7% point estimate; the rate must fall below 5% |
| B3 | Real-data government-message false positives | 12.7% (7 of 55, PH-inbox corpus) | Same record, per-category table | Any claim about legitimate government notices; needs model work, not more rows |
| B4 | Cross-corpus transfer is partial | PH-inbox spam recall 57.1% (686 of 1,599 missed) against 0.890 precision on the candidate's own held-out Tagalog groups | Same record, reading note 2 | A claim that same-domain training generalises across publishers |

Two categories could not be assessed at all: `bank_alert` and `delivery` have
**zero** real rows in any frozen set and carry an explicit
`insufficient_evidence` verdict. That is a data blocker, not a model defect, and
it is why the pilot coverage targets exist.

## Reproduction

The artifacts are local-only and Git-ignored, so reproduction needs a local
candidate bundle. With `models/spam_detector_v2_1_candidate.pkl` and its
sidecar present:

For B1 alone, supply the SHA-256 of a trusted local bundle. This command
checks the tracked synthetic holdout against the recorded digest, scores the
24 `bank_phishing` spam fixtures at the recorded 0.50 threshold, and prints
aggregate counts. Exit 0 matches the recorded incumbent and exit 1 means the
candidate missed more rows. Exit 2 means the check could not be run with the
supplied evidence.

```bash
SMSD_MODEL_SHA256=732cad3898b3d4bb255ef7ae47f46bff3edff220d58de8a24d3265cc1c55bca7 \
  python -m scripts.check_synthetic_regression --model models/spam_detector_v2_1_candidate.pkl
```

Append `--include-hard-negatives` to add false-positive counts for five
legitimate OTP notices and six legitimate government notices at the same
threshold. This uses the separate SHA-256-pinned `data/raw/ph_hard_negatives.csv`
challenge set and reports only the fixture hash, support, and false-positive
counts by category. The exit code continues to reflect the bank-phishing check.
B2 and B3 still require the authorized development evidence listed below.

For the wider diagnostic, use the applicable local corpus snapshots.

```bash
# Re-score the tracked synthetic holdout (diagnostic only, never evidence)
make eval DATA=data/raw/ph_holdout.csv \
  MODEL=models/spam_detector_v2_1_candidate.pkl \
  OUTPUT_DIR=data/processed/regression-recheck-<date>

# Public-corpus diagnostics (local, message-free aggregates)
make eval DATA=data/external/tagalog-sms.csv MODEL=models/spam_detector_v2_1_candidate.pkl
make eval DATA=data/external/ph-spam-marketing-sms.csv MODEL=models/spam_detector_v2_1_candidate.pkl
```

No command here may be run against a sealed evaluation set, and none of these
outputs establishes field performance.

## What would close each blocker

| Blocker | Closing evidence |
|---|---|
| B1 | Either a candidate that keeps `bank_phishing` synthetic false negatives at or below the incumbent's recorded rate on the same fixture, or a dated owner decision accepting the regression with a stated reason |
| B2 | A measured point false-positive rate below 5% on real legitimate OTP rows from the authorized development set, with the certification budget described in [`PROGRAM_18M.md`](../PROGRAM_18M.md) section 6 |
| B3 | The same measurement for government notices, on real rows |
| B4 | A published per-corpus diagnostic showing the transfer gap narrowed at a fixed threshold, on identical frozen rows |

## Constraints on any fix

- Development and validation rows only. The sealed draw is never inspected,
  scored or used to choose a candidate.
- No threshold retuning aimed at the recorded gate. The candidate's threshold
  came from validation data and changing it to chase a number would invalidate
  the comparison.
- No synthetic-fixture score may be described as Philippine field accuracy, and
  no figure on this page is a probability of fraud.
- These numbers stay diagnostic until consented rows exist.

## Status

| Blocker | Status | Next owner action |
|---|---|---|
| B1 | Open | Model review during the program's model-quality phase |
| B2 | Open | Blocked on consented development rows |
| B3 | Open | Blocked on consented development rows |
| B4 | Open | Diagnostic re-run when approved local snapshots exist |

## Dated addendum 2026-12-02 — B1 reproduced on the archived candidate

The reproduction command below was run against the archived candidate bundle
on 2026-12-02 with the independent pin
`SMSD_MODEL_SHA256=732cad3898b3d4bb255ef7ae47f46bff3edff220d58de8a24d3265cc1c55bca7`
(`models/spam_detector_v2_1_candidate.pkl`, artifact SHA-256 matches the pin).
The archived candidate's own run is now recorded; the earlier 2026-11-30 note
said it "still needs its own run". Exit code 1 (regression) is the expected
outcome for the archived candidate, not a fix or a gate change.

- Base run (24 synthetic `bank_phishing` spam fixtures, threshold 0.50):
  candidate false negatives **13**, incumbent false negatives **0** —
  `status: "regression"`, `support: 24`, fixture SHA-256
  `ec5ff937…` (tracked holdout digest).
- Hard-negative run (`--include-hard-negatives`, pinned synthetic challenge
  set `6568bca9…`): OTP false positives **0 of 5**, government false
  positives **3 of 6**, at the same threshold. Diagnostic only; these are
  challenge fixtures, not field numbers.

Status remains **Open**: the archived candidate still misses half of a
synthetic phishing family — promotion of this candidate is blocked on an
owner decision or a future candidate that meets the B1 closing evidence.

A separate CI guard now trains the current pipeline on the tracked synthetic
supplements only and requires the same 0/24 bank-phishing baseline on the
unchanged fixture. That regression test protects future synthetic training
changes; it does not alter or certify the archived candidate.
