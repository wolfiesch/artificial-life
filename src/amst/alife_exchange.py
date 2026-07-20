"""Independent reader and EvoGrid writer for ALife trajectory exchange v0.1."""

from __future__ import annotations

import hashlib
import io
import json
import os
import tempfile
import zipfile
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any, Mapping

import numpy as np

from .artifacts import source_revision
from .evogrid import EvoGridWorldConfig, evogrid_resource_field
from .hashing import canonical_json_sha256, json_compatible
from .schema import Trajectory

EXCHANGE_SCHEMA = "alife-trajectory-exchange-v0.1"
EXCHANGE_SUFFIX = ".alifetraj"
_MEMBERS = frozenset(
    {
        "manifest.json",
        "configuration.json",
        "states.npy",
        "environment.npy",
        "events.json",
    }
)
_MANIFEST_KEYS = frozenset(
    {
        "artifact_schema",
        "run_id",
        "condition_id",
        "seed",
        "boundary",
        "time",
        "state",
        "environment",
        "events",
        "configuration_sha256",
        "claims",
        "source",
        "proof_boundary",
    }
)
_CLAIM_KEYS = frozenset({"R", "H", "M", "S", "A", "N", "E"})
_CLAIM_STATUSES = frozenset({"present", "absent", "unknown", "not_applicable"})


@dataclass(frozen=True, slots=True)
class ExchangeArtifact:
    """A strictly validated neutral artifact and its root-project trajectory."""

    manifest: Mapping[str, Any]
    configuration: Mapping[str, Any]
    event_document: Mapping[str, Any]
    environment: np.ndarray
    trajectory: Trajectory
    artifact_sha256: str


