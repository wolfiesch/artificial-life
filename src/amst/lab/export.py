"""Collision-safe immutable export for completed ALife Lab sessions."""

from __future__ import annotations

import json
import secrets
import shutil
from pathlib import Path
from typing import Any

from amst.artifacts import environment_record, write_json, write_trajectory
from amst.hashing import canonical_json_sha256
from amst.schema import Trajectory

EXPORT_SCHEMA = "alife-lab-export-v0.1"


def _slug(value: str) -> str:
    return "".join(
        character if character.isalnum() or character in {"-", "_"} else "-"
        for character in value.lower()
    ).strip("-")


def _existing_export(path: Path, state_sha256: str) -> dict[str, Any] | None:
    manifest_paths = sorted((path / "fixtures").glob("*/manifest.json"))
    if len(manifest_paths) != 1:
        return None
    manifest = json.loads(manifest_paths[0].read_text(encoding="utf-8"))
    if manifest.get("state_sha256") != state_sha256:
        return None
    return {
        "artifact_id": path.name,
        "artifact_path": str(path),
        "ref": f"{path.name}:{manifest['run_id']}",
        "created": False,
    }


def export_trajectory(
    export_root: Path,
    trajectory: Trajectory,
    metric_records: list[dict[str, Any]],
    execution_revision: dict[str, str | bool],
) -> dict[str, Any]:
    """Publish one trajectory without ever replacing an existing artifact."""

    metadata = dict(trajectory.metadata)
    configuration = _slug(str(metadata.get("configuration_id", "default")))
    condition = _slug(trajectory.condition_id)
    artifact_id = (
        f"alife-lab-{_slug(trajectory.fixture_id)}-{configuration}-{condition}-"
        f"seed-{trajectory.seed}-{trajectory.state_sha256[:12]}"
    )
    root = export_root.resolve()
    root.mkdir(parents=True, exist_ok=True)
    destination = root / artifact_id
    if destination.exists():
        existing = _existing_export(destination, trajectory.state_sha256)
        if existing is not None:
            return existing
        raise FileExistsError(
            f"refusing to overwrite conflicting artifact directory: {destination}"
        )

    staging = root / f".{artifact_id}.tmp-{secrets.token_hex(6)}"
    staging.mkdir(exist_ok=False)
    try:
        manifest = write_trajectory(
            staging,
            trajectory,
            revision=execution_revision,
            state_chunk_size=16,
        )
        write_json(staging / "scores.json", metric_records)
        write_json(staging / "checks.json", [])
        summary = {
            "schema_version": EXPORT_SCHEMA,
            "environment": environment_record(),
            "execution_source_revision": dict(execution_revision),
            "fixture_count": 1,
            "metric_result_count": len(metric_records),
            "ok_result_count": sum(
                record.get("status") == "ok" for record in metric_records
            ),
            "fixture_manifest_hashes": {trajectory.run_id: manifest["manifest_sha256"]},
            "state_sha256": trajectory.state_sha256,
        }
        summary["summary_sha256"] = canonical_json_sha256(summary)
        write_json(staging / "summary.json", summary)
        (staging / "report.md").write_text(
            "# ALife Lab immutable export\n\n"
            "This artifact was explicitly exported from a completed in-memory "
            "ALife Lab session. The writer refuses to overwrite a non-identical "
            "artifact.\n",
            encoding="utf-8",
        )
        staging.rename(destination)
    except Exception:
        if staging.exists():
            shutil.rmtree(staging)
        if destination.exists():
            existing = _existing_export(destination, trajectory.state_sha256)
            if existing is not None:
                return existing
        raise

    return {
        "artifact_id": artifact_id,
        "artifact_path": str(destination),
        "ref": f"{artifact_id}:{trajectory.run_id}",
        "created": True,
    }
