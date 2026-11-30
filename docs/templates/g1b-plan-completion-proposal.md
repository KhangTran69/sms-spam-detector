# G1b: completion proposal for the consented-evaluation plan template

**Status: DRAFT v0.1, 2026-11-30. Decision owners: the project owner and the
qualified privacy/legal reviewer (gate G1b of the proposed program calendar).**
This document proposes values for the empty numerical fields in
[consented-evaluation-plan.json](consented-evaluation-plan.json). It is an
agent-prepared proposal only: nothing here is approved, and no field takes
effect until the owner and reviewer sign it, and no plan is registered until
the sealed-test freeze (gate G4).

Message-free: no SMS content, sender data or corpus row is quoted or used.

## Why this exists

D1 (2026-11-28) decided the interval widths, the coverage minimums and the 12
campaign groups Poisson. The machine-readable template still carries empty or
null fields that the evaluator's preflight rejects. As read in
`src/public_evaluation.py` (`_validate_consent_evaluation_plan` and helpers,
about lines 506-760) on 2026-11-30, a plan file with the current empty fields
fails preflight with all of these blockers:

- `evaluation_plan_intended_use_missing` (`intended_use` empty)
- `evaluation_plan_acceptance_rationale_missing` (the three rationale strings
  under 20 characters)
- `evaluation_plan_valid_replicate_fraction_invalid`
  (`minimum_valid_cluster_fraction` null)
- `evaluation_plan_performance_bounds_invalid` (cluster lower/upper bounds
  null)
- `evaluation_plan_annotation_gates_invalid` (pairs/agreement/kappa null)
- `evaluation_plan_subgroup_gates_invalid` (empty codes, null minimums)

The evaluator's checks are not relaxed by this proposal. If the owner and
reviewer decline any value, the decline is recorded with a reason and the
blocker stays; the plan cannot be registered with a missing field.

## What each field must satisfy (validator rules, abridged)

| Field | Rule that must hold |
|---|---|
| `intended_use` | non-empty string |
| `coverage_rationale`, `uncertainty_rationale`, `performance_rationale` | each a non-empty string of at least 20 characters |
| `minimum_valid_cluster_fraction` | number in (0, 1] |
| `minimum_cluster_lower_bound` | exactly keys `precision`, `recall`, `f1`, each a number in [0, 1] |
| `maximum_cluster_upper_bound` | exactly keys `false_positive_rate`, `false_negative_rate`, each in [0, 1] |
| `subgroup_error_gates` | 2-50 entries; each a dict with exactly `dimension`, `code`, `metric`, `minimum_groups`, `maximum_upper_bound`, `maximum_interval_width`; `code` matching `^[A-Za-z0-9][A-Za-z0-9._-]{0,31}$` and not "unknown"; `metric` in (`false_positive_rate`, `false_negative_rate`); `minimum_groups` integer >= 2; `maximum_upper_bound` in [0, 1]; `maximum_interval_width` in (0, 1]; dimensions across entries exactly `{language, category}`; no duplicate `(dimension, code, metric)` |
| `annotation_quality_gates` | exactly keys `spam_label`, `scam_assessment`; each with `minimum_pairs` integer >= 2, `agreement` in [0, 1], `minimum_kappa` in [0, 1] - **required non-null for `spam_label`** - and `rationale` >= 20 characters. At runtime every evaluation row must be double-labeled and adjudicated (`paired == len(dataset)`) |

## Proposed values

Proposed values align with the ratified minimums, the gate record's power
arithmetic ([v2-1-0-gates-not-met-20261128.md](../benchmarks/v2-1-0-gates-not-met-20261128.md)),
and the volume arithmetic in [PROGRAM_18M.md](../PROGRAM_18M.md) section 6.
Every value is a decision, not a default: change any of them by signing an
amendment with a reason.

### Free text

| Field | Proposed value (draft wording) | Why |
|---|---|---|
| `intended_use` | "Assistive local triage of Philippine SMS for spam and scam awareness: flags likely spam for the recipient's attention; never blocks, reports, deletes or acts on a sender; the score is not a fraud probability." | Mirrors the model card's assistive framing |
| `coverage_rationale` | "Minimums certify that each language subgroup was measured (100 per language), that critical legitimate categories carry enough rows for a false-positive-rate interval of width about 0.10 (150 each), that spam recall has at least 300 rows across the top three spam categories, and that at least 12 campaign groups allow cluster intervals. The pilot targets more: the gate record's power arithmetic shows 150 rows certify only a 3.33% point FPR against the 5% point / 8% upper gate, so the collection goal is 200 or more legitimate rows per critical category, with a separate development draw." | Explains the floor is not a target |
| `uncertainty_rationale` | "Cluster confidence intervals are computed by campaign-group bootstrap (1000 replicates); per-category rates use Wilson intervals; subgroups whose support cannot sustain an interval are reported as insufficient evidence with their counts, never averaged into a headline. Interval widths above cause a blocker rather than a footnote." | Mirrors the readiness document's interval rules |
| `performance_rationale` | "The release decision is bound by: point false-positive rate at most 5% with Wilson 95% upper bound at most 8% per critical legitimate category; spam recall at least 80%; cluster lower bounds on precision, recall and F1 as registered; cluster upper bounds on false-positive and false-negative rates as registered; and calibration wording staying cautious (ECE at most 0.05 and at least 30 rows per populated bin) before any calibrated-percentage copy." | D1's acceptance-gates table, made machine-checkable |