def read_exchange_artifact(path: str | Path) -> ExchangeArtifact:
    """Validate the contract without importing any source simulation package."""

    source = Path(path)
    if source.suffix != EXCHANGE_SUFFIX:
        raise ValueError(f"exchange artifacts must use the {EXCHANGE_SUFFIX} suffix")
    with zipfile.ZipFile(source, "r") as archive:
        names = archive.namelist()
        if len(names) != len(_MEMBERS) or frozenset(names) != _MEMBERS:
            raise ValueError("exchange artifact contains unexpected or missing members")
        payloads = {name: archive.read(name) for name in _MEMBERS}
    manifest = _json_object(payloads["manifest.json"], "manifest")
    if set(manifest) != _MANIFEST_KEYS:
        raise ValueError("exchange manifest has unexpected or missing keys")
    if manifest["artifact_schema"] != EXCHANGE_SCHEMA:
        raise ValueError("unsupported exchange artifact_schema")
    _validate_manifest_sections(manifest)
    configuration = _json_object(payloads["configuration.json"], "configuration")
    events = _json_object(payloads["events.json"], "events")
    if _sha256(payloads["configuration.json"]) != manifest["configuration_sha256"]:
        raise ValueError("configuration hash does not match the manifest")
    for declaration_name in ("state", "environment"):
        declaration = manifest[declaration_name]
        member = declaration["member"]
        if _sha256(payloads[member]) != declaration["sha256"]:
            raise ValueError(f"{declaration_name} hash does not match the manifest")
    if _sha256(payloads["events.json"]) != manifest["events"]["sha256"]:
        raise ValueError("event hash does not match the manifest")

    states = np.load(io.BytesIO(payloads["states.npy"]), allow_pickle=False)
    environment = np.load(io.BytesIO(payloads["environment.npy"]), allow_pickle=False)
    _validate_array(states, manifest["state"], "state", allow_zero_channels=False)
    _validate_array(
        environment,
        manifest["environment"],
        "environment",
        allow_zero_channels=True,
    )
    if (
        states.shape[0] != environment.shape[0]
        or states.shape[2:] != environment.shape[2:]
    ):
        raise ValueError("state and environment arrays must share time and space axes")
    steps = manifest["time"]["steps"]
    if (
        len(steps) != states.shape[0]
        or steps != sorted(set(steps))
        or any(not isinstance(step, int) or step < 0 for step in steps)
    ):
        raise ValueError(
            "declared simulation steps must be unique, ordered, and complete"
        )
    if manifest["time"].get("unit") != "simulation_step":
        raise ValueError("unsupported time unit")
    if events.get("schema_version") != manifest["events"].get("schema_version"):
        raise ValueError("event schema does not match the manifest")
    event_records = events.get("events")
    if (
        not isinstance(event_records, list)
        or len(event_records) != manifest["events"]["count"]
    ):
        raise ValueError("event count does not match the manifest")
    for sequence, event in enumerate(event_records):
        if set(event) != {"sequence", "step", "event_type", "values"}:
            raise ValueError("event record has unexpected or missing keys")
        if (
            event["sequence"] != sequence
            or not isinstance(event["step"], int)
            or event["step"] < 0
            or not isinstance(event["event_type"], str)
            or not event["event_type"]
            or not isinstance(event["values"], dict)
        ):
            raise ValueError("event sequence, step, type, or values are invalid")
    claims = manifest["claims"]
    if set(claims) != _CLAIM_KEYS or any(
        value not in _CLAIM_STATUSES for value in claims.values()
    ):
        raise ValueError("claim keys or statuses do not match the contract")
    if not isinstance(manifest["run_id"], str) or not manifest["run_id"]:
        raise ValueError("run_id must be a non-empty string")
    if not isinstance(manifest["condition_id"], str) or not manifest["condition_id"]:
        raise ValueError("condition_id must be a non-empty string")
    if not isinstance(manifest["seed"], int) or manifest["seed"] < 0:
        raise ValueError("seed must be a non-negative integer")

    states.setflags(write=False)
    environment.setflags(write=False)
    metadata = {
        "fixture_version": EXCHANGE_SCHEMA,
        "configuration_id": canonical_json_sha256(configuration),
        "exchange_manifest": manifest,
        "exchange_configuration": configuration,
        "simulation_steps": list(steps),
        "state_channels": manifest["state"]["channels"],
        "environment_channels": manifest["environment"]["channels"],
        "source_project_id": manifest["source"]["project_id"],
        "proof_boundary": manifest["proof_boundary"],
    }
    trajectory = Trajectory(
        run_id=manifest["run_id"],
        fixture_id=f"exchange_{manifest['source']['project_id']}",
        condition_id=manifest["condition_id"],
        seed=manifest["seed"],
        states=states,
        frames=None,
        sample_steps=tuple(range(len(states))),
        labels={key: value for key, value in claims.items()},
        metadata=metadata,
    )
    return ExchangeArtifact(
        manifest=MappingProxyType(manifest),
        configuration=MappingProxyType(configuration),
        event_document=MappingProxyType(events),
        environment=environment,
        trajectory=trajectory,
        artifact_sha256=_file_sha256(source),
    )


def _validate_manifest_sections(manifest: Mapping[str, Any]) -> None:
    if set(manifest["time"]) != {"unit", "steps", "time_step"}:
        raise ValueError("time declaration has unexpected or missing keys")
    if set(manifest["events"]) != {
        "member",
        "sha256",
        "schema_version",
        "count",
    }:
        raise ValueError("event declaration has unexpected or missing keys")
    expected_source_keys = {
        "project_id",
        "source_schema",
        "source_artifact_sha256",
        "source_revision",
        "source_dirty",
        "engine",
        "backend",
    }
    source = manifest["source"]
    if set(source) != expected_source_keys:
        raise ValueError("source declaration has unexpected or missing keys")
    if any(
        not isinstance(source[key], str) or not source[key]
        for key in expected_source_keys - {"source_dirty"}
    ):
        raise ValueError("source string declarations must be non-empty")
    if not isinstance(source["source_dirty"], bool):
        raise ValueError("source_dirty must be boolean")
    if not _is_sha256(source["source_artifact_sha256"]):
        raise ValueError("source_artifact_sha256 must be a lowercase SHA-256 value")
    if not _is_sha256(manifest["configuration_sha256"]):
        raise ValueError("configuration_sha256 must be a lowercase SHA-256 value")
    if manifest["boundary"] != "periodic":
        raise ValueError("v0.1 exchange currently supports only periodic boundaries")
    if (
        not isinstance(manifest["proof_boundary"], str)
        or not manifest["proof_boundary"]
    ):
        raise ValueError("proof_boundary must be a non-empty string")


