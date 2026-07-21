"""Immutable evidence for functional packet copying across persistent splits."""

from __future__ import annotations

import hashlib
import io
import json
import math
import os
import tempfile
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

import numpy as np

from ._version import __version__
from .contracts import WorldState
from .flow_lenia import ReferenceFlowLenia, seeded_patch_state
from .heredity import (
    HeritableParameterSpec,
    LocalizedParameterState,
    MutationRecord,
    advance_behavioral_state,
    component_packet,
    initialize_parameter_state,
    mutate_component_packet,
)
from .identity import (
    IdentityTrackingSpec,
    IdentityTransition,
    PersistentComponentIdentity,
    root_identities,
    track_identity_transition,
)
from .lineage import LineageObservationSpec, segment_components
from .reference_case import parse_reference_case

FUNCTIONAL_HERITAGE_SCHEMA = "alien-garden-functional-heritage-v0.1"
FUNCTIONAL_HERITAGE_SPEC_SCHEMA = "alien-garden-functional-heritage-spec-v0.1"
FUNCTIONAL_HERITAGE_SUFFIX = ".agfunctional"
PROOF_BOUNDARY = (
    "mechanically testable localized behavioral-packet copying and bounded mutation "
    "across persistent controlled lineages; not organism identity, natural "
    "reproduction, fitness, adaptation, evolution, or open-endedness evidence"
)
_MEMBERS = frozenset(
    {
        "manifest.json",
        "evidence.json",
        "functional_spec.json",
        "parameter_spec.json",
        "identity_spec.json",
        "lineage_spec.json",
        "behavior_case.json",
        "matter.npy",
        "pre_mutation_parameters.npy",
        "post_mutation_parameters.npy",
    }
)


def _canonical_json(values: object) -> bytes:
    return (
        json.dumps(values, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
        + "\n"
    ).encode("utf-8")


@dataclass(frozen=True, slots=True)
class FunctionalHeritageSpec:
    """Frozen success thresholds for a controlled functional-heredity lane."""

    copy_tolerance: float = 1e-5
    minimum_generation_depth: int = 3
    minimum_child_persistence_transitions: int = 1
    behavior_parameter_name: str = "mobility"
    behavior_control_packet: tuple[float, ...] = (0.0, 0.0)
    behavior_treatment_packet: tuple[float, ...] = (1.0, 0.0)
    minimum_behavior_l1_difference: float = 1e-6

    def __post_init__(self) -> None:
        if (
            not math.isfinite(self.copy_tolerance)
            or not 0 <= self.copy_tolerance <= 1e-3
        ):
            raise ValueError("copy tolerance must be in [0, 1e-3]")
        if not 1 <= self.minimum_generation_depth <= 32:
            raise ValueError("minimum generation depth must be in [1, 32]")
        if self.minimum_child_persistence_transitions != 1:
            raise ValueError("v0.1 requires exactly one later persistence transition")
        object.__setattr__(
            self, "behavior_control_packet", tuple(self.behavior_control_packet)
        )
        object.__setattr__(
            self, "behavior_treatment_packet", tuple(self.behavior_treatment_packet)
        )
        if not self.behavior_parameter_name.isidentifier():
            raise ValueError("behavior parameter name must be an identifier")
        if (
            not self.behavior_control_packet
            or len(self.behavior_control_packet) != len(self.behavior_treatment_packet)
            or not all(
                math.isfinite(value)
                for value in self.behavior_control_packet
                + self.behavior_treatment_packet
            )
        ):
            raise ValueError("behavior packets must be equal-length finite vectors")
        if (
            not math.isfinite(self.minimum_behavior_l1_difference)
            or not 0 < self.minimum_behavior_l1_difference <= 1.0
        ):
            raise ValueError("minimum behavior difference must be in (0, 1]")

    @property
    def document(self) -> bytes:
        return _canonical_json(self.to_dict())

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.document).hexdigest()

    def to_dict(self) -> dict[str, object]:
        return {
            "schema_version": FUNCTIONAL_HERITAGE_SPEC_SCHEMA,
            "copy_tolerance": self.copy_tolerance,
            "minimum_generation_depth": self.minimum_generation_depth,
            "minimum_child_persistence_transitions": self.minimum_child_persistence_transitions,
            "behavior_parameter_name": self.behavior_parameter_name,
            "behavior_control_packet": list(self.behavior_control_packet),
            "behavior_treatment_packet": list(self.behavior_treatment_packet),
            "minimum_behavior_l1_difference": self.minimum_behavior_l1_difference,
        }

    @classmethod
    def from_dict(cls, values: Mapping[str, Any]) -> FunctionalHeritageSpec:
        if (
            set(values)
            != {
                "schema_version",
                "copy_tolerance",
                "minimum_generation_depth",
                "minimum_child_persistence_transitions",
                "behavior_parameter_name",
                "behavior_control_packet",
                "behavior_treatment_packet",
                "minimum_behavior_l1_difference",
            }
            or values["schema_version"] != FUNCTIONAL_HERITAGE_SPEC_SCHEMA
        ):
            raise ValueError("functional heritage specification is unsupported")
        result = cls(
            copy_tolerance=float(values["copy_tolerance"]),
            minimum_generation_depth=int(values["minimum_generation_depth"]),
            minimum_child_persistence_transitions=int(
                values["minimum_child_persistence_transitions"]
            ),
            behavior_parameter_name=str(values["behavior_parameter_name"]),
            behavior_control_packet=tuple(
                float(item) for item in values["behavior_control_packet"]
            ),
            behavior_treatment_packet=tuple(
                float(item) for item in values["behavior_treatment_packet"]
            ),
            minimum_behavior_l1_difference=float(
                values["minimum_behavior_l1_difference"]
            ),
        )
        if result.to_dict() != dict(values):
            raise ValueError("functional heritage specification is not canonical")
        return result


