"""Command-line entry point for the cross-system development smoke lane."""

from __future__ import annotations

import argparse
from pathlib import Path

from .cross_system import run_cross_system_smoke


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Validate and score neutral ALife exchange artifacts"
    )
    parser.add_argument("artifact", nargs="+", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    checks, summary = run_cross_system_smoke(tuple(args.artifact), args.output)
    print(
        f"Cross-system smoke: {summary['passed_check_count']}/{len(checks)} checks passed"
    )
    print(f"Report: {args.output / 'report.md'}")
    return 1 if summary["failed_check_count"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