def write_evogrid_exchange(trajectory: Trajectory, destination: str | Path) -> Path:
    """Export EvoGrid as one-hot scientific occupancy plus its resource field."""

    destination_path = Path(destination)
    if destination_path.suffix != EXCHANGE_SUFFIX:
        raise ValueError(f"exchange artifacts must use the {EXCHANGE_SUFFIX} suffix")
    if trajectory.metadata.get("fixture_version") != "evogrid-v0.2":
        raise ValueError(
            "EvoGrid exchange export requires fixture_version evogrid-v0.2"
        )
    if trajectory.states.ndim != 3 or not np.issubdtype(
        trajectory.states.dtype, np.integer
    ):
        raise ValueError("EvoGrid states must be integer [time, y, x] arrays")
    if int(trajectory.states.min()) < 0 or int(trajectory.states.max()) >= 16:
        raise ValueError("EvoGrid genomes must be between 0 and 15")
    states = np.moveaxis(np.eye(16, dtype=np.float32)[trajectory.states], -1, 1).copy(
        order="C"
    )
    world_config = EvoGridWorldConfig(**dict(trajectory.metadata["world_config"]))
    environment = np.empty(
        (len(states), 1, states.shape[2], states.shape[3]), dtype=np.float32
    )
    for step in range(len(states)):
        target = (
            world_config.pre_shift_target
            if step < world_config.shift_step
            else world_config.post_shift_target
        )
        environment[step, 0] = evogrid_resource_field(target).astype(np.float32)
    configuration = {
        "schema_version": "amst-evogrid-exchange-configuration-v0.1",
        "world_config": json_compatible(trajectory.metadata["world_config"]),
        "sample_steps": list(trajectory.sample_steps),
    }
    event_records = {
        "schema_version": "alife-trajectory-exchange-events-v0.1",
        "events": _structured_events(trajectory.events),
    }
    payloads = {
        "configuration.json": _canonical_json(configuration),
        "states.npy": _npy_bytes(states),
        "environment.npy": _npy_bytes(environment),
        "events.json": _canonical_json(event_records),
    }
    claims = {key: trajectory.labels.get(key, "unknown") for key in sorted(_CLAIM_KEYS)}
    revision = source_revision()
    source_commitment = canonical_json_sha256(
        {
            "state_sha256": trajectory.state_sha256,
            "event_sha256": trajectory.event_sha256,
            "configuration": configuration,
        }
    )
    manifest = {
        "artifact_schema": EXCHANGE_SCHEMA,
        "run_id": trajectory.run_id,
        "condition_id": trajectory.condition_id,
        "seed": trajectory.seed,
        "boundary": "periodic",
        "time": {
            "unit": "simulation_step",
            "steps": list(range(len(states))),
            "time_step": 1.0,
        },
        "state": {
            "member": "states.npy",
            "sha256": _sha256(payloads["states.npy"]),
            "shape": list(states.shape),
            "dtype": "float32",
            "layout": "time_channel_y_x",
            "channels": [
                {
                    "channel_id": f"genome_{index}",
                    "role": "categorical_occupancy",
                    "value_domain": "finite_nonnegative_density",
                    "meaning": f"Occupancy indicator for EvoGrid genome {index}",
                }
                for index in range(16)
            ],
        },
        "environment": {
            "member": "environment.npy",
            "sha256": _sha256(payloads["environment.npy"]),
            "shape": list(environment.shape),
            "dtype": "float32",
            "layout": "time_channel_y_x",
            "channels": [
                {
                    "channel_id": "resource_target",
                    "role": "resource_target_field",
                    "value_domain": "finite_nonnegative_density",
                    "meaning": "EvoGrid spatial resource-target genome field",
                }
            ],
        },
        "events": {
            "member": "events.json",
            "sha256": _sha256(payloads["events.json"]),
            "schema_version": event_records["schema_version"],
            "count": len(event_records["events"]),
        },
        "configuration_sha256": _sha256(payloads["configuration.json"]),
        "claims": claims,
        "source": {
            "project_id": "amst",
            "source_schema": "trajectory-manifest-v0.1-in-memory",
            "source_artifact_sha256": source_commitment,
            "source_revision": revision["commit"],
            "source_dirty": revision["dirty"],
            "engine": "evogrid",
            "backend": "numpy_cpu",
        },
        "proof_boundary": (
            "scientific state interchange and generic state-change measurement only; "
            "EvoGrid causal labels remain source declarations"
        ),
    }
    payloads["manifest.json"] = _canonical_json(manifest)
    _write_container(destination_path, payloads)
    return destination_path