def load_functional_heritage_spec(path: str | Path) -> FunctionalHeritageSpec:
    """Load one strict functional-heredity gate declaration."""

    try:
        values = json.loads(Path(path).read_bytes())
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError(
            "functional heritage specification must contain UTF-8 JSON"
        ) from error
    if not isinstance(values, dict):
        raise ValueError("functional heritage specification must be a JSON object")
    return FunctionalHeritageSpec.from_dict(values)


@dataclass(frozen=True, slots=True)
class FunctionalInheritanceEvent:
    """Direct packet evidence for one persistent parent splitting into children."""

    parent_step: int
    child_step: int
    parent_component_id: str
    parent_persistent_id: str
    child_component_ids: tuple[str, ...]
    child_persistent_ids: tuple[str, ...]
    parent_packet: tuple[float, ...]
    child_packets_before_mutation: tuple[tuple[float, ...], ...]
    child_packets_after_mutation: tuple[tuple[float, ...], ...]
    maximum_copy_error: float
    mutation_record_count: int
    all_children_persist: bool

    def to_dict(self) -> dict[str, object]:
        return {
            "parent_step": self.parent_step,
            "child_step": self.child_step,
            "parent_component_id": self.parent_component_id,
            "parent_persistent_id": self.parent_persistent_id,
            "child_component_ids": list(self.child_component_ids),
            "child_persistent_ids": list(self.child_persistent_ids),
            "parent_packet": list(self.parent_packet),
            "child_packets_before_mutation": [
                list(item) for item in self.child_packets_before_mutation
            ],
            "child_packets_after_mutation": [
                list(item) for item in self.child_packets_after_mutation
            ],
            "maximum_copy_error": self.maximum_copy_error,
            "mutation_record_count": self.mutation_record_count,
            "all_children_persist": self.all_children_persist,
        }


