"""Command-line entry point for recording and inspecting Alien Garden runs."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .batch import run_matched_cohort
from .capture import default_tour, load_tour, render_offline_tour
from .colossus import prepare_colossus_case
from .controlled_pedigree import build_controlled_functional_pedigree
from .complexity import build_complexity_index
from .complexity_exploration import (
    benchmark_complexity_expedition,
    load_complexity_expedition_spec,
    run_complexity_expedition,
)
from .evidence import EvidenceLevel
from .ecology_analysis import analyze_ecology_cohort
from .exploration import (
    BranchRequest,
    RemixRequest,
    load_archive,
    load_expedition_spec,
    run_branch_expedition,
    run_expedition,
    run_random_baseline,
    run_remix_expedition,
)
from .exploration_benchmark import run_benchmark
from .explorer import build_explorer_site
from .integration import export_run_artifact
from .heritage import (
    generate_heritage_artifact,
    load_trait_packet_spec,
    read_heritage_artifact,
    write_heritage_artifact,
)
from .functional_heritage import (
    load_functional_heritage_spec,
    read_functional_heritage_artifact,
    write_functional_heritage_artifact,
)
from .functional_redteam import read_functional_redteam, run_functional_redteam
from .heredity import load_heritable_parameter_spec
from .identity import load_identity_tracking_spec
from .lineage import (
    load_lineage_spec,
    observe_run_lineage,
    write_lineage_observation,
)
from .lineage_explorer import build_lineage_explorer
from .observatory import build_candidate_archive
from .qualification import run_cross_system_qualification_cohort
from .run_artifact import promote_run_artifact, read_run_artifact
from .recording import record_reference_trajectory
from .trajectory import artifact_sha256, read_trajectory
from .viewer import build_static_viewer


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="alien-garden")
    subparsers = parser.add_subparsers(dest="command")
    subparsers.add_parser("info", help="show implemented project capabilities")

    record = subparsers.add_parser(
        "record", help="record a declared reference case as one .agtraj artifact"
    )
    record.add_argument(
        "--case", type=Path, default=_project_path("configs/reference_world.json")
    )
    record.add_argument(
        "--output",
        type=Path,
        default=_project_path("artifacts/two_channel_teardrop_v0.1.agtraj"),
    )

    inspect = subparsers.add_parser(
        "inspect", help="validate and summarize a trajectory artifact"
    )
    inspect.add_argument("artifact", type=Path)

    viewer = subparsers.add_parser(
        "build-viewer", help="build a static viewer from a validated artifact"
    )
    viewer.add_argument("artifact", type=Path)
    viewer.add_argument(
        "--output",
        type=Path,
        default=_project_path("output/replay-viewer"),
    )
    capture = subparsers.add_parser(
        "capture-tour",
        help="render a deterministic offline cinematic PNG sequence from a run",
    )
    capture.add_argument("artifact", type=Path)
    capture.add_argument(
        "--tour",
        type=Path,
        help="canonical cinematic tour JSON; defaults to a generated three-shot tour",
    )
    capture.add_argument("--output", type=Path, required=True)

    explore = subparsers.add_parser(
        "explore",
        help="run or resume a bounded autonomous Flow-Lenia expedition",
    )
    explore.add_argument(
        "--config",
        type=Path,
        default=_project_path("configs/default_expedition.json"),
    )
    explore.add_argument(
        "--reference-case",
        type=Path,
        default=_project_path("configs/reference_world.json"),
    )
    explore.add_argument(
        "--workspace",
        type=Path,
        default=_project_path("artifacts/default-expedition"),
    )
    explore.add_argument(
        "--strategy",
        choices=("archive_guided", "random"),
        default="archive_guided",
    )
    explore.add_argument("--max-candidates", type=int)
    explore.add_argument(
        "--site",
        type=Path,
        help="also publish the current retained archive as a static explorer",
    )

    build_explorer = subparsers.add_parser(
        "build-explorer",
        help="build a static expedition gallery and cinematic microscope",
    )
    build_explorer.add_argument("workspace", type=Path)
    build_explorer.add_argument("--output", type=Path, required=True)

    steer = subparsers.add_parser(
        "steer-expedition",
        help="start or recover a branch/remix expedition from downloaded request JSON",
    )
    steer.add_argument("request", type=Path)
    steer.add_argument("--source-archive", type=Path, required=True)
    steer.add_argument("--workspace", type=Path, required=True)
    steer.add_argument(
        "--config",
        type=Path,
        default=_project_path("configs/default_expedition.json"),
    )
    steer.add_argument(
        "--reference-case",
        type=Path,
        default=_project_path("configs/reference_world.json"),
    )

    benchmark = subparsers.add_parser(
        "benchmark-explorer",
        help="compare archive-guided and random search at equal evaluation budgets",
    )
    benchmark.add_argument(
        "--config",
        type=Path,
        default=_project_path("configs/default_expedition.json"),
    )
    benchmark.add_argument(
        "--reference-case",
        type=Path,
        default=_project_path("configs/reference_world.json"),
    )
    benchmark.add_argument("--output", type=Path, required=True)
    benchmark.add_argument("--max-candidates", type=int)

    complexity = subparsers.add_parser(
        "index-complexity",
        help="build the multi-axis Giant Modular Life index for an expedition",
    )
    complexity.add_argument("workspace", type=Path)
    complexity.add_argument("--output", type=Path, required=True)

    complexity_search = subparsers.add_parser(
        "run-complexity-expedition",
        help="run or resume six-axis search with earned longer horizons",
    )
    complexity_search.add_argument("--config", type=Path, required=True)
    complexity_search.add_argument("--reference-case", type=Path, required=True)
    complexity_search.add_argument("--workspace", type=Path, required=True)
    complexity_search.add_argument(
        "--strategy",
        choices=("complexity_guided", "random"),
        default="complexity_guided",
    )
    complexity_search.add_argument("--max-candidates", type=int)

    complexity_benchmark = subparsers.add_parser(
        "benchmark-complexity-expedition",
        help="compare six-axis guided and random lanes at equal candidate budgets",
    )
    complexity_benchmark.add_argument("--config", type=Path, required=True)
    complexity_benchmark.add_argument("--reference-case", type=Path, required=True)
    complexity_benchmark.add_argument("--output", type=Path, required=True)
    complexity_benchmark.add_argument("--max-candidates", type=int)

    colossus = subparsers.add_parser(
        "prepare-colossus",
        help="scale the top eligible complexity candidate into a golden case",
    )
    colossus.add_argument("workspace", type=Path)
    colossus.add_argument("--complexity-index", type=Path, required=True)
    colossus.add_argument("--candidate-id", required=True)
    colossus.add_argument("--scale-factor", type=int, default=2)
    colossus.add_argument("--output", type=Path, required=True)

    cohort = subparsers.add_parser(
        "run-cohort", help="run or resume a declared matched-seed cohort"
    )
    cohort.add_argument("config", type=Path)
    cohort.add_argument("--output", type=Path, required=True)
    analyze_ecology = subparsers.add_parser(
        "analyze-ecology",
        help="validate a matched cohort and publish paired ecology and lineage evidence",
    )
    analyze_ecology.add_argument("summary", type=Path)
    analyze_ecology.add_argument(
        "--lineage-spec",
        type=Path,
        default=_project_path("configs/lineage_observation_v0.1.json"),
    )
    analyze_ecology.add_argument("--output", type=Path, required=True)
    cross_qualification = subparsers.add_parser(
        "run-cross-qualification",
        help="generate Alien Garden exchange inputs from a frozen cross-system cohort",
    )
    cross_qualification.add_argument("cohort", type=Path)
    cross_qualification.add_argument("--output", type=Path, required=True)
    index_cohort = subparsers.add_parser(
        "index-cohort",
        help="build an immutable candidate archive from validated cohort summaries",
    )
    index_cohort.add_argument("summary", nargs="+", type=Path)
    index_cohort.add_argument("--output", type=Path, required=True)
    index_cohort.add_argument("--project-root", type=Path, default=_project_path("."))

    inspect_run = subparsers.add_parser(
        "inspect-run", help="validate and summarize a strict .agrun artifact"
    )
    inspect_run.add_argument("artifact", type=Path)

    lineage = subparsers.add_parser(
        "observe-lineage",
        help="record conservative component-split and heredity-boundary observations",
    )
    lineage.add_argument("artifact", type=Path)
    lineage.add_argument(
        "--spec",
        type=Path,
        default=_project_path("configs/lineage_observation_v0.1.json"),
    )
    lineage.add_argument("--output", type=Path, required=True)

    heritage = subparsers.add_parser(
        "trace-heritage",
        help="replay a run with a passive matter-bound trait packet",
    )
    heritage.add_argument("artifact", type=Path)
    heritage.add_argument(
        "--trait-spec",
        type=Path,
        default=_project_path("configs/passive_trait_packet_v0.1.json"),
    )
    heritage.add_argument(
        "--lineage-spec",
        type=Path,
        default=_project_path("configs/lineage_observation_v0.1.json"),
    )
    heritage.add_argument(
        "--identity-spec",
        type=Path,
        default=_project_path("configs/identity_tracking_v0.1.json"),
    )
    heritage.add_argument("--output", type=Path, required=True)

    inspect_heritage = subparsers.add_parser(
        "inspect-heritage",
        help="validate and summarize a passive-trait heritage artifact",
    )
    inspect_heritage.add_argument("artifact", type=Path)
    inspect_heritage.add_argument(
        "--source",
        type=Path,
        help="also verify the exact source .agrun binding",
    )

    functional_fixture = subparsers.add_parser(
        "build-functional-fixture",
        help="build the controlled three-generation functional pedigree",
    )
    functional_fixture.add_argument(
        "--functional-spec",
        type=Path,
        default=_project_path("configs/functional_heritage_v0.1.json"),
    )
    functional_fixture.add_argument(
        "--parameter-spec",
        type=Path,
        default=_project_path("configs/heritable_parameters_v0.1.json"),
    )
    functional_fixture.add_argument(
        "--identity-spec",
        type=Path,
        default=_project_path("configs/controlled_pedigree_identity_v0.1.json"),
    )
    functional_fixture.add_argument(
        "--lineage-spec",
        type=Path,
        default=_project_path("configs/controlled_pedigree_lineage_v0.1.json"),
    )
    functional_fixture.add_argument(
        "--behavior-case",
        type=Path,
        default=_project_path("configs/reference_world.json"),
    )
    functional_fixture.add_argument("--output", type=Path, required=True)

    inspect_functional = subparsers.add_parser(
        "inspect-functional-heritage",
        help="recompute and summarize a functional heredity artifact",
    )
    inspect_functional.add_argument("artifact", type=Path)

    functional_redteam = subparsers.add_parser(
        "redteam-functional-heritage",
        help="run the visible attacks against the controlled pedigree",
    )
    functional_redteam.add_argument(
        "--functional-spec",
        type=Path,
        default=_project_path("configs/functional_heritage_v0.1.json"),
    )
    functional_redteam.add_argument(
        "--parameter-spec",
        type=Path,
        default=_project_path("configs/heritable_parameters_v0.1.json"),
    )
    functional_redteam.add_argument(
        "--identity-spec",
        type=Path,
        default=_project_path("configs/controlled_pedigree_identity_v0.1.json"),
    )
    functional_redteam.add_argument(
        "--lineage-spec",
        type=Path,
        default=_project_path("configs/controlled_pedigree_lineage_v0.1.json"),
    )
    functional_redteam.add_argument(
        "--behavior-case",
        type=Path,
        default=_project_path("configs/reference_world.json"),
    )
    functional_redteam.add_argument("--output", type=Path, required=True)

    inspect_redteam = subparsers.add_parser(
        "inspect-functional-redteam",
        help="validate and summarize a controlled inheritance attack report",
    )
    inspect_redteam.add_argument("report", type=Path)

    lineage_explorer = subparsers.add_parser(
        "build-lineage-explorer",
        help="build a static explorer from functional inheritance evidence",
    )
    lineage_explorer.add_argument("artifact", type=Path)
    lineage_explorer.add_argument("--output", type=Path, required=True)

    export_exchange = subparsers.add_parser(
        "export-exchange",
        help="export a validated .agrun as a neutral .alifetraj artifact",
    )
    export_exchange.add_argument("artifact", type=Path)
    export_exchange.add_argument("--output", type=Path, required=True)

    promote = subparsers.add_parser(
        "promote-run", help="create a manually promoted immutable run artifact"
    )
    promote.add_argument("artifact", type=Path)
    promote.add_argument("--output", type=Path, required=True)
    promote.add_argument(
        "--target",
        choices=[level.value for level in tuple(EvidenceLevel)[1:]],
        required=True,
    )
    promote.add_argument(
        "--evidence-ref", action="append", required=True, dest="evidence_refs"
    )

    arguments = parser.parse_args(argv if argv is not None else sys.argv[1:])
    command = arguments.command or "info"
    try:
        if command == "info":
            payload = {
                "project": "Alien Garden",
                "version": __version__,
                "status": (
                    "reference engine, resource ecology, replay, observatory, and "
                    "Giant Modular Life development"
                ),
                "implemented": [
                    "mass-conserving NumPy Flow-Lenia",
                    "deterministic reference case",
                    "validated .agtraj recording",
                    "strict scientific .agrun experiment artifacts",
                    "four-condition matched-seed resource ecology cohorts",
                    "bounded resource fields with matter-side metabolic accounting",
                    "source-bound component split and heredity-boundary observations",
                    "paired source-bound ecology and lineage analysis bundles",
                    "passive matter-bound trait packets with bounded split variation",
                    "controlled three-generation behavioral-packet pedigree artifacts",
                    "machine-readable functional-inheritance red-team reports",
                    "artifact-backed functional lineage explorer",
                    "frozen unseen heredity qualification with exact negative replay",
                    "pre-coupling matter identity checks",
                    "pattern persistence and collapse metrics",
                    "deterministic candidate descriptors and deduplication",
                    "multi-axis large coordinated-pattern complexity index",
                    "six-axis archive-guided search with earned long horizons",
                    "exact-initial-state Colossus scale trials",
                    "immutable replay-only candidate archives",
                    "manual evidence promotion",
                    "static scientific replay viewer",
                ],
                "next": (
                    "add frozen multi-seed holdouts, a cloned-channel control, and "
                    "separate scientific and visual archives before another Colossus"
                ),
            }
        elif command == "record":
            path = record_reference_trajectory(arguments.case, arguments.output)
            artifact = read_trajectory(path)
            payload = {
                "artifact": str(path.resolve()),
                "artifact_sha256": artifact_sha256(path),
                "frames": len(artifact.states),
                "steps": [state.step for state in artifact.states],
            }
        elif command == "inspect":
            artifact = read_trajectory(arguments.artifact)
            payload = {
                "artifact": str(arguments.artifact.resolve()),
                "artifact_sha256": artifact_sha256(arguments.artifact),
                "schema_version": artifact.manifest["schema_version"],
                "backend": artifact.manifest["backend"],
                "frames": artifact.manifest["frames"],
            }
        elif command == "explore":
            spec = load_expedition_spec(arguments.config)
            runner = (
                run_expedition
                if arguments.strategy == "archive_guided"
                else run_random_baseline
            )
            archive = runner(
                arguments.workspace,
                spec,
                arguments.reference_case,
                max_candidates=arguments.max_candidates,
            )
            site = (
                build_explorer_site(arguments.workspace, arguments.site)
                if arguments.site is not None
                else None
            )
            payload = {
                "workspace": str(arguments.workspace.resolve()),
                "archive": str((arguments.workspace / "archive.json").resolve()),
                "expedition_id": archive.expedition_id,
                "strategy": archive.strategy,
                "evaluated": archive.evaluated_count,
                "budget": spec.budget,
                "retained": len(archive.records),
                "complete": archive.evaluated_count == spec.budget,
                "site": None if site is None else str(site.resolve()),
            }
        elif command == "build-explorer":
            path = build_explorer_site(
                arguments.workspace,
                arguments.output,
            )
            payload = {
                "explorer": str(path.resolve()),
                "open": f"http://127.0.0.1:8765/{path.name}/",
                "serve_from": str(path.parent.resolve()),
                "serve_command": "python3 -m http.server 8765 --bind 127.0.0.1",
            }
        elif command == "steer-expedition":
            spec = load_expedition_spec(arguments.config)
            source = load_archive(arguments.source_archive)
            request_values = json.loads(arguments.request.read_text(encoding="utf-8"))
            if not isinstance(request_values, dict):
                raise ValueError("steering request must be a JSON object")
            schema = request_values.get("schema_version")
            if schema == "alien-garden-branch-request-v0.1":
                request = BranchRequest.from_dict(request_values)
                archive = run_branch_expedition(
                    arguments.workspace,
                    spec,
                    arguments.reference_case,
                    source,
                    request,
                )
            elif schema == "alien-garden-remix-request-v0.1":
                request = RemixRequest.from_dict(request_values)
                archive = run_remix_expedition(
                    arguments.workspace,
                    spec,
                    arguments.reference_case,
                    source,
                    request,
                )
            else:
                raise ValueError("unsupported steering request schema_version")
            payload = {
                "workspace": str(arguments.workspace.resolve()),
                "archive": str((arguments.workspace / "archive.json").resolve()),
                "seeded_candidate": archive.records[0].candidate_id,
                "parent_ids": list(archive.records[0].parent_ids),
                "request_schema": schema,
            }
        elif command == "benchmark-explorer":
            path = run_benchmark(
                arguments.config,
                arguments.reference_case,
                arguments.output,
                max_candidates=arguments.max_candidates,
            )
            report = json.loads(path.read_text(encoding="utf-8"))
            payload = {
                "benchmark": str(path.resolve()),
                "evaluation_budget": report["evaluation_budget"],
                "quality": report["quality"],
                "timing": report["timing"],
            }
        elif command == "index-complexity":
            path = build_complexity_index(arguments.workspace, arguments.output)
            index = json.loads(path.read_text(encoding="utf-8"))
            payload = {
                "index": str(path.resolve()),
                "schema_version": index["schema_version"],
                "source_archive_sha256": index["source_archive_sha256"],
                "indexed": index["indexed_count"],
                "eligible": index["eligible_count"],
                "comparable_sampling": index["comparable_sampling"],
                "champions": len(index["champion_candidate_ids"]),
                "proof_boundary": index["proof_boundary"],
            }
        elif command == "run-complexity-expedition":
            specification = load_complexity_expedition_spec(arguments.config)
            archive = run_complexity_expedition(
                arguments.workspace,
                specification,
                arguments.reference_case,
                strategy=arguments.strategy,
                max_candidates=arguments.max_candidates,
            )
            payload = {
                "workspace": str(arguments.workspace.resolve()),
                "archive": str((arguments.workspace / "archive.json").resolve()),
                "expedition_id": archive.expedition_id,
                "strategy": archive.strategy,
                "evaluated": archive.evaluated_count,
                "champions": len(archive.champion_candidate_ids),
                "eligible_early": sum(
                    record.early_descriptor.eligible for record in archive.records
                ),
                "promoted": sum(
                    record.long_stage is not None for record in archive.records
                ),
            }
        elif command == "benchmark-complexity-expedition":
            specification = load_complexity_expedition_spec(arguments.config)
            path = benchmark_complexity_expedition(
                arguments.output,
                specification,
                arguments.reference_case,
                max_candidates=arguments.max_candidates,
            )
            payload = json.loads(path.read_text(encoding="utf-8"))
            payload["benchmark"] = str(path.resolve())
        elif command == "prepare-colossus":
            path = prepare_colossus_case(
                arguments.workspace,
                arguments.complexity_index,
                arguments.candidate_id,
                arguments.output,
                scale_factor=arguments.scale_factor,
            )
            case = json.loads(path.read_text(encoding="utf-8"))
            payload = {
                "case": str(path.resolve()),
                "case_sha256": artifact_sha256(path),
                "case_id": case["case_id"],
                "source_candidate_id": case["provenance"]["source_candidate_id"],
                "scale_factor": case["colossus_trial"]["scale_factor"],
                "world": case["world"],
                "checkpoints": case["run"]["checkpoints"],
                "proof_boundary": case["provenance"]["proof_boundary"],
            }
        elif command == "run-cohort":
            result = run_matched_cohort(arguments.config, arguments.output)
            payload = {
                "cohort_id": result.cohort_id,
                "created": result.created,
                "resumed": result.resumed,
                "summary": str(result.summary_path.resolve()),
                "runs": [str(path.resolve()) for path in result.run_paths],
            }
        elif command == "analyze-ecology":
            specification = load_lineage_spec(arguments.lineage_spec)
            path = analyze_ecology_cohort(
                arguments.summary,
                specification,
                arguments.output,
            )
            report = json.loads(path.read_text(encoding="utf-8"))
            payload = {
                "analysis": str(path.resolve()),
                "analysis_sha256": artifact_sha256(path),
                "cohort_id": report["cohort_id"],
                "runs": report["run_count"],
                "condition_summary": report["condition_summary"],
                "paired_differences_vs_uncoupled": report[
                    "paired_differences_vs_uncoupled"
                ],
                "reproduction_supported": report["reproduction_supported"],
                "heredity_supported": report["heredity_supported"],
                "proof_boundary": report["proof_boundary"],
            }
        elif command == "run-cross-qualification":
            summary = run_cross_system_qualification_cohort(
                arguments.cohort, arguments.output
            )
            payload = {
                "output": str(arguments.output.resolve()),
                "artifact_count": summary["artifact_count"],
                "scientific_payload_sha256": summary["scientific_payload_sha256"],
            }
        elif command == "inspect-run":
            artifact = read_run_artifact(arguments.artifact)
            payload = {
                "artifact": str(arguments.artifact.resolve()),
                "artifact_sha256": artifact_sha256(arguments.artifact),
                "schema_version": artifact.manifest["schema_version"],
                "run_id": artifact.spec.run_id,
                "condition": artifact.spec.condition,
                "seed": artifact.spec.seed,
                "frames": artifact.manifest["frames"],
                "resource_equations": [
                    equation.to_dict() for equation in artifact.equations
                ],
                "metric_declaration_sha256": artifact.metric_declaration.sha256,
                "metrics": artifact.metrics.to_dict(),
                "events": len(artifact.events),
                "accounting": artifact.accounting.to_dict(),
                "evidence": artifact.evidence.to_dict(),
            }
        elif command == "observe-lineage":
            specification = load_lineage_spec(arguments.spec)
            observation = observe_run_lineage(arguments.artifact, specification)
            path = write_lineage_observation(arguments.output, observation)
            payload = {
                "observation": str(path.resolve()),
                "observation_sha256": observation.sha256,
                "source_artifact_sha256": observation.source_artifact_sha256,
                "run_id": observation.run_id,
                "components": len(observation.components),
                "split_candidates": len(observation.split_candidates),
                "reproduction_supported": False,
                "heredity_supported": False,
                "proof_boundary": observation.to_dict()["proof_boundary"],
            }
        elif command == "trace-heritage":
            trait_specification = load_trait_packet_spec(arguments.trait_spec)
            lineage_specification = load_lineage_spec(arguments.lineage_spec)
            identity_specification = load_identity_tracking_spec(
                arguments.identity_spec
            )
            heritage_artifact = generate_heritage_artifact(
                arguments.artifact,
                trait_specification,
                lineage_specification,
                identity_specification,
            )
            path = write_heritage_artifact(arguments.output, heritage_artifact)
            summary = heritage_artifact.observations["summary"]
            payload = {
                "artifact": str(path.resolve()),
                "artifact_sha256": artifact_sha256(path),
                "source_artifact_sha256": (heritage_artifact.source_artifact_sha256),
                "run_id": heritage_artifact.source_run_id,
                **summary,
                "functional_heredity_supported": False,
                "proof_boundary": heritage_artifact.observations["proof_boundary"],
            }
        elif command == "inspect-heritage":
            heritage_artifact = read_heritage_artifact(
                arguments.artifact, arguments.source
            )
            payload = {
                "artifact": str(arguments.artifact.resolve()),
                "artifact_sha256": artifact_sha256(arguments.artifact),
                "source_artifact_sha256": (heritage_artifact.source_artifact_sha256),
                "run_id": heritage_artifact.source_run_id,
                **heritage_artifact.observations["summary"],
                "functional_heredity_supported": False,
                "proof_boundary": heritage_artifact.observations["proof_boundary"],
            }
        elif command == "build-functional-fixture":
            functional_artifact = build_controlled_functional_pedigree(
                functional_specification=load_functional_heritage_spec(
                    arguments.functional_spec
                ),
                parameter_specification=load_heritable_parameter_spec(
                    arguments.parameter_spec
                ),
                identity_specification=load_identity_tracking_spec(
                    arguments.identity_spec
                ),
                lineage_specification=load_lineage_spec(arguments.lineage_spec),
                behavior_case_document=arguments.behavior_case.read_bytes(),
            )
            path = write_functional_heritage_artifact(
                arguments.output, functional_artifact
            )
            payload = {
                "artifact": str(path.resolve()),
                "artifact_sha256": artifact_sha256(path),
                **functional_artifact.evidence["summary"],
                "proof_boundary": functional_artifact.evidence["proof_boundary"],
            }
        elif command == "inspect-functional-heritage":
            functional_artifact = read_functional_heritage_artifact(arguments.artifact)
            payload = {
                "artifact": str(arguments.artifact.resolve()),
                "artifact_sha256": artifact_sha256(arguments.artifact),
                **functional_artifact.evidence["summary"],
                "proof_boundary": functional_artifact.evidence["proof_boundary"],
            }
        elif command == "redteam-functional-heritage":
            path = run_functional_redteam(
                output=arguments.output,
                functional_specification=load_functional_heritage_spec(
                    arguments.functional_spec
                ),
                parameter_specification=load_heritable_parameter_spec(
                    arguments.parameter_spec
                ),
                identity_specification=load_identity_tracking_spec(
                    arguments.identity_spec
                ),
                lineage_specification=load_lineage_spec(arguments.lineage_spec),
                behavior_case_document=arguments.behavior_case.read_bytes(),
            )
            report = read_functional_redteam(path)
            payload = {
                "report": str(path.resolve()),
                "report_sha256": artifact_sha256(path),
                **report["summary"],
                "proof_boundary": report["proof_boundary"],
            }
        elif command == "inspect-functional-redteam":
            report = read_functional_redteam(arguments.report)
            payload = {
                "report": str(arguments.report.resolve()),
                "report_sha256": artifact_sha256(arguments.report),
                **report["summary"],
                "proof_boundary": report["proof_boundary"],
            }
        elif command == "build-lineage-explorer":
            path = build_lineage_explorer(arguments.artifact, arguments.output)
            build = json.loads((path / "build.json").read_text(encoding="utf-8"))
            payload = {
                "explorer": str(path.resolve()),
                "source_artifact_sha256": build["source_artifact_sha256"],
                "lineage_data_sha256": build["lineage_data_sha256"],
                "open": f"http://127.0.0.1:8765/{path.name}/",
                "serve_from": str(path.parent.resolve()),
                "serve_command": "python3 -m http.server 8765 --bind 127.0.0.1",
            }
        elif command == "export-exchange":
            path = export_run_artifact(arguments.artifact, arguments.output)
            payload = {
                "artifact": str(path.resolve()),
                "artifact_sha256": artifact_sha256(path),
                "schema_version": "alife-trajectory-exchange-v0.1",
            }
        elif command == "index-cohort":
            path = build_candidate_archive(
                arguments.summary,
                arguments.output,
                project_root=arguments.project_root,
            )
            archive = json.loads(path.read_text(encoding="utf-8"))
            payload = {
                "archive": str(path.resolve()),
                "schema_version": archive["schema_version"],
                "candidates": len(archive["candidates"]),
            }
        elif command == "promote-run":
            path = promote_run_artifact(
                arguments.artifact,
                arguments.output,
                target=EvidenceLevel(arguments.target),
                evidence_refs=tuple(arguments.evidence_refs),
            )
            artifact = read_run_artifact(path)
            payload = {
                "artifact": str(path.resolve()),
                "artifact_sha256": artifact_sha256(path),
                "run_id": artifact.spec.run_id,
                "evidence": artifact.evidence.to_dict(),
            }
        elif command == "capture-tour":
            artifact = read_run_artifact(arguments.artifact)
            tour = (
                load_tour(arguments.tour)
                if arguments.tour is not None
                else default_tour(artifact)
            )
            path = render_offline_tour(
                arguments.artifact,
                tour,
                arguments.output,
            )
            manifest = json.loads((path / "manifest.json").read_text(encoding="utf-8"))
            payload = {
                "capture": str(path.resolve()),
                "manifest": str((path / "manifest.json").resolve()),
                "frames": manifest["frame_count"],
                "ffmpeg_command": manifest["ffmpeg_command"],
            }
        elif command == "build-viewer":
            path = build_static_viewer(arguments.artifact, arguments.output)
            payload = {
                "viewer": str(path.resolve()),
                "open": f"http://127.0.0.1:8765/{path.name}/",
                "serve_from": str(path.parent.resolve()),
                "serve_command": "python3 -m http.server 8765 --bind 127.0.0.1",
            }
        else:  # pragma: no cover - argparse prevents this branch
            parser.error(f"unsupported command: {command}")
    except (FileExistsError, RuntimeError, ValueError) as error:
        print(json.dumps({"error": str(error)}, indent=2), file=sys.stderr)
        return 1
    print(json.dumps(payload, indent=2))
    return 0


def _project_path(relative: str) -> Path:
    source_project = Path(__file__).resolve().parents[2]
    if (source_project / "pyproject.toml").is_file():
        return source_project / relative
    return Path.cwd() / relative


if __name__ == "__main__":
    raise SystemExit(main())
