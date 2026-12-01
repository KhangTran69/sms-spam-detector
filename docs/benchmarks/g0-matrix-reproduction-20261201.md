# G0 reproduction note: clean-checkout CI baseline (2026-12-01)

**Closes:** gate G0 clause 8 of [PROGRAM_18M.md](../PROGRAM_18M.md) - the
three-interpreter matrix - **and** provides the "clean-tree CI reproduction"
artifact G0 lists as its required output (section 5, month 1; section 10,
2026-12-11 parity check).

Message-free. No SMS content, sender data or consent value appears here.

## Correction to the earlier readiness record

[g0-readiness-20261201.md](g0-readiness-20261201.md) recorded clause 8 as "**not
claimed from this machine** - the local venv is Python 3.13.3 only" and cited
CI. That was wrong about the machine, not about the method: `python3.11`,
`python3.12`, `python3.13` and `uv` are all installed under `~/.local/bin`. The
earlier statement came from checking the project venv instead of the
interpreter matrix, and is corrected here rather than quietly edited.

## Method

Three throwaway worktrees, all at the same commit - `origin/main` `7563164`,
which is PR #69's merge commit and contains #64-#69. Each gets an interpreter
pinned env built **only** from committed constraint files, then the full suite
plus the lint and type gates:

```bash
git worktree add --detach /tmp/mXYX origin/main      # XYX = 311, 312
uv venv --python 3.XY .venv                         # 3.11 / 3.12
uv pip install -r requirements.txt -r requirements-dev.txt \
    -c constraints/py3.XY.txt -e ".[dev]"
.venv/bin/python -m pytest -q -p no:cacheprovider
.venv/bin/python -m mypy src api
.venv/bin/python -m ruff check .
.venv/bin/python -m ruff format --check .
```

3.13 is the fresh `git clone` (not a worktree) made earlier today, same commit,
with `python3 -m venv` and no extra state.

## Result

| Interpreter | Constraint file | Suite | Coverage floor | mypy | ruff check | ruff format |
|---|---|---|---|---|---|---|
| CPython 3.11.15 | `constraints/py3.11.txt` | **1070 passed, 4 skipped** | enforced, met | 54 files clean | passed | 195 files |
| CPython 3.12.13 | `constraints/py3.12.txt` | **1070 passed, 4 skipped** | enforced, met | 54 files clean | passed | 195 files |
| CPython 3.13.12 | `constraints/py3.13.txt` | **1070 passed, 4 skipped** | enforced, met | 54 files clean | passed | 195 files |

All three runs are identical in count and outcome. The 4 skips are the same on
each: three `tests/test_data.py` cases that require the not-downloaded base
dataset, and one `tests/test_download_datasets.py` case that requires the
optional `openpyxl` `datasets` extra (CI installs `openpyxl` explicitly, so CI
reports one fewer skip; both are expected-honest, not green-washing).

Installing the `datasets` extra locally turns the openpyxl skip into a pass:
`1071 passed, 3 skipped` on 3.13 - measured, recorded here so the skip is
accounted for rather than ignored.

## What this closes, and what it still does not

**Closed:** G0 clause "a clean `origin/main` checkout reproduces the CI baseline
... on 3.11/3.12/3.13" - for the suite, the coverage floor, mypy, and ruff, on
this host, from committed files only.

**Still open (owner):**
- 10 commits + 1 merge that exist only on a local `main`; they now merge into
  `7563164` cleanly but went through the gates here, so they remain the owner's
  publish/park decision.
- `api/web/app.js` dirty; its content is already upstream, and evidence that the
  local edit is redundant was recorded in the #69 review.
- bwandowando ruling still unwritten.

**Explicitly not claimed:** Windows, macOS x86, any interpreter below 3.11, or a
machine without `uv`. "Reproduces on this host from committed files" is the whole
of the claim.

## Rejected: an "installed pins match the constraint file" doctor check (2026-12-01)

A candidate hardening - `doctor` WARNs when installed versions disagree with
`constraints/py{version}.txt` - was implemented, exercised, and discarded
unmerged. Recorded so it is not re-derived.

**Why it was attempted.** `make doctor`'s `python-constraints` line only checks
that a file *exists* for the running interpreter. On a 3.13 machine, running the
README Quickstart's `py3.12.txt` step reports `OK`.

**What the exercise showed.**

- The tiers are effectively congruent for this purpose: `py3.12.txt` and
  `py3.13.txt` pin identical versions for every shared package; 3.11 differs
  only by `tomli` (3.11-only backport) and four transitive versions. Installing
  the "wrong" file therefore produces the same environment, so the file-existence
  check is not currently masking a real difference. This is why it was not
  urgent.
- A version comparison cannot tell which tier built an environment anyway, and
  produces false warnings: the dev environment legitimately carries
  `httpx2`, `httpcore2`, `truststore` and newer `certifi`,
  `mypy`, `pandas` from `.[dev]` extra resolution that no constraint file pins.
- The check would false-WARN on a correctly-built environment and still miss
  a genuinely mis-tiered one, which is the opposite of what a gate is for.

**What to do instead, if this ever matters.** Have `make dev-install` (and the
install path a contributor uses) print the tier file it consumed, and keep that
in the tool's own output. Attribution at the point of build beats reconstruction
at the point of diagnosis. Not implemented here - it is a small change with no
current failure behind it.

**Related signal, already covered elsewhere.** If a pin genuinely drifts, the
existing CI matrix (three interpreters, `make lint typecheck test`, dependency
audit) fails on the tier that would break, which is a stronger signal than a
local WARN.
