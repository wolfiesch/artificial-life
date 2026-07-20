"""Command-line entry point for recording and inspecting Alien Garden runs."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .batch import run_matched_cohort
from .evidence import EvidenceLevel
from .integration import export_run_artifact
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

    cohort = subparsers.add_parser(
        "run-cohort", help="run or resume a declared matched-seed cohort"
    )
    cohort.add_argument("config", type=Path)
    cohort.add_argument("--output", type=Path, required=True)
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
    index_cohort.add_argument(
        "--project-root", type=Path, default=_project_path(".")
    )

    inspect_run = subparsers.add_parser(
        "inspect-run", help="validate and summarize a strict .agrun artifact"
    )
    inspect_run.add_argument("artifact", type=Path)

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
                "status": "reference engine, resource ecology, replay, and observatory",
                "implemented": [
                    "mass-conserving NumPy Flow-Lenia",
                    "deterministic reference case",
                    "validated .agtraj recording",
                    "strict scientific .agrun experiment artifacts",
                    "four-condition matched-seed resource ecology cohorts",
                    "pre-coupling matter identity checks",
                    "pattern persistence and collapse metrics",
                    "deterministic candidate descriptors and deduplication",
                    "immutable replay-only candidate archives",
                    "manual evidence promotion",
                    "static scientific replay viewer",
                ],
                "next": "held-out candidate evaluation without biological claims",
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
        elif command == "run-cohort":
            result = run_matched_cohort(arguments.config, arguments.output)
            payload = {
                "cohort_id": result.cohort_id,
                "created": result.created,
                "resumed": result.resumed,
                "summary": str(result.summary_path.resolve()),
                "runs": [str(path.resolve()) for path in result.run_paths],
            }
        elif command == "run-cross-qualification":
            summary = run_cross_system_qualification_cohort(
                arguments.cohort, arguments.output
            )
            payload = {
                "output": str(arguments.output.resolve()),
                "artifact_count": summary["artifact_count"],
                "scientific_payload_sha256": summary[
                    "scientific_payload_sha256"
                ],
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