@dataclass(frozen=True, slots=True)
class FunctionalHeritageArtifact:
    """Inputs and independently derived evidence for one controlled pedigree."""

    run_id: str
    functional_specification: FunctionalHeritageSpec
    parameter_specification: HeritableParameterSpec
    identity_specification: IdentityTrackingSpec
    lineage_specification: LineageObservationSpec
    behavior_case_document: bytes
    matter_states: tuple[WorldState, ...]
    pre_mutation_parameters: tuple[LocalizedParameterState, ...]
    post_mutation_parameters: tuple[LocalizedParameterState, ...]
    mutation_records: tuple[MutationRecord, ...]
    evidence: Mapping[str, Any]

    def __post_init__(self) -> None:
        object.__setattr__(
            self, "behavior_case_document", bytes(self.behavior_case_document)
        )
        object.__setattr__(self, "matter_states", tuple(self.matter_states))
        object.__setattr__(
            self, "pre_mutation_parameters", tuple(self.pre_mutation_parameters)
        )
        object.__setattr__(
            self, "post_mutation_parameters", tuple(self.post_mutation_parameters)
        )
        object.__setattr__(self, "mutation_records", tuple(self.mutation_records))
        if len(self.run_id) != 64:
            raise ValueError("functional heritage run_id must be a SHA-256 value")
        derived = _derive_evidence(
            self.run_id,
            self.functional_specification,
            self.parameter_specification,
            self.identity_specification,
            self.lineage_specification,
            self.behavior_case_document,
            self.matter_states,
            self.pre_mutation_parameters,
            self.post_mutation_parameters,
            self.mutation_records,
        )
        if dict(self.evidence) != derived:
            raise ValueError("functional heritage evidence does not match its states")

    @property
    def passed(self) -> bool:
        return bool(
            self.evidence["summary"]["controlled_functional_inheritance_supported"]
        )


def build_functional_heritage_artifact(
    *,
    run_id: str,
    functional_specification: FunctionalHeritageSpec,
    parameter_specification: HeritableParameterSpec,
    identity_specification: IdentityTrackingSpec,
    lineage_specification: LineageObservationSpec,
    behavior_case_document: bytes,
    matter_states: tuple[WorldState, ...],
    pre_mutation_parameters: tuple[LocalizedParameterState, ...],
    post_mutation_parameters: tuple[LocalizedParameterState, ...],
    mutation_records: tuple[MutationRecord, ...],
) -> FunctionalHeritageArtifact:
    """Derive all gates from exact matter, packet, identity, and mutation evidence."""

    evidence = _derive_evidence(
        run_id,
        functional_specification,
        parameter_specification,
        identity_specification,
        lineage_specification,
        behavior_case_document,
        matter_states,
        pre_mutation_parameters,
        post_mutation_parameters,
        mutation_records,
    )
    return FunctionalHeritageArtifact(
        run_id=run_id,
        functional_specification=functional_specification,
        parameter_specification=parameter_specification,
        identity_specification=identity_specification,
        lineage_specification=lineage_specification,
        behavior_case_document=behavior_case_document,
        matter_states=matter_states,
        pre_mutation_parameters=pre_mutation_parameters,
        post_mutation_parameters=post_mutation_parameters,
        mutation_records=mutation_records,
        evidence=evidence,
    )


