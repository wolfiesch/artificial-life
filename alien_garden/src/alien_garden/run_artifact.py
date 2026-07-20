"""Strict, versioned experiment artifacts for replay and scientific inspection."""

from __future__ import annotations

import hashlib
import io
import json
import os
import tempfile
import zipfile
from dataclasses import dataclass, replace
from pathlib import Path
from types import MappingProxyType
from typing import Any, Mapping

import numpy as np

from .accounting import ResourceAccounting, ScientificEvent
from .contracts import WorldState
from .ecology import (
    MetricDeclaration,
    MetricResults,
    ResourceEquation,
    ResourceFieldState,
    compute_metrics,
    scientific_state_sha256,
    validate_equations,
)
from .evidence import EvidenceLevel, EvidenceRecord
from .experiments import ExperimentSpec
from .flow_lenia import FlowLeniaConfig
from .provenance import RunProvenance

RUN_ARTIFACT_SCHEMA = "alien-garden-run-artifact-v0.2"
_EVENTS_SCHEMA = "alien-garden-event-stream-v0.1"
_EQUATIONS_SCHEMA_V1 = "alien-garden-resource-equations-v0.1"
_EQUATIONS_SCHEMA = "alien-garden-resource-equations-v0.2"
_EXPECTED_MEMBERS = frozenset(
    {
        "manifest.json",
        "spec.json",
        "provenance.json",
        "case.json",
        "fields.npy",
        "resource_fields.npy",
        "events.json",
        "accounting.json",
        "equations.json",
        "metric_declaration.json",
        "metrics.json",
        "evidence.json",
    }
)
_COMPONENT_MEMBERS = _EXPECTED_MEMBERS - {"manifest.json"}


@dataclass(frozen=True, slots=True)
class RunArtifact:
    """One fully validated immutable experiment run and its scientific ecology."""

    manifest: Mapping[str, Any]
    spec: ExperimentSpec
    provenance: RunProvenance
    case_document: bytes
    config: FlowLeniaConfig
    states: tuple[WorldState, ...]
    resource_states: tuple[ResourceFieldState, ...]
    equations: tuple[ResourceEquation, ...]
    metric_declaration: MetricDeclaration
    metrics: MetricResults
    events: tuple[ScientificEvent, ...]
    accounting: ResourceAccounting
    evidence: EvidenceRecord


def create_run_artifact(
    *,
    spec: ExperimentSpec,
    provenance: RunProvenance,
    case_document: bytes,
    config: FlowLeniaConfig,
    states: tuple[WorldState, ...],
    resource_states: tuple[ResourceFieldState, ...],
    equations: tuple[ResourceEquation, ...],
    metric_declaration: MetricDeclaration,
    metrics: MetricResults,
    events: tuple[ScientificEvent, ...],
    accounting: ResourceAccounting,
    evidence: EvidenceRecord | None = None,
) -> RunArtifact:
    """Validate all persisted evidence before an artifact can be serialized."""

    if provenance.run_id != spec.run_id:
        raise ValueError("provenance run_id must match the experiment specification")
    if hashlib.sha256(case_document).hexdigest() != spec.case_sha256:
        raise ValueError("case document hash must match the experiment specification")
    if config.seed != spec.named_rng.seed_for("initialization"):
        raise ValueError("world seed must match the named initialization RNG stream")
    if not states or tuple(state.step for state in states) != spec.checkpoints:
        raise ValueError("artifact states must match the declared checkpoints")
    if tuple(resource.step for resource in resource_states) != spec.checkpoints:
        raise ValueError("resource states must match the declared checkpoints")
    expected_shape = (config.channels, config.height, config.width)
    if any(state.fields.shape != expected_shape for state in states):
        raise ValueError(f"every matter state must have shape {expected_shape}")
    if any(
        resource.field.shape != (config.height, config.width)
        for resource in resource_states
    ):
        raise ValueError("every resource state must match the world dimensions")
    validate_equations(equations, spec.steps)
    for resource in resource_states:
        if (
            resource.step > 0
            and resource.state_sha256 != equations[resource.step - 1].next_state_sha256
        ):
            raise ValueError("resource checkpoint does not match its equation record")
    if ResourceAccounting.from_events(events).to_dict() != accounting.to_dict():
        raise ValueError("resource accounting does not match the event stream")
    if spec.ecology.resource in accounting.accounts and resource_states:
        if (
            abs(
                accounting.accounts[spec.ecology.resource].final
                - resource_states[-1].total
            )
            > 1e-3
        ):
            raise ValueError(
                "resource accounting final total does not match resource field"
            )
    if metrics.declaration_sha256 != metric_declaration.sha256:
        raise ValueError(
            "metric result declaration hash does not match the declaration"
        )
    if metrics.to_dict() != compute_metrics(metric_declaration, states).to_dict():
        raise ValueError("metric results do not match the stored scientific states")
    record = evidence or EvidenceRecord()
    manifest = _manifest(
        spec=spec,
        provenance=provenance,
        config=config,
        states=states,
        resource_states=resource_states,
        equations=equations,
        metric_declaration=metric_declaration,
        metrics=metrics,
        events=events,
        accounting=accounting,
        evidence=record,
        components={},
    )
    return RunArtifact(
        manifest=MappingProxyType(manifest),
        spec=spec,
        provenance=provenance,
        case_document=case_document,
        config=config,
        states=states,
        resource_states=resource_states,
        equations=equations,
        metric_declaration=metric_declaration,
        metrics=metrics,
        events=events,
        accounting=accounting,
        evidence=record,
    )


