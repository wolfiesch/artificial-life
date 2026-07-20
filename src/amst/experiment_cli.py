"""Command-line interface for declarative AMST experiments."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .experiment import (
    freeze_model_selection,
    run_experiment_plan,
    write_experiment_plan,
)


def parser() -> argparse.ArgumentParser:
    value = argparse.ArgumentParser(
        description="Instantiate and run configuration-bound AMST experiments"
    )
    commands = value.add_subparsers(dest="command", required=True)

    instantiate = commands.add_parser(
        "instantiate",
        help="validate an experiment and split, then write an immutable run plan",
    )
    instantiate.add_argument("--experiment", required=True, type=Path)
    instantiate.add_argument("--split", required=True, type=Path)
    instantiate.add_argument("--selection", type=Path)
    instantiate.add_argument("--output", required=True, type=Path)

    run = commands.add_parser(
        "run", help="execute one previously instantiated experiment plan"
    )
    run.add_argument("--plan", required=True, type=Path)
    run.add_argument("--output", required=True, type=Path)

    freeze = commands.add_parser(
        "freeze-selection",
        help="freeze metric selection from a completed development artifact",
    )
    freeze.add_argument("--development-artifact", required=True, type=Path)
    freeze.add_argument("--output", required=True, type=Path)
    freeze.add_argument(
        "--metric-id",
        action="append",
        dest="metric_ids",
        help="metric to retain; repeat for multiple metrics (default: all)",
    )
    return value


def main(argv: list[str] | None = None) -> int:
    arguments = parser().parse_args(argv)
    try:
        if arguments.command == "instantiate":
            plan = write_experiment_plan(
                arguments.experiment,
                arguments.split,
                arguments.output,
                selection_path=arguments.selection,
            )
            payload = {
                "plan": str(arguments.output),
                "plan_sha256": plan["plan_sha256"],
                "evaluation_lane": plan["split"]["lane"],
                "isolation_status": plan["isolation"]["status"],
            }
        elif arguments.command == "run":
            summary, checks = run_experiment_plan(arguments.plan, arguments.output)
            payload = {
                "artifact": str(arguments.output),
                "evaluation_lane": summary["evaluation_lane"],
                "scientific_payload_sha256": summary["scientific_payload_sha256"],
                "failed_check_count": summary["failed_check_count"],
            }
            print(json.dumps(payload, indent=2, sort_keys=True))
            return 1 if any(not bool(check["passed"]) for check in checks) else 0
        else:
            selection = freeze_model_selection(
                arguments.development_artifact,
                arguments.output,
                metric_ids=(
                    None
                    if arguments.metric_ids is None
                    else tuple(arguments.metric_ids)
                ),
            )
            payload = {
                "selection": str(arguments.output),
                "selection_sha256": selection["selection_sha256"],
                "development_split_id": selection["development_split_id"],
                "selected_metrics": selection["selected_metrics"],
            }
    except (
        FileExistsError,
        FileNotFoundError,
        KeyError,
        TypeError,
        ValueError,
    ) as error:
        print(json.dumps({"error": str(error)}, indent=2), file=sys.stderr)
        return 2
    print(json.dumps(payload, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
