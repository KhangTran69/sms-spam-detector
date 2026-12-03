"""Check draft evaluation rules using one selected JSON file.

The report covers the draft rules only. Registration, dataset and model
matching, consent, custody, and scoring remain with the sealed evaluator.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from src.evaluation_plan import PlanReadError, draft_rule_blockers, read_evaluation_plan

TEMPLATE_PATH = Path(__file__).resolve().parents[1] / "docs" / "templates" / "consented-evaluation-plan.json"
MAX_PLAN_BYTES = 256 * 1024


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--template", action="store_true", help="Check the repository's plan template.")
    source.add_argument("--plan", type=Path, help="Check a private draft plan JSON file (maximum 256 KiB).")
    args = parser.parse_args(argv)
    try:
        plan, _ = read_evaluation_plan(TEMPLATE_PATH if args.template else args.plan, max_bytes=MAX_PLAN_BYTES)
        blockers = draft_rule_blockers(plan)
    except PlanReadError as exc:
        blockers = [str(exc)]
    print(
        json.dumps(
            {
                "status": "blocked" if blockers else "valid_draft_rules",
                "scope": "draft_plan_rules",
                "blockers": blockers,
            },
            sort_keys=True,
        )
    )
    return 2 if blockers else 0


if __name__ == "__main__":
    raise SystemExit(main())
