# Project Improvement Execution Record

Updated: 2026-10-24

> **Dated record, partially superseded (noted 2026-11-30; refreshed
> 2026-12-02).** Sections 1-2 describe the 2026-10-24 baseline run and its
> provisional criteria. The release criteria were decided on 2026-11-28 as D1,
> pending qualified-reviewer countersign, in
> [OWNER_DECISIONS.md](OWNER_DECISIONS.md). D6's coverage target is also decided
> there; the enforced value is read from `pyproject.toml`, not from this
> historical record. Two public Philippine corpora now carry published
> message-free diagnostics (see [ROADMAP.md](ROADMAP.md) section 0). The
> engineering snapshot in section 7 (326 tests, 2026-10-24) and the provisional
> wording of section 2 are historical. Current pointers are in the ROADMAP
> dated-state refresh and progress log; the later sections below record their
> own scoped engineering checks. Nothing here is a performance claim, and no
> figure here may be cited as field accuracy.

This record separates measured engineering checks from proposals and work that
still needs consented data or participant input. It does not approve a
production release policy.

## 1. Baseline and provenance

The local file data/raw/spam.csv is declared unknown provenance in the dataset
inventory and was excluded. I downloaded the UCI SMS Spam Collection from the
official archive, verified the archive and extracted-file SHA-256 values
against docs/BENCHMARKING.md, and imported it with its CC BY 4.0 attribution.
UCI contains English SMS; it is not Philippine data.

The benchmark used 5,157 retained public UCI messages and the five tracked
synthetic Philippine supplements (513 messages). Duplicate removal dropped
415 base rows (414 exact and one normalized duplicate). The final training
input had 5,670 rows: 4,752 ham and 918 spam. Its category metadata is absent
for 5,285 rows. The separate 264-message Philippine holdout is fully synthetic.
No consented Philippine messages are present.

The grouped split used seed 42 and placed 810 rows in each validation and test
split. It is grouped for known duplicate/template metadata; this does not make
synthetic template groups equivalent to independent real campaigns. The
validation-only threshold candidate was 0.93, but the cv-robust rule retained
0.50 because the candidate did not improve every cross-validation fold.

The run is in the ignored local directory
data/processed/phase-baseline-20261024/. It contains a message-free report,
candidate artifact, metadata, and manifest. The report records source revision
c616ff0e9b28b81e49c318d9a673e7e24d3967c4, model SHA-256
7f6d627316fd5a41f343c9611a8f48b49a20d5bd68cd99622e12931792923d20, Python
3.13.3, and dependency versions. source_tree_clean is false because UI work
was in progress during the run; training and evaluation code did not change.
The generated inputs and report remain ignored and are not part of Git.

| Evaluation set | Support | Precision | Recall | False positives | False-positive rate (95% Wilson interval) |
|---|---:|---:|---:|---:|---:|
| Internal test, public UCI | 740 (637 ham, 103 spam) | 99.0% | 93.2% | 1 | 0.16% (0.03%–0.88%) |
| Internal test, synthetic | 70 (42 ham, 28 spam) | 81.8% | 96.4% | 6 | 14.3% (6.7%–27.8%) |
| Synthetic Philippine holdout | 264 (124 ham, 140 spam) | 96.9% | 90.0% | 4 | 3.2% (1.3%–8.0%) |

The mixed internal test reports a Brier score of 0.0159 and expected
calibration error of 0.0115; the synthetic holdout reports 0.0591 and 0.0446.
Calibration bins are sparse outside the extreme score ranges, so these numbers
are descriptive, not evidence that scores transfer to Philippine recipients.

On the synthetic holdout, 1 of 11 legitimate OTPs and 3 of 8 legitimate
e-wallet receipts were flagged. Bank alerts had 0/16 and delivery notices 0/11
flagged. Those small denominators produce wide uncertainty; for example, the
OTP false-positive interval is approximately 1.6%–37.7%. They cannot establish
acceptable field performance. Language support in the internal test was
especially thin: 10 Taglish and 3 Filipino (tl) rows, compared with 759
English and 38 unknown-language rows. The synthetic holdout contains 149
English, 91 Taglish, and 24 Filipino examples, still author-created fixtures.

