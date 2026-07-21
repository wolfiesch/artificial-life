"""Active localized behavioral packets in garden-generated Flow-Lenia runs."""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

from .flow_lenia import OptimizedNumpyFlowLenia, ReferenceFlowLenia, seeded_patch_state
from .functional_heritage import (
    FunctionalHeritageArtifact,
    FunctionalHeritageSpec,
    build_functional_heritage_artifact,
)
from .heredity import (
    HeritableParameterSpec,
    advance_behavioral_state,
    initialize_parameter_state,
    mutate_component_packet,
)
from .identity import (
    IdentityTrackingSpec,
    root_identities,
    track_identity_transition,
)
from .lineage import LineageObservationSpec, segment_components
from .reference_case import parse_reference_case

NATURAL_FUNCTIONAL_RUN_SCHEMA = "alien-garden-natural-functional-run-v0.1"
MUTATION_DERIVATION_DOMAIN = "alien-garden-natural-functional-mutation-v0.1"


def _canonical_json(values: object) -> bytes:
    return (
        json.dumps(values, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
        + "\n"
    ).encode("utf-8")


@dataclass(frozen=True, slots=True)
class NaturalFunctionalRunSpec:
    """Frozen execution settings for one active-packet garden run."""

    steps: int
    checkpoints: tuple[int, ...]
    initial_packet: tuple[float, ...]
    mutation_magnitude: tuple[float, ...]
    mutation_seed: int
    backend: str = "numpy_optimized"

    def __post_init__(self) -> None:
        object.__setattr__(self, "checkpoints", tuple(self.checkpoints))
        object.__setattr__(self, "initial_packet", tuple(self.initial_packet))
        object.__setattr__(self, "mutation_magnitude", tuple(self.mutation_magnitude))
        if self.steps < 1:
            raise ValueError("natural functional run needs at least one step")
        if (
            len(self.checkpoints) < 2
            or self.checkpoints[0] != 0
            or self.checkpoints != tuple(sorted(set(self.checkpoints)))
            or self.checkpoints[-1] != self.steps
        ):
            raise ValueError(
                "natural functional checkpoints must be ordered, unique, and span 0 to steps"
            )
        if (
            not self.initial_packet
            or len(self.initial_packet) != len(self.mutation_magnitude)
            or any(not math.isfinite(value) for value in self.initial_packet)
            or any(
                not math.isfinite(value) or value < 0
                for value in self.mutation_magnitude
            )
        ):
            raise ValueError("natural functional packet settings are invalid")
        if self.mutation_seed < 0:
            raise ValueError("natural functional mutation seed must be non-negative")
        if self.backend not in {"numpy_reference", "numpy_optimized"}:
            raise ValueError("natural functional backend is unsupported")

    @property
    def document(self) -> bytes:
        return _canonical_json(self.to_dict())

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.document).hexdigest()

    def to_dict(self) -> dict[str, object]:
        return {
            "schema_version": NATURAL_FUNCTIONAL_RUN_SCHEMA,
            "steps": self.steps,
            "checkpoints": list(self.checkpoints),
            "initial_packet": list(self.initial_packet),
            "mutation_magnitude": list(self.mutation_magnitude),
            "mutation_seed": self.mutation_seed,
            "backend": self.backend,
        }

    @classmethod
    def from_dict(cls, values: Mapping[str, Any]) -> NaturalFunctionalRunSpec:
        expected = {
            "schema_version",
            "steps",
            "checkpoints",
            "initial_packet",
            "mutation_magnitude",
            "mutation_seed",
            "backend",
        }
        if (
            set(values) != expected
            or values["schema_version"] != NATURAL_FUNCTIONAL_RUN_SCHEMA
        ):
            raise ValueError("natural functional run specification is unsupported")
        result = cls(
            steps=int(values["steps"]),
            checkpoints=tuple(int(item) for item in values["checkpoints"]),
            initial_packet=tuple(float(item) for item in values["initial_packet"]),
            mutation_magnitude=tuple(
                float(item) for item in values["mutation_magnitude"]
            ),
            mutation_seed=int(values["mutation_seed"]),
            backend=str(values["backend"]),
        )
        if result.to_dict() != dict(values):
            raise ValueError("natural functional run specification is not canonical")
        return result


