# G0 readiness: repository parity (2026-12-01)

**Due:** 2026-12-11. **Status: partially met.** Measurable clauses are proven
below; two clauses remain owner actions. Message-free.

**Update after PR #69 (2026-12-01).** The ten feature commits described below
are included in `main` through [PR #69](https://github.com/KhangTran69/sms-spam-detector/pull/69).
That PR also incorporated the local theme change in `f3c89dc` and `509607e`.
The divergence figures below describe the pre-publication checkout. Closing G0
still requires checking the current owner checkout and its remaining local files.

This page records what a clean checkout of `origin/main` (`7f2b974`) actually
reproduces, and separates that from the clauses only the owner can close. It
closes nothing by itself and claims no field performance.

Gate text: [PROGRAM_18M.md](../PROGRAM_18M.md) section 4, row G0:

> A clean `origin/main` checkout reproduces the CI baseline (825 passed, 4
> skipped, floor 85) on 3.11/3.12/3.13; no unpublished local commits; untracked
> work artifacts archived or removed; dated sections in `ROADMAP.md` section 0
> and `DATASET_INVENTORY.md` carry a dated correction instead of contradicting
> the progress log.

Two details in that wording were already stale when it was written:

- The `825 passed / 4 skipped` figures predate PRs #62-#68. The current baseline
  on `origin/main` is measured below.
- The three-interpreter clause cannot be proven from this machine, which has
  one interpreter (3.13.3). It is CI evidence, cited as such - not local evidence.

## Measured on a clean `origin/main` (`7f2b974`), 2026-12-01 03:10

| # | Clause | Check | Result |
|---|---|---|---|
| 1 | Suite reproduces | `pytest -q` on a clean checkout | **1062 passed, 3 skipped**, 1 warning, 32.3 s |
| 2 | Coverage floor | `--cov-fail-under=85` enforced in that run | met (88.06% on this tree in the #67 run) |
| 3 | Types | `mypy src api` | **Success**, 53 source files |
| 4 | Lint | `ruff check src scripts tests api` | **All checks passed** |
| 5 | Format | `ruff format --check src scripts tests api` | **141 files already formatted** |
| 6 | Claims guard | `scripts/check_headline_claims.py` | **passed**, 3 files |
| 7 | Model pin | `scripts/verify_model_pin.py` | pin format valid; no bundle local (git-ignored) |
| 8 | Interpreter matrix 3.11/3.12/3.13 | CI matrix on PR #68, **superseded by a local run same day** | CI green; a local three-interpreter reproduction was added in [g0-matrix-reproduction-20261201.md](g0-matrix-reproduction-20261201.md), which corrects this row. The "not obtainable on this machine" statement was wrong: `python3.11/3.12/3.13` and `uv` are installed under `~/.local/bin` |
| 9 | Dated docs corrections | PR #64 changes to ROADMAP section 0, DATASET_INVENTORY, readiness go/no-go, IMPROVEMENT_EXECUTION | merged; each carries its own dated note |
| 10 | No unpublished local commits | `git rev-list --count origin/main..main` on the primary checkout | **NOT met: 11** (10 commits + 1 merge) - owner action |
| 11 | Untracked work artifacts resolved | `git check-ignore` on each directory | `models/releases/**` (`.gitignore:46`) and `.superpowers/plans/` (`.gitignore:47`) are ignored, so archived in place. `.superpowers/sdd/**` is not matched by a repo rule; it exists only in the primary checkout and depends on a local `.gitignore` there |

## The open clause, stated precisely

Clause 10 is false today, and only the owner can close it. Primary checkout
`main` is **11 commits ahead of and 6 behind** `origin/main` (`7f2b974`).

- The 10 feature commits are genuinely local. Their added paths -
  `src/error_analysis.py`, `scripts/repeated_cv_report.py`,
  `data/raw/ph_hard_negatives.csv`, `eslint.config.js`,
  `tests/test_error_analysis.py` - do not exist upstream. Verified by content
  comparison, not by title.
- The 11th is a local merge commit integrating `origin/main`; not new work.
- **They merge cleanly.** A dry-run merge of the 10 commits onto `origin/main`
  on a throwaway worktree finished with zero conflicts. So clause 10 can be
  closed by a publish decision, not by a rebase project - but it is the owner's
  decision.
- **One file is not covered by that green result.** `api/web/app.js` carries an
  uncommitted local edit and also changed upstream between the two histories.
  Publishing will require reconciling it. No agent should do that silently:
  the local edit's intent is not recorded anywhere this agent can read.

## What is not claimed

- This run is one interpreter. The 3.11/3.12 claim is a CI run reference, not a
  local result.
- The suite ran on a derived clean worktree (`docs/g0-readiness`), not on the
  owner's primary checkout, which is dirty by one file.
- The dated corrections predate this report and describe the program plan; they
  are not this report's own work.
- Nothing here is an owner signature.

## What the owner can do to close G0

1. Decide the fate of the 10 unpublished commits. Measured: local-only, disjoint
   from the pilot docs work, merge into current `origin/main` without conflict.
   Nothing in the repository blocks publishing them or parking them.
2. Reconcile `api/web/app.js`, or declare the local edit scratch and discard it.
3. Fast-forward the primary checkout once step 1 is done.
4. Paste the CI run URLs for the 3.11/3.12/3.13 legs against clause 8, so the
   matrix is cited rather than asserted.

## Reproduction

```bash
git worktree add --detach /tmp/g0 origin/main
cd /tmp/g0
PYTHONPATH=. python -m pytest -q -p no:cacheprovider
PYTHONPATH=. python -m mypy src api
PYTHONPATH=. python -m ruff check src scripts tests api
PYTHONPATH=. python -m ruff format --check src scripts tests api
PYTHONPATH=. python scripts/check_headline_claims.py
PYTHONPATH=. python scripts/verify_model_pin.py
git rev-list --count origin/main..main   # run in the primary checkout, not this worktree
```

No SMS content, no sender data and no consent value appears in this record. The
only data-plane path it mentions, `models/releases/**`, is git-ignored.