The selected LinearSVC model exceeded the same-split MultinomialNB baseline on
the internal mixed-provenance test (F1 0.943 vs. 0.855). This is a reproducible
pipeline comparison, not a claim of real Philippine improvement. No model,
feature, calibration, or threshold change was made from this run.

## 2. Proposed release criteria (provisional)

The release criteria must be approved and registered before the final test is
opened. Do not use fixed example counts as a universal sufficiency rule. Set
minimum language/category coverage and maximum uncertainty widths from the
intended use, expected false-positive and false-negative costs, and the
effective number of independent campaign groups. Explain why each threshold is
adequate for the specific decision. The evaluator's two-group floor only
allows cluster calculations; it is not evidence of adequate support. Report
per-class/category/language sample counts and missingness, confusion counts,
and campaign-cluster uncertainty. If the registered criteria are unmet, report
readiness blockers rather than a performance claim.

Compare candidates and the incumbent on identical development splits; set any
false-positive or recall tolerances explicitly with an uncertainty rationale.
Do not tune on the frozen test or use a calibrated spam/ham score as a fraud
probability.
- Keep operational gates from docs/RETRAINING.md: no message-body logging or
  server-side message persistence, successful /ready, known artifact
  provenance, and a verified rollback path.
- For comprehension review, use the provisional thresholds in
  docs/HUMAN_REVIEW.md; a misunderstanding of a low score as a safety
  guarantee blocks the interface until the copy is revised and retested.

These criteria must be approved or replaced by the project owner before a real
release evaluation. Under the current evidence, the detector does not meet a
validated Philippine performance gate because the required consented data do
not exist.

## 3. Collection and labeling plan

The intake and labeling process in docs/DATA_COLLECTION.md is the source of
truth. It requires separate consent choices, a restricted consent register,
de-identification review, two independent labels, an independent adjudicator
for disagreements, campaign/template grouping, a local preflight, and
withdrawal/retention handling. Consent fields are operator attestations; they
cannot prove consent or catch every identifier. The group code must not encode
or derive from donor or sender identifiers. Campaign separation therefore does
not establish independent contributors; disclose this limitation rather than
claiming donor-level separation.

Proposed coverage matrix:

| Label | Priority categories | Language coverage |
|---|---|---|
| ham | OTP, bank/e-wallet alerts and receipts, delivery notices, bills, promotions, personal/everyday messages | English, Filipino, Taglish |
| spam | credential/OTP theft, bank/e-wallet impersonation, parcel fees, prize claims, job/loan lures, investment claims, government/telco impersonation | English, Filipino, Taglish |

Recruitment, if later authorized, should request only masked, expired messages
under an approved consent process. Never request live OTPs, credentials,
account numbers, identifying screenshots, or message content in public
channels. Reviewers label independently before discussion; a third reviewer
adjudicates disagreements. Preserve an ambiguous label state and exclude
unresolved examples from training and evaluation.

Create the final evaluation set before experiments. Use campaign/template
groups and chronological separation, then freeze the final set under an
independent custodian. Do not retain donor/sender IDs to derive groups. Because
contributor-level linkage is not available, campaign groups cannot guarantee
that all messages from one contributor are isolated; document this limitation
and avoid claims of independent contributors. Do not use final-test errors to
tune features, calibration, or thresholds.

Human actions still required: approve the consent text, retention period,
coverage and release targets; appoint a data steward, labelers, and adjudicator;
and obtain participant donations through an authorized process. No participants
have been contacted and no real messages were collected for this work.

## 4. Development experiments

No changes to preprocessing, model selection, calibration, or decision
threshold were justified by the available evidence. Public-English data do not
represent Philippine message language or category mix, and the synthetic
Philippine examples cannot validate field errors. Do not treat the synthetic
holdout as an iterative development set.

After a consented development set is available, compare word, character, and
combined TF-IDF candidates with the same group-aware splits and seed. Record
the report, source hashes, split fingerprints, class/category/language support,
confidence intervals, and candidate artifact hash in a fresh benchmark
directory for each configuration. Use development data for error review and
candidate selection; open the frozen evaluation set once after criteria and
candidate selection are fixed. Add complexity only if these controlled
experiments show a repeatable baseline limitation.

## 5. Interface changes and comprehension review

