# Pilot measurement-definition freeze (proposal)

**Status: PROPOSED, 2026-11-30. Owner decision required before the first
donation is accepted.** This is the "freeze the measurement definitions"
item from [PROGRAM_18M.md](../PROGRAM_18M.md) section 5, Months 2-3. It is the
least glamorous item in that calendar and the one that most often turns a
month-7 dataset into an unusable one.

Message-free: no SMS content, no donor identity and no consent-register value
appears here. No participant has been contacted.

## Why this must be signed before collection

Every number in the sealed evaluation is computed from five columns -
`label`, `language`, `category`, `group`, `consent_record_id`. If two people
disagree about how a message acquires one of those values, the disagreement
becomes unauditable after the fact: the messages are the same, the counting
rules are not, and re-filing rows post hoc is exactly the tuning the gates exist
to prevent. The definitions below are therefore frozen before round one and
changed only by a dated amendment.

## Finding 1: three language vocabularies are in circulation

Read on 2026-11-30, the codebase and fixtures carry three different spellings
for the same distinctions:

| Where | Codes it uses |
|---|---|
| Ratified plan (`templates/consented-evaluation-plan.json`) | `en`, `tl`, `tl-en` |
| Donation/labeling flow (as documented by `scripts/pilot_status.py`) | `en`, `fil`, `tl-en`, `unknown` |
| Tracked synthetic fixtures (`data/raw/*.csv`) | `en`, `tl`, `taglish` |

`scripts/pilot_status.py` reports codes present in the data but absent from the
plan as a **warning and never canonicalizes them**, by design: its comment says
vocabulary re-ratification is an owner decision and "a permanent coverage gap
must stay visible instead of being silently papered over".

That is the right engineering default, and it creates a scheduling hazard.
If the round is collected under `fil`/`taglish` and the gate is read under
`tl`/`tl-en`, the coverage report shows a complete-looking round and two
language cells at zero. The failure arrives at the freeze, not at the donation
page.

### Measured, not predicted (2026-11-30 probe)

A five-row fictional probe CSV was fed to `scripts/pilot_status.py` carrying
rows under `fil`, `taglish`, `tl-en` and `tl`. Every row's message was the
literal string "fictional probe row". Observed output:

```
Language coverage: en 0/100 needed 100 | tl 1/100 needed 99 | tl-en 1/100 needed 99
Language vocabulary warning: fil, taglish (plan keys: en, tl, tl-en) - vocabulary re-ratification is an owner decision.
Warnings: duplicate_messages 4 | unrecognized_label_rows 0 | languages_outside_plan 2
```

The two rows coded `fil` and the one row coded `taglish` contributed **nothing**
to `tl`. The only `tl` row counted was the one whose code was literally `tl`.
So a round labelled in the donation flow's own vocabulary reports `tl: 1/100`
while its messages sit on disk - the "complete-looking round, cells at zero"
hazard, now demonstrated rather than assumed.

The probe also exposed two second-order defects, neither of them in
`pilot_status` itself:

- The `bank_phishing` row was accepted and silently contributed to
  `spam_top3`. Under V2 that code belongs to `scam_family`, not `category`.
- The same campaign `c002` appeared with both a spam row and a ham row, and no
  warning fired for it. The tool flags duplicate *messages*; it does not flag
  campaign *label conflicts*. Finding 3's manual near-duplicate review is
  therefore mandatory, not optional.

The probe was written outside the repository, carried no real message, and was
deleted after the run.

The coverage report now counts campaigns that contain both a ham and a spam
label. Its JSON also includes each plan language's ham and spam row and
campaign support, plus distinct campaign counts for the critical legitimate
categories. Use these aggregates to plan a steward review of grouping and
sampling. Keep mixed-label groups together during the review and record any
adjudication under the approved campaign procedure.

### Proposal V1 - choose one vocabulary, normalize on import

Three options, no default chosen by an agent:

