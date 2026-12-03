# Optional local message donations

Donation intake is a separate, optional local workflow. Prediction and analysis
continue to process messages in memory; donation storage stays **disabled by
default**. This page describes the implementation, not a legal determination
that any particular collection is lawful.

## Presentation note

The donation page shares the detector's design tokens (`tokens.css`, added
2026-11-28) with the same Editorial material as the main interface; the
restyle is presentational only — consent gating, notice version, PII
rejection, withdrawal, and export behavior are unchanged.

## Enable only for a reviewed local service

Before enabling collection, the project owner must complete and sign the
pre-collection go/no-go record in [`DATA_COLLECTION.md`](DATA_COLLECTION.md)
after qualified privacy/legal review. Resolve controller/contact, lawful
basis, access, retention, withdrawal, backup deletion, and incident handling;
appoint a data steward, two independent labelers, and a separate sealed-test
custodian. An unresolved item keeps collection off. The form is disabled unless both
`SMSD_DONATIONS_ENABLED=1` and `SMSD_DONATIONS_OPERATOR_CONTACT` are set. The
contact is shown on both the form and notice. The optional settings are:

| Setting | Default | Purpose |
|---|---|---|
| `SMSD_DONATIONS_ENABLED` | off | Explicitly enables the page and API routes |
| `SMSD_DONATIONS_OPERATOR_CONTACT` | empty | Required contact displayed to donors; without it collection stays off |
| `SMSD_DONATIONS_PATH` | `data/donations/donations.sqlite3` | Local SQLite file path |
| `SMSD_DONATION_RATE_LIMIT_PER_MINUTE` | `5` | In-process per-client donation request limit |

The app has no authentication. CORS does not provide access control. Donation
routes accept only loopback clients and literal loopback Host authorities.
Browser requests with an Origin must match that authority and scheme; cross-site
writes are refused. The intake is unavailable when `SMSD_ENV=production`. Keep it on localhost without a public reverse proxy;
do not expose or deploy the intake publicly. Run the service with
`python -m api.cli` / `smsd-serve`. Withdrawal IDs are sent in a JSON body,
not a URL path; the CLI disables Uvicorn access logs for a single sanitized
log stream.

## Consent and processing sequence

The form uses version [`privacy-notice.md`](privacy-notice.md),
`2026-11-01-v4`. It requires two separate affirmative choices: consent to local
human review/labeling, and confirmation that the submitter is authorized to
share the message. The form says to submit only messages sent directly to the
donor or written by them. Do not solicit another person's private conversation,
live codes, credentials, or complete sender details. A third, **optional and
unchecked** choice separately allows the message to be considered for future
model research, including training or evaluation. The server records each
choice, the notice version, and its own UTC consent timestamp. A request without
review consent or sharing authorization is rejected. A message with review-only
consent cannot be used for model research. Earlier notice versions remain as
recorded; they are never silently relabeled as version 4.

Message text is length-bounded and screened with the strict PII scanner before
SQLite storage. The storage layer repeats that check, and review export screens
again. If likely PII appears, the API rejects the submission and returns only
the flagged spans needed for manual redaction. The form returns keyboard
focus to the message field, associates it with the error list, and clears the
stale finding state when the donor edits. URLs are flagged; the scanner can
miss information, so donors must review and redact messages themselves.

The form collects only message text, an optional `spam`/`ham` hint, an optional
language code, consent choices/version/time, and a random withdrawal ID. It does
not request names, phone numbers, email addresses, account numbers, contact
lists, or sender identifiers. Donor hints are never shown in the reviewer
export and are not ground truth. Submissions are held for local review and are
not automatically used in training, evaluation, analytics, or model updates.
Never submit a live OTP, password, credential, someone else's private
conversation, or full sender details.

The response shows a withdrawal ID in the page only. The page does not put it or
the SMS in localStorage, sessionStorage, caches, or analytics. Copy or note the
ID somewhere private if you may withdraw later; after reopening the page, paste
it into the withdrawal form. Losing the ID means the service cannot recover it.
Withdrawal erases the stored message, label hint, and language, vacuums the
database, then keeps only a content-free tombstone until its 90-day expiry. The
app purges expired rows on the next donation database access. Active records
expire 90 days from consent. The operator must delete backups on the same
schedule. The database is not encrypted by the application; keep it on an
encrypted, access-controlled device and outside cloud-synced folders. The v1 to
v2 database migration marks previous rows as lacking the new sharing and model
research choices; those legacy rows are excluded from reviewer export.

