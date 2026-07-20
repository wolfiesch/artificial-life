"""Command-line entry point for renderer-independent metric development."""

from __future__ import annotations

import argparse
from pathlib import Path

from .behavioral_evaluate import run_behavioral_regression
from .metrics.behavioral import (
    evogrid_behavioral_metrics,
    evogrid_behavioral_metrics_v2,
)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run renderer-independent behavioral metric regressions"
    )
    parser.add_argument("--source-qualification", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--causal-seeds", nargs="+", type=int, default=[101, 202])
    parser.add_argument("--metric-version", choices=("v0.1", "v0.2"), default="v0.1")
    args = parser.parse_args()
    metrics = (
        evogrid_behavioral_metrics_v2()
        if args.metric_version == "v0.2"
        else evogrid_behavioral_metrics()
    )
    checks, summary = run_behavioral_regression(
        args.source_qualification,
        args.output,
        causal_seeds=tuple(args.causal_seeds),
        metrics=metrics,
        schema_version=f"behavioral-regression-{args.metric_version}",
    )
    print(
        "Behavioral regression: "
        f"{summary['passed_check_count']}/{summary['check_count']} checks passed"
    )
    print(f"Report: {args.output / 'report.md'}")
    return 1 if any(not check["passed"] for check in checks) else 0


if __name__ == "__main__":
    raise SystemExit(main())
