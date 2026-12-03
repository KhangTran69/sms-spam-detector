# Long-Term Improvement Roadmap

Created: 2026-11-27 · Horizon: ~4 quarters · Review cadence: quarterly, or immediately after any evidence-state change (new dataset, frozen-test opening, owner decision).

This roadmap is the forward-looking view. It complements, and does not
replace:

- [`PLAN.md`](../PLAN.md) — original goal-level phases (still accurate).
- [`IMPROVEMENT_EXECUTION.md`](IMPROVEMENT_EXECUTION.md) — dated execution
  record; update it when a roadmap item lands, not vice versa.
- [`evaluation.md`](evaluation.md) — evaluation methods, gates, data status.
- [`MODEL_CARD.md §4`](MODEL_CARD.md) — canonical limitations statement.

**One-line strategy:** the engineering is ahead of the evidence. Every track
below either (a) unblocks real Philippine evidence, (b) runs safely in
parallel without weakening claims, or (c) is explicitly gated until evidence
exists.

---

## 0. Where we are (2026-11-27 snapshot; superseded 2026-11-30)

> **Superseded.** The table and paragraphs below are preserved as written on
> 2026-11-27 so the record of what was believed then is not rewritten. Every
> correction is dated and sourced in the "Current state" block underneath.
> Read the current block first; read this snapshot only to understand what
> changed and why.

| Evidence source | Status (as of 2026-11-27) | What it could support |
|---|---|---|
| Tracked synthetic PH supplements + holdout (513 + 264 rows, one author) | In Git, used in CI gates | Pipeline correctness only |
| Verified UCI English corpus (CC BY 4.0) | CI quality gate, F1 >= 0.90 | English-corpus diagnostics |
| Public PH inbox (Kaggle, CC BY 4.0, one contributor) | Local-only; group-isolated internal diagnostic (1,664 rows, **10 ham** in test) | Diagnostic only - extreme class imbalance |
| Tagalog-SMS (CC0 per Kaggle metadata) | Downloader built, **never fetched or evaluated** | Nothing yet |
| Consented PH messages | **Zero collected.** Donation intake is built and operator-gated | Nothing yet |

Engineering state (as of 2026-11-27): CI (pytest 352+, coverage floor 78%,
ruff, mypy, browser smoke, container smoke, wheel smoke, UCI gate) green;
donation intake, PII scrubbing, Redis rate limiting, artifact attestation,
release-provenance workflow, and a local transformer spike all implemented.
Primary model was sigmoid-calibrated TF-IDF (word + char) with CV-selected
LogisticRegression/LinearSVC.

Known debts (as of 2026-11-27): local checkout 24 commits behind `origin/main`;
the 2026-11-08 docs commit on `codex/reviewer-map-sms-2026-11-08`;
`docs/superpowers/` untracked; local API demo serving legacy
`spam_detector_v1` (uncalibrated, no provenance); local venv Python 3.13 while
CI tested 3.11/3.12; provisional release criteria unapproved.

### Current state (2026-11-30 correction)

| Item | Current | Change since the snapshot |
|---|---|---|
| Tagalog-SMS | Fetched and normalized: 3,455 raw -> 2,739 rows (715 duplicates excluded). Message-free diagnostic published 2026-11-28 | The snapshot's "never fetched" row is obsolete |
| Real PH corpora with a published diagnostic | Two: PH inbox (2026-11-06) and Tagalog-SMS (2026-11-28). T2 exit criterion met | New since snapshot |
| Engineering baseline | 825 passed, 4 skipped, **87.03%** coverage on Python 3.11, 3.12 and 3.13 (CI run 46170305718) | Supersedes "pytest 352+, floor 78%" |
| Per-PR coverage floor | **92%** (D6 target reached 2026-11-29, ahead of its 2027-03-31 checkpoint) | Raised 78 -> 80 -> 82 -> 85 -> 90 -> 91 -> 92 through measured 2026-12-02 ratchets |
| Release criteria | **Decided** 2026-11-28 as D1 (pending qualified-reviewer countersign) | No longer "provisional and unapproved" |
| Local checkout | At `origin/main` `d35df66`, 0 ahead / 0 behind as of 2026-11-30 | Was 24 behind; the earlier 9-commit local divergence was content-compared and superseded upstream |
| `docs/superpowers/` | Tracked upstream under `docs/superpowers/` | No longer untracked scratch |
| 2026-11-08 docs commit | Already contained in `origin/main` (T0.2 closed 2026-11-27) | Debt was stale when written |
| Legacy `spam_detector_v1` | Canonical `make train` output name, not a legacy path (T0.4 correction); local serving points at `demo_synthetic.pkl` | Snapshot misread the name |
| Python versions in CI | 3.11, 3.12 and 3.13 | Snapshot said 3.11/3.12 only |
| Transformers spike | Archived and local-only per D4 (2026-11-28) | Decision recorded |
| Consented PH messages | **Still zero collected.** Donation intake, consent gates, blinding, withdrawal and sealed-test tooling are implemented and operator-gated | Unchanged, and still the only thing blocking a field claim |
| Program calendar | Proposed 18-month plan in [PROGRAM_18M.md](PROGRAM_18M.md) (draft, unapproved) | New 2026-11-30 |

No row above is a performance claim. Every evidence row still supports exactly
what the snapshot said it supported, or less.

### State refresh (2026-12-02, no new measurements)

This dated note records the later state without rewriting either historical
snapshot above. It resolves the remaining contradictions identified by the
proposed [Month 1 program work](PROGRAM_18M.md); it does not add benchmark, test
count, coverage, or accuracy figures.

| Topic | Current reading |
|---|---|
| Tagalog-SMS | The 2026-11-30 correction already supersedes the snapshot's "never fetched" row. Use [DATASET_INVENTORY.md](DATASET_INVENTORY.md) and the linked message-free diagnostic for the current corpus status. |
| Dated engineering figures | The 2026-11-27 pytest/coverage/checkout statements are historical. Later engineering results live in the dated progress entries below and [IMPROVEMENT_EXECUTION.md](IMPROVEMENT_EXECUTION.md); no figure in the older snapshots is current merely because it appears first. |
| D1 release criteria | [OWNER_DECISIONS.md](OWNER_DECISIONS.md) records D1 as **decided 2026-11-28**, pending qualified-reviewer countersign. Section 2 of the older execution record remains historical proposals, not the authoritative gate. |
| D6 coverage floor | The owner register records the **85% target as decided**, and `pyproject.toml` is authoritative for the enforced value. The 2026-11-29 progress entry records when that target was reached; later measured 2026-12-02 ratchets raise the enforced floor to 90%, then 91%, then 92%. |
| Collection and release | No consented Philippine corpus has been collected. The draft program authorizes no collection, evaluation, release, or deployment; D1/D3 countersign and the evidence gates remain controlling. |