def _derive_evidence(
    run_id: str,
    functional_specification: FunctionalHeritageSpec,
    parameter_specification: HeritableParameterSpec,
    identity_specification: IdentityTrackingSpec,
    lineage_specification: LineageObservationSpec,
    behavior_case_document: bytes,
    matter_states: tuple[WorldState, ...],
    pre_parameters: tuple[LocalizedParameterState, ...],
    post_parameters: tuple[LocalizedParameterState, ...],
    mutation_records: tuple[MutationRecord, ...],
) -> dict[str, Any]:
    if len(run_id) != 64 or len(matter_states) < 2:
        raise ValueError("functional heritage requires a valid run and checkpoints")
    steps = tuple(item.step for item in matter_states)
    if steps != tuple(sorted(set(steps))) or not (
        len(matter_states) == len(pre_parameters) == len(post_parameters)
    ):
        raise ValueError("functional heritage checkpoints must align and be ordered")
    if len({item.fields.shape for item in matter_states}) != 1:
        raise ValueError("functional heritage matter shapes must match")
    for matter, before, after in zip(
        matter_states, pre_parameters, post_parameters, strict=True
    ):
        before.values(matter, parameter_specification)
        after.values(matter, parameter_specification)

    if len(functional_specification.behavior_control_packet) != len(
        parameter_specification.parameters
    ):
        raise ValueError("behavior packets do not match the parameter specification")
    try:
        behavior_parameter_index = parameter_specification.names.index(
            functional_specification.behavior_parameter_name
        )
    except ValueError as error:
        raise ValueError("behavior parameter is not declared") from error
    differing_parameters = tuple(
        index
        for index, (control, treatment) in enumerate(
            zip(
                functional_specification.behavior_control_packet,
                functional_specification.behavior_treatment_packet,
                strict=True,
            )
        )
        if control != treatment
    )
    if differing_parameters != (behavior_parameter_index,):
        raise ValueError("behavior probe must change only its declared parameter")
    behavior_case = parse_reference_case(behavior_case_document)
    behavior_engine = ReferenceFlowLenia(behavior_case.config, behavior_case.rule)
    behavior_initial = seeded_patch_state(
        behavior_case.config,
        patch_size=behavior_case.patch_size,
        amplitude=behavior_case.initial_amplitude,
    )
    behavior_control = initialize_parameter_state(
        behavior_initial,
        functional_specification.behavior_control_packet,
        parameter_specification,
    )
    behavior_treatment = initialize_parameter_state(
        behavior_initial,
        functional_specification.behavior_treatment_packet,
        parameter_specification,
    )
    behavior_control_next, _ = advance_behavioral_state(
        behavior_engine,
        behavior_initial,
        behavior_control,
        parameter_specification,
        mobility_parameter_name=functional_specification.behavior_parameter_name,
    )
    behavior_treatment_next, _ = advance_behavioral_state(
        behavior_engine,
        behavior_initial,
        behavior_treatment,
        parameter_specification,
        mobility_parameter_name=functional_specification.behavior_parameter_name,
    )
    behavior_l1_difference = float(
        np.abs(
            behavior_control_next.fields.astype(np.float64)
            - behavior_treatment_next.fields.astype(np.float64)
        ).sum()
    )

    components = {
        matter.step: segment_components(matter, run_id, lineage_specification)
        for matter in matter_states
    }
    if any(not components[step] for step in steps):
        raise ValueError("every functional checkpoint needs a qualified component")
    matter_by_step = dict(zip(steps, matter_states, strict=True))
    component_by_id = {
        step: {item.observation.component_id: item for item in items}
        for step, items in components.items()
    }
    roots = root_identities(components[steps[0]])
    transitions: list[IdentityTransition] = []
    identities_by_step: dict[int, tuple[PersistentComponentIdentity, ...]] = {
        steps[0]: roots
    }
    previous_identities = roots
    for parent_step, child_step in zip(steps[:-1], steps[1:], strict=True):
        transition = track_identity_transition(
            components[parent_step],
            components[child_step],
            previous_identities,
            identity_specification,
        )
        transitions.append(transition)
        identities_by_step[child_step] = transition.child_identities
        previous_identities = transition.child_identities

    records_by_step: dict[int, list[MutationRecord]] = {step: [] for step in steps}
    for record in mutation_records:
        if record.step not in records_by_step:
            raise ValueError("mutation record step is not a checkpoint")
        records_by_step[record.step].append(record)
    mutation_chain_passed = True
    for step, before, after in zip(steps, pre_parameters, post_parameters, strict=True):
        current = before
        for record in records_by_step[step]:
            component = component_by_id[step].get(record.component_id)
            if component is None:
                mutation_chain_passed = False
                continue
            try:
                replayed, replayed_record = mutate_component_packet(
                    current,
                    matter_by_step[step],
                    component.mask,
                    record.component_id,
                    record.requested_delta,
                    parameter_specification,
                )
            except ValueError:
                mutation_chain_passed = False
                continue
            mutation_chain_passed &= replayed_record == record
            current = replayed
        mutation_chain_passed &= current.state_sha256 == after.state_sha256

    post_by_step = dict(zip(steps, post_parameters, strict=True))
    pre_by_step = dict(zip(steps, pre_parameters, strict=True))
    transition_by_parent_step = {item.parent_step: item for item in transitions}
    identity_by_component = {
        step: {item.component_id: item for item in identities}
        for step, identities in identities_by_step.items()
    }
    events: list[FunctionalInheritanceEvent] = []
    mutation_targets: set[str] = set()
    for transition in transitions:
        split_parents = sorted(
            {
                edge.parent_component_id
                for edge in transition.edges
                if edge.relation == "split"
            }
        )
        for parent_component_id in split_parents:
            child_ids = tuple(
                sorted(
                    edge.child_component_id
                    for edge in transition.edges
                    if edge.relation == "split"
                    and edge.parent_component_id == parent_component_id
                )
            )
            parent_identity = identity_by_component[transition.parent_step][
                parent_component_id
            ]
            children = tuple(
                component_by_id[transition.child_step][identifier]
                for identifier in child_ids
            )
            parent_packet = component_packet(
                post_by_step[transition.parent_step],
                matter_by_step[transition.parent_step],
                component_by_id[transition.parent_step][parent_component_id].mask,
                parameter_specification,
            )
            before_packets = tuple(
                component_packet(
                    pre_by_step[transition.child_step],
                    matter_by_step[transition.child_step],
                    child.mask,
                    parameter_specification,
                )
                for child in children
            )
            after_packets = tuple(
                component_packet(
                    post_by_step[transition.child_step],
                    matter_by_step[transition.child_step],
                    child.mask,
                    parameter_specification,
                )
                for child in children
            )
            copy_error = max(
                abs(child_value - parent_value)
                for packet in before_packets
                for child_value, parent_value in zip(packet, parent_packet, strict=True)
            )
            child_persistent_ids = tuple(
                identity_by_component[transition.child_step][identifier].persistent_id
                for identifier in child_ids
            )
            next_transition = transition_by_parent_step.get(transition.child_step)
            persistent_children = {
                edge.parent_component_id
                for edge in (() if next_transition is None else next_transition.edges)
                if edge.relation in {"continuation", "split"}
            }
            child_records = [
                record
                for record in records_by_step[transition.child_step]
                if record.component_id in child_ids
            ]
            mutation_targets.update(record.component_id for record in child_records)
            events.append(
                FunctionalInheritanceEvent(
                    parent_step=transition.parent_step,
                    child_step=transition.child_step,
                    parent_component_id=parent_component_id,
                    parent_persistent_id=parent_identity.persistent_id,
                    child_component_ids=child_ids,
                    child_persistent_ids=child_persistent_ids,
                    parent_packet=parent_packet,
                    child_packets_before_mutation=before_packets,
                    child_packets_after_mutation=after_packets,
                    maximum_copy_error=copy_error,
                    mutation_record_count=len(child_records),
                    all_children_persist=set(child_ids).issubset(persistent_children),
                )
            )

    depth: dict[str, int] = {item.persistent_id: 0 for item in roots}
    for transition in transitions:
        for item in transition.child_identities:
            parent_depth = max(
                (depth.get(parent, 0) for parent in item.parent_persistent_ids),
                default=0,
            )
            depth[item.persistent_id] = parent_depth + (item.relation == "split_child")
    maximum_depth = max(depth.values(), default=0)
    disallowed_relations = sum(
        edge.relation in {"merge", "complex"}
        for transition in transitions
        for edge in transition.edges
    )
    mutation_ids = {record.component_id for record in mutation_records}
    declared_split_children = {
        identifier for event in events for identifier in event.child_component_ids
    }
    mutation_bounds_and_masks_passed = all(
        record.component_id in component_by_id[record.step]
        and record.mask_sha256
        == component_by_id[record.step][record.component_id].observation.mask_sha256
        and len(record.requested_delta)
        == len(record.realized_delta)
        == len(parameter_specification.parameters)
        and all(
            abs(requested) <= maximum + functional_specification.copy_tolerance
            and abs(realized) <= maximum + functional_specification.copy_tolerance
            for requested, realized, maximum in zip(
                record.requested_delta,
                record.realized_delta,
                parameter_specification.maximum_mutation_delta,
                strict=True,
            )
        )
        for record in mutation_records
    )
    gates = [
        {
            "gate_id": "declared_packet_changes_actual_flow_lenia_state",
            "passed": behavior_l1_difference
            >= functional_specification.minimum_behavior_l1_difference,
            "detail": (
                f"l1_difference={behavior_l1_difference} "
                f"required={functional_specification.minimum_behavior_l1_difference}"
            ),
        },
        {
            "gate_id": "at_least_one_qualified_split",
            "passed": bool(events),
            "detail": f"events={len(events)}",
        },
        {
            "gate_id": "all_child_packets_copy_parent_before_mutation",
            "passed": bool(events)
            and all(
                item.maximum_copy_error <= functional_specification.copy_tolerance
                for item in events
            ),
            "detail": f"tolerance={functional_specification.copy_tolerance}",
        },
        {
            "gate_id": "all_mutation_records_form_complete_hash_chains",
            "passed": mutation_chain_passed,
            "detail": f"records={len(mutation_records)}",
        },
        {
            "gate_id": "every_split_child_receives_one_bounded_local_mutation",
            "passed": bool(events)
            and mutation_ids == mutation_targets == declared_split_children
            and len(mutation_records) == len(declared_split_children),
            "detail": (
                f"records={len(mutation_records)} "
                f"split_children={len(declared_split_children)}"
            ),
        },
        {
            "gate_id": "all_mutations_are_bounded_and_mask_bound",
            "passed": mutation_bounds_and_masks_passed,
            "detail": "requested and realized deltas plus component masks checked",
        },
        {
            "gate_id": "every_split_child_persists_independently",
            "passed": bool(events)
            and all(item.all_children_persist for item in events),
            "detail": "one later continuation or split required per child",
        },
        {
            "gate_id": "identity_graph_has_no_merge_or_complex_edges",
            "passed": disallowed_relations == 0,
            "detail": f"disallowed_edges={disallowed_relations}",
        },
        {
            "gate_id": "minimum_multigeneration_depth_reached",
            "passed": maximum_depth
            >= functional_specification.minimum_generation_depth,
            "detail": f"observed={maximum_depth} required={functional_specification.minimum_generation_depth}",
        },
    ]
    passed = all(item["passed"] for item in gates)
    return {
        "schema_version": FUNCTIONAL_HERITAGE_SCHEMA,
        "run_id": run_id,
        "functional_specification_sha256": functional_specification.sha256,
        "parameter_specification_sha256": parameter_specification.sha256,
        "identity_specification_sha256": identity_specification.sha256,
        "lineage_specification_sha256": lineage_specification.sha256,
        "behavior_probe": {
            "case_id": behavior_case.identifier,
            "case_document_sha256": hashlib.sha256(behavior_case_document).hexdigest(),
            "parameter_name": functional_specification.behavior_parameter_name,
            "control_packet": list(functional_specification.behavior_control_packet),
            "treatment_packet": list(
                functional_specification.behavior_treatment_packet
            ),
            "initial_matter_sha256": behavior_initial.state_sha256,
            "control_next_matter_sha256": behavior_control_next.state_sha256,
            "treatment_next_matter_sha256": behavior_treatment_next.state_sha256,
            "l1_difference": behavior_l1_difference,
        },
        "frames": [
            {
                "step": matter.step,
                "matter_sha256": matter.state_sha256,
                "pre_parameter_sha256": before.state_sha256,
                "post_parameter_sha256": after.state_sha256,
            }
            for matter, before, after in zip(
                matter_states, pre_parameters, post_parameters, strict=True
            )
        ],
        "root_identities": [item.to_dict() for item in roots],
        "identity_transitions": [item.to_dict() for item in transitions],
        "mutation_records": [item.to_dict() for item in mutation_records],
        "inheritance_events": [item.to_dict() for item in events],
        "gates": gates,
        "summary": {
            "checkpoint_count": len(steps),
            "split_event_count": len(events),
            "mutation_record_count": len(mutation_records),
            "maximum_generation_depth": maximum_depth,
            "passed_gate_count": sum(bool(item["passed"]) for item in gates),
            "failed_gate_count": sum(not bool(item["passed"]) for item in gates),
            "controlled_functional_inheritance_supported": passed,
            "natural_reproduction_or_heredity_supported": False,
        },
        "proof_boundary": PROOF_BOUNDARY,
    }


