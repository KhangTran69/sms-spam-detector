# 18-month program plan (2026-12 to 2028-05)

**Status: PROPOSED draft v0.1, 2026-11-30. Not approved. Not a commitment and
not evidence.** It authorizes no collection, no evaluation, no release and no
deployment. The owner approves it by signing section 10; until then it is a
scheduling proposal that may be edited or dropped without notice.

Authority order. If this document disagrees with any of these, they win and
this document is wrong:

1. [`OWNER_DECISIONS.md`](OWNER_DECISIONS.md) - D1-D6 status and scope.
2. [`PH_FIELD_EVALUATION_READINESS.md`](PH_FIELD_EVALUATION_READINESS.md) -
   go/no-go procedure, acceptance gates, custody, one-shot rules.
3. [`DATA_COLLECTION.md`](DATA_COLLECTION.md), [`HUMAN_REVIEW.md`](HUMAN_REVIEW.md),
   [`PRIVACY.md`](PRIVACY.md) - consent, labeling, deletion, session limits.
4. [`evaluation.md`](evaluation.md) - evaluation methods.
5. [`ROADMAP.md`](ROADMAP.md) - T0-T5 tracks, owner-decision register, progress
   log. This plan dates that work; it does not replace it.
6. [`templates/consented-evaluation-plan.json`](templates/consented-evaluation-plan.json) -
   the registered evaluation plan.

## 1. Why this document exists

`ROADMAP.md` plans by track (T0-T5) over roughly four quarters and remains the
authority for *what* the work is. The critical path is no longer engineering:
it is a countersignature, a recruited reviewer, labelled donations, a named
custodian, and one sealed evaluation that may be run exactly once.

Track plans have no slip rule for human gates. An 18-month horizon without
dates is how a project finds out in month 15 that the collection round never
started. This document adds only what the track plans deliberately leave out:
dates, the evidence that closes each gate, the volume arithmetic hidden inside
"collect data", and the rule for what happens when a gate is missed. The phase
titles below are the owner's, dated 2026-11-30; everything else is added here
for traceability.

## 2. Starting state (dated snapshot, no new measurement)

Copied from committed, message-free records as of 2026-11-30. Nothing was
re-run to produce this plan.

| Item | Dated state | Source | Not claimed |
|---|---|---|---|
| Engineering baseline | 825 passed, 4 skipped, 87.03% coverage on Python 3.11/3.12/3.13 (commit `720496b`, CI run 46170305718); UCI diagnostic gate F1 0.9425 | `ROADMAP.md` progress log, 2026-11-29 | Not model or field quality |
| Coverage floor | 85% per PR (D6 target met ahead of its 2027-03-31 checkpoint) | `pyproject.toml` | - |
| Governance | D1-D6 all decided 2026-11-28 | `OWNER_DECISIONS.md` | - |
| Open signatures | D1 and D3 await a qualified-reviewer countersign; the pilot-recruitment kit awaits owner review | `OWNER_DECISIONS.md`, `ROADMAP.md` | A decision without countersign is not an authorization |
| Released artifact | `v2.0.0` attested release is the incumbent, threshold 0.50; timed rollback 2.444 s (5.311 s total drill) | [`benchmarks/release-drill-20261128.md`](benchmarks/release-drill-20261128.md) | - |
| Candidate | v2.1.0 candidate: preregistered real-data gates **NOT met**. OTP false-positive rate 7.0% (4/57; Wilson upper 16.7%); bank_alert and delivery `insufficient_evidence` (zero real rows); synthetic bank_phishing false-negative rate 54.2% vs 0% incumbent; PH-inbox spam recall 57.1% | [`benchmarks/v2-1-0-gates-not-met-20261128.md`](benchmarks/v2-1-0-gates-not-met-20261128.md) | No release, no version bump, no promotion |
| Calibration wording | "Uncalibrated model score" stays: candidate held-out ECE 0.031 but smallest populated bin n = 3 (rule requires 30); incumbent post-hoc isotonic ECE 0.082 against a 0.05 bar | [`benchmarks/v2-1-0-calibration-experiment-20261128.md`](benchmarks/v2-1-0-calibration-experiment-20261128.md) | The displayed score is not a fraud probability |
| Real Philippine corpora | Two public corpora with published message-free diagnostics (PH inbox 2026-11-06; Tagalog-SMS 2026-11-28). Both single-inbox and non-representative | [`DATASET_INVENTORY.md`](DATASET_INVENTORY.md), `ROADMAP.md` | No Philippine field performance estimate |
| Consented messages | Zero collected. Intake, consent gates, blinding and withdrawal are implemented and operator-gated | `ROADMAP.md` section 0 | No corpus exists |
| Third corpus | bwandowando STOP: sender identifiers, hashes and timestamps beyond SMS text. Local-only, never normalized | [`benchmarks/bwandowando-stop-report-20261128.md`](benchmarks/bwandowando-stop-report-20261128.md) | Not usable data |
| Quarterly ritual | Dated checklist; first series 2027-01-15 to 2027-03-31, boundaries from 2027-02-28 | `ROADMAP.md` section Quarterly ritual | - |

