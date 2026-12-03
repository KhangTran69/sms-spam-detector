# Documentation

Operational and governance documentation for the Philippine SMS Spam/Scam
Detector. Start with the top-level [README](../README.md) for setup, current
evidence status, and API examples; this directory covers the
"how do we run and maintain this responsibly" questions.

| Document | What it answers |
|---|---|
| [ARCHITECTURE.md](ARCHITECTURE.md) | High-level system architecture, offline ML pipeline, real-time inference flow, and feedback loops. |
| [DATA_COLLECTION.md](DATA_COLLECTION.md) | Consent and privacy controls, independent labeling, grouped chronological split, sealed-test custody, and withdrawal. |
| [DONATION_INTAKE.md](DONATION_INTAKE.md) | Optional local donation intake, consent configuration, retention, withdrawal, export, and DPA considerations. |
| [privacy-notice.md](privacy-notice.md) | Versioned donor-facing notice shown before an optional donation. |
| [DATASET_INVENTORY.md](DATASET_INVENTORY.md) | Message-free audit of the current workspace's sources, counts, provenance, coverage, and evidence limits. |
| [evaluation.md](evaluation.md) | Public corpus status, disposable end-to-end synthetic rehearsal, consented evaluation plan, one-shot sealed-test gates, and interpretation limits. |
| [benchmarks/v2-1-0-gates-not-met-20261128.md](benchmarks/v2-1-0-gates-not-met-20261128.md) | v2.1.0-candidate preregistered gate evaluation on frozen sets — gates NOT met (no release), per-category numbers, and the pilot's quantified recruitment targets. |
| [benchmarks/v2-1-0-calibration-experiment-20261128.md](benchmarks/v2-1-0-calibration-experiment-20261128.md) | Group-isolated recalibration experiment: incumbent ECE 0.287→0.082 post-calibration (bar 0.05 not met); candidate held-out ECE 0.031 but bin support too small — "uncalibrated model score" wording stays. |
| [benchmarks/repository-parity-20261130.md](benchmarks/repository-parity-20261130.md) | Gate G0 record: local main reconciled to origin/main; all nine diverged commits confirmed upstream by content; suite 1042 passed at 88.05% coverage; pip-audit clean on all three tiers. |
| [benchmarks/v2-1-0-known-regressions-20261130.md](benchmarks/v2-1-0-known-regressions-20261130.md) | Disposition of the four measured defects that block v2.1.0 promotion (B1-B4), with reproduction commands and closing evidence. |
| [benchmarks/bwandowando-stop-report-20261128.md](benchmarks/bwandowando-stop-report-20261128.md) | STOP record: the bwandowando archive contains real personal data beyond SMS text; no normalization, diagnostic, or cross-corpus check was run. |
| [benchmarks/rollback-drill-v2-1-0-candidate-20261128.md](benchmarks/rollback-drill-v2-1-0-candidate-20261128.md) | Timed rollback drill: candidate → v2.0.0 immutable copies in 2.444 s (total drill 5.311 s), `/ready`-verified both directions. |
| [benchmarks/public-prior-shift-diagnostic-20261129.md](benchmarks/public-prior-shift-diagnostic-20261129.md) | Hypothetical class-prior sensitivity calculated from published public diagnostic counts; no new evaluation or release decision. |
| [benchmarks/g0-readiness-20261201.md](benchmarks/g0-readiness-20261201.md) | Gate G0 readiness record for the 2026-12-01 parity check: what a clean checkout reproduced, and which clauses remain owner actions. |
| [benchmarks/g0-matrix-reproduction-20261201.md](benchmarks/g0-matrix-reproduction-20261201.md) | Gate G0 matrix reproduction: the clean-checkout Python 3.11/3.12/3.13 baseline and its measured CI result. |
| [benchmarks/tagalog-sms-attempt-20261128.md](benchmarks/tagalog-sms-attempt-20261128.md) | Message-free record of the blocked 2026-11-28 Tagalog-SMS download attempt and the credentials it required. |
| [benchmarks/tagalog-sms.md](benchmarks/tagalog-sms.md) | Tagalog-SMS fetch, normalization, and message-free diagnostic; a public-dataset result, not representative traffic. |
| [benchmarks/cross-corpus-overlap-20261202.md](benchmarks/cross-corpus-overlap-20261202.md) | Aggregate-only T2.3 overlap audit across the verified UCI import, PH inbox, Tagalog-SMS, and tracked synthetic fixtures at the 0.90 thresholds; synthetic–public overlap measures zero; the two public PH corpora share 76 exact messages. Diagnostic, not evidence of independence. |
| [benchmarks/backup-recovery-drill-20261203.md](benchmarks/backup-recovery-drill-20261203.md) | Synthetic timed backup/restore drill: two backup cycles across a withdrawal, stale-snapshot reconciliation before export, retention purge, and refusal after deletion. No real store or message accessed. |
| [BENCHMARKING.md](BENCHMARKING.md) | Reproducible training/evaluation commands, the dated UCI/synthetic benchmark, near-duplicate audit, and optional transformer research workflow. |
| [DEPLOYMENT.md](DEPLOYMENT.md) | Local setup, training, serving, Docker/compose, reverse proxy + TLS, environment variables, health/readiness, artifact mounting, rollback, and limits. |
| [MODEL_CARD.md](MODEL_CARD.md) | What the model is and is not for, training data provenance, evaluation caveats, threshold/confidence guidance, known failure modes, fairness, and ethics. |
| [RETRAINING.md](RETRAINING.md) | Retraining cadence and triggers, validation gates, artifact versioning, reproducible splits, monitoring, incident response, and audit trail. |
| [PRIVACY.md](PRIVACY.md) | Prediction privacy, the optional consent-gated donation exception, opt-in browser history, logging rules, retention, and data-subject requests. |
| [HUMAN_REVIEW.md](HUMAN_REVIEW.md) | Consent-first review sessions, safe participant tasks, qualitative analysis, and release gates. |
| [OPERATIONAL_AND_ACCESSIBILITY_REVIEW.md](OPERATIONAL_AND_ACCESSIBILITY_REVIEW.md) | Production resilience, safe failure handling, security review, and manual accessibility checklist. |
| [PH_FIELD_EVALUATION_READINESS.md](PH_FIELD_EVALUATION_READINESS.md) | Preregistered methodology and consent-first go/no-go procedure for future Philippine field evaluation; no field result. |
| [IMPROVEMENT_EXECUTION.md](IMPROVEMENT_EXECUTION.md) | Current baseline reproduction, proposed provisional release criteria, collection plan, UX changes, and remaining pilot work. |
| [PROGRAM_18M.md](PROGRAM_18M.md) | Proposed 18-month program calendar (2026-12 to 2028-05): gates G0-G7, dated phases, volume arithmetic, slip rules, human action register. Unapproved draft; authorizes nothing. |
| [ROADMAP.md](ROADMAP.md) | Long-term improvement tracks (T0–T5), sequencing, owner-decision register, and progress log. |
| [OWNER_DECISIONS.md](OWNER_DECISIONS.md) | The owner-only decision register (D1–D6): what must be approved, where each decision is defined, and current status. |
| [UI_UX_DESIGN_PLAN.md](UI_UX_DESIGN_PLAN.md) | Hallmark-method design plan: floor audit of the current UI, the chosen Editorial material, phased de-slop work, and new regression gates. |
| [templates/measurement-definitions-proposal.md](templates/measurement-definitions-proposal.md) | Proposed freeze of label/language/category/group definitions before any collection: language vocabulary normalization (probe-demonstrated), category vs scam-family split, opaque campaign-group assignment. Owner decision, undecided. |
| [templates/owner-gate-dossier.md](templates/owner-gate-dossier.md) | Action pack for the three human gates O1-O3: reviewer qualifications and independence screen, recruitment-kit review checklist, countersign assembly and the numbers being signed. Decides nothing. |
| [templates/owner-readout-checklist.md](templates/owner-readout-checklist.md) | Owner working checklist for O1-O3: what is ready to send today, what is still owed before a reviewer can sign, how to handle a refusal, the likely silence, and the glossary a privacy generalist needs. Decides nothing. |
| [templates/owner-decision-sheet.md](templates/owner-decision-sheet.md) | One-sitting decision sheet for O1, O2, O3 and the bwandowando ruling: each row is a concrete choice with its consequence and a named default. All rows blank. Decides nothing. |
| [templates/g1b-signoff-slate.md](templates/g1b-signoff-slate.md) | The five open G1b choices on one page with accept/amend/decline boxes and the two signature blocks; rows are drafted, nothing is signed. Decides nothing. |
| [templates/g1b-plan-completion-proposal.md](templates/g1b-plan-completion-proposal.md) | Draft G1b proposal: values for the empty plan-template fields, validator constraints, verified against the real evaluator; owner + reviewer decision, unapproved. |
| [templates/comprehension-session-script.md](templates/comprehension-session-script.md) | Facilitator script for the UI comprehension session; a plan, not a report, with no passing percentage set. |
| [templates/labeling-worksheet.md](templates/labeling-worksheet.md) | Blank independent-labeling worksheet for donation review exports; no consented batch exists yet. |
| [history/README.md](history/README.md) | Archived, already-executed plan documents; provenance only, do not re-execute. |

## Scope of current evidence

All Philippine SMS examples tracked in Git are synthetic. A licensed public
one-person Philippine inbox was evaluated in an internal group-split diagnostic
on November 6, 2026, but this is neither an independent corpus evaluation nor
representative Philippine field evidence. The consented split/evaluation workflow
is implemented, but no independently labeled consented corpus or consented-trained
artifact is available. No Philippine field performance has been established. The canonical statement of limitations is
[MODEL_CARD.md §4](MODEL_CARD.md#4-evaluation-and-the-synthetic-only-caveat).
The top-level [README evaluation section](../README.md#evaluation) summarizes
the current state; dataset-specific instructions and quality gates are in
[evaluation.md](evaluation.md) and [DEPLOYMENT.md](DEPLOYMENT.md).