def write_functional_heritage_artifact(
    path: str | Path, artifact: FunctionalHeritageArtifact
) -> Path:
    """Write a deterministic, immutable, no-clobber evidence bundle."""

    destination = Path(path)
    if not destination.name.endswith(FUNCTIONAL_HERITAGE_SUFFIX):
        raise ValueError(f"functional artifacts must use {FUNCTIONAL_HERITAGE_SUFFIX}")
    arrays = {
        "matter.npy": _array_bytes(
            np.stack([item.fields for item in artifact.matter_states])
        ),
        "pre_mutation_parameters.npy": _array_bytes(
            np.stack([item.numerators for item in artifact.pre_mutation_parameters])
        ),
        "post_mutation_parameters.npy": _array_bytes(
            np.stack([item.numerators for item in artifact.post_mutation_parameters])
        ),
    }
    payloads = {
        "evidence.json": _canonical_json(artifact.evidence),
        "functional_spec.json": artifact.functional_specification.document,
        "parameter_spec.json": artifact.parameter_specification.document,
        "identity_spec.json": artifact.identity_specification.document,
        "lineage_spec.json": artifact.lineage_specification.document,
        "behavior_case.json": artifact.behavior_case_document,
        **arrays,
    }
    hashes = {
        name: hashlib.sha256(payload).hexdigest() for name, payload in payloads.items()
    }
    payloads["manifest.json"] = _canonical_json(
        {
            "schema_version": FUNCTIONAL_HERITAGE_SCHEMA,
            "run_id": artifact.run_id,
            "implementation": _implementation_manifest(),
            "members": hashes,
        }
    )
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
            f"refusing to overwrite functional artifact: {destination}"
        ) from error
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
    return destination


