# Cross-corpus overlap audit (2026-12-02)

Message-free aggregate record: no SMS content, sender metadata, path, row
identifier, or template signature is quoted here. Raw numbers:
[cross-corpus-overlap-20261202.json](cross-corpus-overlap-20261202.json).

## What was run

`python -m src.corpus_audit` on the existing normalized approved local files
(the verified UCI import, the PH inbox snapshot, and the Tagalog-SMS snapshot)
plus the tracked synthetic training and holdout fixtures. The audit does not
download, fit a classifier, open consented data, or modify the model.

| Corpus role | Rows loaded | Class counts (ham / spam) | Source SHA-256 |
|---|---:|---|---|
| `uci` | 5,572 | 4,825 / 747 | `18d69dd0…` |
| `ph_inbox` | 1,664 | 65 / 1,599 | `981f837c…` |
| `tagalog` | 2,739 | 1,995 / 744 | `cc750662…` |
| `synthetic_training` | 513 | 237 / 276 | five tracked supplement hashes |
| `synthetic_holdout` | 264 | 124 / 140 | `ec5ff937…` |

## Results

All five corpora pass the within-corpus checks: zero normalized
conflicting-label keys and zero conflicting-label pairs. The UCI import shows
415 normalized duplicate rows (its recorded duplicate count); the other four
corpora show none.

Between-corpus pair counts (exact and normalized overlap are counted
separately from near-duplicate candidates, which are heuristic screens at the
0.90 cosine and 0.90 sequence thresholds):

| Pair | Exact keys / row-pairs | Normalized keys / row-pairs | Conflicting-label pairs | Near-duplicate candidates | Near-duplicate conflicting-label pairs |
|---|---:|---:|---:|---:|---:|
| uci – ph_inbox | 0 / 0 | 0 / 0 | 0 | 0 | 0 |
| uci – tagalog | 1 / 4 | 1 / 4 | 4 | 0 | 0 |
| uci – synthetic_training | 0 / 0 | 0 / 0 | 0 | 0 | 0 |
| uci – synthetic_holdout | 0 / 0 | 0 / 0 | 0 | 0 | 0 |
| ph_inbox – tagalog | 76 / 76 | 123 / 123 | 20 | 64 | 13 |
| ph_inbox – synthetic_training | 0 / 0 | 0 / 0 | 0 | 0 | 0 |
| ph_inbox – synthetic_holdout | 0 / 0 | 0 / 0 | 0 | 0 | 0 |
| tagalog – synthetic_training | 0 / 0 | 0 / 0 | 0 | 0 | 0 |
| tagalog – synthetic_holdout | 0 / 0 | 0 / 0 | 0 | 0 | 0 |
| synthetic_training – synthetic_holdout | 0 / 0 | 0 / 0 | 2 | 0 | 0 |

The template-key screen also reports category-independent template overlap:
the only nonzero template pairs are uci–ph_inbox (1 key / 1 row-pair),
uci–tagalog (2 keys / 21 row-pairs), ph_inbox–tagalog (162 keys / 939
row-pairs), and synthetic_training–synthetic_holdout (2 keys / 2 row-pairs).

## Reading

- **The tracked synthetic fixtures share no measured overlap with any public
  corpus at the 0.90 thresholds**: zero exact, zero normalized, and zero
  near-duplicate candidates in all eight synthetic–public comparisons. Style
  overlap between synthetic and public data is quantified as absent by this
  screen, not assumed.
- **The two public PH corpora overlap each other**: 76 exact shared messages
  (123 normalized), 20 conflicting-label pairs, and 64 near-duplicate
  candidates (13 with conflicting labels). The same single-inbox publisher
  lineage (the PH inbox publisher compiled the Tagalog corpus export) is the
  known cause; the row-pair counts include repeats and are not distinct-row
  counts.
- The uci–tagalog exact pair carries a conflicting label (4 row-pairs; the
  recorded cross-source label-conflict exclusion).

This is a heuristic diagnostic, not evidence of confirmed duplicates or
population independence. Candidate overlap requires private review before any
future development split. It is not a release gate and not model performance
evidence during the program's pilot phase. The blocked bwandowando and merged
Hugging Face corpora were not included.
