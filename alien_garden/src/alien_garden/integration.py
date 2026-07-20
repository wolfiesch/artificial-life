"""Artifact-only export to the ALife trajectory exchange contract."""

from __future__ import annotations

import hashlib
import io
import json
import os
import tempfile
import zipfile
from pathlib import Path
from typing import Any, Mapping

import numpy as np

from .run_artifact import read_run_artifact
from .trajectory import artifact_sha256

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
_CLAIM_KEYS = frozenset({"R", "H", "M", "S", "A", "N", "E"})


def export_run_artifact(source: str | Path, destination: str | Path) -> Path:
    """Export one validated `.agrun` without depending on metric-project code."""

    source_path = Path(source)
    destination_path = Path(destination)
    if destination_path.suffix != EXCHANGE_SUFFIX:
        raise ValueError(f"exchange artifacts must use the {EXCHANGE_SUFFIX} suffix")
    run = read_run_artifact(source_path)
    states = np.ascontiguousarray(
        np.stack([state.fields for state in run.states]), dtype=np.float32
    )
    environment = np.ascontiguousarray(
        np.stack([state.field for state in run.resource_states])[:, None, :, :],
        dtype=np.float32,
    )
    configuration = {
        "schema_version": "alien-garden-exchange-configuration-v0.1",
        "experiment_spec": run.spec.to_dict(),
        "world": {
            "height": run.config.height,
            "width": run.config.width,
            "channels": run.config.channels,
            "time_step": run.config.time_step,
            "kernel_radius": run.config.kernel_radius,
            "seed": run.config.seed,
        },
        "source_case_sha256": run.spec.case_sha256,
        "metric_declaration_sha256": run.metric_declaration.sha256,
    }
    event_records = {
        "schema_version": "alife-trajectory-exchange-events-v0.1",
        "events": [
            {
                "sequence": event.sequence,
                "step": event.step,
                "event_type": event.kind.value,
                "values": {
                    "resource": event.resource,
                    "amount": event.amount,
                    "balance_before": event.balance_before,
                    "balance_after": event.balance_after,
                },
            }
            for event in run.events
        ],
    }
    payloads = {
        "configuration.json": _canonical_json(configuration),
        "states.npy": _npy_bytes(states),
        "environment.npy": _npy_bytes(environment),
        "events.json": _canonical_json(event_records),
    }
    resource_name = run.spec.ecology.resource
    claims = {key: "unknown" for key in sorted(_CLAIM_KEYS)}
    manifest = {
        "artifact_schema": EXCHANGE_SCHEMA,
        "run_id": run.spec.run_id,
        "condition_id": run.spec.condition,
        "seed": run.spec.seed,
        "boundary": "periodic",
        "time": {
            "unit": "simulation_step",
            "steps": list(run.spec.checkpoints),
            "time_step": run.config.time_step,
        },
        "state": {
            "member": "states.npy",
            "sha256": _sha256(payloads["states.npy"]),
            "shape": list(states.shape),
            "dtype": "float32",
            "layout": "time_channel_y_x",
            "channels": [
                {
                    "channel_id": f"matter_{index}",
                    "role": "matter_density",
                    "value_domain": "finite_nonnegative_density",
                    "meaning": f"Flow-Lenia matter density channel {index}",
                }
                for index in range(states.shape[1])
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
                    "channel_id": resource_name,
                    "role": "resource_density",
                    "value_domain": "finite_nonnegative_density",
                    "meaning": f"Declared {resource_name} resource density",
                }
            ],
        },
        "events": {
            "member": "events.json",
            "sha256": _sha256(payloads["events.json"]),
            "schema_version": event_records["schema_version"],
            "count": len(run.events),
        },
        "configuration_sha256": _sha256(payloads["configuration.json"]),
        "claims": claims,
        "source": {
            "project_id": "alien_garden",
            "source_schema": run.manifest["schema_version"],
            "source_artifact_sha256": artifact_sha256(source_path),
            "source_revision": run.provenance.source_revision,
            "source_dirty": run.provenance.source_dirty,
            "engine": run.provenance.engine,
            "backend": run.provenance.backend,
        },
        "proof_boundary": (
            "scientific state interchange and generic state-change measurement only; "
            "no organism, reproduction, heredity, adaptation, evolution, or "
            "open-endedness claim"
        ),
    }
    payloads["manifest.json"] = _canonical_json(manifest)
    _write_container(destination_path, payloads)
    return destination_path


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