def read_functional_heritage_artifact(path: str | Path) -> FunctionalHeritageArtifact:
    """Read every array, recompute every relationship, and reject mismatches."""

    source = Path(path)
    if not source.name.endswith(FUNCTIONAL_HERITAGE_SUFFIX):
        raise ValueError(f"functional artifacts must use {FUNCTIONAL_HERITAGE_SUFFIX}")
    with zipfile.ZipFile(source, "r") as archive:
        if frozenset(archive.namelist()) != _MEMBERS or len(archive.namelist()) != len(
            _MEMBERS
        ):
            raise ValueError("functional heritage artifact members are invalid")
        payloads = {name: archive.read(name) for name in _MEMBERS}
    manifest = json.loads(payloads["manifest.json"])
    if (
        set(manifest) != {"schema_version", "run_id", "implementation", "members"}
        or manifest["schema_version"] != FUNCTIONAL_HERITAGE_SCHEMA
        or set(manifest["members"]) != _MEMBERS - {"manifest.json"}
        or not _valid_implementation_manifest(manifest["implementation"])
    ):
        raise ValueError("functional heritage manifest is malformed")
    for name in _MEMBERS - {"manifest.json"}:
        if hashlib.sha256(payloads[name]).hexdigest() != manifest["members"].get(name):
            raise ValueError(f"functional heritage {name} hash does not match")
    evidence = json.loads(payloads["evidence.json"])
    functional_spec = FunctionalHeritageSpec.from_dict(
        json.loads(payloads["functional_spec.json"])
    )
    parameter_spec = HeritableParameterSpec.from_dict(
        json.loads(payloads["parameter_spec.json"])
    )
    identity_spec = IdentityTrackingSpec.from_dict(
        json.loads(payloads["identity_spec.json"])
    )
    lineage_spec = LineageObservationSpec.from_dict(
        json.loads(payloads["lineage_spec.json"])
    )
    frames = evidence["frames"]
    matter_array = np.load(io.BytesIO(payloads["matter.npy"]), allow_pickle=False)
    pre_array = np.load(
        io.BytesIO(payloads["pre_mutation_parameters.npy"]), allow_pickle=False
    )
    post_array = np.load(
        io.BytesIO(payloads["post_mutation_parameters.npy"]), allow_pickle=False
    )
    if not (len(frames) == len(matter_array) == len(pre_array) == len(post_array)):
        raise ValueError("functional heritage arrays do not match frame declarations")
    matter_states = tuple(
        WorldState(step=int(frame["step"]), fields=matter_array[index])
        for index, frame in enumerate(frames)
    )
    pre_states = tuple(
        LocalizedParameterState(
            step=matter.step,
            matter_sha256=matter.state_sha256,
            numerators=pre_array[index],
            specification_sha256=parameter_spec.sha256,
        )
        for index, matter in enumerate(matter_states)
    )
    post_states = tuple(
        LocalizedParameterState(
            step=matter.step,
            matter_sha256=matter.state_sha256,
            numerators=post_array[index],
            specification_sha256=parameter_spec.sha256,
        )
        for index, matter in enumerate(matter_states)
    )
    return FunctionalHeritageArtifact(
        run_id=str(manifest["run_id"]),
        functional_specification=functional_spec,
        parameter_specification=parameter_spec,
        identity_specification=identity_spec,
        lineage_specification=lineage_spec,
        behavior_case_document=payloads["behavior_case.json"],
        matter_states=matter_states,
        pre_mutation_parameters=pre_states,
        post_mutation_parameters=post_states,
        mutation_records=tuple(
            MutationRecord.from_dict(item) for item in evidence["mutation_records"]
        ),
        evidence=evidence,
    )


