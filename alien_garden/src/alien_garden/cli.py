"""Command-line entry point for recording and inspecting Alien Garden runs."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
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

    arguments = parser.parse_args(argv if argv is not None else sys.argv[1:])
    command = arguments.command or "info"
    try:
        if command == "info":
            payload = {
                "project": "Alien Garden",
                "version": __version__,
                "status": "reference engine and replay artifacts",
                "implemented": [
                    "mass-conserving NumPy Flow-Lenia",
                    "deterministic reference case",
                    "validated .agtraj recording",
                    "static scientific replay viewer",
                ],
                "next": "optimized-backend parity and automated creature discovery",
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
        elif command == "build-viewer":
            path = build_static_viewer(arguments.artifact, arguments.output)
            payload = {
                "viewer": str(path.resolve()),
                "open": f"http://127.0.0.1:8765/{path.name}/",
                "serve_from": str(path.parent.resolve()),
                "serve_command": "python -m http.server 8765 --bind 127.0.0.1",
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