The single-message result now presents the assessment, score, a visible
limitation, and one immediate next step. The full text-pattern explanation is
collapsed under a keyboard-operable disclosure. Model version, data
provenance, and thresholds are under a separate collapsed disclosure. Browser
and model readiness plus the retry control remain visible. Batch and comparison
views retain their detailed independent results.

The human-review protocol contains a comprehension script and questions for a
future owner-approved review. No participant sessions have occurred; the
questions are prepared, not validated, and no passing percentage is set.
Automated browser checks cover opening and closing model details by keyboard,
mobile reflow, missing-model behavior, and API recovery. Manual screen-reader
review and participant comprehension testing remain outstanding.

## 6. Limited pilot and rollback readiness

No public deployment, participant recruitment, or real-message collection is
authorized by this plan. The disposable synthetic rehearsal described in
`evaluation.md` checks the software workflow only. It is not a human study,
consented participant data, or predictive evidence. The pre-collection
go/no-go handoff in `DATA_COLLECTION.md` is authoritative; collection stays
disabled until the project owner signs it after qualified privacy/legal review.
Any future usability session using fictional examples is a separate owner
decision and cannot be treated as a model evaluation.

For any later pilot:

- Owner: approves scope, criteria, stop conditions, and release decision.
- Data steward: verifies consent, access, retention, withdrawals, and deletion.
- Two labelers plus an independent adjudicator: produce reviewed labels.
- Operator: checks readiness, monitors service-level aggregates, and can
  restore the previous artifact.
- Record only request counts, latency percentiles, status/error counts,
  artifact version, and aggregate correction counts. Disable request-body
  logging. Treat corrections as unverified investigation signals, never as
  ground truth or automatic training data.
- Stop for any message-content exposure, unavailable model beyond the existing
  operational limit, material increase in errors, or repeated reports of a
  critical legitimate-message category. Follow the incident and rollback
  procedure in docs/RETRAINING.md.

Rollback steps are documented in docs/RETRAINING.md and
docs/DEPLOYMENT.md. They were exercised locally by starting the API with the
phase-baseline candidate, restarting with the previously saved
demo_synthetic_combined artifact, and switching back to the candidate.
Each start returned /ready=ready and the expected model version from
/model-info. This verifies path selection and startup readiness only; it is
not a production rollback or an evaluation of either artifact's accuracy.

No initial participant count, study duration, or pass threshold is proposed
here. Before any human session, the project owner and qualified reviewer must
approve its purpose, recruitment, consent, script, decision rule, and data
handling. For a future real-message study, they must justify and register
coverage and uncertainty criteria before the sealed test is opened. Do not
collect messages or claim model performance based on the synthetic rehearsal.

The app does not currently provide aggregate telemetry. For a future pilot,
the operator must prepare message-free counters for request totals, p50/p95
latency, status/error counts, model version, and opt-in correction counts,
with request-body and per-user logging disabled. A correction cluster prompts
human review and does not establish a verified error rate.

## 7. Validation and remaining work

Validation completed on 2026-10-24. The figures below are a historical
snapshot from that date; later CI runs report different counts and coverage.

Historical snapshot (2026-10-24):

- Python suite: 326 passed. One existing Starlette deprecation warning notes
  the TestClient/httpx integration.
- Ruff lint and format checks passed; mypy passed for src and api.
- JavaScript module tests passed. Browser smoke tests passed, including
  keyboard operation of the disclosure, mobile reflow, missing-model behavior,
  and API recovery.
- Desktop (1365×900) and mobile (390×844) screenshots were visually reviewed.
  The result and one next step remained visible, details began collapsed, and
  neither size had horizontal overflow.
- The rollback artifact switch and return were verified as described above.
- git diff --check passed. The UCI import, baseline candidate, and report are
  in ignored paths; no SMS data or model artifact was added to Git.

Still required before any real-message collection or real-world claim:

1. A signed owner go/no-go record after qualified privacy/legal review that
   resolves the controller/contact, lawful basis, access, retention, withdrawal
   and derived-artifact handling, backup deletion, and incident process.
2. Named and trained data steward, two independent labelers, adjudicator, and
   separate sealed-test custodian, with access and blinding controls.