### Numbers

| Field | Proposed | Why | Notes |
|---|---|---|---|
| `minimum_valid_cluster_fraction` | 0.8 | With 12 sealed groups, at least 10 must yield valid bootstrap replicates or the cluster intervals are not computed | Lower alternative 0.75 acceptable if the reviewer wants slack; 1.0 would make one degenerate group fail the whole plan |
| `minimum_cluster_lower_bound.precision` | 0.85 | A release-worthy artifact should keep the cluster lower bound of precision at or above 0.85 | See the caution below |
| `minimum_cluster_lower_bound.recall` | 0.80 | Matches the recall floor in the gates table | |
| `minimum_cluster_lower_bound.f1` | 0.80 | Consistent with precision 0.85 / recall 0.80 | |
| `maximum_cluster_upper_bound.false_positive_rate` | 0.08 | Matches the registered Wilson upper bound of 8% for critical legitimate categories | |
| `maximum_cluster_upper_bound.false_negative_rate` | 0.20 | Recall >= 0.80 implies false-negative rate <= 0.20 | |

**Caution on the lower bounds.** The incumbent `v2.0.0` measured 0.546
precision / 0.696 recall on the held-out Tagalog groups and 43% recall on the
PH-inbox corpus (diagnostics, not field evidence). If the sealed result falls
short of the proposed bounds, the verdict is "gate not met", not a reason to
lower the bound. If the owner prefers a first measurement over a release gate,
the alternative pair (0.80 / 0.75 / 0.75) is defensible and must be signed as
an explicit amendment. This proposal keeps the stricter pair because the
purpose of the gate is to measure the miss.

### Subgroup error gates (six entries)

| Dimension | Code | Metric | `minimum_groups` | `maximum_upper_bound` | `maximum_interval_width` | Why |
|---|---|---|---|---|---|---|
| language | en | false_negative_rate | 4 | 0.20 | 0.15 | Missed-spam floor per language; at least 4 campaign groups per language so the cluster interval is computable |
| language | tl | false_negative_rate | 4 | 0.20 | 0.15 | Same, Filipino |
| language | tl-en | false_negative_rate | 4 | 0.20 | 0.15 | Same, Taglish; the code `tl-en` matches the validator's pattern |
| category | otp | false_positive_rate | 4 | 0.08 | 0.10 | Critical legitimate category; matches the 8% upper bound and the 0.10 FPR width |
| category | bank_alert | false_positive_rate | 4 | 0.08 | 0.10 | Same |
| category | delivery | false_positive_rate | 4 | 0.08 | 0.10 | Same |

Alternatives: a subset (e.g., only `tl` and `tl-en` for language) is allowed by
the validator as long as both dimensions appear at least once; drop a category
gate only by amendment, because the readiness document treats all three as
critical. `minimum_groups` below 4 makes the bootstrap intervals fragile; the
validator's floor of 2 is not a recommendation.

### Annotation quality gates

| Gate | `minimum_pairs` | `agreement` | `minimum_kappa` | `rationale` (draft) |
|---|---|---|---|---|
| spam_label | 200 | 0.90 | 0.80 | "Spam/ham labeling must reach at least 90% observed agreement and Cohen kappa 0.80 on at least 200 double-labeled rows; every evaluation row is double-labeled and adjudicated. Lower agreement blocks the sealed verdict, not the labeling process." |
| scam_assessment | 200 | 0.85 | 0.70 | "The separate suspected-scam assessment (not the spam label) may be harder; 85% agreement and kappa 0.70 on 200 rows. A spam label never substantiates an actual criminal scam." |

Notes: `minimum_pairs` of 200 fits the pilot arithmetic in PROGRAM_18M section 6
(900-2,600 rows), and the validator's runtime rule requires every evaluation
row to be paired anyway, so this is a floor, not a cap. The validator requires
`minimum_kappa` non-null for `spam_label`; it permits null for
`scam_assessment`, so 0.70 is a choice - leave it null only by amendment with a
reason.

## Ready-to-paste plan fields (draft; not a registered plan)

The snippet below fills only the G1b fields. Corpus hashes, model hash,
threshold and `registered_at` stay empty until the sealed-test freeze (G4),
and the filled values are proposals until signed:

