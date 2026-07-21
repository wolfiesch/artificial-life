"""Step-resolved development runner for active heredity v0.2."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any

from .flow_lenia import OptimizedNumpyFlowLenia, ReferenceFlowLenia, seeded_patch_state
from .functional_heritage import FunctionalHeritageSpec
from .heredity import (
    HeritableParameterSpec,
    MutationRecord,
    advance_behavioral_state,
    initialize_parameter_state,
    mutate_component_packet,
)
from .heredity_v2 import (
    SplitChild,
    SplitCopyRecord,
    copy_parent_packet_to_split_children,
)
from .identity import IdentityTransition, PersistentComponentIdentity, root_identities
from .identity_v2 import (
    AuditedIdentityTransition,
    DominantIdentityTrackingSpec,
    track_dominant_identity_transition,
)
from .lineage import LineageObservationSpec, SegmentedComponent, segment_components
from .natural_functional import NaturalFunctionalRunSpec
from .reference_case import parse_reference_case

NATURAL_FUNCTIONAL_V2_RESULT_SCHEMA = "alien-garden-natural-functional-result-v0.2"
NATURAL_FUNCTIONAL_V2_RUN_DOMAIN = "alien-garden-natural-functional-run-v0.2"
NATURAL_FUNCTIONAL_V2_MUTATION_DOMAIN = "alien-garden-natural-functional-mutation-v0.2"
PROOF_BOUNDARY = (
    "development evidence for step-resolved dominant identity, explicit split-copy, "
    "and bounded mutation mechanics; not a frozen unseen heredity qualification"
)


def _canonical_json(values: object) -> bytes:
    return (
        json.dumps(values, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
        + "\n"
    ).encode("utf-8")


@dataclass(frozen=True, slots=True)
class StepDigest:
    step: int
    matter_sha256: str
    parameter_sha256: str
    component_ids: tuple[str, ...]

    def __post_init__(self) -> None:
        object.__setattr__(self, "component_ids", tuple(self.component_ids))
        if (
            self.step < 0
            or len(self.matter_sha256) != 64
            or len(self.parameter_sha256) != 64
        ):
            raise ValueError("step digest has invalid step or hashes")
        if any(len(item) != 64 for item in self.component_ids):
            raise ValueError("step digest component ids must be SHA-256 values")

    def to_dict(self) -> dict[str, Any]:
        return {
            "step": self.step,
            "matter_sha256": self.matter_sha256,
            "parameter_sha256": self.parameter_sha256,
            "component_ids": list(self.component_ids),
        }

    @classmethod
    def from_dict(cls, values: dict[str, Any]) -> StepDigest:
        if set(values) != {
            "step",
            "matter_sha256",
            "parameter_sha256",
            "component_ids",
        }:
            raise ValueError("step digest has unexpected or missing keys")
        return cls(
            step=int(values["step"]),
            matter_sha256=str(values["matter_sha256"]),
            parameter_sha256=str(values["parameter_sha256"]),
            component_ids=tuple(str(item) for item in values["component_ids"]),
        )


@dataclass(frozen=True, slots=True)
class RootEpisode:
    step: int
    identities: tuple[PersistentComponentIdentity, ...]

    def __post_init__(self) -> None:
        object.__setattr__(self, "identities", tuple(self.identities))
        if self.step < 0 or any(item.step != self.step for item in self.identities):
            raise ValueError("root episode identities must share its step")

    def to_dict(self) -> dict[str, Any]:
        return {
            "step": self.step,
            "identities": [item.to_dict() for item in self.identities],
        }

    @classmethod
    def from_dict(cls, values: dict[str, Any]) -> RootEpisode:
        if set(values) != {"step", "identities"}:
            raise ValueError("root episode has unexpected or missing keys")
        return cls(
            step=int(values["step"]),
            identities=tuple(
                PersistentComponentIdentity.from_dict(item)
                for item in values["identities"]
            ),
        )


@dataclass(frozen=True, slots=True)
class NaturalFunctionalV2Result:
    run_id: str
    step_digests: tuple[StepDigest, ...]
    root_episodes: tuple[RootEpisode, ...]
    identity_audits: tuple[AuditedIdentityTransition, ...]
    split_copy_records: tuple[SplitCopyRecord, ...]
    mutation_records: tuple[MutationRecord, ...]
    empty_component_steps: tuple[int, ...]
    maximum_generation_depth: int
    functional_specification_sha256: str
    parameter_specification_sha256: str
    identity_specification_sha256: str
    lineage_specification_sha256: str

    def __post_init__(self) -> None:
        for name in (
            "step_digests",
            "root_episodes",
            "identity_audits",
            "split_copy_records",
            "mutation_records",
            "empty_component_steps",
        ):
            object.__setattr__(self, name, tuple(getattr(self, name)))
        hashes = (
            self.run_id,
            self.functional_specification_sha256,
            self.parameter_specification_sha256,
            self.identity_specification_sha256,
            self.lineage_specification_sha256,
        )
        if any(len(item) != 64 for item in hashes):
            raise ValueError("v0.2 result identities must be SHA-256 values")
        if self.maximum_generation_depth < 0:
            raise ValueError("generation depth must be non-negative")

    @property
    def summary(self) -> dict[str, Any]:
        accepted_edges = tuple(
            edge for audit in self.identity_audits for edge in audit.transition.edges
        )
        ambiguous_decisions = sum(
            decision.resolution == "ambiguous_parents"
            for audit in self.identity_audits
            for decision in audit.decisions
        )
        rejected_edges = sum(
            len(audit.rejected_edges) for audit in self.identity_audits
        )
        split_children = tuple(
            component_id
            for record in self.split_copy_records
            for component_id in record.child_component_ids
        )
        mutated_children = tuple(
            record.component_id for record in self.mutation_records
        )
        transition_by_parent_step = {
            audit.transition.parent_step: audit.transition
            for audit in self.identity_audits
        }
        all_children_persist = bool(self.split_copy_records) and all(
            set(record.child_component_ids).issubset(
                {
                    edge.parent_component_id
                    for edge in transition_by_parent_step.get(
                        record.child_step,
                        _empty_transition(record.child_step),
                    ).edges
                    if edge.relation in {"continuation", "split"}
                }
            )
            for record in self.split_copy_records
        )
        return {
            "step_count": len(self.step_digests),
            "empty_component_steps": list(self.empty_component_steps),
            "split_event_count": len(self.split_copy_records),
            "split_child_count": len(split_children),
            "mutation_record_count": len(self.mutation_records),
            "maximum_generation_depth": self.maximum_generation_depth,
            "accepted_merge_or_complex_edge_count": sum(
                edge.relation in {"merge", "complex"} for edge in accepted_edges
            ),
            "rejected_weaker_candidate_edge_count": rejected_edges,
            "ambiguous_parent_decision_count": ambiguous_decisions,
            "all_split_copies_exact": bool(self.split_copy_records)
            and all(
                record.maximum_post_copy_error <= 1e-7
                for record in self.split_copy_records
            ),
            "every_split_child_mutated_once": sorted(split_children)
            == sorted(mutated_children),
            "every_split_child_persists_one_step": all_children_persist,
            "natural_reproduction_or_heredity_supported": False,
        }

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": NATURAL_FUNCTIONAL_V2_RESULT_SCHEMA,
            "run_id": self.run_id,
            "functional_specification_sha256": self.functional_specification_sha256,
            "parameter_specification_sha256": self.parameter_specification_sha256,
            "identity_specification_sha256": self.identity_specification_sha256,
            "lineage_specification_sha256": self.lineage_specification_sha256,
            "step_digests": [item.to_dict() for item in self.step_digests],
            "root_episodes": [item.to_dict() for item in self.root_episodes],
            "identity_audits": [item.to_dict() for item in self.identity_audits],
            "split_copy_records": [item.to_dict() for item in self.split_copy_records],
            "mutation_records": [item.to_dict() for item in self.mutation_records],
            "empty_component_steps": list(self.empty_component_steps),
            "summary": self.summary,
            "proof_boundary": PROOF_BOUNDARY,
        }

    @classmethod
    def from_dict(cls, values: dict[str, Any]) -> NaturalFunctionalV2Result:
        expected = {
            "schema_version",
            "run_id",
            "functional_specification_sha256",
            "parameter_specification_sha256",
            "identity_specification_sha256",
            "lineage_specification_sha256",
            "step_digests",
            "root_episodes",
            "identity_audits",
            "split_copy_records",
            "mutation_records",
            "empty_component_steps",
            "summary",
            "proof_boundary",
        }
        if (
            set(values) != expected
            or values["schema_version"] != NATURAL_FUNCTIONAL_V2_RESULT_SCHEMA
            or values["proof_boundary"] != PROOF_BOUNDARY
        ):
            raise ValueError("natural functional v0.2 result is unsupported")
        result = cls(
            run_id=str(values["run_id"]),
            step_digests=tuple(
                StepDigest.from_dict(item) for item in values["step_digests"]
            ),
            root_episodes=tuple(
                RootEpisode.from_dict(item) for item in values["root_episodes"]
            ),
            identity_audits=tuple(
                AuditedIdentityTransition.from_dict(item)
                for item in values["identity_audits"]
            ),
            split_copy_records=tuple(
                SplitCopyRecord.from_dict(item) for item in values["split_copy_records"]
            ),
            mutation_records=tuple(
                MutationRecord.from_dict(item) for item in values["mutation_records"]
            ),
            empty_component_steps=tuple(
                int(item) for item in values["empty_component_steps"]
            ),
            maximum_generation_depth=int(values["summary"]["maximum_generation_depth"]),
            functional_specification_sha256=str(
                values["functional_specification_sha256"]
            ),
            parameter_specification_sha256=str(
                values["parameter_specification_sha256"]
            ),
            identity_specification_sha256=str(values["identity_specification_sha256"]),
            lineage_specification_sha256=str(values["lineage_specification_sha256"]),
        )
        if result.to_dict() != values:
            raise ValueError("natural functional v0.2 result is not self-consistent")
        return result


def _empty_transition(step: int):
    return IdentityTransition(
        parent_step=step,
        child_step=step + 1,
        edges=(),
        child_identities=(),
    )


def _clean_split_child_ids(
    transition: IdentityTransition,
) -> dict[str, tuple[str, ...]]:
    """Return only whole parent events whose accepted edges are all a clean split."""

    result = {}
    parent_ids = sorted({edge.parent_component_id for edge in transition.edges})
    for parent_id in parent_ids:
        parent_edges = tuple(
            edge for edge in transition.edges if edge.parent_component_id == parent_id
        )
        if len(parent_edges) >= 2 and all(
            edge.relation == "split" for edge in parent_edges
        ):
            result[parent_id] = tuple(
                sorted(edge.child_component_id for edge in parent_edges)
            )
    return result


def simulate_natural_functional_case_v2(
    *,
    case_document: bytes,
    run_specification: NaturalFunctionalRunSpec,
    functional_specification: FunctionalHeritageSpec,
    parameter_specification: HeritableParameterSpec,
    identity_specification: DominantIdentityTrackingSpec,
    lineage_specification: LineageObservationSpec,
) -> NaturalFunctionalV2Result:
    """Track every step and intervene only at accepted one-step splits."""

    if not (
        len(run_specification.initial_packet)
        == len(run_specification.mutation_magnitude)
        == len(parameter_specification.parameters)
    ):
        raise ValueError("natural v0.2 packet does not match parameter declaration")
    case = parse_reference_case(case_document)
    engine_type = {
        "numpy_reference": ReferenceFlowLenia,
        "numpy_optimized": OptimizedNumpyFlowLenia,
    }[run_specification.backend]
    engine = engine_type(case.config, case.rule)
    run_id = _run_id(
        case_document,
        run_specification,
        functional_specification,
        parameter_specification,
        identity_specification,
        lineage_specification,
    )
    matter = seeded_patch_state(
        case.config, patch_size=case.patch_size, amplitude=case.initial_amplitude
    )
    parameters = initialize_parameter_state(
        matter, run_specification.initial_packet, parameter_specification
    )
    previous_matter = None
    previous_parameters = None
    previous_components: tuple[SegmentedComponent, ...] = ()
    previous_identities: tuple[PersistentComponentIdentity, ...] = ()
    depths: dict[str, int] = {}
    step_digests = []
    root_episodes = []
    audits = []
    copy_records = []
    mutation_records = []
    empty_steps = []

    for step in range(run_specification.steps + 1):
        components = segment_components(matter, run_id, lineage_specification)
        if not components:
            empty_steps.append(step)
            identities: tuple[PersistentComponentIdentity, ...] = ()
        elif not previous_components:
            identities = root_identities(components)
            root_episodes.append(RootEpisode(step=step, identities=identities))
            depths.update({item.persistent_id: 0 for item in identities})
        else:
            assert previous_matter is not None and previous_parameters is not None
            audit = track_dominant_identity_transition(
                previous_components,
                components,
                previous_identities,
                identity_specification,
            )
            audits.append(audit)
            transition = audit.transition
            identities = transition.child_identities
            parent_identity_by_component = {
                item.component_id: item for item in previous_identities
            }
            child_identity_by_component = {
                item.component_id: item for item in identities
            }
            previous_component_by_id = {
                item.observation.component_id: item for item in previous_components
            }
            component_by_id = {
                item.observation.component_id: item for item in components
            }
            split_groups = _clean_split_child_ids(transition)
            for parent_component_id, child_ids in split_groups.items():
                parent_identity = parent_identity_by_component[parent_component_id]
                children = tuple(
                    SplitChild(
                        component_id=child_id,
                        persistent_id=child_identity_by_component[
                            child_id
                        ].persistent_id,
                        mask=component_by_id[child_id].mask,
                    )
                    for child_id in child_ids
                )
                parameters, copy_record = copy_parent_packet_to_split_children(
                    parent_parameters=previous_parameters,
                    parent_matter=previous_matter,
                    parent_mask=previous_component_by_id[parent_component_id].mask,
                    parent_component_id=parent_component_id,
                    parent_persistent_id=parent_identity.persistent_id,
                    child_parameters=parameters,
                    child_matter=matter,
                    children=children,
                    specification=parameter_specification,
                )
                copy_records.append(copy_record)
                for child in children:
                    parameters, mutation_record = mutate_component_packet(
                        parameters,
                        matter,
                        child.mask,
                        child.component_id,
                        _mutation_delta(
                            run_id,
                            child.component_id,
                            step,
                            run_specification,
                        ),
                        parameter_specification,
                    )
                    mutation_records.append(mutation_record)
            for identity in identities:
                parent_depth = max(
                    (
                        depths.get(parent_persistent_id, 0)
                        for parent_persistent_id in identity.parent_persistent_ids
                    ),
                    default=0,
                )
                depths[identity.persistent_id] = parent_depth + (
                    identity.relation == "split_child"
                )

        step_digests.append(
            StepDigest(
                step=step,
                matter_sha256=matter.state_sha256,
                parameter_sha256=parameters.state_sha256,
                component_ids=tuple(
                    sorted(item.observation.component_id for item in components)
                ),
            )
        )
        previous_matter = matter
        previous_parameters = parameters
        previous_components = components
        previous_identities = identities
        if step < run_specification.steps:
            matter, parameters = advance_behavioral_state(
                engine,
                matter,
                parameters,
                parameter_specification,
                mobility_parameter_name=functional_specification.behavior_parameter_name,
            )

    return NaturalFunctionalV2Result(
        run_id=run_id,
        step_digests=tuple(step_digests),
        root_episodes=tuple(root_episodes),
        identity_audits=tuple(audits),
        split_copy_records=tuple(copy_records),
        mutation_records=tuple(mutation_records),
        empty_component_steps=tuple(empty_steps),
        maximum_generation_depth=max(depths.values(), default=0),
        functional_specification_sha256=functional_specification.sha256,
        parameter_specification_sha256=parameter_specification.sha256,
        identity_specification_sha256=identity_specification.sha256,
        lineage_specification_sha256=lineage_specification.sha256,
    )


def _mutation_delta(
    run_id: str,
    component_id: str,
    step: int,
    specification: NaturalFunctionalRunSpec,
) -> tuple[float, ...]:
    result = []
    for index, magnitude in enumerate(specification.mutation_magnitude):
        if magnitude == 0:
            result.append(0.0)
            continue
        payload = (
            f"{NATURAL_FUNCTIONAL_V2_MUTATION_DOMAIN}|{specification.mutation_seed}|"
            f"{run_id}|{step}|{component_id}|{index}"
        ).encode("utf-8")
        sign = 1.0 if hashlib.sha256(payload).digest()[0] & 1 else -1.0
        result.append(sign * magnitude)
    return tuple(result)


def _run_id(
    case_document: bytes,
    run_specification: NaturalFunctionalRunSpec,
    functional_specification: FunctionalHeritageSpec,
    parameter_specification: HeritableParameterSpec,
    identity_specification: DominantIdentityTrackingSpec,
    lineage_specification: LineageObservationSpec,
) -> str:
    declaration = {
        "domain": NATURAL_FUNCTIONAL_V2_RUN_DOMAIN,
        "case_document_sha256": hashlib.sha256(case_document).hexdigest(),
        "run_specification_sha256": run_specification.sha256,
        "functional_specification_sha256": functional_specification.sha256,
        "parameter_specification_sha256": parameter_specification.sha256,
        "identity_specification_sha256": identity_specification.sha256,
        "lineage_specification_sha256": lineage_specification.sha256,
    }
    return hashlib.sha256(_canonical_json(declaration)).hexdigest()