## Export for independent review

The operator may export a new CSV outside the repository or into ignored
`data/donations/` storage:

```bash
make export-donations OUTPUT=/secure/local/review-staging.csv
# Or choose the database explicitly:
make export-donations DATABASE=/secure/local/donations.sqlite3 OUTPUT=/secure/local/review-staging.csv
```

The command prints aggregate counts only, refuses to overwrite, and refuses a
destination inside tracked repository paths. It omits withdrawn, expired,
unauthorized, and newly PII-flagged rows. File and directory permissions are
restricted where the filesystem supports POSIX modes. Formula-like values are
prefixed as text in the CSV so spreadsheet software does not evaluate donated
messages as formulas. The CSV is a **review
staging export**, not a model dataset: `label` is blank, `review_status` is
`pending_review`, no donor label hint or model prediction is included, and
`eligible_for_modeling=false`. It cannot be loaded as training/evaluation
ground truth. Reviewers work independently without model outputs or donor
hints. Only a separate consent-register-verified, independently adjudicated,
campaign/time-separated batch may pass [`DATA_COLLECTION.md`](DATA_COLLECTION.md)
and enter research use. Keep exports/backups private and outside Git and public
CI.

Campaign grouping uses message/campaign evidence rather than sender IDs to
reduce leakage. It cannot prove contributor-level independence. The repository
sets no real-study sample-size target; coverage and uncertainty criteria must be
justified and registered before the sealed test is opened.

## Philippine Data Privacy Act considerations

The Data Privacy Act of 2012 (Republic Act No. 10173), its Implementing Rules
and Regulations, and National Privacy Commission issuances may apply to
processing message content and identifiers. The operator must assess the role
of personal information controller/processor, the purpose, the appropriate
lawful basis, transparency, proportionality, safeguards, retention, data
subject requests, and any applicable registration or breach duties. This code
does not establish legal compliance; obtain qualified privacy/legal review for
the deployment and actual dataset.

**Public availability is not consent.** The NPC's 2026 Advisory No. 2026-01
states that publicly available personal data do not become consent for
processing beyond purposes reasonably contemplated, and that scraping must
still satisfy DPA obligations and a suitable lawful basis. **Scraping public
pages is not automatically exempt** from the DPA. A license answers a separate
copyright/contract question; it does not by itself answer privacy or data
protection requirements. Review each dataset's terms and collection context
before downloading, processing, or redistributing it. In this repository the
Kaggle corpus is documented as CC BY 4.0, but it is one person's inbox and has
not yet been fetched or evaluated. The merged
`DATA103_filipino_spam_detection` corpus remains **blocked**: its Space-level
MIT tag coexists with upstream CC BY 4.0, CC BY-NC-SA 4.0, and BSD 3-Clause
sources. The merged message rows' provenance, authorization, and compatible
downstream terms are unresolved. See
[`data/external/README.md`](../data/external/README.md) and
[`evaluation.md`](evaluation.md).

