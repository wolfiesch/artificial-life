"""Command-line entry point for behavioral metric adversarial testing."""

from __future__ import annotations

import argparse
from pathlib import Path

from .behavioral_redteam import V2_EXPECTED_OUTCOMES, run_behavioral_redteam
from .metrics.behavioral import (
    evogrid_behavioral_metrics,
    evogrid_behavioral_metrics_v2,
)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run adversarial tests against the behavioral metrics"
    )
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--fixture-seed", type=int, default=101)
    parser.add_argument("--metric-version", choices=("v0.1", "v0.2"), default="v0.1")
    parser.add_argument(
        "--search-seeds",
        nargs="+",
        type=int,
        default=[1001, 1002, 1003, 1004, 1005, 1006, 1007, 1008],
    )
    args = parser.parse_args()
    metrics = (
        evogrid_behavioral_metrics_v2()
        if args.metric_version == "v0.2"
        else evogrid_behavioral_metrics()
    )
    attacks, checks = run_behavioral_redteam(
        args.output,
        fixture_seed=args.fixture_seed,
        search_seeds=tuple(args.search_seeds),
        metrics=metrics,
        expected_outcomes=(
            V2_EXPECTED_OUTCOMES if args.metric_version == "v0.2" else None
        ),
        schema_version=f"behavioral-redteam-{args.metric_version}",
    )
    exposed = sum(
        attack["observed_outcome"] == "limitation_exposed" for attack in attacks
    )
    print(
        "Behavioral red team: "
        f"{sum(check['passed'] for check in checks)}/{len(checks)} "
        f"attacks classified as expected; limitations exposed={exposed}"
    )
    print(f"Report: {args.output / 'report.md'}")
    return 1 if any(not check["passed"] for check in checks) else 0


if __name__ == "__main__":
    raise SystemExit(main())
