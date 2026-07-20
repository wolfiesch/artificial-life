"""Versioned, self-validating trajectory artifacts for replayable evidence."""

from __future__ import annotations

import hashlib
import io
import json
import os
import platform
import tempfile
import zipfile
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any, Mapping

import numpy as np

from ._version import __version__
from .contracts import WorldState
from .flow_lenia import FlowLeniaConfig


TRAJECTORY_SCHEMA = "alien-garden-trajectory-v0.1"
_EXPECTED_MEMBERS = frozenset({"manifest.json", "case.json", "fields.npy"})


@dataclass(frozen=True, slots=True)
class TrajectoryArtifact:
    """A validated trajectory loaded entirely from one artifact file."""

    manifest: Mapping[str, Any]
    case_document: bytes
    states: tuple[WorldState, ...]


def write_trajectory(
    path: str | Path,
    *,
    case_document: bytes,
    config: FlowLeniaConfig,
    states: tuple[WorldState, ...],
) -> Path:
    """Atomically create one artifact, refusing to replace an existing file."""

    destination = Path(path)
    if destination.suffix != ".agtraj":
        raise ValueError("trajectory artifacts must use the .agtraj suffix")
    if not states:
        raise ValueError("a trajectory must contain at least one state")
    steps = tuple(state.step for state in states)
    if steps != tuple(sorted(set(steps))):
        raise ValueError("trajectory steps must be unique and ordered")
    expected_shape = (config.channels, config.height, config.width)
    if any(state.fields.shape != expected_shape for state in states):
        raise ValueError(f"every state must have shape {expected_shape}")
    try:
        json.loads(case_document)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError("case_document must contain UTF-8 JSON") from error

    fields = np.stack([state.fields for state in states]).astype(np.float32, copy=False)
    fields_buffer = io.BytesIO()
    np.save(fields_buffer, fields, allow_pickle=False)
    fields_bytes = fields_buffer.getvalue()
    manifest = {
        "schema_version": TRAJECTORY_SCHEMA,
        "case_sha256": hashlib.sha256(case_document).hexdigest(),
        "fields_sha256": hashlib.sha256(fields_bytes).hexdigest(),
        "engine": "flow_lenia",
        "backend": {
            "name": "numpy_reference",
            "alien_garden_version": __version__,
            "numpy_version": np.__version__,
            "python_version": platform.python_version(),
        },
        "world": {
            "height": config.height,
            "width": config.width,
            "channels": config.channels,
            "time_step": config.time_step,
            "kernel_radius": config.kernel_radius,
            "seed": config.seed,
            "stored_dtype": "float32",
        },
        "frames": [
            {
                "array_index": index,
                "step": state.step,
                "state_sha256": state.state_sha256,
                "channel_mass": list(state.channel_mass),
            }
            for index, state in enumerate(states)
        ],
    }
    manifest_bytes = (json.dumps(manifest, indent=2) + "\n").encode("utf-8")

    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            prefix=f".{destination.name}.",
            suffix=".tmp",
            dir=destination.parent,
            delete=False,
        ) as temporary:
            temporary_path = Path(temporary.name)
        with zipfile.ZipFile(temporary_path, "w") as archive:
            _write_member(archive, "manifest.json", manifest_bytes)
            _write_member(archive, "case.json", case_document)
            _write_member(archive, "fields.npy", fields_bytes)
        with temporary_path.open("rb") as handle:
            os.fsync(handle.fileno())
        os.link(temporary_path, destination)
    except FileExistsError as error:
        raise FileExistsError(
            f"refusing to overwrite trajectory: {destination}"
        ) from error
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
    return destination


def read_trajectory(path: str | Path) -> TrajectoryArtifact:
    """Load an artifact only after validating its members, hashes, and frame data."""

    source = Path(path)
    with zipfile.ZipFile(source, "r") as archive:
        member_names = archive.namelist()
        members = frozenset(member_names)
        if len(member_names) != len(_EXPECTED_MEMBERS) or members != _EXPECTED_MEMBERS:
            raise ValueError("trajectory contains unexpected or missing members")
        manifest_bytes = archive.read("manifest.json")
        case_document = archive.read("case.json")
        fields_bytes = archive.read("fields.npy")

    manifest = json.loads(manifest_bytes)
    if manifest.get("schema_version") != TRAJECTORY_SCHEMA:
        raise ValueError("unsupported trajectory schema_version")
    if hashlib.sha256(case_document).hexdigest() != manifest.get("case_sha256"):
        raise ValueError("case document hash does not match the manifest")
    if hashlib.sha256(fields_bytes).hexdigest() != manifest.get("fields_sha256"):
        raise ValueError("fields hash does not match the manifest")

    fields = np.load(io.BytesIO(fields_bytes), allow_pickle=False)
    world = manifest["world"]
    frames = manifest["frames"]
    indices = [frame["array_index"] for frame in frames]
    steps = [frame["step"] for frame in frames]
    if indices != list(range(len(frames))) or steps != sorted(set(steps)):
        raise ValueError(
            "trajectory frame indices and steps must be unique and ordered"
        )
    expected_shape = (
        len(frames),
        world["channels"],
        world["height"],
        world["width"],
    )
    if fields.shape != expected_shape or fields.dtype != np.float32:
        raise ValueError("stored fields do not match the declared shape and dtype")

    states = tuple(
        WorldState(step=frame["step"], fields=fields[frame["array_index"]])
        for frame in frames
    )
    for frame, state in zip(frames, states, strict=True):
        if frame["state_sha256"] != state.state_sha256:
            raise ValueError(f"state hash mismatch at step {state.step}")
        if not np.allclose(
            frame["channel_mass"], state.channel_mass, rtol=0.0, atol=0.0
        ):
            raise ValueError(f"channel mass mismatch at step {state.step}")

    return TrajectoryArtifact(
        manifest=MappingProxyType(manifest),
        case_document=case_document,
        states=states,
    )


def artifact_sha256(path: str | Path) -> str:
    """Hash the complete artifact container for transfer verification."""

    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _write_member(archive: zipfile.ZipFile, name: str, payload: bytes) -> None:
    info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
    info.compress_type = zipfile.ZIP_DEFLATED
    info.external_attr = 0o644 << 16
    archive.writestr(info, payload)