3. Active purpose-specific consent, independently adjudicated labels,
   campaign/time separation, and documented limits on contributor-level
   independence.
4. Owner- and reviewer-justified coverage and uncertainty criteria registered
   before the sealed test is opened; this project sets no sample-size target.
5. Manual screen-reader review and any separately approved usability review.
6. A locally exercised rollback and a named operator before any service pilot.

## 8. 2026-12-02 — Continuation: monitoring counters and robustness audit

The section 6 note about absent aggregate telemetry is superseded for the
local, process-scoped case: a Prometheus `/metrics` scrape endpoint now
exposes route-group request counts, response status classes, and the served
model version alongside the existing request/latency/drift series. Labels are
bounded and escaped; no path, message, or client identity is exposed and no
request-body logging exists. Accepted anonymous correction reports are also
counted process-locally (`smsd_feedback_reports_total` /
`feedback_reports_total`), incremented only after a report is persisted.
Shared gateway aggregation remains open.

The paired synthetic robustness audit additionally covers zero-width,
leetspeak, mixed-script, and masked-number obfuscation families for both
classes alongside the existing formatting variants. Output stays a synthetic
formatting diagnostic only; no field robustness or accuracy is claimed, and
no consented collection, model release, public deployment, or owner decision
changed in this session.


## 9. 2026-12-02 — Documentation drift guards

T5.5 is closed with three repository controls: a prose-aware public-claim
guard, a transitive docs-index reachability check with broken-link detection,
and a MODEL_CARD reviewed model/feature/schema check plus a WARN-only
served-model comparison. The guards read repository documentation only; they
do not collect messages, touch model artifacts, or assert performance. CI runs
the guards in the quality matrix, and the local `make check-docs-drift` target
reproduces them. Verification: 1140 tests passed (coverage 88.22%); ruff,
format, and mypy clean; doctor exits 0 with only optional warnings.


## 10. 2026-12-02 — Reliability failure paths and accessibility states

This follow-up stayed within synthetic fixtures and repository checks. The
monitor now snapshots its rejected-score counter under the same lock as the
rest of its state. New tests cover malformed/oversized/incompatible monitoring
baselines, monitor-baseline replacement and training-export validation,
artifact-loading failures, and CLI port boundaries. The full Python suite
passed 1176 tests with 88.52% coverage; lint, formatting, and mypy are clean.

Browser accessibility coverage now waits for finite reveal animations before
running axe, then checks the single result, expanded safety guidance,
comparison, batch, donation form, and PII-correction states. That broader
coverage exposed invalid ARIA ownership on the donation PII list: `role=alert`
made the `li` children presentational. The alert semantics now live on a
wrapper while the findings remain a real list. The module, browser, docs-drift,
and installed-wheel checks also passed. No model, evidence, collection,
release, or deployment decision changed.

## 11. 2026-12-02 — Coverage-ratchet failure contracts

This T5.3 follow-up stayed inside synthetic fixtures and existing test suites.
It strengthened the macOS LaunchAgent lifecycle, benchmark command/failure
boundaries, and local transformer training validation. Coverage for the three
selected modules is now 96% (`api/macos_service.py`), 98% (`src/benchmark.py`),
and 100% (`src/transformer_training.py`). The tests assert observable
contracts: launchctl and readiness failure exits, malformed agent fallback,
refusal to overwrite benchmark-owned artifacts, subprocess ordering and exit
propagation, grouped split integrity, optional-dependency boundaries,
checkpoint labels/model family, and temporary-output cleanup.

Draft coverage was not accepted on its own. Overlapping untracked suites and a
simulated recovery suite were removed because they duplicated existing tests,
failed against actual contracts, or exercised test doubles rather than the
application. The useful cases were moved into the tracked module suites. No
production source, model, dataset, API contract, dependency, evidence claim,
collection decision, or deployment state changed.

## 12. 2026-12-02 — Dependency tiers and fail-closed regression checks

This Month 1 security/dependency-hygiene slice refreshed all three supported
Python constraint tiers together from the unchanged project metadata. Notable
pins include FastAPI 0.165.0, OpenTelemetry API 1.45.3, HTTPX/HTTPX2 0.29.0 /
2.17.0, and the tier-appropriate NumPy and SciPy releases. The lockstep refresh
keeps the development and optional Redis dependencies aligned without changing
runtime requirements or supported Python versions.