def write_run_artifact(path: str | Path, artifact: RunArtifact) -> Path:
    """Atomically create a strict .agrun container without replacing evidence."""

    destination = Path(path)
    if destination.suffix != ".agrun":
        raise ValueError("experiment artifacts must use the .agrun suffix")
    components = _component_payloads(artifact)
    manifest = _manifest(
        spec=artifact.spec,
        provenance=artifact.provenance,
        config=artifact.config,
        states=artifact.states,
        resource_states=artifact.resource_states,
        equations=artifact.equations,
        metric_declaration=artifact.metric_declaration,
        metrics=artifact.metrics,
        events=artifact.events,
        accounting=artifact.accounting,
        evidence=artifact.evidence,
        components={
            name: hashlib.sha256(payload).hexdigest()
            for name, payload in components.items()
        },
    )
    payloads = {"manifest.json": _canonical_json(manifest), **components}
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
                _write_member(archive, name, payloads[name])
        with temporary_path.open("rb") as handle:
            os.fsync(handle.fileno())
        os.link(temporary_path, destination)
    except FileExistsError as error:
        raise FileExistsError(
            f"refusing to overwrite experiment artifact: {destination}"
        ) from error
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
    return destination


def read_run_artifact(path: str | Path) -> RunArtifact:
    """Replay stored scientific state after strict member, hash, and formula checks."""

    source = Path(path)
    with zipfile.ZipFile(source, "r") as archive:
        names = archive.namelist()
        if (
            len(names) != len(_EXPECTED_MEMBERS)
            or frozenset(names) != _EXPECTED_MEMBERS
        ):
            raise ValueError(
                "experiment artifact contains unexpected or missing members"
            )
        payloads = {name: archive.read(name) for name in _EXPECTED_MEMBERS}
    manifest = _load_object(payloads["manifest.json"], "manifest")
    _validate_manifest(manifest)
    for name in _COMPONENT_MEMBERS:
        if hashlib.sha256(payloads[name]).hexdigest() != manifest["components"].get(
            name
        ):
            raise ValueError(f"{name} hash does not match the manifest")
    spec = ExperimentSpec.from_document(payloads["spec.json"])
    if manifest["run_id"] != spec.run_id:
        raise ValueError("manifest run_id does not match the experiment specification")
    provenance = RunProvenance.from_dict(
        _load_object(payloads["provenance.json"], "provenance")
    )
    if provenance.run_id != spec.run_id:
        raise ValueError(
            "provenance run_id does not match the experiment specification"
        )
    if hashlib.sha256(payloads["case.json"]).hexdigest() != spec.case_sha256:
        raise ValueError(
            "case document hash does not match the experiment specification"
        )
    world = manifest["world"]
    config = FlowLeniaConfig(
        height=int(world["height"]),
        width=int(world["width"]),
        channels=int(world["channels"]),
        time_step=float(world["time_step"]),
        kernel_radius=int(world["kernel_radius"]),
        seed=int(world["seed"]),
    )
    fields = np.load(io.BytesIO(payloads["fields.npy"]), allow_pickle=False)
    resource_fields = np.load(
        io.BytesIO(payloads["resource_fields.npy"]), allow_pickle=False
    )
    expected_shape = (
        len(spec.checkpoints),
        config.channels,
        config.height,
        config.width,
    )
    if fields.shape != expected_shape or fields.dtype != np.float32:
        raise ValueError("stored fields do not match the declared shape and dtype")
    if (
        resource_fields.shape != (len(spec.checkpoints), config.height, config.width)
        or resource_fields.dtype != np.float32
    ):
        raise ValueError(
            "stored resource fields do not match the declared shape and dtype"
        )
    states = tuple(
        WorldState(step=step, fields=fields[index])
        for index, step in enumerate(spec.checkpoints)
    )
    resource_states = tuple(
        ResourceFieldState(step=step, field=resource_fields[index])
        for index, step in enumerate(spec.checkpoints)
    )
    frames = manifest["frames"]
    if len(frames) != len(states):
        raise ValueError("manifest frames do not match stored states")
    for index, (frame, state, resource) in enumerate(
        zip(frames, states, resource_states, strict=True)
    ):
        expected_frame = {
            "array_index": index,
            "step": state.step,
            "state_sha256": state.state_sha256,
            "channel_mass": list(state.channel_mass),
            "resource_state_sha256": resource.state_sha256,
            "resource_total": resource.total,
            "scientific_state_sha256": scientific_state_sha256(state, resource),
        }
        if frame != expected_frame:
            raise ValueError(
                f"manifest frame does not match scientific state at step {state.step}"
            )
    equations_document = _load_object(payloads["equations.json"], "resource equations")
    if set(equations_document) != {"schema_version", "equations"} or equations_document[
        "schema_version"
    ] not in {_EQUATIONS_SCHEMA_V1, _EQUATIONS_SCHEMA}:
        raise ValueError("resource equations have unexpected keys or schema_version")
    equations = tuple(
        ResourceEquation.from_dict(item) for item in equations_document["equations"]
    )
    declaration = MetricDeclaration.from_dict(
        _load_object(payloads["metric_declaration.json"], "metric declaration")
    )
    metrics = MetricResults.from_dict(
        _load_object(payloads["metrics.json"], "metric results")
    )
    event_document = _load_object(payloads["events.json"], "event stream")
    if (
        set(event_document) != {"schema_version", "events"}
        or event_document["schema_version"] != _EVENTS_SCHEMA
    ):
        raise ValueError("event stream has unexpected or missing keys")
    events = tuple(ScientificEvent.from_dict(item) for item in event_document["events"])
    accounting = ResourceAccounting.from_dict(
        _load_object(payloads["accounting.json"], "accounting")
    )
    evidence = EvidenceRecord.from_dict(
        _load_object(payloads["evidence.json"], "evidence")
    )
    artifact = create_run_artifact(
        spec=spec,
        provenance=provenance,
        case_document=payloads["case.json"],
        config=config,
        states=states,
        resource_states=resource_states,
        equations=equations,
        metric_declaration=declaration,
        metrics=metrics,
        events=events,
        accounting=accounting,
        evidence=evidence,
    )
    return replace(artifact, manifest=MappingProxyType(manifest))


