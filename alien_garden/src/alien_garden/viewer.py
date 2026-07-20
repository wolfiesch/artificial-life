"""Build a static scientific viewer from a validated trajectory artifact."""

from __future__ import annotations

import json
import shutil
import tempfile
from importlib.resources import files
from pathlib import Path

import numpy as np

from .raw_preview import two_channel_rgb, write_rgb_png
from .run_artifact import RunArtifact, read_run_artifact
from .trajectory import artifact_sha256, read_trajectory


def build_static_viewer(
    artifact_path: str | Path,
    output_directory: str | Path,
    *,
    maximum_density: float = 1.0,
    pixel_scale: int = 4,
) -> Path:
    """Create a no-clobber static viewer directory backed by real artifact data."""

    artifact_source = Path(artifact_path)
    destination = Path(output_directory)
    if destination.exists():
        raise FileExistsError(f"refusing to overwrite viewer directory: {destination}")
    artifact = (
        read_run_artifact(artifact_source)
        if artifact_source.suffix == ".agrun"
        else read_trajectory(artifact_source)
    )
    if artifact.manifest["world"]["channels"] != 2:
        raise ValueError("the current static viewer requires exactly two channels")
    case_data = json.loads(artifact.case_document)

    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = Path(
        tempfile.mkdtemp(prefix=f".{destination.name}.", dir=destination.parent)
    )
    try:
        data_directory = temporary / "data"
        frame_directory = data_directory / "frames"
        frame_directory.mkdir(parents=True)
        viewer_frames = []
        first_mass = artifact.states[0].channel_mass
        for state in artifact.states:
            filenames = {}
            views = {
                "combined": state.fields,
                "channel_0": _isolated_channel(state.fields, 0),
                "channel_1": _isolated_channel(state.fields, 1),
            }
            for view_name, fields in views.items():
                filename = f"step-{state.step:04d}-{view_name}.png"
                image = two_channel_rgb(
                    fields,
                    maximum_density=maximum_density,
                    pixel_scale=pixel_scale,
                )
                write_rgb_png(frame_directory / filename, image)
                filenames[view_name] = f"data/frames/{filename}"
            mass = state.channel_mass
            viewer_frames.append(
                {
                    "step": state.step,
                    "state_sha256": state.state_sha256,
                    "channel_mass": list(mass),
                    "mass_delta": [
                        mass[index] - first_mass[index] for index in range(len(mass))
                    ],
                    "images": filenames,
                }
            )

        viewer_data = {
            "viewer_schema": "alien-garden-static-viewer-v0.1",
            "artifact_schema": artifact.manifest["schema_version"],
            "artifact_sha256": artifact_sha256(artifact_source),
            "run_id": artifact.manifest.get("run_id"),
            "condition": artifact.spec.condition
            if isinstance(artifact, RunArtifact)
            else None,
            "evidence_level": artifact.manifest.get("evidence_level"),
            "case_id": case_data["case_id"],
            "engine": artifact.manifest["engine"],
            "backend": artifact.manifest["backend"],
            "world": artifact.manifest["world"],
            "proof_boundary": case_data["provenance"]["proof_boundary"],
            "observed": "Persistent localized pattern",
            "not_established": "Reproduction · heredity · adaptation",
            "maximum_density": maximum_density,
            "frames": viewer_frames,
        }
        (data_directory / "run.json").write_text(
            json.dumps(viewer_data, indent=2) + "\n", encoding="utf-8"
        )

        assets = files("alien_garden.viewer_assets")
        for filename in ("index.html", "styles.css", "app.js"):
            (temporary / filename).write_text(
                assets.joinpath(filename).read_text(encoding="utf-8"),
                encoding="utf-8",
            )
        temporary.rename(destination)
    except Exception:
        shutil.rmtree(temporary, ignore_errors=True)
        raise
    return destination


def _isolated_channel(fields: np.ndarray, channel: int) -> np.ndarray:
    isolated = fields.copy()
    isolated[1 - channel] = 0
    return isolated