Primary references: [Republic Act No. 10173 (Official Gazette)](https://officialgazette.gov.ph/2012/15/republic-act-no-10173),
[Data Privacy Act Implementing Rules and Regulations (NPC)](https://privacy.gov.ph/implementing-rules%20regulations-data-privacy-act-2012/),
[NPC Circular No. 2023-04, Guidelines on Consent](https://privacy.gov.ph/wp-content/uploads/2023/11/NPC-Circular-No.-2023-04_Guidelines-on-Consent_07Nov2023.pdf),
[NPC data-subject rights](https://privacy.gov.ph/data-subject-rights/),
and [NPC Advisory No. 2026-01 on scraping publicly available personal data](https://privacy.gov.ph/wp-content/uploads/2026/04/SGD_A_1.pdf). RA 10173 §11 addresses purpose limitation and retention, §12 sets lawful-processing criteria including consent, and §16 describes data-subject rights; the IRR elaborates transparency, legitimate purpose, proportionality, and revocable/time-bounded consent. The operator must assess how these rules apply; the software does not make that legal determination.

### Donation request boundary and availability

Consent values must be actual JSON booleans, not strings or numbers. Duplicate
JSON keys and nonfinite JSON constants are rejected. The literal loopback
authority must be well formed; conflicting or duplicate browser authority
headers and non-same-origin Fetch Metadata on writes are refused. Local CLI
requests may omit browser headers. These controls are not authentication and
do not authorize public collection.

SQLite operations run outside the async request loop while retaining the
write-admission slot until the operation finishes. Storage failures return
a generic 503 without private exception details. An uncertain response is
not proof of rejection: do not automatically resend a donation. The browser
guard prevents simultaneous submissions. A new optional 32-character opaque
submission key provides durable idempotency across worker/process restarts.
An exact retry returns the original withdrawal ID and does not refresh consent
or extend retention. A different payload or withdrawn record returns a generic
409; withdrawal does not recreate the message. The database stores only a
hash of the random key, never a message fingerprint or raw submission key.
Key hashes are purged with their donation rows after the retention period;
idempotency is therefore bounded by that period. Legacy unkeyed clients remain
supported but must not assume safe retry. The browser keeps the key and pending
choices only in memory, refuses changed retries after uncertain outcomes, and
never retries automatically. Reloading loses that state: consult the operator
before repeating the donation. Version 3 adds the nullable key hash and unique
index; exported review CSV format remains version 2.


### Retention maintenance and recovery (local only)

Run `python -m scripts.maintain_donations --database /private/donations.sqlite3`
against the explicitly selected existing database, including on days with no
intake. A purge commits with SQLite secure_delete enabled. Optional
`--compact` separately attempts VACUUM; exit 1 means purge committed but
compaction needs another maintenance window. Exit 2 means maintenance was
refused. Avoid concurrent collection during planned maintenance. Neither
SQLite secure_delete nor VACUUM guarantees physical erasure of filesystem
snapshots, SSD blocks or backups.

Run `python -m scripts.rehearse_donation_recovery` for the disposable
fictional backup/restore test. A pre-withdrawal backup really can restore
withdrawn content: never reopen a restored store for intake or export until
the custodian has reconciled it with current consent, withdrawal and expiry
records, verified integrity, and removed expired copies. If the current
register is unavailable, quarantine the restore; do not assume active consent.
The rehearsal uses no actual data, does not restore an operator database and
does not establish that an actual backup is safe. Record the operator's
maintenance results privately without message text or receipt IDs.

The report includes backup and isolated restore durations for the disposable
fixture. The drill verifies the v4 notice, the 90-day retention interval, a
maintenance purge after simulated expiry, and restore refusal after the stale
fixture backup is removed. Keep these timings with fixture evidence. Record
the actual backup cadence, timed restore and withdrawal-deletion procedure
separately with the appointed custodian before closing G2.

While a donation submission is in progress, its text, choices and withdrawal controls are temporarily disabled, then restored for keyboard access. An invalid receipt is an uncertain outcome. A later validation rejection cannot erase the pending key if an earlier outcome was uncertain; resolve that request with the operator instead of starting a different submission. The live status explains this distinction. A page reload still loses the in-memory retry state.

### Reconcile an earlier private review export before reuse

Run `python -m scripts.verify_review_export --database /private/current.sqlite3 --export /private/review.csv` against the **current authoritative** store, not an unverified restored backup. Add `--require-model-research` before a research preparation step. The check opens the existing database read-only, matches all spreadsheet-safe export fields, rejects duplicates, missing/expired/withdrawn rows, changed content and insufficient research consent, and reports only aggregate counts. Exit 0 means a nonempty matching snapshot, 1 means blocked, and 2 means unreadable/unsafe input. It is not proof of actual consent or authorization. Coordinate with the custodian, repeat immediately before reuse, and quarantine stale exports; no automatic deletion of external copies occurs. A withdrawal after the check can invalidate the snapshot. The synthetic end-to-end rehearsal exercises this gate before independent review and after a fictional withdrawal.

### Guarded v4 worksheet consumption

For current-notice local donations the label importer requires both `--current-database /private/current.sqlite3` and `--review-export /private/review.csv`. It checks every unmodified staging row against the authoritative store and binds accepted worksheet content, language, notice and consent dates to that snapshot while holding a short SQLite write reservation through exclusive CSV publication. A stale, changed or research-ineligible export is refused; a competing withdrawal waits or returns a retryable storage error. Never hold a reservation during human review or training. Derived copies are still revocable: the custodian must reconcile again before further processing and quarantine/delete affected private copies after withdrawal or expiry. Earlier notice imports retain their historical register-only compatibility; do not use that route for v4 donations. This is not approval of the notice, consent or backup freshness. The database connection verifies DELETE journal mode and secure_delete rather than assuming PRAGMA requests took effect; inaccessible filesystem backups are not securely erased by this check.


### Reconciliation at downstream intake consumption

Guarded worksheet imports carry a private, domain-separated SHA-256 donation
record digest. The digest is linkable private metadata, not an anonymous
identifier or a replacement for the legal consent register. The raw withdrawal
receipt is not added to the intake schema. Keep all derived CSVs private.

For a v4 or donation-linked batch, use the current authoritative store and
unmodified private review export at each subsequent intake import:

```sh
python -m src.import_consented --input /private/intake.csv \
  --current-database /private/current.sqlite3 \
  --review-export /private/review.csv --output-dir /private/imported
```

Old v4 intake without linkage must be regenerated from the original worksheet
and current eligible review export. A withdrawal, changed record, missing
linkage, or non-DELETE journal blocks use. Explicit local Python dataset reads
can provide the same two paths to `load_dataset`; ordinary training and
split commands refuse linked/v4 input until an authorized research workflow
passes current-store context. This keeps generic training and sealed evaluation
entry points closed for these inputs. A successful read does not authorize a
later training run or release, and a stale restored database remains
indistinguishable from a current store without custodian reconciliation.

Never remove linkage or change notice metadata to bypass these checks. Historical
register-only inputs retain their separate consent-register policy. Before any
further reuse, reconcile current consent and withdrawals, remove stale copies
under the custodian's control, and repeat the check. No physical backup erasure
or real field approval is implied.


Review export publication now holds a bounded SQLite write reservation through
exclusive file creation. It refuses exports beyond 20,000 candidate rows or
50 MiB, and refuses a staged snapshot if an included donation expires before
publication. Concurrent withdrawals may wait or receive a retryable storage
error while the export finishes. An already-published file can still become
stale immediately afterward: recheck at consumption and remove stale copies
according to the independent consent and withdrawal register.


### Offline restore reconciliation

Keep a restored copy offline, with collection, review, exports and model
processing disabled. The custodian must independently reconcile the current
legal consent and withdrawal register, including records newer than the
backup. In an owner-only directory, prepare an owner-only JSON register:

```json
{"schema_version": 1, "as_of_utc": "<actual current UTC ISO timestamp>",
 "complete": true, "active_record_digests": []}
```

The empty array is valid only when the independent current register confirms
that no donation remains active. Use the domain-separated digest computed by
`src.review_reconciliation.donation_record_digest` for each approved active
receipt. Do not derive this list from the restored snapshot. This private
linkage is not anonymous and must not be published. The register must be at
most 15 minutes old at reconciliation; this is an operator freshness guard,
not proof of authenticity or consent.

```sh
python -m src.donation_recovery --database /private/isolated-restored.sqlite3 \
  --current-register /private/current-register.json --confirm-isolated-restore
```

The command checks integrity, schema, journal mode and secure deletion; it
transactionally purges expired rows and tombstones unapproved active rows,
retaining their original retry-key hashes until the original expiry. It
never resurrects withdrawn records or creates missing records. Missing or
ineligible approved records return exit 1; malformed input or failed
reconciliation returns exit 2. Exit 0 means the supplied register matched
the surviving active set, not that the store is authorized to reopen.
All outcomes leave the restore quarantined. Reconcile missing newer
donations, missing retry tombstones, current consent and external copies
independently before any authorized return to service. Delete stale exports
and inaccessible-backup copies according to the custodian's retention and
recovery policy; the tool cannot verify their erasure.


For mixed review-only and research-consented staging exports, a guarded import
requires research consent on the selected donation digests only. Every row of
the original export must still match the current store; regenerate it after
any withdrawal or expiry rather than editing the file. A final wall-clock
retention check runs immediately before the atomic intake link is created.
Supplying current-store context without linkage is refused rather than treated
as a historical register-only input. These checks serialize short publication
operations, not human review or subsequent training.


A schema-v1 membership register cannot establish model-research permission:
reconciliation conservatively removes any surviving research permission.
To preserve a previously granted permission, the independently verified
register must use schema v2 with `active_records` instead of
`active_record_digests`, mapping each active donation digest to a literal
boolean for current model-research consent. The other fields stay unchanged.
A true value never upgrades a review-only stored donation; false revokes
research use. Review/sharing withdrawal still requires removing the digest
from the complete active set. Recovery additionally rejects retention
extensions beyond 90 days and scrubs residual content in existing tombstones.
Neither schema authenticates itself, nor authorizes resuming the service.


Coverage reports for v4 or linked intake now require the same current-store
arguments as import. They fail closed if technical preflight or reconciliation
fails and check duplicate donation linkage across all linked input batches.
The status report also includes aggregate campaign concentration and legitimate
language/category intersection counts. These are private diagnostic counts,
not independent donors, sampling weights, or evidence of representativeness.
Historical coverage-only inputs remain supported with explicit limitations.


Chronological split preparation accepts explicit current-store context
(`--current-database` and `--review-export`) for v4 or donation-linked
inputs. It rechecks current eligibility at publication, stages complete
private outputs, publishes exclusively, and publishes the manifest last.
This does not authorize creating or opening an actual sealed evaluation;
obtain custodian approval first. A process crash can leave uncommitted
outputs in either private directory: quarantine them, verify absence of the
completed manifest and remove them before retrying. A later withdrawal
invalidates affected derived batches; do not alter the frozen manifest or
open a sealed evaluation to investigate. Reconcile via the independent
custodian under the approved procedure.


An approved, independently separated **development** member of a newly
prepared linked split may be used for the aggregate-only comparison:

```sh
python -m src.development_study --role consented_development \
  --development /private/dev/consented-development-<source-prefix>.csv \
  --split-manifest /private/dev/consented-split-<source-prefix>.json \
  --approved-manifest-sha256 <independently-approved-manifest-sha256> \
  --approved-sha256 <independently-approved-development-sha256> \
  --current-database /private/current.sqlite3 --review-export /private/review.csv \
  --confirm-independent-development
```

The development member must match the manifest, its membership and an
independently approved digest. The sealed member is not read. The study
checks current-store consent before fitting and again before returning
aggregate output, rejecting later withdrawal/expiry; no database lock
is held during the fit and computation already performed cannot be undone.
No model is persisted, no threshold is selected, and no release is authorized.
The approval flag is an operator assertion, not authenticated governance
evidence. Do not run this with real records without the requisite approvals.


Use `python -m scripts.export_donations --database /private/current.sqlite3 --output /private/research-staging.csv --research-only`
for a custodian's research-eligible staging snapshot. Filtering occurs inside
the reserved SQLite query, before message encoding and row-budget accounting.
The file still contains raw withdrawal receipts and must not be distributed
to research reviewers. Review-only consent never authorizes research.
For schema-v2 recovery, supply `--approved-register-sha256` obtained
independently from the authorized custodian after verifying the complete
current register. The command checks the exact bytes and rereads the register
before commit, refusing changes or expiry. A digest does not authenticate
consent or the custodian; do not derive the approved digest from the same
untrusted input. Legacy schema v1 still downgrades research permissions.


### Receipt-free research review

After the authorized custodian has prepared a research-only export, prepare
two independently delivered blank reviewer sheets using:

```sh
python -m scripts.prepare_research_review --database /private/current.sqlite3 \
  --research-export /private/research-staging.csv --output /private/reviewer-a.csv \
  --confirm-approved-review
```

Repeat for reviewer B with a new destination. Each sheet contains a private
`donation_<digest>` pseudonym, spreadsheet-safe message, language and blank
assessment fields. It does not carry raw withdrawal receipts, donor hints,
other reviewer decisions or scores. A mixed, stale or expired export is
refused. A separate consent-register and approval check remains mandatory.
The coordinator assembles the master worksheet and separate outcome sidecar
using the same pseudonym as record ID; the independently verified consent
register must be keyed by that pseudonym too. The importer resolves it
against the custodian-only current export and verifies content and consent,
without adding a raw withdrawal receipt to the intake. Keep the pseudonym
private; it is linkable rather than anonymous. Never distribute the
authoritative database or raw staging export to independent reviewers.
These files remain subject to withdrawal and retention; reconcile before
each handoff/use and quarantine outdated copies. Do not use real data until
the requisite consent, governance and reviewer approvals are in place.


The fictional study rehearsal now prepares separate receipt-free reviewer
sheets using the installed research-review module, omits a generated
review-only record, checks linked intake and verifies that subsequent
withdrawal blocks both linked consumption and a fresh handoff. The separate
disposable backup rehearsal calls the actual scope-aware recovery function
and confirms research consent downgrade and retry tombstones. No actual
participant or sealed field data are used. For linked batches, use canonical
YYYY-MM-DD UTC consent/retention dates and explicit timezone-bearing
ISO 8601 received timestamps (when supplied); ambiguous or timezone-free
chronology, duplicate linkage, and retention beyond 90 days are refused.
Historical register-only input parsing is unchanged.


### Reconcile a previously distributed reviewer worksheet

Use a fresh research-only custodian export, never a restored store of
unverified currency:

```sh
python -m scripts.prepare_research_review --database /private/current.sqlite3 \
  --research-export /private/current-research.csv --verify-worksheet /private/reviewer-a.csv
```

The check binds each pseudonym, message and language to a current eligible
record; a partial sheet may be reconciled against a fresh larger export.
It rejects changed, duplicate, expired, withdrawn or review-only records,
including changes to worksheet bytes during the check. Only aggregate counts
are emitted. Assessment fields remain unverified; independent adjudication
is still required. On refusal, quarantine the entire sheet and coordinate
with its custodian before any further use. This does not erase distributed
copies or establish future eligibility. Recovery now also reports a missing
approved research scope separately from missing active membership, returning
exit 1 for either discrepancy without ever granting new permission.


Private export, handoff, import and split publication now share an exclusive
same-directory publication helper that removes its temporary link and syncs
the containing directory on POSIX. A reported sync failure attempts to roll
back only the file it just linked. Abrupt termination or a filesystem that
does not honor durability guarantees can still leave an orphan: stop the
custodian process, isolate the directory, and reconcile or quarantine its
contents before reuse. No automatic deletion of unrelated or sealed files
is performed. The split manifest is still published last. Export and
reconciliation also refuse malformed or extended stored retention timestamps
and read-only reconciliation rechecks expiry at the end of its scan.


Linked development studies additionally require `--approved-manifest-sha256`
from the independent custodian. The manifest and development bytes are both
checked before fitting and reread before returning aggregate results.
Membership counts and sealed-member metadata are checked without opening
the sealed file. A changed manifest or development derivative suppresses
the report; this does not undo computation or prove independent approval.
Withdrawal acknowledgments in the local UI now require the expected JSON
status. An HTML or unexpected success response remains uncertain; the
receipt is preserved for a deliberate retry or operator contact.


The generic dataset loader now reparses consent-bearing CSV bytes with the
strict intake parser before interpreting their labels or provenance. Exact
duplicate headers, ragged records and relabeling consent-bearing records as
public or synthetic are refused. The public/synthetic audit and development
entry points likewise refuse consent-marker columns. This is defense in depth,
not detection of a deliberately stripped or falsified provenance history;
the independent custodian must still verify origins and approved fingerprints.


### Bounded private backup (operator-only)

After explicit approval and retention maintenance, in an isolated owner-only
custodian workspace use `python -m src.donation_backup --database /private/current.sqlite3 --output /private/backup.sqlite3 --confirm-authorized-backup`.
The tool reads one DELETE-journal SQLite snapshot without migrating or
mutating the source, checks membership and SQLite integrity, fingerprints
the private copy and publishes exclusively. It refuses an expired snapshot,
over 100,000 records, over 256 MiB of database pages, or a copy exceeding the
15-second progress budget. The copy budget does not bound every filesystem
or SQLite integrity-check call. These are conservative backup safeguards,
not real storage sizing or recovery-time objectives. The existing review
export and register limits are unchanged. The snapshot may contain private
messages and retry tombstones; the SHA-256 digest is private audit evidence,
not authentication. A snapshot can become stale immediately after release.
Never serve it, export from it or treat it as current consent without
independent recovery reconciliation. The disposable recovery rehearsal uses
this same backup implementation and only fictional records.


For a stopped, dedicated interrupted-publication workspace outside the
repository, `python -m src.privacy.quarantine --workspace /private/interrupted --quarantine-root /private/quarantine --confirm-isolated-workspace`
moves the entire directory into a fresh owner-only quarantine container on
the same filesystem. Both the workspace and its parent must be private.
Do not select a live database directory, shared workspace or unrelated files.
This operation intentionally preserves all members, including complete files,
without reading or deleting them. If directory sync is uncertain, inspect
both locations while writers remain stopped; do not automatically retry or
restore the directory. A new custodian-approved workflow is required before
reuse. The aggregate report contains no private filenames or message content.

The local donation form also refuses redirect responses, verifies the exact
receipt acknowledgment status, notice version and retention period before
clearing the submitted message, and keeps uncertain requests under the
existing same-key retry policy. Draft Filipino permission explanations
remain subject to native-speaker and participant validation.

The fictional consented study also quarantines both stale reviewer workspaces
after withdrawal blocks reconciliation. The generated quarantine identifier
is a random operation reference for local operator records, not a donor ID.


### Verified isolated restore

Use `python -m src.donation_restore --help` for the approved-backup restore
command. Supply the private snapshot and its separately approved SHA-256,
the current independent register and its separately approved SHA-256, and
an unused output in a dedicated isolated quarantine workspace. The command
copies exact bounded bytes, refuses SQLite sidecars, checks the backup digest,
and reconciles the copy with the current register. After the last staged file
sync, the command rechecks the approved register and the earliest staged
record expiry before exclusive quarantine publication. Any missing approved
membership or research scope prevents publication (exit 1); invalid evidence
returns exit 2. A crash can leave a staged private file: isolate the whole
workspace as documented above. Neither the digest nor this procedure proves
legal authorization, independent register completeness, future eligibility,
or deletion of other copies. The rehearsal exercises this path with fictional
records only. Do not point the command at a serving database.


The generic loader and public/synthetic audit now also recognize surviving
private provenance markers (donation source, consented-private license,
local donation dataset identity, reviewer pseudonym, consent/scope fields).
A deliberately stripped derivative containing only text and labels cannot
be identified by schema inspection; independent source approval remains
mandatory. The synthetic API preflight exercises same-key replay,
research-choice conflict, review-only export exclusion, withdrawal replay
refusal and stale export reconciliation. Preflight reports use exclusive
durable publication; select a new output for every run rather than
overwriting historical evidence.

The browser now distinguishes known application rejection codes paired with
their expected HTTP status from ambiguous gateway responses. An HTML 400,
unknown JSON error, or mismatched status/code retains the in-memory same-key
retry state rather than treating the first request as definitively rejected.
No automatic retry or browser persistence is introduced.

Development recipes also report fixed-vocabulary language diagnostics and
ham-only OTP, bank-alert and delivery false-positive diagnostics, including
language strata and paired error transitions versus the unweighted recipe.
A group needs at least ten observations and five independent campaign
components to report rates; language-wide calibration also requires at
least five observations of each class. These are diagnostic disclosure and
support rules, not revised field-release gates. Small strata are marked
insufficient rather than assigned zero error. Reports remain private;
aggregate suppression does not guarantee anonymity or representativeness.

Backups also refuse invalid retention metadata, non-boolean stored scope
values, or withdrawn rows containing residual message fields. Recovery
rechecks retention after register reread, purging in-flight expirations
before commit and reporting newly missing approved membership. Review
exports reject malformed stored message, language and notice metadata.
