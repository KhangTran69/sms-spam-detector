# Philippine field evaluation: preregistration and readiness

> **Methodology only.** No new datasets, participant recruitment, message
> collection, manual labeling, or field-performance claims are part of this
> engineering change. Tracked Philippine examples remain synthetic. The one-person
> public Philippine inbox diagnostic is not an independent or representative test.

This is a decision checklist, not a replacement for the authoritative
[DATA_COLLECTION.md](DATA_COLLECTION.md), [HUMAN_REVIEW.md](HUMAN_REVIEW.md),
[evaluation.md](evaluation.md), or the
[consented evaluation plan template](templates/consented-evaluation-plan.json).
The project owner and a qualified privacy/legal reviewer must document a
**go/no-go approval before real collection**.

## Study question, sampling and recruitment

Define precisely where this *assistive spam/ham triage tool* will be used,
including dates, phone/network environment, privacy notice, language support
and the cost of warning on a legitimate message. The model does not establish
fraud or verify a sender.

- Establish a documented sampling frame of consenting adult Philippine SMS
  recipients across supported locations, language use (English, Filipino,
  Taglish), handset/network contexts and time periods. Do not imply national
  representativeness from convenience volunteers or one inbox.
- Stratify legitimate messages into personal chat, school/work, delivery,
  transaction/bank/e-wallet alerts, **expired and masked** OTP notices,
  promotions, bills and other intended uses. Separately stratify spam patterns
  such as phishing, impersonation, payment requests and bulk marketing.
- Document the recruitment process, expected subgroup mix, oversampling plan,
  exclusions, actual missing coverage and whether population-weighted estimates
  have any defensible external population weights. Never manufacture weights
  to make results appear representative.
- Prespecify minimum numbers of **independent campaigns** and coverage by
  language/category after calculating sample requirements from the desired
  interval widths. Count messages, participants and campaigns separately.
  The evaluator's technical floor of two groups is not sufficient evidence.
- Avoid repeated message families, source-specific near-duplicates and any
  contributor/campaign leakage across development and the final holdout.

## Privacy and independent ground truth

Request no active OTP, password, PIN, account number, name, sender number or
private third-party conversation. Accept only authorized, purpose-specifically
consented, minimized samples under the approved workflow. Keep a restricted
consent/withdrawal register separate from research records, with scope, access,
retention, expiration and deletion procedures verified by a human steward.
Automated PII scrubbing is a screen, never proof of de-identification.

Assign two blinded reviewers independently; hide participant suggestions,
model scores and each other's initial labels. Adjudicate disagreement with an
independent reviewer. Preserve separate spam/ham and *suspected scam*
assessments: a spam label cannot substantiate an actual criminal scam. Mark
ambiguous or low-confidence data as unresolved and disclose exclusions.

## Independent evaluation and metrics

1. Freeze a later chronological **campaign-group-separated** test set under an
   independent custodian, with exact/normalized/near-duplicate checks. Keep
   train/validation development data distinct.
2. Train and select the stored threshold on development/validation **only**.
   Register the evaluation plan and the exact model, data and split-membership
   hashes before any sealed test is scored.
3. Use the existing one-shot `src.public_evaluation` readiness gate. A missing
   consent, source hash, group separation or preregistered coverage/uncertainty
   requirement must block the claim, not trigger repeated retesting.
4. Report TP/FP/FN/TN, spam precision, recall, F1, false-positive and
   false-negative rates, specificity, calibration diagnostics, and actual
   sample/campaign support. Use Wilson intervals and campaign-cluster
   bootstrap intervals where supported; avoid precise rates for sparse
   subgroups. Give English, Filipino, Taglish and critical legitimate-message
   category breakdowns and the gap between weighted and unweighted estimates.
5. Compare at a **fixed** threshold to the incumbent model on an unchanged
   holdout. Do not tune on test results, rename an internal split as an
   external holdout or substitute UCI/synthetic performance for field evidence.

## Acceptance gates: owner-preregistered numerical thresholds (ratified 2026-11-28)

The owner decided these on 2026-11-28 (D1), and the qualified-reviewer
countersign is still pending. The change on that date fixed the coverage
minimums and interval widths; it did not relax any criterion, and every
field below remains binding on the sealed evaluation.
The owner and qualified reviewer must specify the exact numerical criterion,
justification based on intended-use error cost, required independent support,
interval type, and action if it fails *before* the sealed evaluation.

| Release gate | Required preregistered decision |
|---|---|
| Provenance/consent | 100% of evaluated records eligible for consented research, independent review, retention and sharing authorization |
| Leakage and custody | Zero accepted train/test campaign/template overlaps and no permitted sealed-test retuning |
| Legitimate SMS false alarms | Maximum overall false-positive rate **and upper confidence bound**, including OTP/bank/delivery critical-category bounds |
| Missed spam | Minimum spam recall **and lower confidence bound**, separately for adequately supported languages/categories |
| Spam precision and F1 | Minimum precision/F1 with supported interval widths; reflect realistic spam prevalence |
| Calibration | If percentages are presented as calibrated, predeclare a maximum calibration error and bin support, else use cautious score language |
| Coverage | Minimum independent campaign groups, participants, language/category support, and maximum missingness; choose using intended precision |
| Uncertainty | Maximum cluster interval width for precision, recall, F1, FPR and FNR in `templates/consented-evaluation-plan.json` |
| Operational safety | No raw-content leakage, acceptable p95 latency on named hardware, recovery and rollback demonstrated, critical-category regressions reviewed |
| Comprehension | Qualified human review finds no material false-safety interpretation or blocking keyboard/screen-reader barrier |

Ratified 2026-11-28, see [OWNER_DECISIONS.md](OWNER_DECISIONS.md); countersign pending.