def simulate_natural_functional_case(
    *,
    case_document: bytes,
    run_specification: NaturalFunctionalRunSpec,
    functional_specification: FunctionalHeritageSpec,
    parameter_specification: HeritableParameterSpec,
    identity_specification: IdentityTrackingSpec,
    lineage_specification: LineageObservationSpec,
) -> FunctionalHeritageArtifact:
    """Run active packet-modulated dynamics and retain every declared checkpoint."""

    if not (
        len(run_specification.initial_packet)
        == len(run_specification.mutation_magnitude)
        == len(parameter_specification.parameters)
    ):
        raise ValueError("natural run packet does not match parameter declaration")
    for value, magnitude, bound, maximum in zip(
        run_specification.initial_packet,
        run_specification.mutation_magnitude,
        parameter_specification.parameters,
        parameter_specification.maximum_mutation_delta,
        strict=True,
    ):
        if not bound.minimum <= value <= bound.maximum:
            raise ValueError(f"initial {bound.name} is outside its declared bound")
        if magnitude > maximum:
            raise ValueError(f"{bound.name} mutation magnitude exceeds its bound")

    case = parse_reference_case(case_document)
    config = case.config
    engines = {
        "numpy_reference": ReferenceFlowLenia,
        "numpy_optimized": OptimizedNumpyFlowLenia,
    }
    engine = engines[run_specification.backend](config, case.rule)
    run_id = _run_id(
        case_document,
        run_specification,
        functional_specification,
        parameter_specification,
        identity_specification,
        lineage_specification,
    )
    matter = seeded_patch_state(
        config, patch_size=case.patch_size, amplitude=case.initial_amplitude
    )
    parameters = initialize_parameter_state(
        matter, run_specification.initial_packet, parameter_specification
    )
    checkpoint_set = set(run_specification.checkpoints)
    matter_states = []
    pre_mutation_parameters = []
    post_mutation_parameters = []
    mutation_records = []
    previous_components = None
    previous_identities = None

    for step in range(run_specification.steps + 1):
        if step in checkpoint_set:
            components = segment_components(matter, run_id, lineage_specification)
            if not components:
                raise ValueError(
                    f"natural functional run has no component at step {step}"
                )
            if previous_components is None:
                identities = root_identities(components)
            else:
                transition = track_identity_transition(
                    previous_components,
                    components,
                    previous_identities,
                    identity_specification,
                )
                identities = transition.child_identities
            before = parameters
            component_by_id = {
                item.observation.component_id: item for item in components
            }
            for identity in identities:
                if identity.relation != "split_child":
                    continue
                component = component_by_id[identity.component_id]
                delta = _mutation_delta(
                    run_id,
                    identity.component_id,
                    identity.step,
                    run_specification,
                )
                parameters, record = mutate_component_packet(
                    parameters,
                    matter,
                    component.mask,
                    identity.component_id,
                    delta,
                    parameter_specification,
                )
                mutation_records.append(record)
            matter_states.append(matter)
            pre_mutation_parameters.append(before)
            post_mutation_parameters.append(parameters)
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

    return build_functional_heritage_artifact(
        run_id=run_id,
        functional_specification=functional_specification,
        parameter_specification=parameter_specification,
        identity_specification=identity_specification,
        lineage_specification=lineage_specification,
        behavior_case_document=case_document,
        matter_states=tuple(matter_states),
        pre_mutation_parameters=tuple(pre_mutation_parameters),
        post_mutation_parameters=tuple(post_mutation_parameters),
        mutation_records=tuple(mutation_records),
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
            f"{MUTATION_DERIVATION_DOMAIN}|{specification.mutation_seed}|"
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
    identity_specification: IdentityTrackingSpec,
    lineage_specification: LineageObservationSpec,
) -> str:
    declaration = {
        "case_document_sha256": hashlib.sha256(case_document).hexdigest(),
        "run_specification_sha256": run_specification.sha256,
        "functional_specification_sha256": functional_specification.sha256,
        "parameter_specification_sha256": parameter_specification.sha256,
        "identity_specification_sha256": identity_specification.sha256,
        "lineage_specification_sha256": lineage_specification.sha256,
    }
    return hashlib.sha256(_canonical_json(declaration)).hexdigest()


def load_natural_functional_run_spec(path: str | Path) -> NaturalFunctionalRunSpec:
    try:
        values = json.loads(Path(path).read_bytes())
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError(
            "natural functional run specification must contain UTF-8 JSON"
        ) from error
    if not isinstance(values, dict):
        raise ValueError("natural functional run specification must be a JSON object")
    return NaturalFunctionalRunSpec.from_dict(values)
