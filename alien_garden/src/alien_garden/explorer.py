"""Build the static expedition archive and cinematic microscope data surface."""

from __future__ import annotations

import hashlib
import json
import shutil
import tempfile
from importlib.resources import files
from pathlib import Path
from typing import Any, Mapping

import numpy as np

from .capture import render_cinematic_frame
from .exploration import load_archive
from .raw_preview import write_rgb_png
from .run_artifact import read_run_artifact
from .trajectory import artifact_sha256

EXPLORER_DATA_SCHEMA = "alien-garden-expedition-explorer-v0.1"
DISCOVERY_SCHEMA = "alien-garden-microscope-discovery-v0.1"
BUILD_SCHEMA = "alien-garden-explorer-build-v0.1"


def build_explorer_site(
    workspace: str | Path,
    output_directory: str | Path,
) -> Path:
    """Publish validated retained discoveries as a no-clobber static application."""

    root = Path(workspace).resolve()
    archive_path = root / "archive.json"
    expedition_path = root / "expedition.json"
    if not archive_path.is_file() or not expedition_path.is_file():
        raise ValueError(
            "expedition workspace requires archive.json and expedition.json"
        )
    archive = load_archive(archive_path)
    destination = Path(output_directory)
    if destination.exists():
        raise FileExistsError(
            f"refusing to overwrite explorer directory: {destination}"
        )
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = Path(
        tempfile.mkdtemp(prefix=f".{destination.name}.", dir=destination.parent)
    )
    try:
        _copy_assets(temporary)
        data = temporary / "data"
        discoveries = data / "discoveries"
        fields = data / "fields"
        thumbnails = data / "thumbnails"
        discoveries.mkdir(parents=True)
        fields.mkdir()
        thumbnails.mkdir()

        records: list[dict[str, Any]] = []
        for record in archive.records:
            run_path = _workspace_member(root, record.run_path)
            if artifact_sha256(run_path) != record.run_sha256:
                raise ValueError(
                    f"candidate run hash does not match archive: {record.candidate_id}"
                )
            artifact = read_run_artifact(run_path)
            if artifact.spec.condition != f"expedition:{record.candidate_id}":
                raise ValueError(
                    f"candidate run identity does not match archive: {record.candidate_id}"
                )
            candidate_fields = fields / record.candidate_id
            candidate_fields.mkdir()
            frame_records = []
            maximum_density = max(
                float(np.max(state.fields)) for state in artifact.states
            )
            maximum_resource = max(
                float(np.max(resource.field)) for resource in artifact.resource_states
            )
            for index, (state, resource) in enumerate(
                zip(artifact.states, artifact.resource_states, strict=True)
            ):
                matter_name = f"matter-{index:05d}.f32"
                resource_name = f"resource-{index:05d}.f32"
                matter_path = candidate_fields / matter_name
                resource_path = candidate_fields / resource_name
                matter_path.write_bytes(
                    np.asarray(state.fields, dtype="<f4").tobytes(order="C")
                )
                resource_path.write_bytes(
                    np.asarray(resource.field, dtype="<f4").tobytes(order="C")
                )
                manifest_frame = artifact.manifest["frames"][index]
                frame_records.append(
                    {
                        **manifest_frame,
                        "matter_url": f"data/fields/{record.candidate_id}/{matter_name}",
                        "matter_sha256": _sha256_file(matter_path),
                        "resource_url": f"data/fields/{record.candidate_id}/{resource_name}",
                        "resource_sha256": _sha256_file(resource_path),
                    }
                )

            thumbnail_name = f"{record.candidate_id}.png"
            thumbnail_path = thumbnails / thumbnail_name
            write_rgb_png(
                thumbnail_path,
                render_cinematic_frame(
                    artifact.states[-1].fields,
                    resource_field=artifact.resource_states[-1].field,
                    previous_fields=(
                        artifact.states[-2].fields if len(artifact.states) > 1 else None
                    ),
                    width=480,
                    height=300,
                    exposure=2.4,
                ),
            )
            discovery_name = f"{record.candidate_id}.json"
            discovery_path = discoveries / discovery_name
            case = json.loads(artifact.case_document)
            discovery = {
                "schema_version": DISCOVERY_SCHEMA,
                "candidate": record.to_dict(),
                "run": {
                    "run_id": artifact.spec.run_id,
                    "artifact_sha256": record.run_sha256,
                    "manifest": dict(artifact.manifest),
                    "provenance": artifact.provenance.to_dict(),
                    "evidence": artifact.evidence.to_dict(),
                    "metrics": artifact.metrics.to_dict(),
                    "accounting": artifact.accounting.to_dict(),
                    "events": [event.to_dict() for event in artifact.events],
                },
                "world": {
                    "height": artifact.config.height,
                    "width": artifact.config.width,
                    "channels": artifact.config.channels,
                    "dtype": "float32-little-endian",
                    "layout": "channel-major C order [channel,y,x]",
                    "maximum_density": maximum_density,
                    "maximum_resource": maximum_resource,
                    "resource_available": maximum_resource > 0.0,
                },
                "case": case,
                "frames": frame_records,
            }
            discovery_path.write_bytes(_canonical_json(discovery))
            records.append(
                {
                    **record.to_dict(),
                    "thumbnail_url": f"data/thumbnails/{thumbnail_name}",
                    "thumbnail_sha256": _sha256_file(thumbnail_path),
                    "discovery_url": f"data/discoveries/{discovery_name}",
                }
            )

        archive_document = {
            **archive.to_dict(),
            "schema_version": EXPLORER_DATA_SCHEMA,
            "source_archive_schema_version": archive.to_dict()["schema_version"],
            "source_archive_sha256": _sha256_file(archive_path),
            "expedition": json.loads(expedition_path.read_text(encoding="utf-8")),
            "records": records,
        }
        (data / "archive.json").write_bytes(_canonical_json(archive_document))
        build = {
            "schema_version": BUILD_SCHEMA,
            "expedition_id": archive.expedition_id,
            "candidate_count": len(records),
            "source_archive_sha256": _sha256_file(archive_path),
            "files": {
                str(path.relative_to(temporary)): _sha256_file(path)
                for path in sorted(temporary.rglob("*"))
                if path.is_file()
            },
        }
        (temporary / "build.json").write_bytes(_canonical_json(build))
        temporary.rename(destination)
    except Exception:
        shutil.rmtree(temporary, ignore_errors=True)
        raise
    return destination


def _copy_assets(destination: Path) -> None:
    assets = files("alien_garden.explorer_assets")
    for filename in ("index.html", "styles.css", "living_renderer.js", "app.js"):
        source = assets.joinpath(filename)
        if not source.is_file():
            raise RuntimeError(f"explorer asset is missing: {filename}")
        (destination / filename).write_text(
            source.read_text(encoding="utf-8"), encoding="utf-8"
        )


def _workspace_member(root: Path, relative: str) -> Path:
    path = (root / relative).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise ValueError(
            f"archive references an unavailable workspace member: {relative}"
        )
    return path


def _canonical_json(values: Mapping[str, Any]) -> bytes:
    return (
        json.dumps(values, sort_keys=True, separators=(",", ":"), allow_nan=False)
        + "\n"
    ).encode("utf-8")


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()
