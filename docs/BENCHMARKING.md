# Reproducible benchmark reports

The evaluator can write a message-free JSON report containing dataset file
hashes and aggregate counts, model version and metadata, split configuration and
membership fingerprints, validation threshold diagnostics, false positives,
missed spam, language/category coverage, and uncertainty intervals. Reports
describe only the supplied data and split. A consented Philippine benchmark is
not available yet; never present synthetic or unknown-provenance scores as
Philippine real-world performance.

In subgroup rows, precision, recall, F1, or false-positive rate is `null` when
its denominator is empty. An unavailable rate must not be read as a measured
zero; pooled metrics retain their numeric zero-division convention for model
selection.

The checked-in [UCI + synthetic diagnostic report](benchmarks/uci-synthetic-ph-diagnostic-20261022.json)
is a reproducible example. Its internal test split reports public and synthetic
rows separately, and its external Philippine holdout is fully synthetic. The
report's `run.source_tree_clean` is false because it was generated while the
current changes were uncommitted; `run.source_revision` identifies the base
revision, so retain this change set when reproducing the run.

In this diagnostic run, the 810-row internal test split contains 740 public
corpus rows (1 false positive, 7 missed spam) and 70 synthetic rows (6 false
positives, 1 missed spam). Its separate 264-message synthetic Philippine
holdout has 4 false positives and 14 missed spam, with 0/69 template groups
overlapping training. The holdout covers 149 English, 91 Taglish, and 24
Filipino (`tl`) fixtures; category supports are uneven, and 3 of 8 fictional
e-wallet receipts plus 1 of 11 OTP examples were flagged. These counts describe
the fixtures only. The report includes Wilson marginal intervals and campaign
bootstrap uncertainty; small supports produce wide intervals and do not support
real-world accuracy estimates.

## Reproduce the public + synthetic diagnostic

The public input is the UCI SMS Spam Collection (CC BY 4.0), not a Philippine
corpus. Verify the archive and extracted TSV against the pinned hashes used by
CI before importing. Use a fresh ignored output filename if the default import
already exists:

```bash
mkdir -p .cache/uci
curl --fail --location --retry 3 --output .cache/uci/collection.zip \
  https://archive.ics.uci.edu/static/public/228/sms+spam+collection.zip
echo '1587ea43e58e82b14ff1f5425c88e17f8496bfcdb67a583dbff9eefaf9963ce3  .cache/uci/collection.zip' | shasum -a 256 -c
unzip -o -q .cache/uci/collection.zip SMSSpamCollection -d .cache/uci
echo '7d039a24a6083ed9ef0f806ebad56bbb976e3aeb8de05669173bfdc4996c239d  .cache/uci/SMSSpamCollection' | shasum -a 256 -c

python -m src.import_public_dataset \
  --input .cache/uci/SMSSpamCollection --format uci-tsv \
  --output data/raw/imported/uci_sms_spam.csv
python -m src.train \
  --data data/raw/imported/uci_sms_spam.csv \
  --output models/uci-synthetic-ph-diagnostic.pkl \
  --metadata-output models/uci-synthetic-ph-diagnostic.metadata.json \
  --holdout data/raw/ph_holdout.csv \
  --model-version uci-synthetic-ph-diagnostic-20261022 \
  --text-features combined
python -m src.evaluate \
  --data data/raw/imported/uci_sms_spam.csv \
  --model models/uci-synthetic-ph-diagnostic.pkl \
  --holdout data/raw/ph_holdout.csv --plot none \
  --json-out data/processed/uci-synthetic-ph-diagnostic.json
```

Training automatically adds the five tracked synthetic supplements. The report
breaks the mixed internal test split down by `data_kind`; keep public English
and synthetic Philippine diagnostic results separate when reporting them.
Never relabel the synthetic holdout as field data. The committed JSON identifies
the artifact evaluated by its SHA-256, but the model artifact itself is not
committed; reproduce training in the recorded dependency environment and compare
the artifact hash before treating a rerun as identical.

## Evaluate a frozen, consented holdout

