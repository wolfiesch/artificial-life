"""Command-line entry point for the current smoke gate."""

from __future__ import annotations

import argparse
from pathlib import Path

from .evaluate import run_smoke


def parser() -> argparse.ArgumentParser:
    value = argparse.ArgumentParser(
        description="Run the AMST v0.1 deterministic smoke gate"
    )
    value.add_argument(
        "--output", type=Path, required=True, help="new immutable artifact directory"
    )
    value.add_argument("--seed", type=int, default=20260719)
    return value


def main() -> int:
    args = parser().parse_args()
    _, checks = run_smoke(args.output, args.seed)
    failed = [item for item in checks if not item["passed"]]
    print(f"AMST smoke gate: {len(checks) - len(failed)}/{len(checks)} checks passed")
    print(f"Report: {args.output / 'report.md'}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
