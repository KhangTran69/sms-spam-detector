# Dataset inventory (count snapshot 2026-10-21; source review updated 2026-11-01; evaluation updated 2026-11-06)

This is a message-free count and provenance snapshot from one developer
workspace. Counts reflect the 2026-10-21 workspace; source status was updated
on 2026-11-01. The base CSV and model artifacts are ignored by Git and are not
distributed. Counts are computed after exact and normalized duplicate removal.
The PH Spam + Marketing SMS raw CSV was fetched locally on 2026-11-01 after
this count snapshot; it remains ignored and local-only. A group-isolated
internal split diagnostic was produced on 2026-11-06 and is recorded below.
A Tagalog-SMS download attempt on 2026-11-28 was blocked on Kaggle
credentials; no rows were fetched and the attempt is recorded below. The
2026-11-28 attempt sentence is superseded: after the owner installed the
Kaggle credentials the same day, the corpus was fetched, normalized, and
diagnosed (see the Tagalog-SMS row below and
[benchmarks/tagalog-sms_spam_detector_v1-2026-11-28.json](benchmarks/tagalog-sms_spam_detector_v1-2026-11-28.json)).
No real or public Philippine SMS data was added to Git.

| Source | Role / rows | Labels | Provenance and limitations |
|---|---:|---|---|
| `data/raw/spam.csv` (ignored local file) | 5,574 input; 5,159 retained; 415 duplicates removed | ham 4,517; spam 642 | Source, license, date, and identity unknown. SHA-256: `ec218ffbb1dae2f3a4fca95e92cfe2cd38960c3219759a978f795636355784d8`. |
| `ph_supplement.csv` | 128 | ham 70; spam 58 | Synthetic; source/category/language metadata is mostly unknown. SHA-256: `e2551477919b8def8f87cb8c03f47630b399b26e132f99ddb60974fa43146d00`. |
| `ph_supplement_2.csv` | 141 | ham 41; spam 100 | Synthetic and curated; small coverage. SHA-256: `fc421a56d05211bc74422f5fe00936de3401eec5ccbf7ecaccaf60a55804324e`. |
| `ph_supplement_3.csv` | 52 | ham 36; spam 16 | Synthetic; English and Taglish labels/categories, small support. SHA-256: `638d4992e5cccf9168dfaea85e01fb0bf78361182fa8014bf051488e873dffd2`. |
| `ph_supplement_4.csv` | 42 | spam 42 | Synthetic; English, Taglish, and Filipino scam templates with reserved example domains/placeholders. SHA-256: `1695232f09c55ae852dda75eeee019c525dbdf3eef32dd316ff5f47cb5b1dd91`. |
| `ph_supplement_5.csv` | 150 | ham 90; spam 60 | Synthetic; legitimate and scam categories, with repeated template families grouped. SHA-256: `a58a8352670b96385d1ae6ec9e78d7e8d1fb7678ddca96c222b76a61a74690d7`. |
| Combined training input | 5,672 retained | ham 4,754; spam 918 | 5,159 unknown-provenance and 513 synthetic rows. Languages: unknown 5,428; English 132; Taglish 76; Filipino (`tl`) 36. Category is unknown for 5,287 rows; remaining categories have small supports. |
| `data/raw/ph_holdout.csv` | 264 | ham 124; spam 140 | Synthetic diagnostic only. All 264 rows marked synthetic; languages: English 149, Taglish 91, Filipino (`tl`) 24. SHA-256: `ec5ff937c0e2b55e160fa45cb5639b8afd9b1d86c481c230dd3213608a16ac51`. Current exact/normalized message and derived/explicit group overlap checks against training are zero. |
| Public UCI SMS Spam Collection | Imported local snapshot: 5,572 rows loaded; 415 normalized duplicate rows (within-corpus) | ham 4,825; spam 747 | UCI lists the historical English corpus under CC BY 4.0. It is not Philippine data; importing it requires the operator to obtain the source and preserve attribution. Dated correction 2026-12-02: the verified import is present in this local workspace as a git-ignored `data/raw/imported/uci_sms_spam.csv` (SHA-256 `18d69dd0...`) and participated in the [T2.3 overlap audit](benchmarks/cross-corpus-overlap-20261202.md); the `Not present in this workspace` reading above reflects an earlier tracked snapshot. See the official [UCI record](https://archive.ics.uci.edu/dataset/228/sms%2Bspam%2Bcollection). |
| PH Spam + Marketing SMS (w/ timestamps) | 8,895 raw rows fetched locally; 1,664 unique labeled rows after normalization; internal group-split diagnostic recorded 2026-11-06 | `spam`, `ads`, `gov`, `notifs`, and `OTP` source categories; normalized to spam/ham | Publisher documentation says CC BY 4.0. This is one person's inbox, not a representative sample. The result is not an independent-corpus or consented evaluation; see the [message-free diagnostic report](benchmarks/ph-public-inbox-diagnostic-20261106.json), [evaluation.md](evaluation.md), and [data/external/README.md](../data/external/README.md). |
| Philippine Spam/Scam SMS (bwandowando) | **STOPPED 2026-11-28 before normalization**; license verified CC BY-NC-SA 4.0 via the Kaggle API; archive inspected once and kept local-only under git-ignored `data/external/` (never normalized, redistributed, or quoted) | — (1,023 rows, spam-only collection, no ham/spam label column) | The archive contains real personal data beyond SMS text: partially-masked real sender numbers, phone-number hashes (trivially reversible over the PH mobile space), per-message timestamps, and at least one apparently-unmasked sender identifier. The brief's stop clause fired; no downloader integration, diagnostic, or cross-corpus check was run. Unblock paths and the Tagalog-SMS precedent contrast: [stop report](benchmarks/bwandowando-stop-report-20261128.md). |
| Tagalog-SMS | CC0 local downloader added; **fetched + normalized 2026-11-28** (2,739 rows; 715 duplicates excluded; 0 blank/redacted) and **evaluated with a message-free diagnostic** | spam 645; ads 178; gov 79; notifs 2,039; otp 513 → normalized ham/spam | Kaggle metadata confirms CC0: Public Domain (verified via the Kaggle API). The export includes sender metadata and timestamps; normalization drops the sender field. Diagnostic: precision 0.348 / recall 0.559 at threshold 0.50 — poor transfer to real Tagalog traffic; per-category FP/FN in the [message-free report](benchmarks/tagalog-sms_spam_detector_v1-2026-11-28.json). Diagnostic only — not representative traffic. |

The project does not state a separate license for its synthetic CSV content.
Do not infer redistribution rights from the synthetic label. The local
`spam.csv` remains `unknown`; matching the UCI row count or schema does not
prove it came from UCI.

## Evaluation and reproducibility

The repository now includes a message-free benchmark report at
[`docs/benchmarks/uci-synthetic-ph-diagnostic-20261022.json`](benchmarks/uci-synthetic-ph-diagnostic-20261022.json).
It uses the verified UCI public English corpus plus tracked synthetic training
fixtures, and evaluates the tracked synthetic Philippine holdout separately.
The report records the exact evaluated artifact hash, source revision and
dirty-tree flag, dependency versions, configuration, source hashes, split
membership fingerprints, per-provenance errors, coverage, and uncertainty. It
was generated from an uncommitted source tree; preserve the associated diff if
reproducing that exact run. These diagnostic scores do not establish Philippine
real-world accuracy. The `models/` files are local ignored artifacts, so a
clean checkout cannot independently verify the artifact unless it is retrained
and its hash matches the report. In this workspace as of 2026-11-27, no API
instance is left running; when started via the quickstart it serves
`models/demo_synthetic.pkl` (`synthetic-demo` metadata, synthetic-only
training, validation-tuned threshold). Any locally served artifact is still
not evidence of current source performance. The stale legacy
`spam_detector_v1.pkl` and 2026-10-20 candidate artifacts were deleted from
this workspace; the `spam_detector_v1` name remains the canonical `make train`
output and is regenerated by training.

Training removes exact and normalized duplicates before splitting. The default
split keeps known groups together; threshold selection uses validation only,
and the final internal test split is separate. Model selection and calibration
must also use group-isolated folds. Synthetic checks are not independent field
validation. Use `python -m src.evaluate --json-out <protected-report-path>` to
produce a machine-readable evaluation for a specific model and input set.
Keep the report with its source hashes, model version, split fingerprint,
settings, and sample counts in a restricted location when private data is used.

No real-world Philippine performance claim is currently supported. Establishing
one requires consented, de-identified Philippine messages with independently
reviewed labels, adequate legitimate OTP/bank/delivery/bill/everyday examples,
scam campaigns held out by campaign and time, and an untouched evaluation set.
Keep that set out of model selection, calibration, and threshold tuning.

For the local-only workflow, run `make datasets` for PH Spam + Marketing SMS
(public publisher CSV; no Kaggle credentials needed) or
`make datasets DATASET=tagalog-sms` (Kaggle credentials required), then evaluate that
corpus's own normalized file with `make eval DATA=... MODEL=...`. Public,
synthetic, and consented examples cannot be combined into a single evaluation
report. The PH corpus has only the limited internal split diagnostic linked
above. Tagalog-SMS has since been evaluated with its own message-free
diagnostic (2026-11-28, linked above); that report also cannot establish
representative Philippine performance, and neither result may be cited as
field accuracy.
