# G1b sign-off slate

**Status: unsigned. 2026-12-01.** Companion to [countersign-packet.md](countersign-packet.md),
[g1b-plan-completion-proposal.md](g1b-plan-completion-proposal.md) and
[owner-decision-sheet.md](owner-decision-sheet.md).

Machine-readable record: [g1b-decisions.json](g1b-decisions.json). Run
`make g1b-status` for the message-free readiness report; `make check-g1b`
must pass before the gate closes. Proposed values are not decisions.

Gate **G1b** closes when every row below has an owner decision and a reviewer
signature, and the accepted values are written into
[templates/consented-evaluation-plan.json](consented-evaluation-plan.json) and
verified against the evaluator. Nothing on this page takes effect before then: an
agent acceptance is a draft, and the evaluator keeps rejecting the unfilled
template until the values are signed into the file.

Rows 1-3 are already decided (2026-11-28) and are listed only so the reviewer
sees the whole slate in one place. Rows 4-8 are the empty fields that gate G1b
actually refers to.

Each decision accepts one of:

- **[A]** the proposed value,
- **[B]** an amended value (write it in the Amend column, with a one-line reason),
- **[D]** decline - no bound on this dimension (write the reason; the evaluator
  must then be checked to confirm a decline is representable rather than a
  blocker).

## Rows 1-3: already decided, for countersignature only

| # | Field | Decided value | Source | Reviewer |
|---|---|---|---|---|
| 1 | Maximum cluster interval width | precision 0.10, recall 0.15, F1 0.12, FPR 0.10, FNR 0.15 | D1, 2026-11-28 | [ ] countersigned |
| 2 | Coverage minimums | 100 per language (en/tl/tl-en); 150 per critical legitimate category; 300 across top three spam categories | D1, 2026-11-28 | [ ] countersigned |
| 3 | Sealed campaign groups | at least 12 | D1, 2026-11-28 | [ ] countersigned |

## Rows 4-8: the open G1b additions

Rationale for each proposed value is in
[g1b-plan-completion-proposal.md](g1b-plan-completion-proposal.md); the short
version is below so this page can be decided without it.

| # | Field | Proposed | Why this value | [A] | [B] amend to | [D] decline | Owner | Reviewer |
|---|---|---|---|---|---|---|---|---|
| 4 | minimum_valid_cluster_fraction | 0.80 | With 12 sealed groups, at least 10 must yield usable bootstrap replicates or the cluster intervals are not computable | [ ] | | [ ] | | |
| 5 | minimum_cluster_lower_bound.precision | 0.85 | A release-grade hint should keep its precision lower bound above 0.85; below that the false-positive tail dominates the warning | [ ] | | [ ] | | |
| 5 | minimum_cluster_lower_bound.recall | 0.80 | Matches the recall floor in the acceptance-gates table, so the interval and the point gate cannot disagree | [ ] | | [ ] | | |
| 5 | minimum_cluster_lower_bound.f1 | 0.80 | Consistent with precision 0.85 and recall 0.80 | [ ] | | [ ] | | |
| 6 | maximum_cluster_upper_bound.false_positive_rate | 0.08 | Equals the registered 8% Wilson upper bound for critical legitimate categories | [ ] | | [ ] | | |
| 6 | maximum_cluster_upper_bound.false_negative_rate | 0.20 | Recall at or above 0.80 implies a false-negative rate at or below 0.20 | [ ] | | [ ] | | |
| 7 | subgroup_error_gates | 6 entries, language and category, 4 groups each | The validator needs both dimensions and 2-50 entries; 4 groups keeps the bootstrap interval meaningful, where the validator floor of 2 does not | [ ] | | [ ] | | |
| 8 | annotation_quality_gates.spam_label | 200 pairs, 0.90 agreement, kappa 0.80 | The validator requires a non-null kappa here; 200 pairs fits the volume arithmetic and is a floor, not a cap, since every row is double-labelled | [ ] | | [ ] | | |
| 8 | annotation_quality_gates.scam_assessment | 200 pairs, 0.85 agreement, kappa 0.70 | The separate scam assessment is expected to be harder than spam/ham; null kappa is permitted but is a choice, so 0.70 is proposed | [ ] | | [ ] | | |

