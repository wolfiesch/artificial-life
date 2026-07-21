"""Command-line workflow for v0.2 heredity development artifacts."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .functional_heritage import load_functional_heritage_spec
from .heredity import load_heritable_parameter_spec
from .heredity_v2_development import (
    compare_heredity_v2_development_cohorts,
    run_heredity_v2_development_cohort,
    write_heredity_v2_development_comparison,
)
from .heredity_v2_redteam import run_heredity_v2_redteam
from .identity_v2 import load_dominant_identity_tracking_spec
from .lineage import load_lineage_spec
from .lineage_explorer_v2 import build_lineage_explorer_v2
from .natural_functional import load_natural_functional_run_spec
from .natural_functional_v2 import simulate_natural_functional_case_v2
from .natural_functional_v2_artifact import (
    artifact_sha256,
    read_natural_functional_v2_artifact,
    write_natural_functional_v2_artifact,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="alien-garden-heredity-v2")
    commands = parser.add_subparsers(dest="command", required=True)

    run = commands.add_parser("run", help="run one step-resolved development case")
    run.add_argument("--case", type=Path, required=True)
    run.add_argument("--run-spec", type=Path, required=True)
    run.add_argument("--functional-spec", type=Path, required=True)
    run.add_argument("--parameter-spec", type=Path, required=True)
    run.add_argument("--identity-spec", type=Path, required=True)
    run.add_argument("--lineage-spec", type=Path, required=True)
    run.add_argument("--output", type=Path, required=True)

    verify = commands.add_parser(
        "verify", help="hash-check and independently replay one artifact"
    )
    verify.add_argument("artifact", type=Path)

    redteam = commands.add_parser(
        "redteam", help="run visible corruption attacks against one artifact"
    )
    redteam.add_argument("artifact", type=Path)
    redteam.add_argument("--output", type=Path, required=True)

    explorer = commands.add_parser(
        "build-explorer", help="build a replay-bound static lineage explorer"
    )
    explorer.add_argument("artifact", type=Path)
    explorer.add_argument("--redteam-report", type=Path)
    explorer.add_argument("--qualification-summary", type=Path)
    explorer.add_argument("--repeat-comparison", type=Path)
    explorer.add_argument("--output", type=Path, required=True)

    cohort = commands.add_parser(
        "run-development-cohort",
        help="stress-test the disclosed mechanism on an already-known cohort",
    )
    cohort.add_argument("--cohort", type=Path, required=True)
    cohort.add_argument("--case", type=Path, required=True)
    cohort.add_argument("--run-spec", type=Path, required=True)
    cohort.add_argument("--functional-spec", type=Path, required=True)
    cohort.add_argument("--parameter-spec", type=Path, required=True)
    cohort.add_argument("--identity-spec", type=Path, required=True)
    cohort.add_argument("--lineage-spec", type=Path, required=True)
    cohort.add_argument("--steps", type=int, required=True)
    cohort.add_argument("--output", type=Path, required=True)

    comparison = commands.add_parser(
        "compare-development-cohorts",
        help="compare independent development cohort outputs",
    )
    comparison.add_argument("first", type=Path)
    comparison.add_argument("second", type=Path)
    comparison.add_argument("--output", type=Path)

    arguments = parser.parse_args(argv if argv is not None else sys.argv[1:])
    try:
        if arguments.command == "run":
            case_document = arguments.case.read_bytes()
            run_specification = load_natural_functional_run_spec(arguments.run_spec)
            functional_specification = load_functional_heritage_spec(
                arguments.functional_spec
            )
            parameter_specification = load_heritable_parameter_spec(
                arguments.parameter_spec
            )
            identity_specification = load_dominant_identity_tracking_spec(
                arguments.identity_spec
            )
            lineage_specification = load_lineage_spec(arguments.lineage_spec)
            result = simulate_natural_functional_case_v2(
                case_document=case_document,
                run_specification=run_specification,
                functional_specification=functional_specification,
                parameter_specification=parameter_specification,
                identity_specification=identity_specification,
                lineage_specification=lineage_specification,
            )
            write_natural_functional_v2_artifact(
                arguments.output,
                result=result,
                case_document=case_document,
                run_specification=run_specification,
                functional_specification=functional_specification,
                parameter_specification=parameter_specification,
                identity_specification=identity_specification,
                lineage_specification=lineage_specification,
            )
            payload = {
                "artifact": str(arguments.output.resolve()),
                "artifact_sha256": artifact_sha256(arguments.output),
                "run_id": result.run_id,
                "summary": result.summary,
            }
        elif arguments.command == "verify":
            result = read_natural_functional_v2_artifact(arguments.artifact)
            payload = {
                "artifact": str(arguments.artifact.resolve()),
                "artifact_sha256": artifact_sha256(arguments.artifact),
                "run_id": result.run_id,
                "summary": result.summary,
                "independent_replay_matched": True,
            }
        elif arguments.command == "redteam":
            report = run_heredity_v2_redteam(arguments.artifact, arguments.output)
            payload = {
                "report": str(arguments.output.resolve()),
                "all_attacks_passed": report["all_attacks_passed"],
                "passed_attack_count": report["passed_attack_count"],
                "attack_count": report["attack_count"],
            }
        elif arguments.command == "build-explorer":
            site = build_lineage_explorer_v2(
                arguments.artifact,
                arguments.output,
                redteam_report=arguments.redteam_report,
                qualification_summary=arguments.qualification_summary,
                repeat_comparison=arguments.repeat_comparison,
            )
            build = json.loads((site / "build.json").read_bytes())
            payload = {
                "site": str(site.resolve()),
                "source_artifact_sha256": build["source_artifact_sha256"],
                "lineage_data_sha256": build["lineage_data_sha256"],
                "scientific_state_changed": build["scientific_state_changed"],
                "development_only": build["development_only"],
                "qualification_passed": build["qualification_passed"],
            }
        elif arguments.command == "run-development-cohort":
            report = run_heredity_v2_development_cohort(
                cohort=json.loads(arguments.cohort.read_bytes()),
                base_case_document=arguments.case.read_bytes(),
                run_specification=load_natural_functional_run_spec(arguments.run_spec),
                functional_specification=load_functional_heritage_spec(
                    arguments.functional_spec
                ),
                parameter_specification=load_heritable_parameter_spec(
                    arguments.parameter_spec
                ),
                identity_specification=load_dominant_identity_tracking_spec(
                    arguments.identity_spec
                ),
                lineage_specification=load_lineage_spec(arguments.lineage_spec),
                output=arguments.output,
                steps=arguments.steps,
            )
            payload = {
                "output": str(arguments.output.resolve()),
                "scientific_payload_sha256": report["scientific_payload_sha256"],
                "aggregate": report["aggregate"],
                "development_only": report["development_only"],
            }
        else:
            payload = compare_heredity_v2_development_cohorts(
                arguments.first, arguments.second
            )
            if arguments.output is not None:
                write_heredity_v2_development_comparison(arguments.output, payload)
    except (OSError, ValueError) as error:
        print(json.dumps({"error": str(error)}, sort_keys=True), file=sys.stderr)
        return 2
    print(json.dumps(payload, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