def promote_run_artifact(
    source: str | Path,
    destination: str | Path,
    *,
    target: EvidenceLevel,
    evidence_refs: tuple[str, ...],
) -> Path:
    """Create a new immutable artifact with one explicit evidence promotion."""

    artifact = read_run_artifact(source)
    return write_run_artifact(
        destination,
        replace(
            artifact,
            evidence=artifact.evidence.promote(target, evidence_refs=evidence_refs),
        ),
    )


def _component_payloads(artifact: RunArtifact) -> dict[str, bytes]:
    fields_buffer = io.BytesIO()
    np.save(
        fields_buffer,
        np.stack([state.fields for state in artifact.states]).astype(
            np.float32, copy=False
        ),
        allow_pickle=False,
    )
    resource_buffer = io.BytesIO()
    np.save(
        resource_buffer,
        np.stack([state.field for state in artifact.resource_states]).astype(
            np.float32, copy=False
        ),
        allow_pickle=False,
    )
    return {
        "spec.json": artifact.spec.canonical_document,
        "provenance.json": _canonical_json(artifact.provenance.to_dict()),
        "case.json": artifact.case_document,
        "fields.npy": fields_buffer.getvalue(),
        "resource_fields.npy": resource_buffer.getvalue(),
        "equations.json": _canonical_json(
            {
                "schema_version": _EQUATIONS_SCHEMA,
                "equations": [equation.to_dict() for equation in artifact.equations],
            }
        ),
        "metric_declaration.json": artifact.metric_declaration.document,
        "metrics.json": _canonical_json(artifact.metrics.to_dict()),
        "events.json": _canonical_json(
            {
                "schema_version": _EVENTS_SCHEMA,
                "events": [event.to_dict() for event in artifact.events],
            }
        ),
        "accounting.json": _canonical_json(artifact.accounting.to_dict()),
        "evidence.json": _canonical_json(artifact.evidence.to_dict()),
    }


