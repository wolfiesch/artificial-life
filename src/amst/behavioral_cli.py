"""Command-line entry point for renderer-independent metric development."""

from __future__ import annotations

import argparse
from pathlib import Path

from .behavioral_evaluate import run_behavioral_regression


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run renderer-independent behavioral metric regressions"
    )
    parser.add_argument("--source-qualification", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--causal-seeds", nargs="+", type=int, default=[101, 202])
    args = parser.parse_args()
    checks, summary = run_behavioral_regression(
        args.source_qualification,
        args.output,
        causal_seeds=tuple(args.causal_seeds),
    )
    print(
        "Behavioral regression: "
        f"{summary['passed_check_count']}/{summary['check_count']} checks passed"
    )
    print(f"Report: {args.output / 'report.md'}")
    return 1 if any(not check["passed"] for check in checks) else 0


if __name__ == "__main__":
    raise SystemExit(main())