### Subgroup entries (row 7) if accepted as proposed

| Dimension | Code | Metric | minimum_groups | maximum_upper_bound | maximum_interval_width |
|---|---|---|---|---|---|
| language | en | false_negative_rate | 4 | 0.20 | 0.15 |
| language | tl | false_negative_rate | 4 | 0.20 | 0.15 |
| language | tl-en | false_negative_rate | 4 | 0.20 | 0.15 |
| category | otp | false_positive_rate | 4 | 0.08 | 0.10 |
| category | bank_alert | false_positive_rate | 4 | 0.08 | 0.10 |
| category | delivery | false_positive_rate | 4 | 0.08 | 0.10 |

Once signed, these replace the template's two placeholder rows, which carry an
empty code. The evaluator rejects an empty code, so the amendment is required
for the template to pass preflight, not cosmetic.

## The one dissent to record

Row 4 and row 5's precision bound are the two a reviewer is most likely to
disagree with, for opposite reasons:

- `minimum_valid_cluster_fraction` 0.80 can mark the whole evaluation
  *inconclusive* if a single degenerate campaign group lands badly, because 12
  groups is a small denominator. A reviewer may prefer 0.75 and accept a
  wider interval.
- precision lower bound 0.85 is stricter than the incumbent's recorded real-data
  ~0.55. That is deliberate measurement of the miss, but a reviewer can reasonably
  call it a release gate rather than an evaluation gate and ask for either a
  lower bound or a *decision* bound of 0.80 (see the proposal's alternative).

If the reviewer amends either, record the amended value here and in
`OWNER_DECISIONS.md`; do not relax the evaluator's checks to accommodate it.

## Sign-off

Owner (accepts/amends the values and the resulting release policy):

```
Name:          ______________________________
Date:          ______________________________
Rows 2-3:      [ ] accepted  [ ] changes (above)
```

Qualified privacy/legal reviewer (countersigns that the values are internally
consistent, feasible for the stated pilot scope, and honest about their limits;
does not endorse model accuracy):

```
Name:          ______________________________
Date:          ______________________________
Rows 1-3:      [ ] countersigned  [ ] changes
Rows 4-8:      [ ] countersigned  [ ] changes
```

## How to apply after signing

1. Copy the accepted values into
   [consented-evaluation-plan.json](consented-evaluation-plan.json): replace the
   two empty `code` entries with the six rows above, set
   `minimum_valid_cluster_fraction`, the lower and upper bounds, and both
   annotation gates.
2. Run the evaluator's own preflight on a fictional sealed rehearsal
   (`make rehearse-consented` covers the shape); it must accept the plan with the
   freeze-time flags unset only as the intended two gates, and accept fully when
   they are set.
3. Set the D1 row in [OWNER_DECISIONS.md](../OWNER_DECISIONS.md) to
   "Decided 2026-11-28 - countersigned <date> by <name>" and add a dated
   progress-log line naming this file.
4. Until steps 1-3 are recorded, G1b is open regardless of this page's signature.

### Candidate-plan export and completion checks

`make g1b-status` remains a read-only review of the pending record. Completion
requires distinct named owner and reviewer records with valid dates, every
mandatory rule decided and applied, and the evaluator's draft-rule checks to
pass (including intended use and acceptance rationales). A decline of a
mandatory rule remains a recorded decision but cannot complete the gate under
the unchanged evaluator. The tool does not authenticate signatures or establish
reviewer qualifications; those remain independent human checks.

Use `python -m scripts.check_g1b_decisions --decisions PRIVATE_RECORD --template
PRIVATE_DRAFT --apply NEW_PRIVATE_PLAN` with a new file outside the repository
in an existing private directory. It refuses existing outputs and symbolic
links; it never replaces the source template. This only prepares a candidate
draft, not a registered plan or permission to open an evaluation.

The equivalent Make target is `make apply-g1b DECISIONS=PRIVATE_RECORD
TEMPLATE=PRIVATE_DRAFT OUTPUT=NEW_PRIVATE_PLAN`. Inputs must be an unregistered
and unbound draft; the export refuses an already registered plan, a seal or
artifact/dataset membership binding. Use the separate registration workflow
only after approval, development evidence and independent custody.
