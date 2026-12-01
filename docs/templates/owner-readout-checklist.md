# O1-O3 readout for the owner (working checklist)

**Updated: 2026-12-01.** Not a governance document and not evidence. It tracks
what is *actually* ready to hand to a reviewer, what is still owed, and which
branch of the conversation to take if the reviewer says something other than
yes. Companion to [owner-gate-dossier.md](owner-gate-dossier.md), which holds the
review material itself.

Status vocabulary: **READY** (exists and verified), **DRAFT** (exists, needs an
owner decision to be authoritative), **OWED** (does not exist yet; an agent
cannot close it alone).

## 1. What is ready to hand over today

| Item | State | Where | Notes |
|---|---|---|---|
| Reviewer scope and certifications | READY | [countersign-packet.md](countersign-packet.md) | Reviews the *process*, explicitly not the model's accuracy |
| Reviewer qualifications and independence screen | READY | [owner-gate-dossier.md](owner-gate-dossier.md) section O1 | Screen must actually be answered, not just read |
| Outreach message | DRAFT | branch `docs/reviewer-outreach-draft`, `docs/templates/reviewer-outreach-draft.md` | Unsent; on a separate unpushed branch, so the link does not resolve here. Tone and capacity are the owner's call |
| Numbers to be signed (ratified) | READY | dossier section O3 | FPR <= 5% / Wilson <= 8% per critical category; recall >= 80%; 100 per language; 150 per critical category; 300 across top three spam; 12 sealed campaign groups; interval widths 0.10-0.15 |
| G1b numerical fields | DRAFT | [g1b-plan-completion-proposal.md](g1b-plan-completion-proposal.md) | Proposed and validator-checked; needs owner + reviewer decision, not adoption by an agent |
| Recruitment-kit review checklist | READY | dossier section O2 | Twelve checks; the kit itself is still a draft |
| Measurement-definition freeze | DRAFT | [measurement-definitions-proposal.md](measurement-definitions-proposal.md) | V1-V10 proposed, undecided. It blocks *collection*, not the countersign: the reviewer can sign the consent terms while the vocabulary question stays open |
| Program calendar and gates | DRAFT | [PROGRAM_18M.md](../PROGRAM_18M.md) | Unapproved; authorises nothing |

## 2. What is owed before a reviewer can sign

These are the actual gaps. A qualified reviewer reading the packet today would
find them and have to say "not yet" - which costs a second round trip and, worse,
tells them the owner was not ready.

1. **G1b fields are still blank.** `templates/consented-evaluation-plan.json`
   has nulls for `minimum_valid_cluster_fraction`, the three
   `minimum_cluster_lower_bound`, the two `maximum_cluster_upper_bound`, both
   `subgroup_error_gates` entries, and the `annotation_quality_gates`
   numbers. The evaluator rejects a plan in that state (see the proposal's
   verification section). The reviewer cannot certify a plan the code will
   refuse. **Osphere to choose the proposed values, amend them, or decline with a
   written reason.**
2. **Consent notice version drift.** The D2 note says notice `2026-11-01-v4`
   and 90-day retention; the outreach draft and `privacy-notice.md` both name
   those, so this one is consistent. Verify once more against the running
   constant (`consented_data.RATIFIED_NOTICE`, `RATIFIED_RETENTION_DAYS`)
   immediately before sending, since the code is authoritative and a future
   edit would drift silently.
3. **Who holds custody.** The plan names a "qualified privacy/legal reviewer"
   and a "sealed-test custodian" as separate roles (R4, R6), but no person is
   named anywhere. The reviewer is entitled to ask "who, specifically" and to
   get names back.
4. **The pilot's own ethics scope.** The reviewer will ask whether this is
   research requiring institutional review, and the honest answer has to be
   written down before they ask. D5's "local-only personal tool" framing is the
   current position; it is not the same statement as "no review needed", and
   the difference is theirs to judge, not the agent's to assume.

## 3. Scripts for the three answers that are not "yes"

A reviewer can decline three distinct ways. Handling them badly wastes the only
person who has read the material.

**Refusal A: conflict or scope.** *"This is outside what I can sign."*
Right answer: thank them plainly, ask only whether the conflict is one you
could have avoided (so you don't approach a third person the same way), and
ask if they would name someone who can. Do not argue the scope - it is their
call and arguing it makes you a worse candidate for the next name.

**Refusal B: comfortable but not qualified.** *"Happy to take a look, I use
apps."* This is the dangerous one, because it is a yes that produces an
unreviewable signature. Right answer: decline the signature and ask instead
for a generalist read. "Would you look at it as a user, not as a reviewer?"
Keep the two records separate so no one can later claim a lay friend
countersigned a privacy review.

**Refusal C: the material is not ready.** *"Send me X and I will read it."*
Right answer: this is the most valuable reply in the whole exercise. Write
down the exact X, treat it as a gap in section 2, and fix it before the next
approach. Especially if X is one of the four gaps above.

## 4. The likely stall, named

The realistic outcome is not a refusal but **silence**, because the request is
unpaid and the packet is unfamiliar. If the first approach is unanswered by
2026-12-20, the options are, in order:

1. One short follow-up offering a smaller ask - e.g circulating the signing
   page with the substantive packet need not stall the countersign. Ask for a read
   and a written note of concerns first, and offer to return for the signature once
   those are addressed. A 20-minute ask gets an answer; a 3-hour one gets deferred to
   January, then forgotten.
2. Approach a second candidate in parallel from the start (see below) / rather
   than in rescue.

**Recommendation: approach two people in parallel now, not one.** Nothing in
the dossier requires a single approach. If both say yes, one countersigns and
the other is recorded as a second reader - which the plan has nothing against
and only strengthens the file.  They share the packet and the glossary, no 01
 - dialog to heduplicated.

## 5. The glossary a reviewer will actually need

These words mean something specific in this repository and will be read
wrongly by a privacy generalist if left undefined. Keep this table with the
packet.

| Term in the packet | What it actually means here |
|---|---|
| "spam score" / "spam probability" | The model's numeric output. **Not** a probability that a message is fraud, and never displayed as one |
| "sealed test" | A holdout corpus frozen under a custodian and scored exactly once. It is not encryption, not a secret held from you, and not a legal privilege claim |
| "countersign" | Independent review of the process, recorded with a name and a date. It is not a second signature on the model's accuracy, and it does not make the owner's decision joint |
| "campaign group" / "group" | A cluster of messages from the same scam campaign, used so one campaign cannot leak across development and test. It is not the donor |
| "synthetic" | Hand-written fixtures written by developers. Never a message a Filipino person received. It is not anonymised real data |
| "consented" | A message a borrower received, chose to donate, and submitted under the ratified notice, with a live scope-aware consent record |
| "assistive" | The tool flags messages for the recipient's attention. It never blocks, reports, deletes, attributes or penalises anyone |

The packet already draws this line: it says the reviewer is "not endorsing any
model's accuracy" and that they consider each item "internally consistent".
Keep that distinction in any rewrite. Internally consistent means the gates
contradict neither each other nor the evidence they rest on. It does not mean
the model meets them, and a reviewer who signs is not vouching for a number.

## 6. Single next action

Fill the G1b fields (section 2, item 1) and name the reviewer, custodian and
labelers (section 2, item 3). Everything else in this checklist is already
assembled or is the reviewer's job.

Deliberately not recorded here: any claim that collection is authorised, any
performance figure for Philippine traffic, or any indication that the packet
was sent to anyone. It has not been.
