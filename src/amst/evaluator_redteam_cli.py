"""Command-line entry point for evaluator mutation qualification."""

from __future__ import annotations

import argparse
from pathlib import Path

from .evaluator_redteam import run_evaluator_redteam


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Prove that evaluator bookkeeping corruptions are rejected"
    )
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--seed", type=int, default=20_260_719)
    args = parser.parse_args()
    _, checks = run_evaluator_redteam(args.output, seed=args.seed)
    failed = [check for check in checks if not check["passed"]]
    print(
        "Evaluator red team: "
        f"{len(checks) - len(failed)}/{len(checks)} mutations caught"
    )
    print(f"Report: {args.output / 'report.md'}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