```json
{
  "intended_use": "Assistive local triage of Philippine SMS for spam and scam awareness: flags likely spam for the recipient's attention; never blocks, reports, deletes or acts on a sender; the score is not a fraud probability.",
  "coverage_rationale": "Minimums certify that each language subgroup was measured (100 per language), that critical legitimate categories carry enough rows for a false-positive-rate interval of width about 0.10 (150 each), that spam recall has at least 300 rows across the top three spam categories, and that at least 12 campaign groups allow cluster intervals. The pilot targets more: the gate record's power arithmetic shows 150 rows certify only a 3.33% point FPR against the 5% point / 8% upper gate, so the collection goal is 200 or more legitimate rows per critical category, with a separate development draw.",
  "uncertainty_rationale": "Cluster confidence intervals are computed by campaign-group bootstrap (1000 replicates); per-category rates use Wilson intervals; subgroups whose support cannot sustain an interval are reported as insufficient evidence with their counts, never averaged into a headline. Interval widths above cause a blocker rather than a footnote.",
  "performance_rationale": "The release decision is bound by: point false-positive rate at most 5% with Wilson 95% upper bound at most 8% per critical legitimate category; spam recall at least 80%; cluster lower bounds on precision, recall and F1 as registered; cluster upper bounds on false-positive and false-negative rates as registered; and calibration wording staying cautious (ECE at most 0.05 and at least 30 rows per populated bin) before any calibrated-percentage copy.",
  "minimum_valid_cluster_fraction": 0.8,
  "minimum_cluster_lower_bound": {"precision": 0.85, "recall": 0.80, "f1": 0.80},
  "maximum_cluster_upper_bound": {"false_positive_rate": 0.08, "false_negative_rate": 0.20},
  "subgroup_error_gates": [
    {"dimension": "language", "code": "en", "metric": "false_negative_rate", "minimum_groups": 4, "maximum_upper_bound": 0.20, "maximum_interval_width": 0.15},
    {"dimension": "language", "code": "tl", "metric": "false_negative_rate", "minimum_groups": 4, "maximum_upper_bound": 0.20, "maximum_interval_width": 0.15},
    {"dimension": "language", "code": "tl-en", "metric": "false_negative_rate", "minimum_groups": 4, "maximum_upper_bound": 0.20, "maximum_interval_width": 0.15},
    {"dimension": "category", "code": "otp", "metric": "false_positive_rate", "minimum_groups": 4, "maximum_upper_bound": 0.08, "maximum_interval_width": 0.10},
    {"dimension": "category", "code": "bank_alert", "metric": "false_positive_rate", "minimum_groups": 4, "maximum_upper_bound": 0.08, "maximum_interval_width": 0.10},
    {"dimension": "category", "code": "delivery", "metric": "false_positive_rate", "minimum_groups": 4, "maximum_upper_bound": 0.08, "maximum_interval_width": 0.10}
  ],
  "annotation_quality_gates": {
    "spam_label": {
      "minimum_pairs": 200, "minimum_agreement": 0.90, "minimum_kappa": 0.80,
      "rationale": "Spam/ham labeling must reach at least 90% observed agreement and Cohen kappa 0.80 on at least 200 double-labeled rows; every evaluation row is double-labeled and adjudicated. Lower agreement blocks the sealed verdict, not the labeling process."
    },
    "scam_assessment": {
      "minimum_pairs": 200, "minimum_agreement": 0.85, "minimum_kappa": 0.70,
      "rationale": "The separate suspected-scam assessment (not the spam label) may be harder; 85% agreement and kappa 0.70 on 200 rows. A spam label never substantiates an actual criminal scam."
    }
  }
}
```

Check the template's existing pre-filled fields against this snippet before
pasting: keep `schema_version: 2`, the ratified `minimum_coverage` block, the
ratified widths, `split_method`, `minimum_campaign_groups: 12`, and the
`registered_at`/hash/threshold fields empty until freeze. The validator rejects
a plan whose `code` is empty, so the two empty-code template rows must be
replaced, not kept alongside these entries.


## Verification (2026-11-30)

The proposed values above were run through the real validator
(`_validate_consent_evaluation_plan`) with the ratified base fields and the
proposed G1b fields, on the 2026-11-30 source. Result with the two
freeze-time flags left false: the only remaining blockers are
`evaluation_plan_campaign_overlap_not_verified` and
`evaluation_plan_test_set_not_sealed` - the intended freeze-time gates. With
`campaign_overlap_checked: true` and `test_split_sealed: true` (which happen
at G4, not G1b), the plan is accepted with **zero blockers**. Every proposed
value therefore satisfies the validator's shape, type and range rules as of
this date; no check was modified or bypassed.

## Decision record

| Field | Owner verdict | Reviewer verdict | Date |
|---|---|---|---|
| Free-text rationale block | [ ] accept [ ] amend | [ ] accept [ ] amend | |
| `minimum_valid_cluster_fraction` | [ ] accept [ ] amend | [ ] accept [ ] amend | |
| Cluster lower/upper bounds | [ ] accept [ ] amend | [ ] accept [ ] amend | |
| Subgroup gates (six entries) | [ ] accept [ ] amend | [ ] accept [ ] amend | |
| Annotation gates | [ ] accept [ ] amend | [ ] accept [ ] amend | |

How to record: after signing, apply the accepted values to
`docs/templates/consented-evaluation-plan.json`, set the D1 row in
`OWNER_DECISIONS.md` to reflect the completed addendum, and note the decision
in the countersign packet. Until then this file is a proposal and the template
stays as committed.