**Two findings recorded while drafting (2026-11-30).**

1. *Plan-template completeness.* D1's signed text covers interval widths,
   coverage minimums and the 12 campaign groups, but the machine-readable
   template still carries empty numerical fields: `minimum_valid_cluster_fraction`,
   the three `minimum_cluster_lower_bound` values, the two
   `maximum_cluster_upper_bound` values, both `subgroup_error_gates` entries,
   the `annotation_quality_gates.*` numbers, and the rationale strings. As read
   in `src/public_evaluation.py` (about lines 596-740) on this date, such a
   plan is rejected at preflight with
   `evaluation_plan_valid_replicate_fraction_invalid`,
   `evaluation_plan_performance_bounds_invalid`,
   `evaluation_plan_annotation_gates_invalid` and
   `evaluation_plan_subgroup_gates_invalid`. Completing D1 is an owner plus
   reviewer decision. It is **not** a reason to relax the evaluator, and the
   checks stay strict. Tracked as gate **G1b**.
2. *Checkout divergence.* The checkout this plan was drafted alongside held a
   `main` that was 9 commits diverged and 196 commits behind `origin/main`
   (`d35df66`, PR #62), with dated docs that predate the governance decisions
   above. Nothing was concluded from that tree. Reconciliation is gate **G0**.

## 3. What this plan does not do

- It does not authorize anything. D1-D6 keep their own scope; this plan adds no
  collection beyond D3's single round, no deployment beyond D5's local-only
  posture, and no claim of any kind.
- It does not promise that the dates will be met. They are the dates the
  evidence is *due*; section 6 says what happens when it is not.
- It does not choose the model. Model decisions come from
  development/validation experiments under `IMPROVEMENT_EXECUTION.md` section 4,
  never from a calendar.
- It does not reopen D4. The transformer spike stays archived until a
  consented development set exists.

## 4. Program gates

A gate closes on evidence, not on elapsed time. "Target" is when the evidence
should exist; a missed target triggers section 6 rather than an extension by
silence.

| Gate | Evidence that closes it | Signer | Target |
|---|---|---|---|
| **G0 - Repository parity** | A clean `origin/main` checkout reproduces the CI baseline (**1099 passed, 1 skipped**, floor 85) on 3.11/3.12/3.13; no unpublished local commits; work artifacts resolved; dated corrections in the state docs instead of contradictions | Agent + owner | 2026-12-11 |
| **G1 - Consent authorization** | Qualified privacy/legal reviewer countersigns D1 and D3; signatures recorded in `OWNER_DECISIONS.md` with dates | Reviewer | 2027-01-31 |
| **G1b - Gate completion** | D1 addendum sets every empty numerical field in the plan template (replicate fraction, cluster bounds, subgroup codes and bounds, annotation pairs/agreement/kappa) or declines it with a written reason; countersigned | Owner + reviewer | 2027-01-31 |
| **G2 - Pilot readiness** | Recruitment kit approved; independent labeling reviewer onboarded (D2 precondition); steward, two labelers, adjudicator and sealed-test custodian named against `DATA_COLLECTION.md` roles; donation rehearsal and a retention/withdrawal/backup-deletion drill pass | Owner | 2027-02-28 |
| **G3 - Development coverage** | `scripts/pilot_status.py` reports the ratified minimums met on the private pool; critical legitimate categories carry enough support to *fix* false positives, not merely measure them; reserved sealed campaign groups are disjoint from development; annotation quality measured against the G1b gates | Steward + owner | 2027-05-31 |
| **G4 - Preregistration and freeze** | Plan registered with corpus, training-membership and test-membership hashes, model hash, threshold, coverage and uncertainty criteria, and `registered_at`; the custodian holds the sealed draw; `campaign_overlap_checked` and `test_split_sealed` true; immutable release copies verified; rollback drill re-timed | Owner + reviewer + custodian | 2027-08-31 |
| **G5 - Single evaluation** | One evaluation run by the custodian against the frozen plan: TP/FP/FN/TN, precision, recall, F1, false-positive and false-negative rates with Wilson intervals and campaign-cluster intervals where supported, language and category breakdowns, calibration diagnostics, actual support | Custodian | 2027-11-30 |
| **G6 - Release decision** | Signed decision: publish the artifact and report (under section 9 wording, gates unchanged), or publish the measured miss and prioritize fixes. Re-running the sealed draw is not an option | Owner | 2027-12-15 |
| **G7 - Deployment scope** | D5 reviewed in writing. "Local-only" may stand; anything beyond it needs a named gateway, TLS, worker model, monitoring custodian, incident contact, and the gateway-side per-client limiter proven in months 13-15 | Owner | 2027-11-28 |

### Gate status (2026-12-01, measured on `917d502`)

Status vocabulary: **met** (evidence exists and is cited), **open** (work remains
that no external party blocks), **blocked** (an external signer or data must move
first). A gate is never marked met by intention.

| Gate | Status | Evidence or blocker |
|---|---|---|
| G0 - Repository parity | **met** | Local `main` = `origin/main` `917d502` (was 11 ahead of a 20-behind base on 2026-12-01; reconciled by merging upstream and re-issuing work as #71/#73). Baseline measured at `a312efa` and re-measured after the merge **1099 passed, 1 skipped**, coverage **88.11%** against the enforced 85 floor, mypy 54 files clean, ruff check and format clean. The floor is pinned by `tests/test_repo_hygiene.py` and enforced by the `Python 3.11/3.12/3.13` CI legs ([#73](https://github.com/KhangTran69/sms-spam-detector/pull/73)). Reproductions: `docs/benchmarks/g0-readiness-20261201.md`, `docs/benchmarks/g0-matrix-reproduction-20261201.md`. |
| G1 - Consent authorization | **blocked** | Requires the qualified privacy/legal reviewer's countersign on D1 and D3. The reviewer is not named: O4 (independent *labeling* reviewer) was filled 2026-12-01, which is a different gate collapsed; O1 remains open. Nothing an agent does advances this. |
| G1b - Gate completion | **open, partially prepared** | The five empty numerical fields are still null in `templates/consented-evaluation-plan.json`; the evaluator rejects that plan at preflight. A complete proposal with accept/amend/decline boxes exists in `docs/templates/g1b-signoff-slate.md` and is verified to pass the evaluator once accepted. It is unsigned, and signing it is the reviewer's act, not an agent's. |
| G2 - Pilot readiness | **blocked** | Recruitment kit approved: no. Labeling reviewer onboarded: assigned 2026-12-01, onboarding unscheduled. Steward, labelers, adjudicator, custodian: unnamed. Donation rehearsal: passes (`make rehearse-consented`). Synthetic backup/recovery drill: passes ([report](benchmarks/backup-recovery-drill-20261203.md)); the operator's actual schedule, named roles, and recruitment-kit approval remain open. |
| G3 - Development coverage | **blocked** | Zero consented rows. Blocked behind G1/G1b. `pilot_status.py` reports `below_minimum` by construction and warns on the vocabulary seam. |
| G4 - Preregistration and freeze | **blocked** | Requires the registered plan, corpus and membership hashes, and a custodian. None exist; the template's hash fields are empty by design until then. |
| G5 - Single evaluation | **blocked** | Blocked behind G4. The one-shot marker is intact and unspent. |
| G6 - Release decision | **blocked** | Blocked behind G5. |
| G7 - Deployment scope | **open (owner date)** | D5 ("local-only this cycle") stands and was not reopened. Scheduled for 2027-11-28. Local hardening is authorized and unchanged; nothing beyond that was built. |

Machine-readable index: [program-status.json](program-status.json). Run
`make check-program-status`; a `met` gate must cite dated evidence under
`docs/` and the index must agree with the table above.

### Engineering evidence (2026-12-03)

The current Python CI matrix enforces a 92% coverage floor. The gate status
above cites the baseline and coverage floor from its recorded review date.

| Work | Evidence | Remaining condition |
|---|---|---|
| G0 repository parity | The 2026-12-01 Mac result recorded closure at `917d502`. The [Python matrix and integration checks](https://github.com/KhangTran69/sms-spam-detector/actions/runs/47103065483) passed for `f3f677e`. `python -m scripts.doctor --repository-parity <main-sha>` matched a clean verification checkout at `f3f677e` with zero local divergence or visible changes. | A current inventory of ignored artifacts and local work on the original Mac requires that checkout. |
| G1b draft rules | `make g1b-status` tracks decisions on the open fields. `python -m scripts.check_evaluation_plan --template` checks the evaluator's rules. The private-draft mode uses the same rules before registration hashes are populated. | The owner and qualified reviewer must decide and countersign the actual numerical rules. G1 consent authorization remains a separate requirement. |
| G2 rehearsal and backup safety | Fictional SQLite fixtures exercise withdrawal reconciliation and refusal to publish a staged restore when its register changes or a record reaches expiry. | The approved recruitment kit, reviewer onboarding, named roles, and a real operator's retention and recovery drill are still required. |
| Synthetic model diagnostics | The paired formatting audit compares error counts by category and canonical language. Its separate fictional challenge set includes legitimate OTP and government notices. The archived v2.1.0 B1 regression remains recorded in [the regression log](benchmarks/v2-1-0-known-regressions-20261130.md). | Fixing and measuring the actual pilot error rates requires authorized development evidence. G3–G6 still require their own data, custody and decisions. |
| Accessibility | Browser checks exercise keyboard focus, local edit behavior and result announcements in the privacy review and analysis flows. | Manual assistive-technology, Filipino copy and comprehension reviews remain human activities with their own evidence. |
| Local operations | The fictional container checks exercise authenticated readiness-outcome counts, active write pressure and fixed rolling score buckets. The process-wide invalid-score count survives a model reload. | G7 still requires the owner's D5 decision and gateway evidence before any public scope. |

## 5. Calendar

Phases follow the owner's seven objectives. "Human" items cannot be closed by
an agent commit; agents may prepare and verify them, but the named role signs.

### Months 1 (2026-12-01 to 2026-12-31) - Engineering stability, security and regression resolution

Exit: **G0**. Nothing else starts until G0.

- **Reconcile the checkout.** Fetch and content-compare the diverged local
  commits against `origin/main`. One of them is already upstream as a patch;
  the rest must be compared by content, not patch-id. Re-issue only what is
  genuinely new, as fresh branches from `origin/main`. Do not rebase a stale
  fork into a schedule.
- **Resolve untracked work artifacts.** Decide and record what happens to
  `docs/superpowers/`-era scratch and `models/releases/`. The roadmap's own rule
  is that durable records live in committed docs; untracked proof files must
  not be left where a future agent may re-execute them.
- **Refresh dated state, do not rewrite history.** `ROADMAP.md` section 0 still
  says Tagalog-SMS was never fetched, the coverage floor is 78, pytest is 352,
  and the local checkout is 24 commits behind, while its own progress log
  contradicts all four. Add dated "superseded" notes in the same pass for
  `IMPROVEMENT_EXECUTION.md` (dated 2026-10-24) and the current-state sentence
  in `PH_FIELD_EVALUATION_READINESS.md`. Cite D1 and D6 status. Add no new
  numbers.
- **Security and dependency hygiene.** Refresh constraints in one PR across all
  three interpreter tiers, re-run the dependency audit, and confirm the
  container access log, metrics token and verified model-sidecar paths still
  fail closed. The opentelemetry bump to 1.45.2 is already in the py3.13
  constraints; only tier consistency is open.
- **Regression disposition.** File the v2.1.0 candidate's synthetic
  bank_phishing regression (54.2% false-negative rate) and the real-data OTP and
  government false positives as an annotated blocker with a reproduction command
  and a failing regression test built from synthetic fixtures. The fix cannot be
  attempted against sealed data, because no sealed set exists.
- **Human items that start here:** O1 (select the qualified reviewer) and O2
  (recruitment-kit review). Both lead everything from month 4.

### Months 2-3 (2027-01-01 to 2027-02-28) - Consent safeguards, privacy, backup and disaster recovery

Exit: **G1, G1b, G2**. Mostly verification of built mechanisms, not new
construction. Consent gates, blinding, withdrawal blocking, retention purge and
message-free logging already exist and rehearse with synthetic fixtures. What
has never been exercised is those mechanisms under the ratified notice with a
named human steward, or a restore from a private backup with the withdrawal
obligation intact.

- **Countersign logistics first, not last.** Assemble the D1/D3 packet, confirm
  the signer is qualified for privacy/legal review and conflict-free, and record
  the countersign with a date. A countersign still "in review" on 2027-01-31 is
  a missed gate.
- **D1 completion addendum.** Fill or expressly decline the template fields
  listed in section 2. Do not touch the evaluator's checks.
- **Re-run the notice-bound rehearsals** against the ratified documents: notice
  version `2026-11-01-v4`, 90-day retention, withdrawal invalidating derived
  splits, backup deletion, and message-free report scans.
- **Backup and recovery evidence on a real schedule.** Record cadence, a timed
  restore, the retention window, deletion-on-withdrawal across backups, and the
  drill result. The requirement is incomplete while any of these is a sentence
  without a date.
- **Recruitment kit and role names.** Owner review completes; the independent
  reviewer is onboarded before any labeling starts; steward, two labelers,
  adjudicator and custodian are named with a documented no-conflict check.
- **Freeze the measurement definitions month 4 will use:** what counts as a
  campaign group, which language code a message may enter (English, Filipino or
  Taglish, mutually exclusive), which category it is filed under, and the
  tie-break rule. This is the least glamorous item here and the one that most
  often turns a month-7 dataset into an unusable one.

### Months 4-6 (2027-03-01 to 2027-05-31) - Authorized Philippine data collection and independent labeling

Exit: **G3**. The only block in 18 months that changes the evidence state, and
the block most likely to under-deliver, so completion is quantified in section 6
before a single invitation is sent.

- One authorized round under D3: 10-30 donors from the owner's personal
  network, expired and masked messages only, no public recruitment, no live
  codes or credentials.
- Two blinded labelers per message; disagreements go to the adjudicator;
  ambiguous rows are excluded, never guessed. Labeling begins only after the
  independent reviewer from G2 is onboarded, and the owner's interim
  adjudication exception expires when it expires regardless of progress.
- Weekly coverage read via `scripts/pilot_status.py` on private CSVs plus a
  weekly unresolved-backlog count. Aggregate counts go to the progress log; the
  CSVs stay private.
- Stop conditions are not negotiable: any unmasked live OTP or credential
  arriving triggers the documented stop even if the sample is incomplete.
- Campaign separation is designed here, not at sealing. Write the list of
  campaign groups reserved for the sealed evaluation, freeze it during this
  block, and pick development campaigns from its complement.
- If the round is under-volume, section 6 and section 7 apply. Do not top up the
  gap with public or synthetic rows.

### Months 7-9 (2027-06-01 to 2027-08-31) - Model-quality experiments, calibration and robustness

Exit: **G4**. Development and validation data only. The sealed draw is not
scored, not inspected, and where possible not even loaded.

- Predeclared experiment matrix from `IMPROVEMENT_EXECUTION.md` section 4:
  word, character and combined TF-IDF on identical group-aware splits and seed;
  class weighting; obfuscation variants (zero-width, leetspeak, mixed script,
  masked numbers) applied to both classes; error review by legitimate category.
- Fix OTP and government false positives *on development data* toward a point
  rate of 4% or lower, leaving room for the certification budget in section 6.
  The gate is 5% point and 8% Wilson upper bound; a 7% point estimate never
  passes regardless of sample size.
- Calibration verification is a report, not a promise. The UI-wording rule needs
  ECE at most 0.05 *and* at least 30 rows per populated bin. At expected sample
  sizes the bin test will probably not clear, so the cautious wording remains
  the default and the interface work must not assume a calibrated percentage.
- Finish with development numbers only, a fixed threshold chosen on validation,
  and the sealed draw untouched behind G4.
- Recommended de-risking: run the manual assistive-technology review (O9) and
  start recruiting for the comprehension session (O7) inside these months, so
  months 10-12 are for interpreting evidence rather than chasing volunteers.

### Months 10-12 (2027-09-01 to 2027-11-30) - Independent field evaluation and accessibility validation

Exit: **G5 and G6**, plus the accessibility record.

- The custodian opens the sealed evaluation once, against the frozen plan and
  all four G4 conditions. The attempt marker is consumed at that moment and not
  restored. If coverage or uncertainty validation fails, the miss *is* the
  result; the correction is a new corpus and a new plan, never a rerun.
- Publish per `PH_FIELD_EVALUATION_READINESS.md`: confusion counts, precision,
  recall, F1, false-positive and false-negative rates, specificity, calibration
  diagnostics, subgroup and language support with interval methods,
  weighted-versus-unweighted gaps, and the fixed threshold. Cautious score
  wording applies regardless of outcome, and no number is ever a fraud
  probability.
- Accessibility validation is a separate, also-consented activity: manual
  assistive-technology review on the fictional-fixture UI (VoiceOver with
  Safari; NVDA with Chrome or Firefox where available) and the comprehension
  session with 5-8 volunteers per `HUMAN_REVIEW.md`. Neither uses donor or
  sealed messages. A low score read as a safety guarantee blocks the interface,
  not the model.

### Months 13-15 (2027-12-01 to 2028-02-29) - Authorized staging, infrastructure testing and deployment readiness

Entry condition: **G7 closed at the 2027-11-28 review.** If D5 is not formally
reopened, this block runs as "a locally hosted staging of the same software"
with no external reachability. It is not a renegotiation of D5 in a standup.

- The gateway is the deliverable: per-client rate limiting at the trusted
  gateway, the application continuing to use the direct peer address without
  trusting user-controlled forwarding headers, TLS termination, and proxy body
  and IP suppression verified independently of the application's own logging.
- Prove containment under real concurrency and provider timeouts: bounded
  request bodies, no SMS echo on validation errors, content-free logs and
  crash paths.
- Data handling per `PRIVACY.md` and `DATA_COLLECTION.md`: no message text in
  database, volumes, PID files, crash dumps or log rotations; private storage
  paths; operator access over TLS only.
- Rollback as a scripted, timed exercise in both directions with the model
  artifact and immutable release copies, recorded under `benchmarks/`. The
  meaningful criterion is reconciliation of in-flight requests against a
  predeclared maximum, not a low number on its own.
- If G5 failed, this block is a **hardened blocked release**: no deployment
  readiness claim and no scale-out.

### Months 16-18 (2028-03-01 to 2028-05-31) - Sustainable maintenance, drift monitoring, controlled releases and scaling

- Dated quarterly ritual (one PR, one afternoon): immutable release copies
  verified, rollback drill re-timed, attestation re-verified, D1/D3 countersign
  status re-checked, `pilot_status.py` re-run, preflight re-run.
- Drift monitoring limited to what real serving aggregates can support: request
  counts, latency, status classes, model version, aggregate binned score
  distribution and aggregate correction counts. Message-free, no per-user
  identity, behind the existing token gate.
- Controlled release: a new artifact goes out only with a new hash, a released
  provenance attestation and a verified rollback; the previous copy stays
  immutable for the rollback window.
- Scaling is a decision about *what* is being scaled and it belongs to the
  owner: more donors is a new collection decision under D3 and D5; more workers
  is the gateway path from months 13-15; more traffic is not a goal of this
  plan.
- Close with a retrospective that answers one question plainly - did the
  measurement happen, and what did it license anyone to say - and writes the
  next version of this document rather than extending this one under pressure.

## 6. Volume arithmetic: why 150 rows is a floor, not a target

Ratified coverage minimums, exactly:

| Minimum | Value | What it certifies |
|---|---:|---|
| Language cells `en`, `tl`, `tl-en` | 100 each | that a language subgroup was measured at all |
| Legitimate `otp`, `bank_alert`, `delivery` rows | 150 each | interval *width* for a false-positive rate (about 0.10 at n = 150) |
| Top three spam categories combined | 300 | adequate spam support |
| Sealed campaign groups | 12 | cluster intervals are computable |

They do **not** certify the gate's own upper bound. Reproducing the power
arithmetic from the v2.1.0 gate record, for a gate of point rate at most 5% and
Wilson 95% upper bound at most 8%:

| Legitimate rows per critical category | Largest passing false-positive count | Point rate | Wilson upper |
|---:|---:|---:|---:|
| 150 | 5 | 3.33% | 7.57% |
| 200 | 8 | 4.00% | 7.69% |
| 320 | 16 | 5.00% | 8.00% |

Three consequences follow. First, a model observed at 7% point false-positive
rate fails on expectation and cannot be argued past 5% by adding rows. Second,
at exactly 150 rows only a point rate of 3.33% or lower can certify, so one
extra false positive fails the gate. Third, the honest recruitment version of
"150" is at least 200, and each additional 50 rows buys less than one false
positive of margin.

Two further constraints compound this.

- **The sealed draw is not the development draw.** The registered plan needs its
  own corpus hashes, its own membership fingerprint and untouched support. A
  sealed set carved from a container already spent on hypothesis generation will
  not be certified as sealed. Either collect enough to split once, group-isolated
  and chronologically (the defensible choice), or collect two disjoint rounds
  and record that decision before seeing round two. Charging one round with
  "split 50/50 later" is how a sealed set quietly becomes a development set.
- **Campaign groups must be disjoint.** At least 12 sealed groups plus their
  distinct development groups means roughly 24 or more groups collected, each
  rooted in a different campaign family, or the cluster intervals are
  decorative.

Aggregate arithmetic for one round. Donor counts assume nothing about message
volume per donor; both plausible rates are shown because the difference decides
the round.

| Collection target | Total rows | At ~40 messages/donor | At ~80 messages/donor | Fits D3's 10-30 donors? |
|---|---:|---:|---:|---|
| Bare ratified floor, no dev/sealed separation | ~900 | ~23 | ~12 | On paper only; fails the disjointness requirement above |
| 200 x 3 critical legitimate plus 300 spam, sealed only | 900 | ~23 | ~12 | Requires donors with deep archives |
| Same, plus a separate development draw | 1,600-1,800 | ~40-45 | ~20-23 | Needs the upper half of D3 and deep archives |
| Ample margin: 320 x 3 plus 400 spam plus development | 2,400-2,600 | ~60 | ~30 | Exceeds D3; needs a ratified scope increase |

These are arithmetic, not predictions. The comparison exists to force one
decision before month 4: if 200 x 3 is the real target, a round of 10 friends at
~40 messages each yields roughly 400 rows, and the shortfall appears in month 6
with labeling already underway and no authority for a second round. The honest
options are (i) raise the donor ceiling now in an amended D3, (ii) ask the upper
end of donors for deeper archives and accept slower labeling, or (iii)
preregister a smaller evaluation scope whose support claims are weaker than the
ratified minimums. Option (iii) is available, but it is an owner decision in
January, not an agent's discovery in June.

## 7. Slip rules and re-cut points

Dates are review points; evidence is the completion condition. A missed gate
moves the schedule, and the movement is recorded in the same PR that changes the
date. The ritual's own rule applies at program scale: an item moves to the
following review, and it is never silently skipped. A gate missed twice moves the
dependent phase by the number of review periods missed, and the reason goes into
the progress log in measured terms - counts, not adjectives.

| Review | Date | If the gate this review existed for is unmet |
|---|---|---|
| #1 | 2027-03-31 | **G1, G1b or G2 missed:** collection cannot start. Months 4-6 stand down and are re-planned as intake hardening, diagnostic expansion, and reviewer recruitment. Declare *no sealed test in this 18-month window* and write the dated decline into the D1/D3 rows of `OWNER_DECISIONS.md` in the same PR. A declined decision is a legitimate outcome; silent drift is not. |
| #2 | 2027-05-31 | **G3 missed (under-volume):** do not substitute the ratified minimums into the sealing plan and do not pad with public or synthetic rows. Publish the gap list and the derived donor requirement for one more round, and wait for a *new* owner decision rather than sliding into one. If the gap was avoidable, record that as a dated finding next to the numbers. |
| #3 | 2027-08-31 | **G4 missed (no registered hashes or custodian):** months 10-12 run as development verification and accessibility validation only; no sealed evaluation in this window. A late sealed test is a smaller evil than an unregistered one. |
| #4 | 2027-11-28 | Ritual review. If **G5 was not executed**, the final report carries outcome **C** from section 9 regardless of anything else collected. If **G5 ran and missed**, outcome **B**: the released artifact stays `v2.0.0` and the UI keeps the cautious wording. |
| #5 | 2028-02-28 | Maintenance review against section 9 outcome **A/B/C**; decide whether the program closes or rolls into a successor plan that says so in its own first line. |

No gate is ever closed by argument. If someone wants "G3 by judgement", the
answer is the same as for the evaluator's checks: report the measured miss, and
change the gate only in a dated owner decision record.

## 8. Human action register (all open on 2026-11-30)

There is no purely *engineering* 18-month plan here. This table is the actual
critical path. Agents can draft and verify the middle column; they cannot
supply the right-hand role.

| # | Action | Role | Needed by |
|---|---|---|---|
| O1 | Select a qualified privacy/legal reviewer with no conflict of interest | Owner | 2026-12-31 |
| O2 | Review and approve the pilot-recruitment kit | Owner | 2027-02-28 |
| O3 | Countersign D1 and D3, and either complete or expressly decline the G1b numerical fields | Qualified reviewer | 2027-01-31 |
| O4 | Onboard the recruited independent labeling reviewer (D2 precondition) | Owner | 2027-02-28 |
| O5 | Name data steward, two labelers and an independent adjudicator | Owner | 2027-02-28 |
| O6 | Appoint a sealed-test custodian distinct from the owner and the steward | Owner | 2027-02-28 |
| O7 | Approve the comprehension-session purpose, recruitment, script and decision rule | Owner | 2027-06-30 |
| O8 | Native Filipino copy review of the shipped UI strings | Native speaker | 2027-07-31 |
| O9 | Manual assistive-technology review (VoiceOver with Safari; NVDA where available) | Qualified reviewer | 2027-09-30 |
| O10 | Approve the actual donor list for the one authorized round in writing, with no public recruitment | Owner | 2027-02-28 |
| O11 | Stand up private backup storage, run the restore drill, and schedule disposal of expired backups | Operator (owner or steward) | 2027-02-28 |
| O12 | Sign the amended volume decision from section 6 (donor ceiling, or reduced scope) | Owner | 2027-03-31 |
| O13 | Register the evaluation plan and hashes with the custodian; confirm `registered_at` | Owner + steward | 2027-08-31 |
| O14 | Execute the single evaluation and sign the report | Custodian | 2027-11-30 |
| O15 | Sign the release/withhold decision | Owner | 2027-12-15 |

Assembly and review material for O1-O3 is collected in
[templates/owner-gate-dossier.md](templates/owner-gate-dossier.md) —
reviewer qualifications and the independence screen, a twelve-point
recruitment-kit review checklist, and the countersign document order with
the exact numbers being signed. It decides nothing; it exists so each gate
is a single sitting rather than a scavenger hunt.

## 9. The evidence ladder: what each date allows anyone to say

The point of a dated plan is not the schedule; it is knowing which sentence
becomes true on which day, so that no one has to invent one under pressure.

| From | Permitted summary claim | Not permitted |
|---|---|---|
| 2026-12-04 | *Engineering baseline restored on the current tree; the donation, consent and reporting workflow rehearses with fictional data only.* | Any Philippine performance, accuracy or safety claim; that collection has been approved; that any real message exists |
| 2027-01-31 | *Rates and bounds are registered, not results: the gates bind future evidence and cannot be widened after the fact.* | That the model meets them; that a countersign is evidence; that the gates are final until signed |
| 2027-02-28 | *A pilot round for consented, blinded, independently adjudicated Philippine messages is prepared and may begin.* | Any "accuracy on Philippine SMS" claim; that donors have been recruited |
| 2027-05-31 | *Development data were collected under the approved process; per-category false-positive rates were measured on it and informed feature decisions. Aggregate counts are published; messages never are.* | A held-out or independent-result claim for those numbers; calling the development set "evaluation" |
| 2027-08-31 | *A candidate was fixed and its operating threshold was registered before the evaluation draw was opened.* | What the sealed result will be; expected or projected pass rates |
| 2027-11-30 | *One preregistered evaluation was run on a campaign-separated, independently held draw at a fixed threshold; per-category and per-language results are published with intervals and support counts.* | Headline averages over sparse cells without support; fraud probabilities; "validated" without the met or unmet table next to it |
| 2028-02-29 | *The release decision is published with the evidence it relied on, its limits and its rollback depth; the software is maintained as a documented assistive hint.* | "Trusted" or "secure" as a general property; production security audit claims; regulatory compliance; blocking, reporting or deleting a sender on the strength of a score |

The failure mode this ladder exists to prevent is not a missed date. It is a
smooth sentence: a number without an interval, "tested" without evidence, a slip
without a reason, or a second evaluation that was obviously the first.

## 10. Fixed milestone calendar

These dates come from the **quarterly ritual** defined in `ROADMAP.md`. That
checklist states its own dates - 2027-01-15 benchmark, 2027-02-01 inventory,
2027-02-15 improvement record, 2027-03-31 roadmap review - and this program
reuses the same calendar instead of inventing a parallel one. Reviews therefore
land on ritual days wherever possible; the program gate dates are response
deadlines, not stamp dates.

| Date | Event | Program hook | Required output |
|---|---|---|---|
| 2026-12-01 | plan proposed | - | this document, unapproved |
| 2026-12-11 | parity check | G0 | clean-tree CI reproduction note |
| 2027-01-15 | ritual: dated benchmark | - | message-free benchmark report under `benchmarks/` |
| 2027-01-31 | countersign deadline | G1, G1b | countersigned D1/D3 and completed G1b fields, or a dated decline |
| 2027-02-01 | ritual: dataset inventory | - | refreshed `DATASET_INVENTORY.md` |
| 2027-02-15 | ritual: improvement record | - | `IMPROVEMENT_EXECUTION.md` update |
| 2027-02-28 | pilot readiness | G2 | named roles, approved kit, drill record |
| 2027-02-28 | ritual boundary | program review #1 | go / stand-down minutes |
| 2027-03-31 | ritual: roadmap review | re-cut #0 if review #1 was stand-down | dated decision record |
| 2027-05-28 | ritual | mid-collection read | aggregate coverage report, kept private counts |
| 2027-05-31 | coverage deadline | G3 | coverage verdict and frozen sealed-campaign list, or section 6 outcome C |
| 2027-07-31 | copy review | O8 | Filipino copy-review record |
| 2027-08-28 | ritual | pre-freeze rehearsal | dated rollback and attestation reports |
| 2027-08-31 | freeze deadline | G4 | registered plan with hashes and custodian |
| 2027-09-30 | accessibility review | O9 | assistive-technology record with device and version rows |
| 2027-11-28 | ritual, includes D5 review | G7 | deployment-scope decision |
| 2027-11-30 | evaluation | G5 | single evaluation report |
| 2027-12-15 | release decision | G6 | publish artifact or publish miss |
| 2028-02-28 | ritual | maintenance review | dated maintenance record |

## 11. Definition of done

At the end of May 2028, the program is complete and honest if **exactly one** of
these is true:

1. **Measured.** One preregistered evaluation was executed once on a frozen,
   campaign-separated draw at a fixed threshold; per-category and per-language
   results were published with intervals and support under the cautious score
   wording; the release decision and its limits were recorded; and no claim
   exceeds a confidence bound that covers its cell.
2. **Declined.** The consented data never materialized. There is a dated owner
   record declining collection, the engineering that did not depend on it is
   intact and its tests are stable, and every document that would have cited a
   performance estimate cites the absence with a reason rather than a blank.
3. **Gap-shown.** Development data existed but the sealed evaluation was blocked
   by registered support requirements the round could not meet. A dated report
   prints measured counts against every ratified minimum and states what a
   later round would need (donors, categories, campaign groups). Gates were
   lowered for no one, and the one-shot marker remains unspent.

The failure mode is none of the three, and it is also the easiest one to write
in a doc: a number with no interval, a "tested" with no evidence, a slip with no
dated reason, or a second evaluation that was obviously the first.

## 12. Change control

Who may change what, and what counts as a change:

- **This document.** Any agent may correct links, dates and typos after a
  writable checkout exists, in a PR that says "docs program plan" and touches no
  code. Phases, gates, volume arithmetic and slip rules change only when the
  owner signs, and the signature is the changelog row, not an edit in place.
- **A gate's status.** Closed, missed or waived is recorded in the dated progress
  log entry with the same PR, never inferred later from a plan that happens to be
  checked. An unreferenced gate reads as open.
- **Volume targets.** Section 6 targets are re-derived, not edited by memory: the
  gate wording is read from PH_FIELD_EVALUATION_READINESS and the arithmetic is
  recomputed. If the gate wording changes, this section is invalid and must be
  rewritten with a changelog row.
- **The sealed test.** Nothing in this document may be used to open, reslice,
  relabel, peek at or retry it. If a later decision does any of these, that
  decision - not this plan - is the thing to report.
- **What this plan overrides.** Nothing. Section abo 1 states the authority order;
  the roadmap and the readiness document keep it.

## 13. Approval

| Approver | Decision | Record | Date |
|---|---|---|---|
| Project owner | [ ] approve  [ ] amend  [ ] decline | | |
| Qualified privacy/legal reviewer | [ ] noted with the D1/D3 countersign packet | | |

**Status as of 2026-11-30: not approved.** Drafted on `origin/main` at
`d35df66` (PR #62, 2026-11-29) from committed message-free records only. No SMS
content, no participant, no sender identifier and no consent-register row has
been copied, quoted or used to populate this document.

## Changelog

| Version | Date | Change | Base |
|---|---|---|---|
| 0.1 | 2026-11-30 | Proposed 18-month program calendar: dates for seven owner phases, gates G0-G7, volume arithmetic from the ratified minimums, slip rules, human action register, evidence ladder, change control. | `d35df66` |

## How would we know this plan failed

One level up from the roadmap's own test, because an 18-month plan outlives
this project's memory otherwise:

- A Philippine claim appears with no campaign-separated draw, no interval and
  no custodian.
- The sealed test is served twice.
- The consent-register expiry is never evaluated while the consent obligations
  are renewed.
- Two rituals in a row are "same as last quarter, no notes".
- Real data trains a model while the only released report still describes
  synthetic fixtures as its evidence.
- The roadmap is updated to match the plan, instead of the plan reporting what
  the roadmap's gates actually did.