| Option | Rule | Cost |
|---|---|---|
| **V1a** Normalize intake to the plan (**recommended**) | Import maps `fil -> tl` and `taglish -> tl-en`; unknown stays `unknown`; the mapping is versioned and reported in the run manifest | Plan unchanged; mapping must be reviewed once |
| **V1b** Amend the plan vocabulary | Owner+reviewer re-ratify language keys as `en`, `fil`, `tl-en`; fixtures stay synthetic-only | Reopens a decided gate; needs countersign date |
| **V1c** Both codes everywhere | Plan lists both; coverage sums the pairs | Two keys per cell; easier to double-count a row |

Whatever the owner chooses: exactly one canonical code per message, no cell
counted twice, `unknown` never folded into a language cell silently, and the
decision dated in `OWNER_DECISIONS.md` (a new D7 vocabulary row is cleanest).

## Finding 2: `category` carries two axes and two near-miss codes

The tracked fixtures use 33 category values. They mix two different axes:

- **legitimate-message type** from the ham branch: `otp`, `bank_alert`,
  `delivery`, `promo`, `bill`, `government`, `appointment`, `school`, `work`,
  `personal`, `personal_taglish`, `community`, `telco_notice`, `ewallet_receipt`
- **scam family entries** from the spam branch: `bank_phishing`, `delivery_scam`,
  `prize_scam`, `loan_scam`, `job_scam`, `investment_scam`, `romance_scam`,
  `impersonation_scam`, `load_scam`, `ewallet_phishing`, `parcel_scam`,
  `otp_theft`, `otp_social_engineering`, `government_impersonation`,
  `government_subsidy_scam`, `relative_scam`, `sim_registration_scam`,
  plus the generic `legitimate`

That single column is used for two incompatible jobs: the critical
false-positive gates read ham rows by legitimate type, and `spam_top3` ranks
spam rows by scam family. The near-misses are the hazard - `delivery` vs
`delivery_scam`, `otp` vs `otp_theft`, and `government` vs
`government_impersonation` differ by one suffix and mean opposite things for a
false-positive rate set. One mis-filed row moves support from the gated cell
into the spam ranking, silently, in both directions.

### Proposal V2 - split the axis and award the codes

1. **Two columns, not one.** `category` keeps legitimate type only
   (`otp`, `bank_alert`, `delivery`, `promo`, `bill`, `government`, `personal`,
   `work`, `school`, `community`, `telco_notice`, `ewallet_receipt`,
   `appointment`, `unknown`); a new `scam_family` column holds the spam branch
   (`bank_phishing`, `delivery_scam`, `prize_scam`, `loan_scam`, `job_scam`,
   `investment_scam`, `romance_scam`, `impersonation_scam`, `load_scam`,
   `ewallet_phishing`, `parcel_scam`, `otp_theft`, `otp_social_engineering`,
   `government_impersonation`, `government_subsidy_scam`, `relative_scam`,
   `sim_registration_scam`, `other`, `unknown`).
2. **Filing rule.** A message is filed by what it *is*, never by who sent it or
   what it looks like: a legitimate bank notice is `bank_alert` even if it
   contains a link and a peso amount, and a bank-impersonation scam is
   `bank_phishing` even if it was sent by the real short-code number. Sender,
   link presence, amounts and urgency are never filing criteria. This is the
   rule that keeps the false-positive set honest.
3. **Tie-break, in order.** (a) the category the message's own words name;
   (b) if it names none, the category the donor's hint names, but only as a
   *filing* convenience and never as ground truth; (c) `unknown`. Ties are
   never broken by model score or by which cell needs support. Where two
   labelers file differently, the adjudicator decides and records which rule
   applied.
4. **`spam_top3`** stays computed from the data on every run - the top three
   spam rows' `scam_family` values by count, alphabetical tie-break, sum
   compared to 300. It is not a code anyone assigns.
5. **`legitimate`** disappears as a category. It was an axis-mixing label;
   legitimate rows already carry a legitimate type, and rows whose type is
   unknown carry `unknown`.

