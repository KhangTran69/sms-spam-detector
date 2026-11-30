# Owner gate dossier: O1, O2, O3

**Status: agent-prepared action pack, 2026-11-30. It decides nothing.** Every
item here is an owner or reviewer decision; this file only assembles what each
person needs so the decision is a review rather than a scavenger hunt.

Covers the three human items that block Months 2-3 of the proposed
[program calendar](../PROGRAM_18M.md):

| Item | What | Owner of the decision | Due |
|---|---|---|---|
| O1 | Choose the qualified privacy/legal reviewer | Project owner | 2026-12-31 |
| O2 | Review the pilot-recruitment kit | Project owner | 2027-02-28 |
| O3 | Countersign D1 and D3 (+ complete G1b) | That reviewer | 2027-01-31 |

Nothing in this file authorizes collection. Consented messages collected to
date: **zero**. No donor has been contacted.

---

## O1 - Choosing the qualified privacy/legal reviewer

### What the role actually is

The reviewer is not approving the model. They are reviewing whether the
*governance around the data* is sound: the consent terms, the retention and
deletion mechanics, the withdrawal path, the release gates as written, and the
claim that the study is proportionate. Their countersign converts D1 and D3
from "owner decided" to "decided and independently reviewed".

Read what they must certify in
[countersign-packet.md](countersign-packet.md) - that is the actual scope, not
a summary of it.

### Qualifications that matter

At least one of:

- A practicing data protection officer or privacy counsel with working
  knowledge of the Philippine Data Privacy Act (RA 10173) and its IRR
- An academic with research-ethics or IRB experience, ideally in Philippine
  institutions
- A lawyer or compliance professional who has reviewed consent notices for
  consumer research

Useful but not required: familiarity with SMS/scam research, statistics (for
the D1 gates), or the open-source context.

**Not sufficient on their own:** general software engineering experience;
someone who has only used the app; the owner themself; a relative or someone
whose livelihood depends on the owner.

### Independence screen (record the answers)

The reviewer must not be:

- the project owner, a co-author, or a contributor to this repository
- a relative, partner, or household member of the owner
- someone who would receive payment contingent on a favourable outcome
- someone who has already advised on the numbers being reviewed in a way that
  makes them the author of the decision

If a candidate is close to any of these lines, record it in the decision row
rather than quietly proceeding. A disclosed near-conflict is reviewable; a
hidden one destroys the countersign's value.

### What to send them (one message, no more)

1. This dossier's O1 and O3 sections
2. [countersign-packet.md](countersign-packet.md) - the certifications
3. [g1b-plan-completion-proposal.md](g1b-plan-completion-proposal.md) - the
   proposed numbers, already checked against the evaluator
4. [PH_FIELD_EVALUATION_READINESS.md](../PH_FIELD_EVALUATION_READINESS.md) -
   methodology and the gate table
5. [privacy-notice.md](../privacy-notice.md) and
   [DATA_COLLECTION.md](../DATA_COLLECTION.md) - consent and retention

Estimated review time: 2-3 hours. Say so plainly when asking; a vague ask gets
a vague yes.

### What "qualified" does not require

They do not need to run anything, read code, or understand TF-IDF. The
technical claims are already gated by the evaluator and the tests; the reviewer
is checking the human and legal framing.

### Record when done

Fill the D1/D3 Status cells in [OWNER_DECISIONS.md](../OWNER_DECISIONS.md) with
"Decided 2026-11-28 - countersigned <date> by <name/capacity>", and note the
independence screen result. Until then both remain pending.

---

## O2 - Reviewing the pilot-recruitment kit

The kit is [pilot-recruitment-draft.md](pilot-recruitment-draft.md): a draft
personal message asking friends for expired, masked messages. Answer these
before it is sent to anyone. A "no" or "change this" is a normal outcome.

### Content checks

1. **Does it ask only for expired or masked messages?** It must never ask for a
   live OTP, password, PIN, account number, name, sender number, or a
   third-party conversation. Confirm the prohibition list renders correctly in
   whatever chat client you will use.
2. **Is the notice version correct and current?** It must name
   `2026-11-01-v4` and link or describe `/privacy-notice` accurately.
3. **Is the retention statement true?** 90 days from consent, backups on the
   same schedule, deletion on withdrawal. If any of that is not what the
   running code does, fix the code or fix the message - never leave the
   mismatch.
4. **Is the withdrawal explanation honest?** The page shows the ID once and
   does not save it. The message must not imply the tool can find it later.
5. **Does it avoid promising benefit?** No "your messages will make the tool
   accurate", no claim the tool is safe or validated. It currently says the
   tool works whether or not someone donates - keep that.
6. **Is participation clearly optional and revocable?** Someone must be able to
   decline without friction, and the message must say so without implying
   pressure.
7. **Does it avoid implying public research?** D3 is 10-30 personal contacts,
   no public recruitment. The message must not read like a general call.

