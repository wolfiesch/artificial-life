"""Command-line workflow for frozen heredity qualification v0.2."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .heredity_qualification_v2 import (
    compare_heredity_v2_qualification_repeats,
    derive_heredity_v2_cohort,
    fetch_heredity_v2_beacon,
    read_json_object,
    run_heredity_v2_qualification,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="alien-garden-heredity-qualification-v2")
    commands = parser.add_subparsers(dest="command", required=True)

    fetch = commands.add_parser("fetch-beacon")
    fetch.add_argument("--freeze", type=Path, required=True)
    fetch.add_argument("--output", type=Path, required=True)

    derive = commands.add_parser("derive-cohort")
    derive.add_argument("--freeze", type=Path, required=True)
    derive.add_argument("--beacon", type=Path, required=True)
    derive.add_argument("--output", type=Path, required=True)

    run = commands.add_parser("run")
    run.add_argument("--freeze", type=Path, required=True)
    run.add_argument("--beacon", type=Path, required=True)
    run.add_argument("--cohort", type=Path, required=True)
    run.add_argument("--output", type=Path, required=True)
    run.add_argument("--repository", type=Path)

    compare = commands.add_parser("compare")
    compare.add_argument("first", type=Path)
    compare.add_argument("second", type=Path)
    compare.add_argument("--output", type=Path, required=True)

    arguments = parser.parse_args(argv if argv is not None else sys.argv[1:])
    try:
        if arguments.command == "fetch-beacon":
            freeze = read_json_object(arguments.freeze, "v0.2 freeze")
            result = fetch_heredity_v2_beacon(freeze)
            _write_no_clobber(arguments.output, result)
            payload = {
                "beacon": str(arguments.output.resolve()),
                "round": result["round"],
                "randomness": result["randomness"],
                "beacon_record_sha256": result["beacon_record_sha256"],
            }
        elif arguments.command == "derive-cohort":
            freeze = read_json_object(arguments.freeze, "v0.2 freeze")
            beacon = read_json_object(arguments.beacon, "v0.2 beacon")
            result = derive_heredity_v2_cohort(freeze, beacon)
            _write_no_clobber(arguments.output, result)
            payload = {
                "cohort": str(arguments.output.resolve()),
                "configuration_count": result["configuration_count"],
                "cohort_manifest_sha256": result["cohort_manifest_sha256"],
            }
        elif arguments.command == "run":
            result = run_heredity_v2_qualification(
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
            result = compare_heredity_v2_qualification_repeats(
                arguments.first, arguments.second
            )
            _write_no_clobber(arguments.output, result)
            payload = {"comparison": str(arguments.output.resolve()), **result}
    except (OSError, ValueError) as error:
        print(json.dumps({"error": str(error)}, sort_keys=True), file=sys.stderr)
        return 2
    print(json.dumps(payload, indent=2, sort_keys=True))
    return 0


def _write_no_clobber(path: Path, values: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        stream.write(
            (
                json.dumps(
                    values, sort_keys=True, separators=(",", ":"), ensure_ascii=True
                )
                + "\n"
            ).encode()
        )


if __name__ == "__main__":
    raise SystemExit(main())