def _manifest(
    *,
    spec: ExperimentSpec,
    provenance: RunProvenance,
    config: FlowLeniaConfig,
    states: tuple[WorldState, ...],
    resource_states: tuple[ResourceFieldState, ...],
    equations: tuple[ResourceEquation, ...],
    metric_declaration: MetricDeclaration,
    metrics: MetricResults,
    events: tuple[ScientificEvent, ...],
    accounting: ResourceAccounting,
    evidence: EvidenceRecord,
    components: Mapping[str, str],
) -> dict[str, Any]:
    return {
        "schema_version": RUN_ARTIFACT_SCHEMA,
        "run_id": spec.run_id,
        "engine": provenance.engine,
        "backend": {
            "name": provenance.backend,
            "alien_garden_version": provenance.alien_garden_version,
            "numpy_version": provenance.numpy_version,
            "python_version": provenance.python_version,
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
                "resource_state_sha256": resource.state_sha256,
                "resource_total": resource.total,
                "scientific_state_sha256": scientific_state_sha256(state, resource),
            }
            for index, (state, resource) in enumerate(
                zip(states, resource_states, strict=True)
            )
        ],
        "equation_count": len(equations),
        "metric_declaration_sha256": metric_declaration.sha256,
        "metric_result_names": [
            "mass_persistence_ratio",
            "pattern_persistence",
            "pattern_collapse",
        ],
        "event_count": len(events),
        "resources": sorted(accounting.accounts),
        "evidence_level": evidence.level.value,
        "components": dict(sorted(components.items())),
    }


def _validate_manifest(values: Mapping[str, Any]) -> None:
    expected = {
        "schema_version",
        "run_id",
        "engine",
        "backend",
        "world",
        "frames",
        "equation_count",
        "metric_declaration_sha256",
        "metric_result_names",
        "event_count",
        "resources",
        "evidence_level",
        "components",
    }
    if set(values) != expected:
        raise ValueError("run manifest has unexpected or missing keys")
    if values["schema_version"] != RUN_ARTIFACT_SCHEMA:
        raise ValueError("unsupported run artifact schema_version")
    if set(values["components"]) != _COMPONENT_MEMBERS:
        raise ValueError("run manifest component set is invalid")


def _load_object(payload: bytes, label: str) -> dict[str, Any]:
    try:
        values = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError(f"{label} must contain UTF-8 JSON") from error
    if not isinstance(values, dict):
        raise ValueError(f"{label} must be a JSON object")
    return values


def _canonical_json(values: Mapping[str, Any]) -> bytes:
    return (json.dumps(values, sort_keys=True, separators=(",", ":")) + "\n").encode(
        "utf-8"
    )


def _write_member(archive: zipfile.ZipFile, name: str, payload: bytes) -> None:
    info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
    info.compress_type = zipfile.ZIP_DEFLATED
    info.external_attr = 0o644 << 16
    archive.writestr(info, payload)