### Practical checks

8. **Channel:** which app or channel will you actually send it on, and does
   that channel itself store or forward the message in a way the notice does
   not cover?
9. **Who is asking:** the message should make clear it is you, personally, not
   an organisation or an official study.
10. **What happens to a "yes":** can you describe, in one or two sentences, the
    next step a donor takes - where the form is, that it only works on your
    machine, and how long it takes?
11. **Stop conditions:** do you know the trigger that ends the round early
    (a live OTP arriving, a credential, an unmasked identifier) and what you
    do in that moment?
12. **Deletion discipline:** do you know where donations land on disk, how
    they are purged at 90 days or on withdrawal, and where the backups are?

### Record when done

Mark the kit approved (or list the edits) in the D3 row of
[OWNER_DECISIONS.md](../OWNER_DECISIONS.md), then record the review date in
the roadmap progress log. The kit stays a draft until both this and the
countersign land.

---

## O3 - Assembling the countersign

The packet is [countersign-packet.md](countersign-packet.md). To make the
signature a single sitting, hand over exactly these, in this order:

| Order | Document | Why the reviewer needs it |
|---|---|---|
| 1 | [PH_FIELD_EVALUATION_READINESS.md](../PH_FIELD_EVALUATION_READINESS.md) | The gate table and go/no-go procedure the numbers implement |
| 2 | [templates/consented-evaluation-plan.json](consented-evaluation-plan.json) | Where the ratified values live |
| 3 | [g1b-plan-completion-proposal.md](g1b-plan-completion-proposal.md) | The fields still empty, proposed values, and proof they pass the evaluator |
| 4 | [privacy-notice.md](../privacy-notice.md) | Notice `2026-11-01-v4`, what a donor actually sees |
| 5 | [DATA_COLLECTION.md](../DATA_COLLECTION.md) | Retention, withdrawal, deletion, custody roles |
| 6 | [HUMAN_REVIEW.md](../HUMAN_REVIEW.md) | The owner-adjudication exception and its expiry |
| 7 | [OWNER_DECISIONS.md](../OWNER_DECISIONS.md) | The D1-D6 register and current status |

### The numbers they will be asked to accept

Ratified on 2026-11-28 (D1), unchanged by this dossier:

| Gate | Value |
|---|---|
| Critical legitimate categories | otp, bank_alert, delivery |
| False-positive rate per critical category | point <= 5%, Wilson 95% upper <= 8% |
| Spam recall floor | >= 80% |
| Coverage minimums | 100 rows per language (en, tl, tl-en); 150 per critical category; 300 across the top three spam categories |
| Campaign groups | >= 12 sealed |
| Interval widths | precision 0.10, recall 0.15, F1 0.12, FPR 0.10, FNR 0.15 |

Proposed in the G1b addendum (needs a decision, not yet ratified):

| Field | Proposed | Alternative |
|---|---|---|
| minimum_valid_cluster_fraction | 0.8 | 0.75 |
| cluster lower bounds (precision/recall/F1) | 0.85 / 0.80 / 0.80 | 0.80 / 0.75 / 0.75 |
| cluster upper bounds (FPR/FNR) | 0.08 / 0.20 | - |
| subgroup gates | 6 entries, minimum 4 groups each | subset, both dimensions required |
| annotation gates | spam 200 pairs 90% / kappa 0.80; scam 85% / kappa 0.70 | kappa null for scam, by amendment |

### Decisions the reviewer is most likely to push back on

Prepare an answer, not a defence:

1. **"Is 5% FPR achievable?"** Honestly: the current candidate measured 7.0%
   on real OTP rows and needs model work, not more data. The gate is a
   measurement target, and a documented miss is the acceptable outcome.
2. **"Is 100 rows per language enough?"** For coverage accounting, yes; for
   certifying an 8% upper bound, no - the collection target is 200+ per
   critical category. Say that plainly; do not oversell the minimum.
3. **"Who can see the data?"** The owner, plus a steward if one is named; the
   app is local-only per D5. Be specific about who has filesystem access.
4. **"What happens on withdrawal?"** Immediate row erasure, a content-free
   marker until expiry, and backup deletion on the same schedule - but note
   that already-derived aggregates cannot be un-derived, which is why derived
   artifacts are handled as described in DATA_COLLECTION.
5. **"Is this research?"** The owner decided D5 is a local-only personal tool
   this cycle, and that framing has privacy consequences they should confirm.

### After the signature

Update the D1/D3 rows with the countersign date and name, note the result in
the roadmap progress log, and treat gate G1 as closed. G1b closes in the same
PR if the proposed fields are accepted; otherwise record which were amended.

---

## One-line status

- O1: not started (owner)
- O2: not started (owner)
- O3: packet assembled and ready to hand over; blocked on O1

No donor was contacted, no message was collected, and no field in the
evaluation plan has taken effect.
