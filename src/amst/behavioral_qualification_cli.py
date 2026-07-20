"""Command-line entry point for behavioral metric qualification v0.2."""

from __future__ import annotations

import argparse
from pathlib import Path

from .behavioral_qualification import run_behavioral_qualification


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run the frozen beacon-derived behavioral qualification"
    )
    parser.add_argument("--freeze", required=True, type=Path)
    parser.add_argument("--beacon", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    checks, summary = run_behavioral_qualification(
        args.output, freeze_path=args.freeze, beacon_path=args.beacon
    )
    print(
        "Behavioral qualification: "
        f"{summary['passed_check_count']}/{len(checks)} frozen gates passed"
    )
    print(f"Report: {args.output / 'report.md'}")
    return 1 if summary["failed_check_count"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
