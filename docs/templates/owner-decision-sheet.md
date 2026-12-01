# O1-O3 decision sheet (owner, one sitting)

**2026-12-01.** Companion to [owner-readout-checklist.md](owner-readout-checklist.md)
(state) and [owner-gate-dossier.md](owner-gate-dossier.md) (material). This page
asks only what the owner must decide, one row each, with a default if nothing
moves. Nothing here is an agent decision; the right-hand column is mine to fill in
when you answer.

Each row can be answered with: **yes / yes-with-change / no / defer-to [date]**.
"Defer" is a real answer and gets recorded as one. Silence is not: it leaves the
default, and the default says so.

## O1 - Who reviews the consent terms

**Decision.** Name one person, or two in parallel.

| Option | Meaning | Consequence |
|---|---|---|
| A person by name | Approach them this week with the packet | O3 can close by 2027-01-31 if they say yes |
| Two people in parallel | One signs, one reads; second reader recorded | Survives one "no"; costs one message |
| Defer to [date] | Record the deferral in the roadmap progress log | O3 slips; all later gates slip with it |
| Decline the round | Dated owner decision that consented collection will not happen | Plan's outcome **B** becomes the standing position |

The default if nothing is chosen by **2027-01-31** is "decline the round"
(outcome B), because G1 cannot close without a signature.

Fill in: __________

## O1a - Independence screen for that person

The reviewer must not be a contributor, a relative or household member of the
owner, or paid contingent on a favourable answer. Record which applies:

- contributor to the repository? yes / no
- relative, partner or household member? yes / no
- payment or employment contingent on the answer? yes / no

If any answer is yes, the countersign is still possible but must be recorded as
a *disclosed near-conflict* in `OWNER_DECISIONS.md`. A hidden one destroys the
countersign's value.

Fill in: __________

## O2 - Recruitment kit: approve, or name the changes

The kit is [pilot-recruitment-draft.md](pilot-recruitment-draft.md). The twelve
checks are in the dossier, section O2. Three of them are owner decisions rather
than reviews:

| Check | Question | Default if unchanged |
|---|---|---|
| 1 | Does it ask only for expired or masked messages? | yes; that is what it says |
| 5 | Does it avoid promising benefit? | it says the tool works whether or not someone donates, which is honest; keep |
| 7 | Does it avoid implying public research? | it does: no public recruitment, personal network only |

Fill in: approve / changes list __________

## O3 - Countersign and the G1b fields

| Item | Proposed | Decision |
|---|---|---|
| D1 interval widths | precision 0.10, recall 0.15, f1 0.12, FPR 0.10, FNR 0.15 | accept / amend / decline |
| Coverage minimums | 100 per language; 150 per critical legitimate category; 300 across the top three spam categories | accept / amend / decline |
| Sealed campaign groups | 12 | accept / amend / decline |
| Minimum valid cluster fraction | 0.80 (validator wants 0-1) | accept / amend / decline |
| Cluster lower bounds | precision 0.85, recall 0.80, f1 0.80 | accept / amend / decline |
| Cluster upper bounds | FPR 0.08, FNR 0.20 | accept / amend / decline |
| Subgroup gates | 6 entries, language and category, 4 groups each | accept / amend / decline |
| Annotation gates | spam 200 pairs, 0.90, kappa 0.80; scam 200 pairs, 0.85, kappa 0.70 | accept / amend / decline |

The first three rows were decided on 2026-11-28 and are recorded; the question on
them is whether the reviewer countersigns them, not whether they were proposed.
The last five are the actual additions and are what gate **G1b** closes.

Fill in: __________

## O4 - bwandowando corpus: ruling, or close it

The corpus (CC BY-NC-SA 4.0, published by its owner) is stopped at
[bwandowando stop report](../benchmarks/bwandowando-stop-report-20261128.md). Its
sender column, hashes and per-message timestamps are personal data beyond SMS
text; the same metadata class was accepted from Tagalog-SMS under a written
ruling, so the inconsistency is a decision, not a fact.

| Option | What it would mean | Work |
|---|---|---|
| (a) Unblock, diagnostic-only | Local-only; normalizer drops sender, hash and timestamp; never redistributed; recorded as a D-item with conditions | Demo normalizer + diagnostic run, ~1-2 hrs |
| (b) Stay blocked, recorded | Close it with a dated line: "declined, because masking is inconsistent and third-party sender data is not necessary at this maturity" | One paragraph |
| (c) Defer | Keep it blocked with a review date, no work | One line |

My read, for what it is worth: the stop report's own reasoning makes **(b)** the
sound choice this cycle. Inconsistent masking is the kind of defect a normalizer
can silently paper over, the value is a single spam-recall probe, and it has
already waited a month. But this is yours.

Fill in: __________

## What cannot be decided here

- Which model version to release. That is G6, after the sealed result.
- The sealed-test count or scope. Choose those before opening; the volume
  warning is in [PROGRAM_18M.md](../PROGRAM_18M.md) section 6.
- Whether consent text is adequate. That is the reviewer's signature, not a
  preference.

**Status: all rows blank as of 2026-12-01.** Unanswered rows are listed as
defaults in the check sheet; they are not decisions the agent made on your
behalf.
