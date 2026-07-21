"""Reference/optimized one-step parity at saved v0.2 split boundaries."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import tempfile
import zipfile
from collections import Counter
from pathlib import Path
from typing import Any, Mapping

import numpy as np

from .flow_lenia import OptimizedNumpyFlowLenia, ReferenceFlowLenia, seeded_patch_state
from .functional_heritage import FunctionalHeritageSpec
from .heredity import (
    HeritableParameterSpec,
    LocalizedParameterState,
    advance_behavioral_state,
    initialize_parameter_state,
    mutate_component_packet,
)
from .heredity_v2 import SplitChild, copy_parent_packet_to_split_children
from .identity import PersistentComponentIdentity, root_identities
from .identity_v2 import (
    AuditedIdentityTransition,
    DominantIdentityTrackingSpec,
    track_dominant_identity_transition,
)
from .lineage import LineageObservationSpec, SegmentedComponent, segment_components
from .natural_functional import NaturalFunctionalRunSpec
from .natural_functional_v2 import (
    NATURAL_FUNCTIONAL_V2_MUTATION_DOMAIN,
    NaturalFunctionalV2Result,
    _clean_split_child_ids,
)
from .natural_functional_v2_artifact import (
    artifact_sha256,
    read_natural_functional_v2_artifact,
)
from .reference_case import parse_reference_case

HEREDITY_V2_PARITY_SCHEMA = "alien-garden-heredity-v2-split-parity-v0.1"
PROOF_BOUNDARY = (
    "one-step numerical and structural backend parity at known development split "
    "boundaries; "
    "not an unseen qualification or evidence of natural heredity"
)
PARITY_RUN_ID = hashlib.sha256(b"alien-garden-heredity-v2-parity").hexdigest()


def _canonical_json(values: object) -> bytes:
    return (
        json.dumps(values, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
        + "\n"
    ).encode("utf-8")


def compare_saved_split_boundary_backends(
    artifact_path: str | Path,
    *,
    relative_tolerance: float = 1e-6,
    absolute_tolerance: float = 1e-7,
) -> dict[str, Any]:
    """Replay the optimized run and compare both engines from each split parent."""

    if relative_tolerance < 0 or absolute_tolerance < 0:
        raise ValueError("parity tolerances must be non-negative")
    source = Path(artifact_path)
    expected = read_natural_functional_v2_artifact(source)
    inputs = _artifact_inputs(source)
    run_specification = inputs["run_specification"]
    if run_specification.backend != "numpy_optimized":
        raise ValueError("split parity source must use the optimized backend")
    boundaries = _replay_and_compare(
        expected,
        inputs,
        relative_tolerance=relative_tolerance,
        absolute_tolerance=absolute_tolerance,
    )
    if not boundaries:
        raise ValueError("split parity requires a split-bearing v0.2 artifact")
    payload = {
        "source_artifact": str(source),
        "source_artifact_sha256": artifact_sha256(source),
        "source_run_id": expected.run_id,
        "relative_tolerance": relative_tolerance,
        "absolute_tolerance": absolute_tolerance,
        "boundaries": boundaries,
        "aggregate": {
            "split_boundary_count": len(boundaries),
            "all_numeric_comparisons_within_tolerance": all(
                item["numeric_comparison"]["within_declared_tolerance"]
                for item in boundaries
            ),
            "all_identity_decisions_match": all(
                item["identity_decisions_match"] for item in boundaries
            ),
            "all_boundaries_are_saved_copy_events": all(
                item["saved_split_copy_event"] for item in boundaries
            ),
        },
        "scientific_state_changed": False,
        "natural_reproduction_or_heredity_supported": False,
        "proof_boundary": PROOF_BOUNDARY,
    }
    return {
        "schema_version": HEREDITY_V2_PARITY_SCHEMA,
        **payload,
        "scientific_payload_sha256": hashlib.sha256(
            _canonical_json(payload)
        ).hexdigest(),
    }


def _artifact_inputs(path: Path) -> dict[str, Any]:
    with zipfile.ZipFile(path, "r") as archive:
        values = {
            "case_document": archive.read("case.json"),
            "run_specification": NaturalFunctionalRunSpec.from_dict(
                json.loads(archive.read("run_spec.json"))
            ),
            "functional_specification": FunctionalHeritageSpec.from_dict(
                json.loads(archive.read("functional_spec.json"))
            ),
            "parameter_specification": HeritableParameterSpec.from_dict(
                json.loads(archive.read("parameter_spec.json"))
            ),
            "identity_specification": DominantIdentityTrackingSpec.from_dict(
                json.loads(archive.read("identity_spec.json"))
            ),
            "lineage_specification": LineageObservationSpec.from_dict(
                json.loads(archive.read("lineage_spec.json"))
            ),
        }
    return values


def _replay_and_compare(
    expected: NaturalFunctionalV2Result,
    inputs: Mapping[str, Any],
    *,
    relative_tolerance: float,
    absolute_tolerance: float,
) -> list[dict[str, Any]]:
    case_document = inputs["case_document"]
    run_specification = inputs["run_specification"]
    functional_specification = inputs["functional_specification"]
    parameter_specification = inputs["parameter_specification"]
    identity_specification = inputs["identity_specification"]
    lineage_specification = inputs["lineage_specification"]
    case = parse_reference_case(case_document)
    optimized_engine = OptimizedNumpyFlowLenia(case.config, case.rule)
    reference_engine = ReferenceFlowLenia(case.config, case.rule)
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
    expected_digest_by_step = {item.step: item for item in expected.step_digests}
    split_parent_steps = {item.parent_step for item in expected.split_copy_records}
    saved_copy_steps = {item.child_step for item in expected.split_copy_records}
    boundaries = []

    for step in range(run_specification.steps + 1):
        components = segment_components(matter, expected.run_id, lineage_specification)
        if not components:
            identities: tuple[PersistentComponentIdentity, ...] = ()
        elif not previous_components:
            identities = root_identities(components)
        else:
            assert previous_matter is not None and previous_parameters is not None
            audit = track_dominant_identity_transition(
                previous_components,
                components,
                previous_identities,
                identity_specification,
            )
            identities = audit.transition.child_identities
            parameters = _apply_split_interventions(
                audit,
                previous_components,
                previous_identities,
                components,
                identities,
                previous_matter,
                previous_parameters,
                matter,
                parameters,
                expected.run_id,
                run_specification,
                parameter_specification,
            )

        digest = expected_digest_by_step[step]
        if (
            matter.state_sha256 != digest.matter_sha256
            or parameters.state_sha256 != digest.parameter_sha256
            or tuple(sorted(item.observation.component_id for item in components))
            != digest.component_ids
        ):
            raise ValueError("parity replay diverged from the strict source artifact")

        optimized_next = None
        if step in split_parent_steps:
            optimized_next = advance_behavioral_state(
                optimized_engine,
                matter,
                parameters,
                parameter_specification,
                mobility_parameter_name=functional_specification.behavior_parameter_name,
            )
            reference_next = advance_behavioral_state(
                reference_engine,
                matter,
                parameters,
                parameter_specification,
                mobility_parameter_name=functional_specification.behavior_parameter_name,
            )
            boundaries.append(
                _boundary_comparison(
                    matter,
                    optimized_next,
                    reference_next,
                    identity_specification,
                    lineage_specification,
                    relative_tolerance=relative_tolerance,
                    absolute_tolerance=absolute_tolerance,
                    saved_copy_steps=saved_copy_steps,
                )
            )

        previous_matter = matter
        previous_parameters = parameters
        previous_components = components
        previous_identities = identities
        if step < run_specification.steps:
            if optimized_next is None:
                optimized_next = advance_behavioral_state(
                    optimized_engine,
                    matter,
                    parameters,
                    parameter_specification,
                    mobility_parameter_name=(
                        functional_specification.behavior_parameter_name
                    ),
                )
            matter, parameters = optimized_next
    return boundaries


def _apply_split_interventions(
    audit: AuditedIdentityTransition,
    previous_components: tuple[SegmentedComponent, ...],
    previous_identities: tuple[PersistentComponentIdentity, ...],
    components: tuple[SegmentedComponent, ...],
    identities: tuple[PersistentComponentIdentity, ...],
    previous_matter: Any,
    previous_parameters: LocalizedParameterState,
    matter: Any,
    parameters: LocalizedParameterState,
    run_id: str,
    run_specification: NaturalFunctionalRunSpec,
    parameter_specification: HeritableParameterSpec,
) -> LocalizedParameterState:
    transition = audit.transition
    parent_identity_by_component = {
        item.component_id: item for item in previous_identities
    }
    child_identity_by_component = {item.component_id: item for item in identities}
    previous_component_by_id = {
        item.observation.component_id: item for item in previous_components
    }
    component_by_id = {item.observation.component_id: item for item in components}
    split_groups = _clean_split_child_ids(transition)
    for parent_component_id, child_ids in split_groups.items():
        parent_identity = parent_identity_by_component[parent_component_id]
        children = tuple(
            SplitChild(
                component_id=child_id,
                persistent_id=child_identity_by_component[child_id].persistent_id,
                mask=component_by_id[child_id].mask,
            )
            for child_id in child_ids
        )
        parameters, _ = copy_parent_packet_to_split_children(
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
        for child in children:
            parameters, _ = mutate_component_packet(
                parameters,
                matter,
                child.mask,
                child.component_id,
                _mutation_delta(
                    run_id,
                    child.component_id,
                    matter.step,
                    run_specification,
                ),
                parameter_specification,
            )
    return parameters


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


def _boundary_comparison(
    parent_matter: Any,
    optimized_next: tuple[Any, LocalizedParameterState],
    reference_next: tuple[Any, LocalizedParameterState],
    identity_specification: DominantIdentityTrackingSpec,
    lineage_specification: LineageObservationSpec,
    *,
    relative_tolerance: float,
    absolute_tolerance: float,
    saved_copy_steps: set[int],
) -> dict[str, Any]:
    optimized_matter, optimized_parameters = optimized_next
    reference_matter, reference_parameters = reference_next
    parent_components = segment_components(
        parent_matter, PARITY_RUN_ID, lineage_specification
    )
    parent_identities = root_identities(parent_components)
    optimized_components = segment_components(
        optimized_matter, PARITY_RUN_ID, lineage_specification
    )
    reference_components = segment_components(
        reference_matter, PARITY_RUN_ID, lineage_specification
    )
    optimized_audit = track_dominant_identity_transition(
        parent_components,
        optimized_components,
        parent_identities,
        identity_specification,
    )
    reference_audit = track_dominant_identity_transition(
        parent_components,
        reference_components,
        parent_identities,
        identity_specification,
    )
    optimized_signature = _identity_signature(
        optimized_audit, parent_components, optimized_components
    )
    reference_signature = _identity_signature(
        reference_audit, parent_components, reference_components
    )
    numeric = _numeric_comparison(
        optimized_matter.fields,
        reference_matter.fields,
        optimized_parameters.numerators,
        reference_parameters.numerators,
        relative_tolerance=relative_tolerance,
        absolute_tolerance=absolute_tolerance,
    )
    return {
        "parent_step": parent_matter.step,
        "child_step": optimized_matter.step,
        "saved_split_copy_event": optimized_matter.step in saved_copy_steps,
        "numeric_comparison": numeric,
        "optimized_identity": optimized_signature,
        "reference_identity": reference_signature,
        "identity_decisions_match": optimized_signature == reference_signature,
    }


def _identity_signature(
    audit: AuditedIdentityTransition,
    parents: tuple[SegmentedComponent, ...],
    children: tuple[SegmentedComponent, ...],
) -> dict[str, Any]:
    parent_masks = {
        item.observation.component_id: item.observation.mask_sha256 for item in parents
    }
    child_masks = {
        item.observation.component_id: item.observation.mask_sha256 for item in children
    }
    relation_counts = Counter(edge.relation for edge in audit.transition.edges)
    resolution_counts = Counter(item.resolution for item in audit.decisions)
    edges = sorted(
        (
            parent_masks[edge.parent_component_id],
            child_masks[edge.child_component_id],
            edge.relation,
        )
        for edge in audit.transition.edges
    )
    return {
        "parent_mask_sha256s": sorted(parent_masks.values()),
        "child_mask_sha256s": sorted(child_masks.values()),
        "accepted_edges": [list(item) for item in edges],
        "relation_counts": {
            key: relation_counts[key] for key in sorted(relation_counts)
        },
        "resolution_counts": {
            key: resolution_counts[key] for key in sorted(resolution_counts)
        },
        "candidate_edge_count": len(audit.candidate_edges),
        "rejected_edge_count": len(audit.rejected_edges),
    }


def _numeric_comparison(
    optimized_fields: np.ndarray,
    reference_fields: np.ndarray,
    optimized_numerators: np.ndarray,
    reference_numerators: np.ndarray,
    *,
    relative_tolerance: float,
    absolute_tolerance: float,
) -> dict[str, Any]:
    matter_difference = np.abs(optimized_fields - reference_fields)
    parameter_difference = np.abs(optimized_numerators - reference_numerators)
    return {
        "maximum_matter_absolute_error": float(matter_difference.max(initial=0.0)),
        "matter_l1_error": float(matter_difference.sum(dtype=np.float64)),
        "maximum_parameter_numerator_absolute_error": float(
            parameter_difference.max(initial=0.0)
        ),
        "parameter_numerator_l1_error": float(
            parameter_difference.sum(dtype=np.float64)
        ),
        "optimized_channel_mass": [
            float(item) for item in optimized_fields.sum(axis=(1, 2), dtype=np.float64)
        ],
        "reference_channel_mass": [
            float(item) for item in reference_fields.sum(axis=(1, 2), dtype=np.float64)
        ],
        "within_declared_tolerance": bool(
            np.allclose(
                optimized_fields,
                reference_fields,
                rtol=relative_tolerance,
                atol=absolute_tolerance,
            )
            and np.allclose(
                optimized_numerators,
                reference_numerators,
                rtol=relative_tolerance,
                atol=absolute_tolerance,
            )
        ),
    }


def write_split_boundary_parity(path: str | Path, report: Mapping[str, Any]) -> Path:
    destination = Path(path)
    payload = _canonical_json(dict(report))
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            prefix=f".{destination.name}.", dir=destination.parent, delete=False
        ) as temporary:
            temporary.write(payload)
            temporary.flush()
            os.fsync(temporary.fileno())
            temporary_path = Path(temporary.name)
        os.link(temporary_path, destination)
    except FileExistsError as error:
        raise FileExistsError(
            f"refusing to overwrite heredity v0.2 split parity: {destination}"
        ) from error
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
    return destination


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="alien-garden-heredity-v2-parity")
    parser.add_argument("artifact", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    arguments = parser.parse_args(argv)
    report = compare_saved_split_boundary_backends(arguments.artifact)
    output = write_split_boundary_parity(arguments.output, report)
    print(
        json.dumps(
            {
                "output": str(output.resolve()),
                "scientific_payload_sha256": report["scientific_payload_sha256"],
                "aggregate": report["aggregate"],
            },
            indent=2,
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
