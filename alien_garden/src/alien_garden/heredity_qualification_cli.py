"""Mechanical command-line workflow for frozen heredity qualification."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .heredity_qualification import (
    compare_qualification_repeats,
    derive_heredity_cohort,
    fetch_beacon_record,
    read_json_object,
    run_heredity_qualification,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="alien-garden-heredity-qualification")
    commands = parser.add_subparsers(dest="command", required=True)

    fetch = commands.add_parser(
        "fetch-beacon", help="fetch and verify the frozen public-randomness round"
    )
    fetch.add_argument("--freeze", type=Path, required=True)
    fetch.add_argument("--output", type=Path, required=True)

    derive = commands.add_parser(
        "derive-cohort", help="derive the unseen cohort without running simulations"
    )
    derive.add_argument("--freeze", type=Path, required=True)
    derive.add_argument("--beacon", type=Path, required=True)
    derive.add_argument("--output", type=Path, required=True)

    run = commands.add_parser(
        "run", help="evaluate every frozen unseen configuration exactly once"
    )
    run.add_argument("--freeze", type=Path, required=True)
    run.add_argument("--beacon", type=Path, required=True)
    run.add_argument("--cohort", type=Path, required=True)
    run.add_argument("--output", type=Path, required=True)
    run.add_argument(
        "--repository",
        type=Path,
        help="repository root; normally inferred from the installed source tree",
    )

    compare = commands.add_parser(
        "compare", help="compare two independent qualification output directories"
    )
    compare.add_argument("first", type=Path)
    compare.add_argument("second", type=Path)
    compare.add_argument("--output", type=Path, required=True)

    arguments = parser.parse_args(argv if argv is not None else sys.argv[1:])
    try:
        if arguments.command == "fetch-beacon":
            freeze = read_json_object(arguments.freeze, "heredity freeze")
            result = fetch_beacon_record(freeze)
            _write_json_no_clobber(arguments.output, result)
            payload = {
                "beacon": str(arguments.output.resolve()),
                "round": result["round"],
                "randomness": result["randomness"],
                "beacon_record_sha256": result["beacon_record_sha256"],
            }
        elif arguments.command == "derive-cohort":
            freeze = read_json_object(arguments.freeze, "heredity freeze")
            beacon = read_json_object(arguments.beacon, "heredity beacon")
            result = derive_heredity_cohort(freeze, beacon)
            _write_json_no_clobber(arguments.output, result)
            payload = {
                "cohort": str(arguments.output.resolve()),
                "configuration_count": result["configuration_count"],
                "cohort_manifest_sha256": result["cohort_manifest_sha256"],
            }
        elif arguments.command == "run":
            result = run_heredity_qualification(
                freeze_path=arguments.freeze,
                beacon_path=arguments.beacon,
                cohort_path=arguments.cohort,
                output=arguments.output,
                repository=arguments.repository,
            )
            payload = {
                "output": str(arguments.output.resolve()),
                "qualification_passed": result["qualification_passed"],
                "scientific_payload_sha256": result["scientific_payload_sha256"],
                "passed_check_count": result["passed_check_count"],
                "failed_check_count": result["failed_check_count"],
            }
        else:
            result = compare_qualification_repeats(arguments.first, arguments.second)
            _write_json_no_clobber(arguments.output, result)
            payload = {"comparison": str(arguments.output.resolve()), **result}
    except (OSError, ValueError) as error:
        print(json.dumps({"error": str(error)}, sort_keys=True), file=sys.stderr)
        return 2
    print(json.dumps(payload, indent=2, sort_keys=True))
    return 0


def _write_json_no_clobber(path: Path, values: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as stream:
        json.dump(values, stream, indent=2, sort_keys=True)
        stream.write("\n")


if __name__ == "__main__":
    raise SystemExit(main())
