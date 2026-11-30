# Repository parity record (gate G0) - 2026-11-30

Message-free record: no SMS content, sender data or corpus text is quoted.
This page closes **gate G0** from the proposed
[program calendar](../PROGRAM_18M.md) and nothing else. It makes no performance
claim and authorizes no collection, evaluation, release or deployment.

## What was wrong

A local checkout held `main` 9 commits ahead of and 196 commits behind
`origin/main` (`d35df66`, PR #62, 2026-11-29). Its dated documents predated the
governance decisions of 2026-11-28, so reading them produced a false picture:
the release criteria appeared unapproved, the coverage floor appeared to be 78%,
and Tagalog-SMS appeared never to have been fetched. None of that was true of
the project - only of that tree.

## Method: content comparison, not patch identity

`git cherry` compares patch-ids, which misleads after a rebase or a rewrite, so
every diverged commit was compared by the *content* it claims to introduce,
searched for in `origin/main`. Result: all nine are already upstream, either
verbatim or as a superset.

| Local commit | Subject | Upstream evidence | Disposition |
|---|---|---|---|
| `4199144` | keep container access logs content-free | `origin/main:Dockerfile` carries `--no-access-log` **and** `--no-proxy-headers` | Superseded (upstream is stricter) |
| `a245213` | align architecture claims with runtime behavior | Architecture corrections all present upstream (`SMSD_MAX_MESSAGE_LENGTH`, `spam_detector_v1.pkl`, de-duplication wording, candidate-grid wording) | Superseded |
| `dc059f0` | correct threshold selection description | `src/metrics.py` carries the precision-weighted F0.5 tie-break wording | Superseded |
| `e095c06` | expose feedback triage workflows | `Makefile` has `feedback-summary` and `triage-feedback` targets | Superseded |
| `fbb2724` | add dependency and security checks | `.github/dependabot.yml` and `.github/workflows/security.yml` both present | Superseded |
| `e4be144` | add an inference performance budget | `scripts/check_performance_budget.py` present upstream | Superseded |
| `c3fb0c0` | raise the coverage ratchet to 82 percent | Upstream floor is **85%** (D6 target reached 2026-11-29) | Superseded by a stricter ratchet |
| `2fbb58c` | configure drift monitoring from the model artifact | Upstream implements the same capability differently: `train.py --monitor-baseline-output/--monitor-baseline-source`, `default_monitor.configure_artifact_baseline`, and the doctor's `no_baseline_configured` handling | Superseded by a different design |
| `0942867` | require a verified model sidecar in production | Already contained in `origin/main` | Redundant |

No commit lost unique work, so nothing was re-issued. A safety branch
`backup/local-main-20261130` was created at `2fbb58c` before the local `main`
was reset to `origin/main`; it can be deleted once this record is reviewed.

## Evidence

| Check | Result |
|---|---|
| `main` vs `origin/main` | 0 ahead / 0 behind at `d35df66` |
| Full suite on Python 3.13.3 | **1042 passed**, 1 warning, 51.79 s |
| Coverage | **88.05%**, above the enforced 85% floor (reported, not a new ratchet) |
| Working tree | Clean. The two previously untracked directories are covered by upstream `.gitignore` (`models/releases/**`, `.superpowers/plans/`, plus `.superpowers/sdd/.gitignore`) |
| Dependency audit (pip-audit 2.10.1) | No known vulnerabilities in `constraints/py3.11.txt`, `py3.12.txt` or `py3.13.txt` |
| Constraint tiers | All three carry `opentelemetry-api==1.45.2`; tier files remain in lockstep |
| Headline-claims guard | Passed |

The 1042-test figure is higher than the 825 recorded in the roadmap log on
2026-11-29 because PR #62 landed after that entry. It is the same kind of
number - a test count, not evidence quality.

## Dated corrections applied

Documentation was corrected by adding dated "superseded" notes, not by
rewriting history:

- [`ROADMAP.md`](../ROADMAP.md) section 0 - the 2026-11-27 snapshot is
  preserved verbatim and marked superseded, with a dated current-state table
  underneath.
- [`DATASET_INVENTORY.md`](../DATASET_INVENTORY.md) - the closing paragraph no
  longer says Tagalog-SMS was never evaluated.
- [`PH_FIELD_EVALUATION_READINESS.md`](../PH_FIELD_EVALUATION_READINESS.md) -
  the go/no-go paragraph no longer claims no signed numerical criteria exist
  (D1 was decided 2026-11-28); it now names the two remaining blockers and the
  incomplete plan fields.
- [`IMPROVEMENT_EXECUTION.md`](../IMPROVEMENT_EXECUTION.md) - dated banner
  marking sections 1-2 and the section 7 snapshot as historical.

## Also filed

- [`v2-1-0-known-regressions-20261130.md`](v2-1-0-known-regressions-20261130.md) -
  the four measured defects that block promotion of the v2.1.0 candidate, with
  reproduction commands and closing evidence.
- [`../PROGRAM_18M.md`](../PROGRAM_18M.md) - the proposed 18-month calendar, still
  unapproved.

## Gate status

**G0: met on 2026-11-30.** Two limits on that statement: the suite was run on
Python 3.13 only, so the 3.11/3.12 legs are still CI-only evidence; and no
production pilot, field evaluation or release was performed or authorized.
