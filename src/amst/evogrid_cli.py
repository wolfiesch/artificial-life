"""Command-line entry point for EvoGrid causal-fixture qualification."""

from __future__ import annotations

import argparse
from pathlib import Path

from .evogrid_evaluate import run_evogrid_qualification


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run the EvoGrid causal-fixture qualification"
    )
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--seeds", nargs="+", type=int, default=[101, 202, 303])
    args = parser.parse_args()
    _, checks = run_evogrid_qualification(args.output, tuple(args.seeds))
    failed = [item for item in checks if not item["passed"]]
    print(
        f"EvoGrid qualification: {len(checks) - len(failed)}/{len(checks)} checks passed"
    )
    print(f"Report: {args.output / 'report.md'}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