Read this refresh as a pointer to authoritative records, not a new measurement
or approval. The owner decision register, `pyproject.toml`, data inventory,
benchmark reports, and progress log each retain their stated scope.

---

## T0 — Hygiene and baseline reset (week 1; agent-executable)

Small, unglamorous, and it unblocks everything else.

1. **Fast-forward local `main` to `origin/main`** (verified clean merge-tree;
   no local commits to lose). Refresh `.venv` against
   `constraints/py3.12.txt` (the CI-supported floor) and re-run
   `make lint typecheck test` + `npm run test:modules` locally.
2. **Merge or close the 2026-11-08 docs commit** (`codex/reviewer-map-sms-2026-11-08`,
   1 commit, docs-only route→test map). Low risk; it is the only ref ahead of
   origin/main.
3. **Archive `docs/superpowers/`**: these plans produced merged PRs (#21–#23).
   Move the three files under `docs/history/` with a one-line status note
   each ("implemented in PR #…"), or delete them; do not leave untracked
   plan files that future agents may re-execute.
4. **Retire the legacy model path**: rebuild a current synthetic-demo artifact
   (`make demo`), point local serving at it, and delete stale artifacts
   (`spam_detector_v1.pkl`, candidate artifacts) after confirming nothing
   references them. An uncalibrated legacy model behind the demo endpoint
   contradicts the docs.
5. **Add a repo-state doctor**: extend `scripts/demo_smoke.py` or add
   `make doctor` that asserts (venv Python matches a constraint file, no
   untracked plan files, served model version == newest artifact metadata,
   no unmerged docs commits). Keep it under a minute.

Exit criteria: local == origin; every doc referenced from `docs/README.md`
exists on the checked-out tree; served model matches a current metadata
sidecar.

---

## T1 — Evidence track: consented Philippine data (the critical path)

**Everything headline-worthy is blocked here.** The build already exists
(donation intake, consented-data workflow, sealed-test gates in
`evaluation.md`, consented split in `src/consented_split.py`). What is missing
is owner authorization, participants, and labels. Sequence:

1. **Owner decision pack (week 1–2, human).** Assemble one document that asks
   for exactly the decisions the docs keep deferring: approve/replace the
   provisional release criteria, approve the consent notice version and
   retention period, name data steward + two labelers + adjudicator,
   authorize (or decline) the first collection round. Nothing in T1 starts
   before this exists.
2. **Dry-run the intake loop without participants (week 2–3, agent).** Use
   `src/consented_rehearsal.py` end-to-end: enable `SMSD_DONATIONS_ENABLED`,
   submit synthetic donations, label-hint review, export, withdrawal, and
   deletion; verify the message-free logs/reports claim with the existing
   hygiene tests. Target: the operator can run a collection day from one
   page of runbook.
3. **First consented collection round (weeks 4–10, human-led).** Small and
   honest: 10–30 donors via the documented consent process; expect a few
   hundred messages, not thousands. Every submission keeps notice version +
   consent timestamp; label hints are staging only. Track coverage against
   the matrix in `IMPROVEMENT_EXECUTION.md §3` (OTP / bank-alert / delivery /
   bills / promo / personal × English / Filipino / Taglish).
4. **Two-labeler labeling + adjudication (overlaps weeks 6–12).** Use the
   donation export → review-stage CSV flow. Preserve the ambiguous-label
   state; unresolved rows never enter training or evaluation.
5. **Freeze the sealed evaluation set (week 12+, owner+steward).** Disjoint
   donors/campaigns from development; later-period final set when timestamps
   allow. Register the approved criteria *before* opening it
   (`docs/templates/consented-evaluation-plan.json` exists for this).
6. **First real evaluation, once (after freeze).** Run the consented
   evaluation path; report per-category/language metrics with Wilson
   intervals and cluster-aware uncertainty. Whatever the numbers are, they
   become the first genuine PH performance statement — or the documented
   reason the gate is unmet.

Exit criteria (T1 exit = project's core goal): ≥ 2 independent donors per
reported category×language cell, sealed test opened exactly once, criteria
met or blockers published. Anti-goal: headline numbers before this point.

**Fallback if recruitment stalls:** keep scope honestly reduced — public-corpus
diagnostics (T2) + synthetic engineering gates — and say so on the README
evidence banner rather than relaxing the criteria.

---

## T2 — Public-corpus expansion (parallel; diagnostic-only, agent-executable)

1. **Fetch and evaluate Tagalog-SMS** (CC0 per Kaggle metadata) via the built
   `make datasets DATASET=tagalog-sms` path. Publish a
   `ph-tagalog-sms-diagnostic-<date>.json` in the same message-free format.
   Document the sender-metadata handling and single-inbox caveat.
2. **Imbalance handling study on the PH inbox corpus.** 65 ham vs 1,599 spam
   makes every ham-side number fragile. Evaluate class-weighting /
   threshold-per-dataset effects on *diagnostic* splits only; no model change
   without T1's dev set.
3. **Near-duplicate audits between all public corpora and tracked synthetic
   templates** (the `clean-main…near-duplicate-audit.json` pattern) so style
   overlap between synthetic and public data stays quantified, not assumed.
4. **License/provenance watch:** keep the Hugging Face merged corpus blocked
   until every constituent source's terms are verified; record the check
   date in `data/external/README.md` even when the answer is "still blocked".

Exit criteria: two public PH corpora evaluated with published message-free
reports; no report merges public+synthetic+consented into one headline.

---

## T3 — Model capability (gated on T1's development set)

Ordered by expected value per risk:

1. **Calibration verification on real data** — the pipeline now fits sigmoid
   calibration; validate Brier/ECE on the frozen set, and only then flip the
   UI's `probability_calibrated` copy for the deployed artifact. Until then
   the "uncalibrated model score" wording stays.
2. **Transformer ensemble promotion decision.** The XLM-R spike is
   local-only and deliberately not promoted. With a real dev set: compare
   against the incumbent on identical grouped splits, using the real-holdout
   promotion gate. Expected outcome is a *decision* (promote as optional
   extra / archive with rationale) either way — do not leave it in limbo past
   one quarter after T1's dev set exists.
3. **Robustness/obfuscation suite:** extend `src/patterns.py` tests with
   systematic zero-width/leetspeak/mixed-script/masked-number variants of
   *both* classes; publish FP/FN deltas per family. Robustness work is
   legitimate on synthetic+public data as long as claims stay diagnostic.
4. **Threshold policy review:** the cv-robust rule kept 0.50 over a 0.93
   validation candidate. Revisit with real validation data; document the
   chosen operating point and its measured FP cost per legitimate category.

---

## T4 — Product and human factors (parallel; no evidence dependency)

1. **Comprehension study** per `docs/HUMAN_REVIEW.md`: 5–8 volunteers,
   fictional fixtures, approved script; success = no participant reads a low
   score as a guarantee. Currently the most user-visible open item.
2. **Manual assistive-tech review** (VoiceOver/NVDA) of the result page,
   disclosure pattern, and donation flow — the browser smoke covers
   keyboard/mouse only.
3. **Filipino copy review** by a native speaker (the `fil` dictionary ships
   but was author-written); fix register/terminology, keep API signal terms
   (`url`, `phone`, `money`, `urgency`, `brand`) consistent.
4. **Activate the feedback loop in the pilot**: enable
   `SMSD_FEEDBACK_ENABLED` during T4.1, cluster corrections via
   `src/monitor.py` + `src/active_learning.py`, and treat them strictly as
   review-priority signals (never auto-training data — already enforced).
5. **Donation flow UX check**: include the donate page in the comprehension
   study; verify the consent notice is actually read (short comprehension
   question), not just clicked.

Exit criteria: comprehension criteria met on the approved script; a11y review
findings filed and P1s fixed; no copy change ships without re-running the
affected UI tests.

---

## T5 — Operations, release, and maintenance (parallel; continuous)

1. **First attested release:** tag a version, run the release-provenance
   workflow, verify artifact hash + `/model-info` agreement, and do one
   *timed* rollback drill (the local one took minutes; record actual time in
   RETRAINING.md).
2. **Monitoring counters** (message-free only): request counts, p50/p95
   latency, status/error codes by endpoint, model version, correction counts
   — wired into `/health`-adjacent metrics or a scrape endpoint, with
   request-body logging hard-off. Required before any T1 field pilot.
3. **Coverage ratchet:** 78% → 85% floor, prioritizing `public_evaluation`,
   `donations`, `consented_split` paths; add the floor bump to each PR that
   touches them. The D6 target is reached; continue ratcheting only from
   measured results without weakening existing coverage.
4. **Dependency automation:** enable Dependabot/Renovate against the
   constraint files with a monthly window; keep the three constraint tiers
   (py3.11/3.12/3.13 + transform-*) regenerating in the same PR.
   Dependabot configuration and lockstep regeneration are done; optional
   transformer requirements remain separately pinned.
5. **Docs drift guard:** extend `scripts/check_headline_claims.py` and repo
   hygiene tests to fail on (a) accuracy claims outside allowed docs, (b)
   `docs/README.md` entries pointing at missing files, (c) served-model
   version ≠ MODEL_CARD "last reviewed" model. Done 2026-12-02; see the
   progress log.
6. **Quarterly ritual:** re-run the dated benchmark, refresh
   DATASET_INVENTORY counts, update IMPROVEMENT_EXECUTION.md, and review this
   roadmap. One PR, one afternoon.

---

## Sequencing at a glance

```
T0 hygiene ──► T1 evidence ──(dev set)──► T3 model capability
   │              │
   │              └──(frozen set)──► first real claim (once)
   ├──► T2 public corpora (parallel, diagnostic-only)
   ├──► T4 product/human factors (parallel)
   └──► T5 ops/release (parallel, continuous)
```

Hard dependency: T3.1–T3.3 wait for T1's development set. T2/T4/T5 never
block on it.

## Owner-decision register (things an agent must not decide)

| # | Decision | Blocks | Where recorded |
|---|---|---|---|
| D1 | Approve/replace provisional release criteria | T1.5, T3 | `evaluation.md` + IMPROVEMENT_EXECUTION |
| D2 | Consent notice version + retention period | T1.3 | `privacy-notice.md` |
| D3 | Authorize first collection round; name steward/labelers/adjudicator | T1.3–T1.4 | DATA_COLLECTION |
| D4 | Transformer spike: promote/archive | T3.2 | MODEL_CARD + BENCHMARKING |
| D5 | Public deployment target (if any) | T5.2 beyond local | DEPLOYMENT |
| D6 | Coverage-floor targets | T5.3 | pyproject/CI |

## Guardrails (unchanged by this roadmap)

- No real SMS in Git, logs, reports, caches, or CI.
- No headline performance claims from synthetic or single-inbox public data;
  `check_headline_claims.py` keeps enforcing this in CI.
- Corrections are investigation signals, never automatic training data.
- The Hugging Face merged corpus stays blocked until constituent licenses are
  verified.
- Prediction schema stays stable; UI stays no-build vanilla JS.
- Scores are assistive hints — never blocking/reporting/penalty inputs.

## How we will know this roadmap failed

- One year out: still only synthetic data, still "no real-world claim
  supported", and the gap was *not* an owner decision that was formally
  declined. (A declined D1–D3 with a documented reason is a legitimate
  outcome; silent drift is not.)
- Public-corpus diagnostics quietly start being cited as accuracy.
- The transformer spike remains permanently "pending a decision".
- Coverage floor, doc drift checks, and the quarterly ritual stop being
  exercised.

---

## Quarterly ritual (dated checklist)

Quarterly from 2026-11-28: **next: 2027-02-28**, then 2027-05-28,
2027-08-28, 2027-11-28. One PR, one afternoon; if a date slips, the item
moves to the following week — the ritual is never silently skipped. Actions
only, no claims: record dated, message-free outputs under `docs/benchmarks/`
(or the progress log below) in the same PR. This checklist folds the
artifact/provenance workflow into the T5.6 ritual; the benchmark /
DATASET_INVENTORY / IMPROVEMENT_EXECUTION / roadmap-review items of T5.6 keep
their already-scheduled dates (2027-01-15 → 2027-03-31, see the progress log).

- [ ] **Verify the immutable release copies** (next: 2027-02-28): compare
      `models/releases/v2.0.0/spam_detector_v1.pkl` (sha256) against the
      `artifact_sha256` recorded in
      `models/releases/v2.0.0/spam_detector_v1.metadata.json` and against the
      current canonical `models/spam_detector_v1.pkl` sidecar when it exists;
      record the comparison in the progress log.
- [ ] **Re-run the timed rollback drill** per
      [RETRAINING.md §7](RETRAINING.md#7-rollback-procedure) (next: 2027-02-28)
      and record the measured per-direction durations in a dated,
      message-free report under `docs/benchmarks/` (precedents:
      [release-drill-20261128.md](benchmarks/release-drill-20261128.md),
      [rollback-drill-v2-1-0-candidate-20261128.md](benchmarks/rollback-drill-v2-1-0-candidate-20261128.md)).
- [ ] **Re-run `gh attestation verify`** on the release artifact —
      `gh attestation verify models/releases/v2.0.0/spam_detector_v1.pkl` —
      and record the workflow/run reference (next: 2027-02-28).
- [ ] **Review D1/D3 countersign status** in
      [OWNER_DECISIONS.md](OWNER_DECISIONS.md) (next: 2027-02-28): if a
      qualified-reviewer countersign landed during the quarter, update the
      register rows; if still pending, date this review in the progress log.
- [ ] **Run `python -m scripts.pilot_status <private intake CSVs>`** against
      the private intake CSVs (next: 2027-02-28) and compare the reported
      coverage gaps with the ratified minimums in
      [templates/consented-evaluation-plan.json](templates/consented-evaluation-plan.json);
      keep the counts in the progress log — the CSVs themselves stay private.
- [ ] **Re-run `make pilot-preflight`** (synthetic fixtures only) and confirm
      the preflight output stays message-free (next: 2027-02-28).

## Progress log

### 2026-11-28 — Transfer-gap experiment: adding real training data closes the gap

- Candidate trained on the canonical recipe + 2,738 Tagalog-SMS rows (group-isolated;
  1 cross-source label conflict excluded - a bare 'Ok' text labeled spam in the corpus,
  ham in the UCI base; base label kept).
- On the identical 372 held-out Tagalog rows (out-of-sample for both): incumbent
  precision 0.546 / recall 0.696 / FPR 0.219 -> candidate precision 0.890 / recall 0.951
  / FPR 0.044. Critical-category FPs: notifs 43 -> 7, otp 11 -> 4, gov 5 -> 1.
- Record (aggregates only): docs/benchmarks/tagalog-transfer-experiment-20261128.json.
  Honest caveats in the record: directional evidence on 372 rows; same-domain training;
  matched 0.50 threshold; no real-world accuracy claim. The experiment is diagnostic -
  the attested v2.0.0 release artifact is unchanged (still trained without real data).

### 2026-11-28 — T2.1 executed: Tagalog-SMS fetched, normalized, and diagnosed

- Kaggle credentials installed by the owner (token file outside the repo; never committed).
- `make datasets DATASET=tagalog-sms`: 3,455 raw rows → 2,739 normalized (715 duplicates excluded;
  0 blank/redacted). The archive ships one .xlsx workbook — the downloader now converts a
  one-xlsx archive via a new `datasets` extra (openpyxl) with a focused conversion test.
- Diagnostic (message-free, committed): `docs/benchmarks/tagalog-sms_spam_detector_v1-2026-11-28.json`.
  At threshold 0.50: precision 0.348, recall 0.559 — **the transfer gap to real Tagalog traffic is
  now empirically established**: 669 of 1,439 notifications false-flagged, 91 of 504 OTPs flagged,
  257 of 585 scam texts missed. ROC-AUC 0.635; Brier 0.346 / ECE 0.307 (badly miscalibrated here).
- T2 exit criterion met: two public PH corpora now have published message-free diagnostic reports
  (PH-inbox 2026-11-06; Tagalog-SMS 2026-11-28). License CC0 verified via the Kaggle API.
- New bwandowando corpus identified: license verified CC BY-NC-SA 4.0 (non-commercial OK for this
  project's diagnostic; corpus stays local-only). Fetch deferred until the owner requests it.
- Consequence for T3: model work now has a real-corpus evidence base — the UCI+synthetic pipeline
  does not transfer as-is; any model improvement must train/validate on real Philippine data.

### 2026-11-27 — T0 executed

- **T0.1 done.** Local `main` fast-forwarded to `origin/main` at `acec960`
  (which now includes PRs up to #42 — newer than the snapshot this roadmap was
  drafted against: ops-metrics module, Nov-17/21 benchmark reports,
  `PH_FIELD_EVALUATION_READINESS.md`, `OPERATIONAL_AND_ACCESSIBILITY_REVIEW.md`).
  venv synced against `constraints/py3.13.txt`; suite green (549 passed,
  coverage 81.6%).
- **T0.2 closed without action.** The 2026-11-08 docs commit
  (`codex/reviewer-map-sms-2026-11-08`) is already contained in `origin/main`.
- **T0.3 done.** `docs/superpowers/` moved to `docs/history/` with a status
  README mapping each plan to the PRs that implemented it.
- **T0.4 done with a correction to this roadmap's assumption.** On the current
  tree `spam_detector_v1` is the *canonical `make train` output name*, not a
  legacy path — so nothing was renamed. Instead: stale local artifacts deleted
  (`spam_detector_v1.pkl`, 2026-10-20 candidate set), `make demo` rebuilt and
  smoke-passed (`synthetic-demo`, validation-tuned threshold), and local
  serving pointed at `models/demo_synthetic.pkl`. `sms_spam_model.*` and
  `spam_detector_v2_1.*` kept (referenced by ARCHITECTURE/DEPLOYMENT docs).
  DATASET_INVENTORY's stale "running local API reports spam_detector_v1"
  observation updated with a dated correction.
- **T0.5 done.** `scripts/doctor.py` + `make doctor`: constraint/venv pairing,
  git ff/unpushed state, plan-archive sentinel, referenced-artifact existence
  (WARN + regeneration hint for not-yet-trained outputs), served-model vs
  metadata sidecars, docs-index completeness.
- **T1.1 partially pre-empted upstream.** `PH_FIELD_EVALUATION_READINESS.md`
  already defines the D1–D3 decision content. Added
  `docs/OWNER_DECISIONS.md` as the D1–D6 *register* pointing at authoritative
  docs rather than duplicating them. This is a dated pre-decision note;
  the 2026-11-28 decision entries below and [OWNER_DECISIONS.md](OWNER_DECISIONS.md)
  supersede its "all remain undecided" wording. D1/D3 countersign and the
  evidence gates remain the T1 blockers.
- **T5.2 largely satisfied upstream** for single-process telemetry
  (`api/ops_metrics.py`, token-gated); gateway/shared aggregation remains open.
- **T5.4 done.** `.github/dependabot.yml` (github-actions/pip/npm, monthly).
- **T5.5 partially done.** Docs-index rows added for ROADMAP/OWNER_DECISIONS/
  history; index-completeness check lives in `make doctor` (CI addition still
  open).
- 2026-11-28: Editorial polish pass executed on the untracked plan's successor prompt
  (docs/UI_UX_DESIGN_PLAN.md follow-up): tokens.css extracted and shared with the
  donation page (donate-v6), short meter labels, marker settle via transform,
  result reveal, WCAG token-pair audit test (16 pairs x 2 dials), 200%/400% zoom
  smoke checks, aria-current on tabs. Shell smsd-shell-v27 / ui22-editorial-polish.
  Word-budget copy trimming remains deferred to the comprehension re-review round.
- Queued next: T2.1 Tagalog-SMS fetch+eval (attempted 2026-11-28 — done as far
  as the workspace can go, blocked on Kaggle credentials from the operator;
  see the 2026-11-28 completion entry below), T4.1 comprehension study +
  qualified-reviewer countersign + pilot kits (pending on humans), T5.3
  coverage ratchet and T5.6 quarterly ritual scheduling (done — see the
  2026-11-28 completion entry below: floor at 80 with the 85% checkpoint
  dated 2027-03-31, Q1-2027 ritual dates scheduled).

### 2026-11-28 — Roadmap-completion plan executed (PR #45)

- Plan executed 2026-11-28 in PR #45: D1–D6 ratified and recorded
  (OWNER_DECISIONS.md register + pre-filled consented-evaluation-plan
  template); Tagalog-SMS download attempt honestly recorded as blocked on
  Kaggle credentials (0 rows fetched); three human-task kits drafted
  (comprehension-session script, labeling worksheet, pilot-recruitment
  draft); coverage floor raised 78 → 80; release `v2.0.0` published with
  provenance attestation (workflow run 46125116202) and the timed rollback
  drill recorded at 6.279 s total (`docs/benchmarks/release-drill-20261128.md`);
  headline-claims sweep exit 0; consented rehearsal re-verified PASS
  (`make rehearse-consented`, spec exit criterion G5: consent gates, blind
  two-reviewer review-stage export, withdrawal blocking, message-free
  reports). **Still pending on humans: the qualified-reviewer countersign on
  D1/D3 and the owner review of the pilot-recruitment kit.**

### 2026-11-28 — Q1-2027 quarterly ritual scheduled (T5.6)

- Checklist with target dates (one PR, one afternoon; if a target slips, the
  item moves to the following week — the ritual is never silently skipped):
  - **2027-01-15:** re-run the dated benchmark (`python -m src.benchmark` per
    `docs/BENCHMARKING.md`; dated message-free report under `docs/benchmarks/`).
  - **2027-02-01:** refresh `docs/DATASET_INVENTORY.md` row counts and
    per-source status, including anything fetched or blocked since 2026-11-28.
  - **2027-02-15:** update `docs/IMPROVEMENT_EXECUTION.md` with everything
    that landed during the quarter.
  - **2027-03-31:** review this roadmap (evidence-state changes, the
    owner-decision register, sequencing; this is also the D6 checkpoint for
    the 85% coverage-floor target).

### 2026-11-29 — Roadmap continuation: privacy, audit tooling and pilot review

- T2.3: aggregate-only cross-corpus overlap command in `src/corpus_audit.py`
  with bounded comparison work, source fingerprints and synthetic regression
  tests. Approved local snapshots still need a real execution; no new
  cross-corpus measurements are claimed.
- T2.2: fixed-threshold class-prior sensitivity calculated from the existing
  public aggregate report, [public-prior-shift-diagnostic-20261129.md](benchmarks/public-prior-shift-diagnostic-20261129.md).
  Separate class-weighted training study requires approved development inputs.
- T4/T5: donation loopback Host and browser Origin validation, PII correction
  focus and ARIA relationships, and expanded browser checks. The bilingual
  facilitator draft avoids coaching before the recorded comprehension probes.
  Human review, native-speaker review and the signed pilot prerequisites remain
  outstanding.
- T5: doctor supports operator metrics authentication with bounded JSON,
  redirect refusal and HTTPS/loopback transport; distinguishes denied metrics
  requests from connection failure. The prior pilot status hardening and docs
  index link regression checks remain in PR #60.
- No consented collection, sealed-test interaction, model release, or public
  deployment occurred. D5 remains local-only; coverage target remains 85%.

- T3: paired synthetic formatting robustness diagnostic with fixed artifact
  threshold, aggregate error transitions and regression tests. CI exercises it
  using the synthetic smoke model; field robustness remains unmeasured.

### 2026-11-29 — Consent boundary, storage availability and leakage regression follow-up

- Tighten explicit JSON consent types, refuse duplicate-key/nonfinite JSON,
  ambiguous local authorities and duplicate operator token headers; preserve
  local-only donation policy and the existing withdrawal non-enumeration rule.
- Offload blocking SQLite operations while retaining admission through
  completion. Add failure/recovery and concurrent liveness regressions.
- Expand overlap diagnostics with within-corpus label conflicts and distinct
  row participation; keep both historical similarity cutoffs at 0.90.
- Exercise individual malformed preregistration fields, blocked CLI reporting,
  missing split inputs and dependency discovery. No release gates changed.


- Reject malformed classifier probability matrices before generating a verdict;
  maintain the stored threshold. Correct calibration calculation for one-shot
  score iterables. Exercise real synthetic training/evaluation CLI output,
  plots and artifact verification; test malformed Redis reply recovery.
- Add the native assistive-technology evidence worksheet. It remains unfilled
  until actual qualified review; no accessibility acceptance is asserted.

### 2026-11-29 — Coverage ratchet reaches the D6 target

On commit `720496bf90f4bb0cb0c24cfd4c6caa2b096bae0f`, CI run
[46170305718](https://github.com/KhangTran69/sms-spam-detector/actions/runs/46170305718)
reported identical results on Python 3.11, 3.12 and 3.13: 825 passed,
4 skipped, 87.03% coverage. The UCI diagnostic quality gate passed at
F1 0.9425. Raise the enforced per-PR coverage floor from 82% to the ratified
85% in pyproject and its hygiene regression together. This is an engineering
coverage milestone only, not a field accuracy or model acceptance result.
Retain the unchanged OTP, bank-alert, delivery and calibration release gates.

### Donation reliability and optional spreadsheet coverage

Persist opaque retry keys transactionally with the original donation; preserve consent and expiration on replay, refuse conflicting or withdrawn keys, and test concurrent calls. Retain local-only controls and message-free logging. The browser only retries at the user's explicit request while its unchanged pending form remains in memory.

### Development-only model-quality and deployment review

Add a fingerprint-bound, group-isolated class-weight and formatting experiment that refuses known frozen inputs and cross-fold duplicates. Exercise it with fictional data; approved Philippine development snapshots and qualified independent review remain necessary. Add an offline gateway configuration reviewer with value-free findings, which cannot grant deployment authorization. Keep all production feature semantics, existing acceptance gates and historical evidence unchanged.

### Independent review and coverage readiness

Require actual separate review outcomes and independent disagreement resolution. Reject default-derived agreement and prevent duplicate or incomplete message checks from reporting minimums-met status. Keep native-language and qualified-reviewer approval outstanding.

### Local retention and recovery follow-up

Separate committed erasure from optional compaction, publish private exports exclusively, reject shared database files, and add explicit existing-store retention maintenance plus a disposable stale-backup withdrawal reconciliation rehearsal. No actual operator backup or participant store is accessed.

### Consented intake integrity follow-up

Bound private CSV/JSON reads, reject ambiguous headers and duplicate sidecar keys, constrain import destinations, enforce ratified-notice retention and chronology, and refuse category-hidden template leakage or campaign aliases. Preserve explicit worksheet chronology for later independently sealed evaluation.

### Development experiment and Redis configuration follow-up

Union declared campaign groups with template families before development cross-validation; enforce complete disjoint membership and report paired class-specific error transitions. Reject Redis URL options that can override bounded connection settings or TLS verification, consistently in runtime and offline preflight. No deployed model or real-data acceptance criteria changed.

### Current export reconciliation and strict chronological holdout

Add a bounded, read-only private review-export reconciliation command that checks complete encoded rows against current active, unexpired storage and optional research consent. Exercise withdrawal invalidation in the disposable end-to-end rehearsal. Refuse chronological campaign partitions whose actual row timestamps overlap. These checks do not establish human consent or authorize release.

### Pilot coverage and direct-loopback boundary

Use bounded strict intake parsing for pooled coverage, require legitimate-class support for critical categories without changing ratified minimums, block missing identifiers, and publish reports exclusively. Keep review reconciliation in the installed library, with its CLI wrapper in scripts. Refuse recognizable forwarding metadata on the local-only donation route and retain external isolation requirements.

### Guard current donation consumption

Bind ratified-notice worksheet import to the current authoritative store and original export under a short transaction reservation, publish the validated CSV exclusively, and explicitly verify private SQLite journaling/deletion settings. Preserve historical register-only compatibility and document residual revocation and backup obligations.

### Reservation contention and supported test transport

Exercise competing SQLite writers and release of reservations after failed publication. Add the supported current Starlette TestClient transport to dev dependencies and constrained security auditing, retaining old-client compatibility without adding it to production runtime requirements.

### Consistent evaluator coverage and source isolation

Align actual sealed-evaluation preflight with the existing pilot coverage interpretation, computing top-three spam support and critical legitimate-category support separately. Reject unregistered additional training sources, campaign case aliases and category-hidden cross-split template overlap. No real evaluation executed.

### 2026-11-30 — Program calendar proposed; gate G0 closed

- Proposed 18-month calendar in [PROGRAM_18M.md](PROGRAM_18M.md) (draft,
  unapproved): dates for the seven owner phases, gates G0-G7 with the evidence
  that closes each, volume arithmetic behind the ratified coverage minimums,
  slip and re-cut rules, a human action register (O1-O15), and an evidence
  ladder. It authorizes nothing; see section 3 and the approval block.
- G0 closed on 2026-11-30: local `main` reconciled to `origin/main` at
  `d35df66`. All nine diverged local commits were compared by content and are
  already upstream (one redundant, the rest superseded, two by stricter
  versions); a safety branch `backup/local-main-20261130` was kept at the old
  tip. Dated corrections applied to the ROADMAP section 0 snapshot, the
  dataset inventory, the readiness go/no-go, and the improvement record.
  Full record: [benchmarks/repository-parity-20261130.md](benchmarks/repository-parity-20261130.md).
- Baseline on the reconciled tree (re-run locally, not a CI claim): 1042
  passed, 1 warning, 51.8 s; coverage 88.05% against the enforced 85% floor;
  pip-audit 2.10.1 clean on constraints/py3.11.txt, py3.12.txt and py3.13.txt
  (all three tiers at opentelemetry-api==1.45.2).
- v2.1.0 regression disposition filed:
  [benchmarks/v2-1-0-known-regressions-20261130.md](benchmarks/v2-1-0-known-regressions-20261130.md).
  B1-B4 block promotion of that candidate; closing evidence is defined for
  each; no gate was relaxed and no artifact was promoted.
- Notice-bound rehearsals re-verified on the reconciled tree: `make
  rehearse-consented` passed end-to-end (blinding, adjudication, withdrawal
  blocking, chronological group holdout split, development-only model
  training); `make pilot-preflight` passed with a message-free report (16 log
  records captured, no text or PII patterns). Both use synthetic fixtures
  only.
- Still open and human-owned: D1/D3 countersign (O1/O3), recruitment-kit
  review (O2), and the pilot role appointments (O4-O6). No participant was
  contacted and no real message was collected.

### 2026-11-30 — Synthetic regression and recovery rehearsal

- Added a digest-bound B1 check for the recorded 0.50 comparison on the 24
  synthetic bank phishing fixtures. A disposable model trained on the tracked
  supplements matched the recorded incumbent on these rows. The archived
  v2.1.0 candidate still needs its own run.
- Added aggregate language-by-label campaign support, critical legitimate
  category campaign counts, and a mixed-label campaign count to pilot status.
  The eligible linked fixture produced aggregates and a later withdrawal
  stopped publication from the stale intake. The measurement definitions
  proposal still requires owner and reviewer decisions.
- Rehearsed the v4 notice, withdrawal reconciliation, isolated restoration,
  a 90-day fixture expiry, and restore refusal after removal of the stale
  fixture backup. The two-record drill took about 1.5 ms for backup and 2.3 ms
  for restore on this checkout. G2 still requires the custodian's actual
  backup schedule and recovery and deletion evidence.
- Fixed the Make entry points for donation export and pilot preflight in a
  requirements-only checkout. The export, pilot preflight, and fictional
  study rehearsal ran successfully on Python 3.12.

### 2026-12-02 — T5.2 and T3.3 continuation

- T5.2: `GET /metrics` now exposes process-local route-group request counts,
  response status classes, and the served model version alongside the existing
  request/latency/drift series. Labels are bounded and escaped; no path,
  message, or client identity is exposed.
- T3.3: the paired synthetic robustness audit now covers zero-width,
  leetspeak, mixed-script, and masked-number families in addition to the
  existing formatting variants. Output remains a synthetic formatting
  diagnostic only; no field robustness or accuracy is claimed.
- No consented data, model release, public deployment, or owner decision
  changed in this session.

### 2026-12-02 — Cross-corpus overlap audit executed (T2.3)

- T2.3 executed on the verified UCI import, the PH inbox snapshot, the
  Tagalog-SMS snapshot, and the tracked synthetic fixtures:
  [cross-corpus-overlap-20261202.json](benchmarks/cross-corpus-overlap-20261202.json)
  with a message-free summary
  ([cross-corpus-overlap-20261202.md](benchmarks/cross-corpus-overlap-20261202.md)).
  Synthetic–public overlap is zero at the 0.90 thresholds (exact, normalized,
  and near-duplicate). The two public PH corpora share 76 exact messages and
  64 near-duplicate candidates (single-inbox publisher lineage); the
  uci–tagalog pair carries the recorded cross-source label conflict.
  Diagnostic only; no development split, model, or release change.
- B1: the archived v2.1.0 candidate's own run is now recorded (2026-12-02):
  13 of 24 synthetic bank_phishing false negatives at 0.50 — the recorded
  54.2% regression reproduces; hard-negative OTP 0/5, government 3/6
  (synthetic challenge only). Addendum in
  [v2-1-0-known-regressions-20261130.md](benchmarks/v2-1-0-known-regressions-20261130.md).
  No promotion, no gate change.
- T5.2 completion: accepted anonymous correction reports are counted
  process-locally and exposed as `smsd_feedback_reports_total` on `GET
  /metrics` and `feedback_reports_total` in `/metrics/operations`,
  incremented only after a report is persisted; refusals (disabled, stale
  model version, queue full) do not count. No content, path, or client
  identity is exposed; shared gateway aggregation remains open.

### 2026-12-02 — 18-month Month 1 security and dependency hygiene

- Refreshed the Python 3.11, 3.12, and 3.13 constraint tiers together from
  unchanged project metadata. Fresh-environment runs on CPython 3.11.15,
  3.12.13, and 3.13.12 each passed 1227 tests with 2 expected skips and
  89.25% coverage; Ruff, formatting, mypy, and pip-audit also passed on every
  tier. This is dependency/runtime compatibility evidence only, not a model
  evaluation.
- Extended the container hygiene regression to require `--no-proxy-headers`
  as well as `--no-access-log`, keeping client forwarding metadata and client
  IPs out of the supported container path. No application behavior, model,
  dataset, API contract, evidence claim, collection, release, or deployment
  state changed.

### 2026-12-02 — T5.5 docs drift guard completed

- The public-doc claim guard now scans Markdown prose and list items as well
  as headings and meta/H2 copy, while allowing only an overlapping disclaimer
  or a nearby provenance cue; it never echoes matched text. Markdown fences,
  tables, HTML comments, and HTML script/style text are ignored.
- Documentation reachability is transitive from `docs/README.md` and
  CI-enforced; the two G0 reports, two Tagalog reports, and two human-task
  templates are now index rows. `docs/superpowers/**` stays exempt as
  committed provenance. Broken index links are hard failures.
- `docs/MODEL_CARD.md` records the reviewed model, feature version and
  artifact schema; pytest and `make check-model-card` compare them with the
  code, and `make doctor` WARNs when the optional local service serves a
  different model.
- Verification: full suite 1140 passed (coverage 88.22%); the three guards
  report 24 scanned files, 48 reachable pages, and a consistent model card;
  ruff, format, and mypy are clean. No evidence, model, API, or owner
  decision changed.

### 2026-12-02 — B1 continuous synthetic regression guard

- Added a CI regression that trains the current pipeline on the five tracked
  synthetic supplements only and runs the digest-pinned B1 checker on the 24
  synthetic `bank_phishing` fixtures. It requires 0 false negatives, matching
  the recorded incumbent, and fails on changed fixture, threshold, model hash,
  or support. This is the executable regression guard for the program's Month
  1 regression-disposition item.
- The archived v2.1.0 candidate remains blocked by its recorded 13/24 B1
  regression; this guard does not fix, accept, or promote it. OTP and
  government-notice challenge results remain separate diagnostics. No real
  data, model, threshold, gate, release, deployment, or evidence claim changed.
### 2026-12-02 — Lockstep constraint automation (T5.4)

- Added `make constraints`, `make check-constraints`, and `make
  upgrade-constraints`. They regenerate Python 3.11/3.12/3.13 from unchanged
  `pyproject.toml` with the same dev/Redis extras and Linux target, check for
  stale tiers without writing, or opt into allowed upgrades. The tests stub
  process execution and verify all tiers, output paths, environment isolation,
  and CLI failure modes.
- Documented that dependency PRs must update all three tiers together. This is
  maintenance automation only: no pins, runtime requirements, application
  behavior, model, dataset, evidence claim, release, or deployment changed.

### 2026-12-02 — Month 1 dated-state refresh

- Added a no-new-measurements state note to section 0 and a matching pointer in
  `PH_FIELD_EVALUATION_READINESS.md`. The 2026-11-27 and 2026-11-30 snapshots
  remain intact; the note directs readers to the data inventory, owner decision
  register, enforced coverage configuration, and later execution records. D1
  is recorded as decided with qualified-reviewer countersign pending, and the
  D6 target is no longer described as undecided. The execution record now
  carries the same dated pointer without changing its historical baseline.
- Marked dependency automation and the original coverage-ratchet target as
  completed while retaining their ongoing maintenance obligations. No data,
  model, gate, evidence claim, collection, owner decision, release, or
  deployment changed.

### 2026-12-02 — Ingestion failure-contract coverage and D6 ratchet

- Added observable failure-contract coverage for public/consented import,
  shared dataset-schema parsing, message-free error analysis, CLI entry points,
  private temporary-file cleanup, and concurrent/destination-write failures.
  `src/error_analysis.py` is now 98% covered; the other three measured modules
  are 100% (`import_public_dataset`, `import_consented`, `dataset_schema`).
- Full isolated suite passed 1276 tests with 4 expected skips and 90.32%
  coverage on the supported Python 3.13 local environment; Ruff, formatting,
  and mypy also passed. The enforced per-PR coverage floor rises from 85% to
  90% in `pyproject.toml` and its hygiene regression. This is an engineering
  ratchet only, not a model or field-accuracy claim.

### 2026-12-02 — Dataset acquisition, CLI, and private-storage coverage

- Strengthened the safety-focused contract tests for dataset acquisition and
  private publication without contacting any network service or using real
  SMS content. Coverage is now `public_datasets` 99%, `consented_split` 94%,
  `api.cli` 98%, `privacy.quarantine` 100%, and `privacy.storage` 96%.
- Exercised credentials removal on cross-origin redirects, archive traversal
  and size rejection, private-write rollback, invalid/latin-1 CSV handling,
  publisher/download failures, safe CLI startup failure paths, quarantine
  isolation, private-directory permission refusal, and exclusive publication.
- Full isolated suite passed 1313 tests with 4 expected skips and 91.17%
  coverage, so the per-PR floor rises from 90% to 91%. This engineering
  maintenance does not change production behavior, datasets, model artifacts,
  API contracts, or any evidence, collection, release, or deployment claim.

### 2026-12-02 — HTTP boundary, feedback, and training-contract coverage

- Added focused contract tests to the existing API, feedback, feature, model,
  and monitor-baseline suites. `api.request_boundary`, `src.feedback`, and
  `src.features` reached 100%; `src.train` reached 99%. The tests cover
  ambiguous HTTP authorities/origins, operator-token boundaries, malformed
  feedback queues and privacy failures, pipeline-signature edge cases,
  training mode/provenance preconditions, holdout reporting, baseline export
  failures, and CLI supplement handling.
- Full isolated suite passed 1395 tests with 4 expected skips and 92.11%
  coverage, so the per-PR floor rises from 91% to 92%. This is an engineering
  ratchet only: no production source, model artifact, dataset, API contract,
  threshold, evidence claim, collection, release, or deployment changed.


### 2026-12-02 — API contract stability guard

Enforces the "prediction schema stays stable" guardrail: a stdlib-only
`scripts/check_api_contract.py` fails when any of the 13 declared HTTP
error codes is dropped, when any expected public route is missing from the
OpenAPI span, or when any `/v1/` UI path is unserved; `tests/test_api_contract.py`
pins the live success envelopes, key sets, error envelope, and stable error
messages. Wired into `make check-api-contract` and the quality CI matrix.
No evidence, model, API, or owner decision changed.
### 2026-12-02 — Private recovery and synthetic-rehearsal contracts

- Added failure-contract coverage for the synthetic backup, isolated restore,
  withdrawal-aware reconciliation, and synthetic rehearsal paths. New tests
  cover schema/journal/retention preconditions, malformed recovery registers,
  row/work budgets, expired or contradictory evidence, restore discrepancy
  handling, staging cleanup, unblinded/mismatched reviewer sheets, and
  failed-stage reporting.
- Removed two hard-coded checkout paths from the test suite so isolated
  worktrees cannot import modules from a different checkout. This is a
  test-only isolation fix, not a production path change.
- Full isolated suite passed 1630 tests with 66 skips and 93.83% coverage.
  The enforced 92% floor is unchanged because this slice adds targeted
  recovery/rehearsal contracts rather than a measured floor-ratchet decision.
  These are synthetic engineering checks only: no real backup drill, consent
  evidence, countersign, collection, field evaluation, model promotion,
  release, or deployment is established.


### 2026-12-02 — Input-integrity contract coverage

- Extended synthetic tests for artifact sidecar/read/hash failures, corpus
  role/provenance/schema/budget refusal, and exact PII boundaries/coalescing.
  `artifact_integrity` and `corpus_audit` reached 99%; `privacy.scrub` reached
  100%.
- Full isolated suite passed 1643 tests with 66 skips and 93.93% coverage.
  The 92% floor is unchanged. No production source, dataset, model, API, API
  threshold, dependency, evidence claim, or operational decision changed.

### 2026-12-02 — Evaluation-gate contract coverage (T5.3)

- Added focused synthetic contracts for evaluation-plan validation, private
  report and sealed-attempt refusal, split/provenance/coverage diagnostics,
  model-load/uncertainty failures, and CLI output. `public_evaluation` reached
  99% coverage without production changes.
- Full isolated suite passed 1654 tests with 66 skips and 94.93% coverage.
  The enforced 92% floor is unchanged. No real evaluation, participant data,
  sealed-test opening, model promotion, release, deployment, or
  field-performance claim is established.

### 2026-12-03 — Program gate readiness tooling

- Added a checked G0-G7 evidence index ([program-status.json](program-status.json))
  and `scripts/check_program_status.py`. A `met` gate must cite dated, existing
  `docs/` evidence; the checker also refuses a manifest/doc status mismatch.
  Wired into `make check-program-status` and the Python quality CI legs.
- Added the unsigned G1b decision record
  ([templates/g1b-decisions.json](templates/g1b-decisions.json)) and
  `scripts/check_g1b_decisions.py`. `make g1b-status` reports the nine pending
  fields and exits 0; `make check-g1b` refuses until the owner and reviewer
  decide and apply them. No value was accepted by this work.
- Extended the disposable recovery rehearsal to two backup cycles and a
  message-free report:
  [benchmarks/backup-recovery-drill-20261203.md](benchmarks/backup-recovery-drill-20261203.md).
  The stale pre-withdrawal snapshot was reconciled before export; the
  post-withdrawal snapshot had one active row; both fixture backups were
  removed and restore refused the removed snapshot.
- No gate status, owner decision, model, dataset, API contract, release, or
  deployment changed. (docs: record the program gate readiness slice)

### 2026-12-04 — Fail-closed release evidence (T5.3)

The historical internal-F1 and performance-budget checks are hardened against
non-finite and malformed measurements. Tests cover numeric bounds, confusion
count consistency, threshold mismatch, invalid calibration and malformed JSON.
The established numerical gates and frozen model remain unchanged; no field
or deployment gate is closed by these checks.

The program-status guard also rejects malformed or duplicate manifest fields,
noncanonical or inconsistent evidence dates, and completion of a later field
gate without its prerequisite gates. Production model administration refuses
a reused monitoring credential; the offline preflight reports that configuration
error. Neither change closes any human-controlled gate.