def _array_bytes(values: np.ndarray) -> bytes:
    buffer = io.BytesIO()
    np.save(buffer, np.ascontiguousarray(values, dtype=np.float32), allow_pickle=False)
    return buffer.getvalue()


def _implementation_manifest() -> dict[str, str]:
    source = Path(__file__)
    files = {
        "functional_heritage_source_sha256": source,
        "controlled_pedigree_source_sha256": source.with_name("controlled_pedigree.py"),
        "heredity_source_sha256": source.with_name("heredity.py"),
        "identity_source_sha256": source.with_name("identity.py"),
        "lineage_source_sha256": source.with_name("lineage.py"),
        "reference_case_source_sha256": source.with_name("reference_case.py"),
        "reference_engine_source_sha256": source.with_name("flow_lenia")
        / "reference.py",
        "transport_source_sha256": source.with_name("flow_lenia") / "transport.py",
    }
    return {
        "alien_garden_version": __version__,
        **{
            name: hashlib.sha256(path.read_bytes()).hexdigest()
            for name, path in files.items()
        },
    }


def _valid_implementation_manifest(values: object) -> bool:
    expected = {
        "alien_garden_version",
        "functional_heritage_source_sha256",
        "controlled_pedigree_source_sha256",
        "heredity_source_sha256",
        "identity_source_sha256",
        "lineage_source_sha256",
        "reference_case_source_sha256",
        "reference_engine_source_sha256",
        "transport_source_sha256",
    }
    return (
        isinstance(values, dict)
        and set(values) == expected
        and isinstance(values["alien_garden_version"], str)
        and all(
            isinstance(values[name], str) and len(values[name]) == 64
            for name in expected - {"alien_garden_version"}
        )
    )