A number-filled plan must be justified and signed. Do **not** invent a universal
sample count or configure the final thresholds using the sealed test. An
unavailable or overly wide confidence interval means *insufficient evidence*,
not a pass. Human comprehension and accessibility checks are distinct from
classifier accuracy.

## Reproducible procedure (not performed with real SMS)

```bash
# Disposable end-to-end rehearsal with fictional examples only
make rehearse-consented

# These commands require separate approved data, private storage and custody:
make split-consented DATA=/secure/approved-reviewed.csv \
  DEVELOPMENT_DIR=/secure/development EVALUATION_DIR=/secure/sealed-test

python -m src.train --data "/secure/development/consented-development-<hash>.csv" \
  --no-supplements --holdout none --split-by time --threshold-policy validation \
  --output /secure/candidate/model.pkl

# Register every acceptance threshold and artifact/data/membership hash first.
# The custodian must authorize exactly one final evaluation attempt:
make eval DATA="/secure/sealed-test/consented-evaluation-<hash>.csv" \
  TRAINING_DATA="/secure/development/consented-development-<hash>.csv" \
  MODEL=/secure/candidate/model.pkl \
  EVALUATION_PLAN=/secure/registered-plan.json \
  OUTPUT_DIR=/secure/private-reports
```

The sealed-test attempt marker remains consumed even if coverage or
uncertainty validation fails. Do not erase the marker, copy the test set to
retry, or use the result to choose a revised candidate. No project source
file, example, or synthetic rehearsal provides authorization for a field study.

**Current go/no-go (corrected 2026-11-30):** the numerical acceptance
criteria are no longer missing - D1 was decided on 2026-11-28 and the
coverage/uncertainty minimums are pre-filled in
[templates/consented-evaluation-plan.json](templates/consented-evaluation-plan.json)
(see [OWNER_DECISIONS.md](OWNER_DECISIONS.md)). Two things still block a
representative Philippine field-performance release: D1 and D3 await a
qualified-reviewer countersign, and no authorized independent consented
Philippine corpus exists (zero messages collected). Separately, the plan
template's replicate-fraction, cluster-bound, subgroup and annotation-quality
fields remain empty, which the evaluator's preflight rejects; completing them
is an owner-plus-reviewer D1 addendum, not a reason to relax the checks.
See the proposed [program calendar](PROGRAM_18M.md) gates G1 and G1b.

**State pointer (2026-12-02, no new measurements):** this remains the current
readiness boundary. D1 and D6 are decided in the owner register, with D1 still
pending qualified-reviewer countersign; use that register rather than older
"undecided" or "provisional" wording elsewhere. D3 also remains pending the
qualified-reviewer countersign, no authorized consented corpus exists, and the
program calendar remains a draft. This pointer changes no gate and supplies no
missing numerical field.

Run `python -m scripts.check_evaluation_plan --template` to list unfinished
rules in the tracked template. For an explicitly selected draft, use
`python -m scripts.check_evaluation_plan --plan /private/draft-plan.json`.
The command reads only the specified plan metadata and emits fixed diagnostics.
A passing draft can go to owner and reviewer sign-off. Registration, custody,
consent verification and the one-shot evaluator still follow the steps above.

### Executable overall statistical acceptance (plan schema 2)

The template requires an owner-justified minimum fraction of defined campaign
bootstrap replicates, maximum interval widths, lower confidence bounds for
precision/recall/F1, and upper bounds for FPR/FNR. Missing class denominators
are excluded from resamples rather than interpreted as zero error. Too few
valid replicates or overly wide intervals block the evaluation report. When
intervals are adequate, the private report records whether all registered
overall performance bounds were met. A failed performance gate is a completed
statistical evaluation with an unmet criterion, never a reason to retune or
retry the sealed set. Subgroup-specific criteria, annotation quality, coverage,
privacy and deployment gates remain independently required. Schema 1 plans
must be updated and registered **before** opening any sealed set; no migration
or re-registration is permitted to evade an already consumed attempt.

### Registered subgroup error gates

Complete `subgroup_error_gates` before opening the sealed set. Register each
critical legitimate category's false-positive bound and each supported spam
language's false-negative bound, with minimum eligible campaign groups and
maximum interval width. At least one language and one category gate are
required; the evaluator checks class-specific campaign support before scoring.
It records met, not_met or insufficient_evidence independently of the overall
statistical gate. Neither gate alone establishes representativeness or release
approval. Percentile bootstrap intervals can be degenerate for all-correct or
all-incorrect campaigns; the reviewer must consider limited independent support,
Wilson marginal intervals and preregistered coverage rather than interpret a
zero-width interval as certainty. No numerical study values are approved here.

### First-pass annotation acceptance before scoring

Register minimum complete reviewer pairs, observed agreement and Cohen's
kappa for spam labels and scam assessments in the private plan. A spam-label
kappa is mandatory. A scam-assessment kappa may be omitted only with a
registered rationale; the resulting agreement alone is not chance-corrected
evidence. An undefined required kappa, missing pairs or inadequate agreement
blocks scoring before consuming the sealed attempt. Aggregate diagnostics are
bound to the exact validated input snapshot and kept out of public manifests.
Do not use these checks to substitute for independent reviewer training,
qualification, source authorization or adjudicator review.

### Consistent registered coverage and provenance gates

The sealed-evaluation preflight now interprets the existing critical-category minimums as legitimate-message support and computes `spam_top3` from the three most frequent actual spam categories, not a literal category named spam_top3. Raw category counts remain visible. It also refuses additional model-training source fingerprints not present in the registered single development snapshot, and compares campaign identifiers case-insensitively and templates without category annotation. No registered minimum or error threshold was relaxed. Tests use fictional fixtures; no sealed evaluation was opened.
