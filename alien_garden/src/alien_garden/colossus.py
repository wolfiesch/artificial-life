"""Hash-bound scale-up preparation for Giant Modular Life Colossus trials."""

from __future__ import annotations

import hashlib
import json
import math
import os
import tempfile
from pathlib import Path
from typing import Any, Mapping

import numpy as np

from .complexity import (
    COMPLEXITY_INDEX_SCHEMA,
    descriptor_from_artifact,
)
from .exploration import load_archive
from .flow_lenia import ReferenceFlowLenia
from .reference_case import parse_reference_case
from .run_artifact import read_run_artifact
from .trajectory import artifact_sha256

COLOSSUS_TRIAL_SCHEMA = "alien-garden-colossus-trial-v0.1"
COLOSSUS_PROOF_BOUNDARY = (
    "A deterministic spatial scale-up of one predeclared search candidate. "
    "Persistence of measured pattern properties is not organismhood, growth, "
    "development, reproduction, adaptation, evolution, or open-endedness."
)


def prepare_colossus_case(
    workspace: str | Path,
    complexity_index_path: str | Path,
    candidate_id: str,
    output_path: str | Path,
    *,
    scale_factor: int = 2,
) -> Path:
    """Scale the top eligible indexed candidate and freeze genuine golden hashes."""

    if not 2 <= scale_factor <= 8:
        raise ValueError("Colossus scale_factor must be between 2 and 8")
    root = Path(workspace).resolve()
    archive_path = root / "archive.json"
    archive = load_archive(archive_path)
    index_path = Path(complexity_index_path)
    index = _load_index(index_path)
    if index["source_archive_sha256"] != artifact_sha256(archive_path):
        raise ValueError("complexity index does not bind the current source archive")
    if index["expedition_id"] != archive.expedition_id:
        raise ValueError("complexity index expedition does not match its archive")
    if int(index["indexed_count"]) != 16:
        raise ValueError("Colossus v0.1 requires the bound 16-candidate index")
    indexed_records = {record["candidate_id"]: record for record in index["records"]}
    if candidate_id not in indexed_records:
        raise ValueError("Colossus candidate is absent from the complexity index")
    indexed = indexed_records[candidate_id]
    if not indexed["descriptor"]["eligible"]:
        raise ValueError("Colossus candidate did not pass all declared gates")
    eligible = [
        record for record in index["records"] if record["descriptor"]["eligible"]
    ]
    declared_winner = max(
        eligible,
        key=lambda record: (
            float(record["descriptor"]["large_coordinated_interest"]),
            str(record["candidate_id"]),
        ),
    )
    if declared_winner["candidate_id"] != candidate_id:
        raise ValueError(
            "Colossus v0.1 requires the predeclared top eligible interest candidate"
        )
    source_record = next(
        (record for record in archive.records if record.candidate_id == candidate_id),
        None,
    )
    if source_record is None:
        raise ValueError("Colossus candidate is absent from the source archive")
    case_path = _workspace_member(root, source_record.case_path)
    run_path = _workspace_member(root, source_record.run_path)
    case_document = case_path.read_bytes()
    if hashlib.sha256(case_document).hexdigest() != source_record.case_sha256:
        raise ValueError("Colossus source case hash does not match its archive")
    if artifact_sha256(run_path) != source_record.run_sha256:
        raise ValueError("Colossus source run hash does not match its archive")
    source_artifact = read_run_artifact(run_path)
    descriptor = descriptor_from_artifact(source_artifact)
    if descriptor.sha256 != indexed["descriptor_sha256"]:
        raise ValueError("Colossus descriptor does not recompute from its source run")

    values = _load_object(case_document, "candidate case")
    world = values["world"]
    initial = values["initial_state"]
    source_height = int(world["height"])
    source_width = int(world["width"])
    scaled_height = source_height * scale_factor
    scaled_width = source_width * scale_factor
    if scaled_height > 4096 or scaled_width > 4096:
        raise ValueError("scaled Colossus world exceeds supported dimensions")
    world.update(
        {
            "height": scaled_height,
            "width": scaled_width,
            "kernel_radius": int(world["kernel_radius"]) * scale_factor,
        }
    )
    initial["patch_size"] = int(initial["patch_size"]) * scale_factor
    initial["seed"] = source_artifact.config.seed
    initial["cell_scale"] = scale_factor
    initial["centers"] = [
        [
            math.floor(float(center[0]) * source_height) / source_height,
            math.floor(float(center[1]) * source_width) / source_width,
        ]
        for center in initial["centers"]
    ]
    values.pop("generated", None)
    values["case_id"] = f"colossus_{candidate_id[:12]}_scale_{scale_factor}_v0.1"
    values["status"] = "predeclared_colossus_scale_trial"
    values["provenance"] = {
        "equations": values.get("provenance", {}).get("equations", "Flow-Lenia"),
        "parameter_origin": (
            "Exact retained candidate parameters; spatial dimensions, kernel radius, "
            "and activation patch size multiplied by the declared scale factor"
        ),
        "source_candidate_id": candidate_id,
        "source_case_sha256": source_record.case_sha256,
        "source_run_sha256": source_record.run_sha256,
        "source_initial_state_sha256": source_artifact.states[0].state_sha256,
        "source_descriptor_sha256": descriptor.sha256,
        "source_complexity_index_sha256": artifact_sha256(index_path),
        "shortlist_policy": (
            "highest large_coordinated_interest among eligible records in the bound "
            "16-candidate development index; candidate chosen before scale execution"
        ),
        "initial_state_scale_contract": (
            "exact nearest-neighbor expansion of the source run checkpoint 0"
        ),
        "proof_boundary": COLOSSUS_PROOF_BOUNDARY,
    }
    values["colossus_trial"] = {
        "schema_version": COLOSSUS_TRIAL_SCHEMA,
        "scale_factor": scale_factor,
        "source_world": {
            "height": scaled_height // scale_factor,
            "width": scaled_width // scale_factor,
        },
        "scaled_world": {"height": scaled_height, "width": scaled_width},
    }
    checkpoints = tuple(int(step) for step in values["run"]["checkpoints"])
    values["run"]["expected_sha256"] = {str(step): "0" * 64 for step in checkpoints}
    provisional = _canonical_json(values)
    case = parse_reference_case(provisional)
    engine = ReferenceFlowLenia(case.config, case.rule)
    state = case.seeded_state()
    expected_initial = (
        source_artifact.states[0]
        .fields.repeat(scale_factor, axis=1)
        .repeat(scale_factor, axis=2)
    )
    if not np.array_equal(state.fields, expected_initial):
        raise RuntimeError(
            "scaled Colossus initialization does not exactly expand the source state"
        )
    golden: dict[str, str] = {}
    for step in range(case.steps + 1):
        if step in case.checkpoints:
            golden[str(step)] = state.state_sha256
        if step < case.steps:
            state = engine.step(state)
    values["run"]["expected_sha256"] = golden
    destination = Path(output_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    _write_no_clobber(destination, _canonical_json(values))
    return destination


def _load_index(path: Path) -> dict[str, Any]:
    values = _load_object(path.read_bytes(), "complexity index")
    if values.get("schema_version") != COMPLEXITY_INDEX_SCHEMA:
        raise ValueError("unsupported complexity index schema_version")
    if not isinstance(values.get("records"), list):
        raise ValueError("complexity index records must be a list")
    return values


def _load_object(document: bytes, label: str) -> dict[str, Any]:
    try:
        values = json.loads(document)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError(f"{label} must contain UTF-8 JSON") from error
    if not isinstance(values, dict):
        raise ValueError(f"{label} must be a JSON object")
    return values


def _workspace_member(root: Path, relative: str) -> Path:
    path = (root / relative).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise ValueError(f"archive references an unavailable member: {relative}")
    return path


def _canonical_json(values: Mapping[str, Any]) -> bytes:
    return (
        json.dumps(values, sort_keys=True, separators=(",", ":"), allow_nan=False)
        + "\n"
    ).encode("utf-8")


def _write_no_clobber(path: Path, payload: bytes) -> None:
    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            prefix=f".{path.name}.", suffix=".tmp", dir=path.parent, delete=False
        ) as temporary:
            temporary.write(payload)
            temporary.flush()
            os.fsync(temporary.fileno())
            temporary_path = Path(temporary.name)
        os.link(temporary_path, path)
    except FileExistsError as error:
        raise FileExistsError(f"refusing to overwrite Colossus case: {path}") from error
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
