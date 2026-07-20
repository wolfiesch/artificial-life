"""Command-line workflow for frozen cross-system causal qualification."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .artifacts import environment_record, prepare_output, write_json
from .cross_system_qualification import (
    evaluate_cross_system_qualification,
    generate_evogrid_exchange,
    qualification_beacon_checks,
    read_json_object,
    write_derived_cohort,
)
from .visual_qualification import fetch_beacon_record


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run the staged cross-system causal qualification workflow"
    )
    commands = parser.add_subparsers(dest="command", required=True)
    fetch = commands.add_parser("fetch-beacon")
    fetch.add_argument("--freeze", required=True, type=Path)
    fetch.add_argument("--output", required=True, type=Path)
    derive = commands.add_parser("derive")
    derive.add_argument("--freeze", required=True, type=Path)
    derive.add_argument("--beacon", required=True, type=Path)
    derive.add_argument("--output", required=True, type=Path)
    generate = commands.add_parser("generate-evogrid")
    generate.add_argument("--cohort", required=True, type=Path)
    generate.add_argument("--output", required=True, type=Path)
    evaluate = commands.add_parser("evaluate")
    evaluate.add_argument("--freeze", required=True, type=Path)
    evaluate.add_argument("--beacon", required=True, type=Path)
    evaluate.add_argument("--cohort", required=True, type=Path)
    evaluate.add_argument("--evogrid-directory", required=True, type=Path)
    evaluate.add_argument("--alien-directory", required=True, type=Path)
    evaluate.add_argument("--output", required=True, type=Path)
    arguments = parser.parse_args(argv)
    try:
        if arguments.command == "fetch-beacon":
            freeze = read_json_object(arguments.freeze, "freeze")
            beacon = fetch_beacon_record(freeze)
            checks = qualification_beacon_checks(freeze, beacon)
            prepare_output(arguments.output)
            write_json(arguments.output / "beacon.json", beacon)
            write_json(arguments.output / "checks.json", checks)
            write_json(
                arguments.output / "summary.json",
                {
                    "schema_version": "cross-system-beacon-fetch-v0.1",
                    "environment": environment_record(),
                    "round": beacon["round"],
                    "beacon_record_sha256": beacon["beacon_record_sha256"],
                    "passed_check_count": sum(check["passed"] for check in checks),
                    "failed_check_count": sum(not check["passed"] for check in checks),
                },
            )
            payload = {"round": beacon["round"], "output": str(arguments.output)}
        elif arguments.command == "derive":
            cohort = write_derived_cohort(
                arguments.freeze, arguments.beacon, arguments.output
            )
            payload = {
                "output": str(arguments.output),
                "cohort_manifest_sha256": cohort["cohort_manifest_sha256"],
            }
        elif arguments.command == "generate-evogrid":
            summary = generate_evogrid_exchange(arguments.cohort, arguments.output)
            payload = {
                "output": str(arguments.output),
                "artifact_count": summary["artifact_count"],
                "scientific_payload_sha256": summary["scientific_payload_sha256"],
            }
        else:
            summary = evaluate_cross_system_qualification(
                freeze_path=arguments.freeze,
                beacon_path=arguments.beacon,
                cohort_path=arguments.cohort,
                evogrid_directory=arguments.evogrid_directory,
                alien_directory=arguments.alien_directory,
                output=arguments.output,
            )
            payload = {
                "output": str(arguments.output),
                "passed_check_count": summary["passed_check_count"],
                "failed_check_count": summary["failed_check_count"],
                "scientific_payload_sha256": summary["scientific_payload_sha256"],
            }
            print(json.dumps(payload, indent=2, sort_keys=True))
            return 1 if summary["failed_check_count"] else 0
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