Each resulting constraint file was installed into a fresh environment on its
matching CPython patch release (3.11.15, 3.12.13, and 3.13.12). All three runs
completed 1227 passed, 2 skipped, with 89.25% coverage against the enforced 85%
floor. The skips are the opt-in timing comparison and the optional-openpyxl
case absent from a constraints-only environment. Ruff lint/format and mypy also
passed on every tier, and pip-audit 2.10.1 reported no known vulnerabilities
for each tier (the local project package is not a PyPI audit target).

The hygiene regression now requires the container command to include both
`--no-access-log` and `--no-proxy-headers`, so the documented rejection of
client-supplied forwarding metadata cannot drift independently of access-log
suppression. Existing artifact-sidecar/hash, operator-token, admission and
message-free failure-path checks remain unchanged. No application behavior,
model, dataset, API contract, evidence claim, collection, release, or
deployment state changed.

## 13. 2026-12-02 — B1 synthetic regression in CI

The Month 1 regression-disposition work now has an executable guard in
`tests/test_synthetic_regression.py`. The test trains the current pipeline on
the five tracked synthetic supplements only, with no real-message holdout or
private input, then invokes the digest-pinned B1 checker against the tracked
synthetic bank-phishing fixture. It fails if the candidate misses more than the
recorded incumbent's zero false negatives or if the fixture, threshold, model
hash, or support changes unexpectedly.

The local verification trained a disposable synthetic model and matched the
baseline with 0 false negatives out of 24 bank-phishing fixtures. This guards
the current synthetic training path only; it does not fix or promote the
archived v2.1.0 candidate, whose recorded 13/24 regression remains open. The
separate OTP and government-notice diagnostics remain outside this assertion
and are not represented as passing. No real data, model artifact, threshold,
gate, release, deployment, or evidence claim changed.
## 14. 2026-12-02 — Lockstep dependency-tier automation

T5.4 now has one executable entry point for the supported constraint tiers.
`scripts/update_constraints.py`, exposed as `make constraints`, runs the same
`uv pip compile` inputs and Linux platform target for Python 3.11, 3.12, and
3.13 in one invocation. `make check-constraints` resolves into a temporary
directory and reports stale tiers without writing them; `make
upgrade-constraints` opts into newer allowed versions. The implementation
keeps dependencies in `pyproject.toml`, leaves the optional transformer pins
outside the base resolver, and does not install packages or add a runtime
dependency.

The command and Make targets are covered by synthetic unit tests that stub the
subprocess boundary, plus a repository-hygiene check for lockstep wiring. CI
runs those deterministic tests. Contributors must regenerate all three tier
files in a dependency PR; a missing `uv` binary or resolver failure exits
nonzero without a traceback. No dependency pins, application behavior, model,
dataset, API contract, evidence claim, release, or deployment state changed.

## 15. 2026-12-02 — Month 1 dated-state refresh

The historical 2026-11-27 roadmap snapshot and the 2026-10-24 execution baseline
remain preserved, but neither is allowed to supply current owner or gate state
by default. Dated pointers now direct readers to the owner decision register,
data inventory, enforced coverage configuration, readiness boundary, and later
execution records. D1 and D6 are recorded as decided; D1 and D3 still require
qualified-reviewer countersign. The roadmap's older "all remain undecided"
wording is explicitly identified as a pre-decision note.

The refresh also marks the original D6 target and the dependency-automation
implementation as complete without converting either into a one-time task:
coverage remains a ratchet, and all dependency tiers must stay aligned. A
repository-hygiene regression checks these pointers. No new measurement,
threshold, data source, model, collection authorization, release, deployment,
or evidence claim was added.

## 16. 2026-12-02 — Ingestion failure-contract coverage and D6 ratchet

This T5.3 slice targeted shared ingestion boundaries rather than adding a
second overlapping test suite. Existing tracked test modules now exercise
public-dataset format detection and safe failures, consented-import purpose
validation, private-directory failures, temporary-file cleanup, reconciliation
refusals, concurrent destination publication, dataset snapshot parsing,
column-layout resolution, and message-free error-report CLI output. Three
targeted modules reached 100% line coverage; the fourth reached 98%.