Use the separate hash-bound consented workflow in
[`evaluation.md`](evaluation.md#consented-philippine-evaluation-gate), which
preflights independent labeling and consent, creates a chronological
campaign-separated sealed test split, registers coverage/uncertainty criteria,
and blocks metrics if provenance or separation checks fail. The older
`src.evaluate` command is for public, unknown, and synthetic engineering
diagnostics; it rejects a consented final holdout so the consent gates cannot
be bypassed. Keep all consented data and resulting reports in protected local
storage. The tracked synthetic holdout remains a pipeline diagnostic only.

## One-command candidate benchmark

`python -m src.benchmark` validates the named input paths, trains an isolated
candidate, evaluates its held-out split, and stores all artifacts in one new or
empty output directory. A public or consented base CSV must be named explicitly;
the command does not silently add the repository's synthetic supplements.
Training and evaluation use the same named sources and the same grouped split.
The report includes the candidate's exact byte hash, source revision and dirty
tree status, package versions, dataset hashes, split membership fingerprints,
class errors, coverage, uncertainty, and a fixed-threshold MultinomialNB baseline
fit only on the training groups. Baseline and candidate results use identical
test groups. Public and synthetic rows are broken out by provenance.

For example, with an already approved UCI import and tracked synthetic fixtures:

```bash
python -m src.benchmark \
  --data data/raw/imported/uci_sms_spam.csv \
  --supplement data/raw/ph_supplement.csv data/raw/ph_supplement_2.csv \
              data/raw/ph_supplement_3.csv data/raw/ph_supplement_4.csv \
              data/raw/ph_supplement_5.csv \
  --holdout data/raw/ph_holdout.csv \
  --output-dir data/processed/uci-synthetic-run
```

The holdout remains diagnostic and synthetic. For consented files, run
`python -m src.consented_data ... --purpose training` on each training input
and `--purpose evaluation` on the frozen holdout first, then keep the candidate
directory in the same protected workspace as its inputs. Reports omit message
text and local paths, but source hashes and aggregate metrics still derive from
private data. The command refuses to overwrite existing candidate or report
files. Its report schema is versioned; retain the artifact and manifest next to
the report when reproducing a result.

## Clean main reproduction (2026-11-01)

The [clean-main report](benchmarks/clean-main-6ac6a795-20261101.json) reproduces
commit `6ac6a795cce2d23b91796a0a9ca95844d2d565c4` with Python 3.13.3, the pinned
UCI archive and extracted-file hashes, five tracked synthetic supplements, and
the tracked synthetic holdout. It records the dependency versions, dataset
hashes, split fingerprint, class-specific results, fixed-threshold baseline,
and uncertainty. This is a public-plus-synthetic diagnostic, not a Philippine
field-accuracy estimate.

The [near-duplicate audit](benchmarks/clean-main-6ac6a795-20261101-near-duplicate-audit.json)
records zero exact or normalized duplicates and zero template-group overlap,
including zero overlap with the 69 holdout groups. A separate screen required
both a TF-IDF character 3–5-gram cosine similarity of at least 0.90 and a
case-folded SequenceMatcher sequence ratio of at least 0.90. It found 14
high-similarity candidate pairs across internal splits (6 train/validation and
8 train/test); all pairs shared a label and came from the public corpus. The
screen found no pair with cosine
similarity of at least 0.80 between training rows and the synthetic holdout.
The internal pairs are possible template-leakage candidates rather than
confirmed duplicates. Group disjointness alone does not rule out near-duplicate
leakage; read the diagnostic scores with that limit.

## Clean main refresh (2026-11-17)

The [clean-main report](benchmarks/clean-main-bdeaf7-20261117.json) reproduces
commit `bdeaf7b492e65640d009c167c0bdd92625c3fda9` with Python 3.12.13 and the
repository's pinned Python 3.12 dependencies. The UCI archive and extracted TSV
matched the pinned hashes above: `1587ea43e58e82b14ff1f5425c88e17f8496bfcdb67a583dbff9eefaf9963ce3`
for the archive and `7d039a24a6083ed9ef0f806ebad56bbb976e3aeb8de05669173bfdc4996c239d`
for the extracted TSV. These source-file hashes are documented here because
the JSON report records the six benchmark input CSV file hashes, not the
download archive or extracted TSV. All six input-file hashes and the grouped
split fingerprint match the 2026-11-01 report, as do the fixed-threshold test,
baseline, and synthetic-holdout metrics. The current run reports test F1 0.9425
on 810 mixed-provenance rows, baseline Naive Bayes F1 0.8548 on the same split,
and F1 0.9333 on the separate 264-row synthetic Philippine holdout. Its model
artifact hash differs from the earlier run, so this is a matching input/split/
aggregate reproduction, not a claim of byte-identical model artifacts.

The test split contains 740 UCI public-English rows and 70 synthetic rows; the
holdout is synthetic. Neither result estimates representative Philippine
performance. The report contains aggregate metrics and hashes only, no message
text, and records `source_tree_clean: true` for the checked-out `main` commit.

## Clean main refresh (2026-11-21)

The [clean-main report](benchmarks/clean-main-f756098-20261121.json)
reproduces `main` at commit `f75609881dd518b8f9c34c534f103b42c05b1d3d` with Python 3.13.3
and the pinned Python 3.13 dependencies. The UCI archive and extracted TSV
matched the pinned SHA-256 hashes above. Five tracked synthetic supplements
were included in training; the separately evaluated 264-row Philippine
holdout remains synthetic. After duplicate removal, the complete input
dataset contains 5,670 rows: 5,157 public UCI and 513 synthetic. The grouped
training partition contains 4,050 rows: 3,676 public UCI and 374 synthetic.
The 810-row internal test split reports 740 UCI public-English examples
separately from 70 synthetic examples. At threshold 0.5, public UCI precision
is 0.9897, recall 0.9320, and F1 0.9600; the synthetic subgroup and holdout
metrics are diagnostics only.

This report was generated from a clean checkout at the recorded commit, records
the model and input hashes, and contains aggregate metrics without raw SMS
text. It reproduces a historical English corpus plus synthetic Philippine
fixtures; neither result estimates representative Philippine performance.

## Optional local transformer spike

The transformer is an opt-in research path. The default installation, default
training command, and default API continue to use the linear TF-IDF model. The
local loader supports XLM-RoBERTa sequence-classification artifacts only and
never downloads a checkpoint. Obtain and review any base checkpoint separately
before supplying its local directory.

Install the optional stack for the active Python minor version; the three
constraint files pin the same compatibility set for Python 3.11, 3.12, and
3.13; the optional stack was not installed for this repository validation run:

```bash
python -m pip install -e ".[transform]" -c constraints/transform-py3.11.txt
```

Replace the constraints filename with `transform-py3.12.txt` or
`transform-py3.13.txt` for those interpreters. The base `.[dev]` install does
not install PyTorch, Transformers, or Accelerate.

The source-tree training CLI accepts only explicit local data and model paths.
For the combined linear-plus-transformer workflow, name approved non-synthetic
training data, disable implicit supplements, and do not pass any sealed test
file as training input:

```bash
python -m src.train \
  --data /protected/path/approved-training.csv \
  --no-supplements --holdout none \
  --output /protected/path/linear-candidate.pkl \
  --ensemble \
  --transformer-base-model /protected/path/xlm-roberta-base \
  --transformer-output /protected/path/xlm-roberta-smsd-candidate
```

The transformer receives the exact group-aware split created for the linear
candidate. It trains on training groups and uses validation groups for the
Trainer's epoch evaluation and to select its own precision-first decision
threshold; it does not receive the test rows. This threshold selection does
not calibrate the transformer's raw scores. The independent
`scripts/finetune_transformer.py` command follows the same split and provenance
checks. Synthetic-only runs fail unless `--allow-synthetic-demo` is explicit;
synthetic output and mixed synthetic output are marked `demo_quality`. Unknown
provenance is rejected, including when the synthetic-demo flag is supplied.
The output provenance file records the base-checkpoint hash and a hash of the
trained model/tokenizer files (excluding the provenance file itself), plus
source hashes, versions, and split membership fingerprint. It contains no
message text.

To route uncertain API predictions, set both server-side environment variables
before startup:

```bash
SMSD_TRANSFORMER_MODEL_PATH=/protected/path/xlm-roberta-smsd-candidate \
SMSD_TRANSFORMER_CONFIDENCE_BAND=0.10 \
make serve
```

Only messages for which `abs(linear_spam_score - linear_decision_threshold) < band`
are sent to the local transformer when the linear artifact marks its score as
calibrated. If the linear score is uncalibrated, all results remain linear.
Other out-of-band results also remain linear. Each API result
contains `model_path`; transformer-routed results have
`probability_calibrated: false` and identify the transformer artifact using a
prefix of its verified content hash in `model_version`. The transformer's
separate decision threshold was selected on validation data; its score has not
been calibrated. The linear decision threshold remains unchanged. These commands do
not generate a transformer test or holdout accuracy report. Anonymous
correction feedback is disabled while the optional transformer is configured,
because the feedback contract cannot identify which inference route produced
the result. The default linear latency regression test is automated; optional
ensemble latency is documented but has no enforced budget.

**No promotion decision is currently possible.** The Task 5 real-holdout
comparison has not been run, and no minimum improvement margin was registered
in advance. The model card leaves that margin intentionally unset. The
ensemble must remain disabled until the project owner registers the comparison
procedure and minimum margin, and an authorized run evaluates both candidates
against the same approved, hash-bound real holdout. Synthetic checks, local
plumbing tests, and public corpus scores cannot satisfy that gate.

## Cross-corpus overlap audit (T2.3)

Run the aggregate-only audit on existing, normalized approved public files and
the tracked fictional fixtures. It does not download, fit a classifier, open
consented data, or modify the model.

```bash
python -m src.corpus_audit \
  --uci data/raw/imported/uci_sms_spam.csv \
  --ph-inbox data/external/ph-spam-marketing-sms.csv \
  --tagalog data/external/tagalog-sms.csv \
  --include-synthetic
```

Omit unavailable public inputs; at least two roles must remain. The
`--include-synthetic` switch supplies both tracked training and holdout
fixtures, so the command can be rehearsed without private data. The report
records file-level SHA-256 digests, class counts, exact and normalized
overlap, category-independent template overlap, conflicting-label pairs, and
near-duplicate candidate counts. It does not emit messages, source paths,
individual identifiers, or template signatures. Exact and normalized counts
are deliberately separate from the near-duplicate counts; row-pair counts
include repeats to expose duplication rather than remove it.

The pair-local similarity screen follows the historical 0.90 cosine and 0.90
sequence thresholds. Row, byte and sequence-work budgets refuse oversized
runs instead of reporting partial overlap counts. It is a heuristic diagnostic, not evidence of confirmed
duplicates or population independence. Review candidate overlap privately
before any future development split; do not automatically relabel or delete
rows. Keep the blocked merged and bwandowando corpora out of the audit. No
consented or sealed data is accepted by this command. Never use this output
as a release gate or as model performance evidence. A full real-corpus run
requires the existing local approved snapshots; CI exercises fictional data
only.

Executed on 2026-12-02 on the verified UCI import, the PH inbox snapshot, the
Tagalog-SMS snapshot, and the tracked synthetic fixtures:
[cross-corpus-overlap-20261202.json](benchmarks/cross-corpus-overlap-20261202.json)
(summary: [cross-corpus-overlap-20261202.md](benchmarks/cross-corpus-overlap-20261202.md)).
The synthetic fixtures show zero exact, normalized, and near-duplicate overlap
with every public corpus at the 0.90 thresholds; the two public PH corpora
share 76 exact messages and 64 near-duplicate candidates (single-inbox
publisher lineage), all subject to private review before any development
split. This record is a diagnostic, not evidence of independence.

## Synthetic formatting robustness diagnostic

Run `python -m src.robustness_audit --model models/ci-smoke.pkl` after training
or selecting a trusted local fixture artifact. The command verifies the SHA-256
of the tracked synthetic holdout before parsing it. It pairs each row with
predefined formatting changes and uses the stored decision threshold. The report
includes class support, false positives and false negatives, new and corrected
errors, changed rows, and prediction flips. The `by_category` and `by_language`
sections break down the same paired results. Language codes use `en` (English),
`tl` (Filipino), and `tl-en` (Taglish).

Pass `--include-hard-negatives` to add a separate report for the pinned
35-row legitimate challenge set, including OTP and government notices. Support
in that set measures legitimate-message false positives. Artifact and fixture
digests identify the inputs. The report contains aggregate counts only, and
performance claims and threshold decisions require the registered evidence.

The overlap report also records within-corpus normalized duplicate excess,
conflicting-label keys and conflicting-label row pairs, plus distinct
left/right row counts involved in near-duplicate candidates. These supplement,
rather than replace, exact cross-corpus pair counts. The 0.90 similarity
cutoffs are unchanged; boundary tests cover equality, below-cutoff values,
and rejection by the separate sequence gate.

### Development-only formatting and class-weight comparisons

The original feature contract and frozen artifacts stay unchanged. Run the separate diagnostic only on a custodian-approved development snapshot, never a sealed test or a whole corpus containing frozen test membership:

```bash
python -m src.development_study --role tagalog --development /private/approved-dev.csv --approved-sha256 APPROVED_DIGEST --folds 3
```

The tool verifies the exact snapshot hash, refuses known historical frozen input fingerprints, normalized duplicates, class conflicts and cross-fold template/near-duplicate candidates at the existing 0.90 cutoffs. It compares fixed logistic-regression recipes with and without class weighting and NFKC/casefold/whitespace canonicalization on identical group-isolated folds. It reports aggregate error counts, score calibration and paired formatting changes; no model artifact, message text or row identifier is emitted. The custodian must verify independence even for changed file encodings or subsets. Synthetic fixtures exercise the complete fitting path, not independent Philippine evidence. No threshold tuning or production preprocessing change is made.

Development-study schema v2 preserves declared campaign groups and unites them transitively with masked template families before assigning folds. Each row must occur in exactly one validation fold; every train/validation pair must be complete and disjoint. Reports include class support, component count, and paired false-positive/false-negative transitions against the unweighted original-input recipe and within formatting variants. These are diagnostics, not a frozen-baseline release comparison or an independent field estimate.

### Release-evidence validation

The existing CI quality and performance guards fail closed on invalid evidence.
The F1 guard requires finite unit-interval scores, a nonempty internal test
with both classes, consistent confusion counts and derived rates, the stored
decision threshold, and a finite calibration diagnostic. The latency guard
requires finite nonnegative measurements and finite positive budgets. Invalid
reports do not constitute a passing gate. The existing F1 floor (0.90),
latency budgets (250 ms p95 and 10,000 ms load) and independent consented-study
criteria remain unchanged. A passing engineering diagnostic is not a release
approval or a representative Philippine field estimate.