Schema impact: `consented_data.REQUIRED_COLUMNS` currently has `category` only.
V2 adds `scam_family`, so it lands as a schema-version change with a migration
note, not a quiet column. That is an implementing change after signature.

## Finding 3: campaign group must never be derivable from the donor

`group` is the clustering unit for intervals and the separation unit between
development and sealed data. `src/dataset_schema.make_group_key` derives a key
from content, which is correct for synthetic templates and wrong for consented
data if it is exposed to anyone but the steward.

Proposal V3: the steward assigns each real campaign an opaque sequential group
label (`c001`, `c002`, ...) in a restricted register, in order of first
appearance, with no donor/sender/time component. Contributors never learn their
group label; it never appears in a donor-facing export. Template-family
similarity (identical wording with substituted variables) folds into one
campaign group; a manual near-duplicate check happens before sealing, and
disagreements are recorded rather than averaged.

## Finding 4: the remaining definitions worth writing down once

| ID | Definition | Proposed default | Why it is not obvious |
|---|---|---|---|
| V4 | Unresolved/ambiguous rows | Stay out of every dataset and out of every count; reported only as an unresolved backlog | HUMAN_REVIEW already says excluded; the counting consequence is not stated |
| V5 | Duplicate policy | Exact and normalized duplicates are removed **before** pooling; coverage counts post-dedup rows; the number removed is reported | `pilot_status` warns that raw counts include duplicates and duplicates are what are relied upon here |
| V6 | Chronology | Order by `received_at` when present, else `consent_date`; equal timestamps tie-break on `record_id` hash, never on label | A chronological split must be reproducible from files, seeds are documented elsewhere |
| V7 | Confidence mapping | Donor `labeling_confidence` is **not** reviewer confidence; reviewer bands are `low`/`medium`/`high`; adjudicated `low` is rejected at intake | Ledger note: needs an owner decision |
| V8 | Critical-category support | Counted from `ham` rows only; spam rows never enter a false-positive denominator | `pilot_status` limitation, easy to regress |
| V9 | Group count | Distinct non-blank `group` values; blanks excluded rather than accumulated as one group | A blank group must not succeed as "one campaign" |
| V10 | "Donor" | Distinct `consent_record_id`; one person with two IDs counts twice, and that limitation is disclosed | Linked to the documented no-contributor-linkage caveat |

## Pre-flight check the steward can run before the first donation

1. Confirm the intake CSV headers equal `REQUIRED_COLUMNS` (or the versioned
   superset in V2).
2. Confirm every `language` value is one of the chosen canonical codes,
   and every `category`/`scam_family` value is in the closed list above.
3. Run `python -m scripts.pilot_status <private intake CSV>`. Resolve any
   `Language vocabulary warning` against the approved definitions before
   collecting.
4. `make rehearse-consented` and `make pilot-preflight` still pass
   (they do, on 2026-11-30, see
   [benchmarks/repository-parity-20261130.md](../benchmarks/repository-parity-20261130.md)).
5. Record the chosen codes, the mapping version and the date in
   `DATA_COLLECTION.md`; paste this file's V1-V3 rows into `OWNER_DECISIONS.md`
   as the decisions they are.

## Decision record

| ID | Decision | Owner | Reviewer | Date |
|---|---|---|---|---|
| V1 | Language vocabulary: a / b / c, plus the normalization map | [ ] | [ ] | |
| V2 | Split `category` and `scam_family`; filing rule; tie-break | [ ] | [ ] | |
| V3 | Opaque steward-assigned campaign group labels | [ ] | [ ] | |
| V4-V10 | Proportion defaults above | [ ] | [ ] | |

**Not decided here.** No count in this file is coverage, no choice here changes
a ratified gate, and nothing here may be cited as Philippine performance. Until
signed, the plan's month-4 collection is not ready to start - not because
permissions are missing, but because the counted vocabulary is.