The full isolated run recorded 1276 passed, 4 expected skips, and 90.32%
coverage, with Ruff, formatting, and mypy clean. The enforced floor rises from
85% to 90%, preserving the D6 ratchet. No production behavior, model artifact,
dataset, API contract, threshold, evidence claim, collection, release, or
deployment changed.

## 17. 2026-12-02 — Dataset acquisition, CLI, and private-storage coverage

This T5.3 slice extended existing tracked suites rather than adding
overlapping test modules. Public dataset acquisition tests now cover
credential-safe redirects, traversal/size limits, invalid workbooks and CSV
responses, latin-1 normalization, private-write rollback, and download errors.
Consented split tests cover metadata fallback, repository/private-path
boundaries, and staged-publication failures. The startup CLI now has tests for
unsupported Python, dependency discovery, import failures, and unexpected
socket/uvicorn errors. Private quarantine and storage tests cover isolation
and publication failure contracts.

The full isolated run recorded 1313 passed, 4 expected skips, and 91.17%
coverage. `public_datasets` reached 99%, `consented_split` 94%, `api.cli` 98%,
`privacy.quarantine` 100%, and `privacy.storage` 96%. The enforced floor rises
from 90% to 91%. Tests use synthetic fixtures only; no production source,
model artifact, dataset, API contract, threshold, evidence claim, collection,
release, or deployment changed.
## 18. 2026-12-02 — HTTP boundary, feedback, and training-contract coverage

This T5.3 slice extends the existing API, feedback, feature, model, and
monitor-baseline suites. HTTP tests now cover canonical authority/origin
normalization, malformed and ambiguous forms, IPv4/IPv6 handling, port
rejection, operator-token bounds, and fixed failure statuses. Feedback tests
cover directories, blank/malformed/non-object records, invalid labels, unknown
server versions, and stdout/module CLI paths. Feature tests cover invalid
modes, absent named steps, unwrapped calibrated pipelines, combined
vectorizers, and unknown text transformers.

Training tests cover invalid transformer/ensemble combinations, unknown
provenance, threshold-policy selection, holdout warnings/reporting, custom
metadata, run tracking, baseline export failure, supplement parsing, CLI data
errors, and unavailable git metadata. `api.request_boundary`, `src.feedback`,
and `src.features` reached 100%; `src.train` reached 99%.

The full isolated run recorded 1395 passed, 4 expected skips, and 92.11%
coverage. The enforced floor rises from 91% to 92%. Tests use synthetic
fixtures only; no production source, model artifact, dataset, API contract,
threshold, evidence claim, collection, release, or deployment changed.


## 19. 2026-12-02 — API contract stability guard

A stdlib-only `scripts/check_api_contract.py` now fails when (a) any of the
13 declared HTTP error codes (400, 401, 403, 404, 405, 408, 409, 413, 415,
422, 429, 500, 503) is dropped from `_HTTP_ERROR_CODES`, (b) any expected
public route (`/health`, `/ready`, `/model-info`, `/predict`,
`/analyze`, `/analyze/batch`, `/feedback`, `/donate`) is missing from
the OpenAPI span, or (c) any `/v1/` path the bundled UI references is not
served. A live `tests/test_api_contract.py` pins the success envelopes, the
per-route key sets against `api/schemas.py`, the
`{error:{code,message,details}}` envelope for every producible declared
code, and the stable error messages. The guard is wired into
`make check-api-contract` and the quality CI matrix, with a hygiene pin test
keeping it wired. No message content is read or echoed; no model, evidence,
release, or deployment decision changed.

## 20. 2026-12-02 — Private recovery and synthetic-rehearsal contracts

This synthetic-only slice extends the existing donation backup, restore,
recovery, and consented-rehearsal suites. Backup tests now cover unsupported
schema versions and destination reuse. Recovery tests cover duplicate or
malformed register keys, invalid row scopes, register/database identity,
non-DELETE journals, unsupported schemas, malformed retention, row-budget
refusal, and rollback preservation. Restore tests cover direct confirmation
and fingerprint preconditions, register mutation after reconciliation, CLI
success/discrepancy statuses, aggregate-only output, and staging cleanup.
Rehearsal tests exercise duplicate, mismatched, unblinded, and consent-invalid
review sheets plus message-free failed-stage/CLI reporting.