def _validate_array(
    array: np.ndarray,
    declaration: Mapping[str, Any],
    label: str,
    *,
    allow_zero_channels: bool,
) -> None:
    expected_keys = {"member", "sha256", "shape", "dtype", "layout", "channels"}
    if set(declaration) != expected_keys:
        raise ValueError(f"{label} declaration has unexpected or missing keys")
    if array.ndim != 4 or array.dtype != np.float32:
        raise ValueError(f"{label} must be float32 [time, channel, y, x]")
    if list(array.shape) != declaration["shape"]:
        raise ValueError(f"{label} shape does not match the manifest")
    if declaration["dtype"] != "float32" or declaration["layout"] != "time_channel_y_x":
        raise ValueError(f"{label} dtype or layout is unsupported")
    if array.shape[0] < 1 or min(array.shape[2:]) < 1:
        raise ValueError(f"{label} time and spatial dimensions must be positive")
    if (not allow_zero_channels and array.shape[1] < 1) or array.shape[1] < 0:
        raise ValueError(f"{label} channel count is invalid")
    channels = declaration["channels"]
    if not isinstance(channels, list) or len(channels) != array.shape[1]:
        raise ValueError(f"{label} channel declarations do not match the array")
    expected_channel_keys = {"channel_id", "role", "value_domain", "meaning"}
    if any(set(channel) != expected_channel_keys for channel in channels):
        raise ValueError(f"{label} channel declaration keys are invalid")
    if len({channel["channel_id"] for channel in channels}) != len(channels):
        raise ValueError(f"{label} channel IDs must be unique")
    if any(
        channel["value_domain"] != "finite_nonnegative_density" for channel in channels
    ):
        raise ValueError(f"{label} channel value domain is unsupported")
    if not np.isfinite(array).all() or np.any(array < 0):
        raise ValueError(f"{label} values must be finite and non-negative")


def _structured_events(events: np.ndarray | None) -> list[dict[str, Any]]:
    if events is None:
        return []
    names = events.dtype.names
    if names is None:
        raise ValueError("EvoGrid events must be a structured array")
    records = []
    for sequence, event in enumerate(events):
        values = {
            name: json_compatible(event[name]) for name in names if name != "time"
        }
        records.append(
            {
                "sequence": sequence,
                "step": int(event["time"]),
                "event_type": "evogrid_step_observation",
                "values": values,
            }
        )
    return records


def _json_object(payload: bytes, label: str) -> dict[str, Any]:
    try:
        value = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError(f"{label} must contain UTF-8 JSON") from error
    if not isinstance(value, dict):
        raise ValueError(f"{label} must be a JSON object")
    return value


def _npy_bytes(array: np.ndarray) -> bytes:
    buffer = io.BytesIO()
    np.save(buffer, array, allow_pickle=False)
    return buffer.getvalue()


def _canonical_json(values: Mapping[str, Any]) -> bytes:
    return (
        json.dumps(values, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
        + "\n"
    ).encode("utf-8")


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _is_sha256(value: Any) -> bool:
    return (
        isinstance(value, str)
        and len(value) == 64
        and all(character in "0123456789abcdef" for character in value)
    )


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _write_container(destination: Path, payloads: Mapping[str, bytes]) -> None:
    if frozenset(payloads) != _MEMBERS:
        raise ValueError("exchange artifact payload members do not match the contract")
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
            for name in sorted(payloads):
                info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
                info.compress_type = zipfile.ZIP_DEFLATED
                info.external_attr = 0o644 << 16
                archive.writestr(info, payloads[name])
        with temporary_path.open("rb") as handle:
            os.fsync(handle.fileno())
        os.link(temporary_path, destination)
    except FileExistsError as error:
        raise FileExistsError(
            f"refusing to overwrite exchange artifact: {destination}"
        ) from error
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