The test suite also now derives two repository paths from `__file__` instead
of a developer-specific absolute checkout. That removes cross-worktree module
leakage during full-suite verification without changing production behavior.

The full isolated run recorded 1630 passed, 66 skipped, and 93.83% coverage.
The enforced floor remains 92%. No real SMS, production source, model
artifact, dataset, API contract, threshold, dependency, release, deployment,
real backup drill, consent evidence, countersign, collection, or field
evaluation changed.


## 21. 2026-12-02 — Input-integrity contract coverage

Focused synthetic contracts now cover artifact sidecar, integrity-hash, and
directory-hash failure behavior; corpus role/schema/provenance/budget
refusal; and exact PII detection/redaction boundaries, including overlap
coalescing, placeholder suppression, URL punctuation, and ordinary-date or
amount false-positive controls. `src/artifact_integrity.py` and
`src/corpus_audit.py` are each 99% covered; `src/privacy/scrub.py` is 100%.

The full isolated suite passed 1643 tests with 66 skips and 93.93% coverage.
The enforced 92% floor is unchanged. These are synthetic engineering checks;
they do not establish real-world privacy, robustness, detection performance,
collection approval, release readiness, or deployment evidence.

## 22. 2026-12-02 — Evaluation-gate contract coverage

Extended the synthetic `public_evaluation` contract suite across malformed
pre-registration inputs, annotation/subgroup gate validation, development-split
provenance and chronology, coverage/model provenance blockers, private report
immutability, sealed-attempt refusal, model-load and uncertainty failures, and
CLI success/blocked output. `src/public_evaluation.py` coverage rose from 88%
to 99%; the remaining paths are defensive guards or the module entry point.

The full isolated suite passed 1654 tests with 66 skips and 94.93% coverage.
The enforced 92% floor is unchanged. These are synthetic engineering checks
only: no real evaluation, participant data, sealed-test opening, model
promotion, release, deployment, or field-performance claim is established.

## 23. 2026-12-03 — Program gate readiness tooling

The 18-month program now has a machine-checkable gate index rather than only a
prose table. `docs/program-status.json` records G0-G7, their status, target,
signer, review date, and evidence paths; `scripts/check_program_status.py`
requires a `met` gate to cite dated evidence that exists under `docs/`, rejects
missing/duplicate/unknown gates, and compares the manifest with the gate table
in `PROGRAM_18M.md`. `make check-program-status` runs it locally and in the
Python quality CI legs.

The unsigned G1b slate now has a machine-readable companion,
`docs/templates/g1b-decisions.json`, seeded with the same proposed values and
no decisions. `scripts/check_g1b_decisions.py` validates every proposal and
amendment against the evaluator's own rules, reports the nine pending fields,
and refuses to treat a proposed value as decided. `make g1b-status` is the
advisory check; `make check-g1b` is the owner/reviewer completion check and is
deliberately not a CI gate while the slate is unsigned. `--apply` writes only a
candidate under `build/` and never rewrites the evaluation template.

The disposable recovery rehearsal now runs two backup cycles across a
withdrawal, records both fixture fingerprints and timings, demonstrates that
the stale pre-withdrawal snapshot is reconciled before export, and writes a
message-free report. The report is indexed at
`docs/benchmarks/backup-recovery-drill-20261203.md`. No real store, message,
identifier, model, or participant data was used.

Verification: pytest 1685 passed, 66 skipped at 94.93% coverage (above the
92% floor; branch rebased onto origin/main after #103/#105 merged); ruff
check and format clean on all 246 files; mypy clean on 54 source files;
`make check-program-status` exit 0; `make g1b-status` exit 0 with 9 pending;
`make check-g1b` exit 1 (expected unsigned state, deliberately not a CI
gate); `make rehearse-backup` exit 0 with a message-free JSON report;
`make check-api-contract` and `make check-docs-drift` exit 0;
`npm run test:modules` passes. No
gate status, countersign, model artifact, dataset, API contract, threshold,
dependency, release, or deployment changed.
 (docs: record the program gate readiness slice)
