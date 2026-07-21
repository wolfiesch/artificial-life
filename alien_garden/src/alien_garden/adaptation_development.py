"""Causal common-garden development assays for inherited parameter variants.

This module starts a new, disclosed development lane. It replays an existing
strict ``.agheredity2`` archive, isolates one real split-child geometry, and
compares two packets observed in that same split under matched resource
environments. The assay measures environment-dependent performance only. It is
not a frozen unseen adaptation qualification and does not establish population
fitness, selection, evolution, or organismhood.
"""

from __future__ import annotations

import hashlib
import json
import math
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

import numpy as np

from .contracts import WorldState
from .ecology import (
    EcologySpec,
    ResourceCondition,
    ResourceDynamics,
    ResourceFieldState,
    validate_equations,
)
from .flow_lenia import OptimizedNumpyFlowLenia, ReferenceFlowLenia, seeded_patch_state
from .functional_heritage import FunctionalHeritageSpec
from .heredity import (
    HeritableParameterSpec,
    advance_behavioral_state,
    advance_parameter_state,
    apply_mobility_parameter,
    component_packet,
    initialize_parameter_state,
    mutate_component_packet,
)
from .heredity_v2 import SplitChild, copy_parent_packet_to_split_children
from .identity_v2 import DominantIdentityTrackingSpec
from .lineage import LineageObservationSpec, segment_components
from .natural_functional import NaturalFunctionalRunSpec
from .natural_functional_v2_artifact import (
    artifact_sha256,
    read_natural_functional_v2_artifact,
)
from .reference_case import parse_reference_case

ADAPTATION_DEVELOPMENT_SCHEMA = "alien-garden-adaptation-development-v0.1"
ADAPTATION_RESULT_SCHEMA = "alien-garden-adaptation-development-result-v0.1"
PROOF_BOUNDARY = (
    "disclosed common-garden development evidence for an environment-dependent "
    "performance effect of inherited parameter variants; not a frozen unseen "
    "adaptation qualification, population fitness, selection, evolution, or "
    "organismhood"
)


def _canonical_json(values: object) -> bytes:
    return (
        json.dumps(values, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
        + "\n"
    ).encode("utf-8")


@dataclass(frozen=True, slots=True)
class SpatialResourceEnvironment:
    """One finite disk of resource placed relative to the clone centroid."""

    name: str
    offset_y: float
    offset_x: float
    radius: float
    capacity: float
    consumption_rate: float
    matter_growth_rate: float
    matter_growth_cap: float
    metabolic_cost_rate: float
    affinity_effect_strength: float

    def __post_init__(self) -> None:
        numeric = (
            self.offset_y,
            self.offset_x,
            self.radius,
            self.capacity,
            self.consumption_rate,
            self.matter_growth_rate,
            self.matter_growth_cap,
            self.metabolic_cost_rate,
            self.affinity_effect_strength,
        )
        if not self.name or not self.name.isidentifier():
            raise ValueError("adaptation environment name must be an identifier")
        if any(not math.isfinite(value) for value in numeric):
            raise ValueError("adaptation environment values must be finite")
        if self.radius <= 0 or self.capacity <= 0:
            raise ValueError("resource radius and capacity must be positive")
        if any(
            value < 0
            for value in (
                self.consumption_rate,
                self.matter_growth_rate,
                self.matter_growth_cap,
                self.metabolic_cost_rate,
                self.affinity_effect_strength,
            )
        ):
            raise ValueError("resource and matter rates must be non-negative")
        if self.metabolic_cost_rate > 1:
            raise ValueError("metabolic cost rate must be at most one")
        if self.affinity_effect_strength > 1:
            raise ValueError("affinity effect strength must be at most one")

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "offset_y": self.offset_y,
            "offset_x": self.offset_x,
            "radius": self.radius,
            "capacity": self.capacity,
            "consumption_rate": self.consumption_rate,
            "matter_growth_rate": self.matter_growth_rate,
            "matter_growth_cap": self.matter_growth_cap,
            "metabolic_cost_rate": self.metabolic_cost_rate,
            "affinity_effect_strength": self.affinity_effect_strength,
        }

    @classmethod
    def from_dict(cls, values: Mapping[str, Any]) -> SpatialResourceEnvironment:
        expected = {
            "name",
            "offset_y",
            "offset_x",
            "radius",
            "capacity",
            "consumption_rate",
            "matter_growth_rate",
            "matter_growth_cap",
            "metabolic_cost_rate",
            "affinity_effect_strength",
        }
        if set(values) != expected:
            raise ValueError("adaptation environment has unexpected or missing keys")
        return cls(
            name=str(values["name"]),
            offset_y=float(values["offset_y"]),
            offset_x=float(values["offset_x"]),
            radius=float(values["radius"]),
            capacity=float(values["capacity"]),
            consumption_rate=float(values["consumption_rate"]),
            matter_growth_rate=float(values["matter_growth_rate"]),
            matter_growth_cap=float(values["matter_growth_cap"]),
            metabolic_cost_rate=float(values["metabolic_cost_rate"]),
            affinity_effect_strength=float(values["affinity_effect_strength"]),
        )


@dataclass(frozen=True, slots=True)
class AdaptationDevelopmentSpec:
    """Declared common-garden comparison and development-only pass gates."""

    source_split_index: int
    clone_child_index: int
    performance_parameter_name: str
    horizon: int
    home_environment: str
    shifted_environment: str
    minimum_shifted_advantage: float
    minimum_interaction_advantage: float
    environments: tuple[SpatialResourceEnvironment, ...]

    def __post_init__(self) -> None:
        object.__setattr__(self, "environments", tuple(self.environments))
        if self.source_split_index < 0:
            raise ValueError("source split index must be non-negative")
        if self.clone_child_index < 0 or self.horizon < 1:
            raise ValueError("clone child and assay horizon are invalid")
        if not self.performance_parameter_name.isidentifier():
            raise ValueError("performance parameter name must be an identifier")
        if self.performance_parameter_name != "resource_affinity":
            raise ValueError("v0.1 adaptation development tests resource_affinity")
        if len(self.environments) != 2:
            raise ValueError("adaptation development requires exactly two environments")
        names = tuple(item.name for item in self.environments)
        if len(set(names)) != 2 or {
            self.home_environment,
            self.shifted_environment,
        } != set(names):
            raise ValueError(
                "home and shifted environments must name both declarations"
            )
        by_name = {item.name: item for item in self.environments}
        home = by_name[self.home_environment]
        shifted = by_name[self.shifted_environment]
        if home.affinity_effect_strength != 0 or shifted.affinity_effect_strength <= 0:
            raise ValueError(
                "home affinity must be neutral and shifted affinity must be active"
            )
        home_matched = home.to_dict()
        shifted_matched = shifted.to_dict()
        for values in (home_matched, shifted_matched):
            values.pop("name")
            values.pop("affinity_effect_strength")
        if home_matched != shifted_matched:
            raise ValueError(
                "common-garden environments may differ only in affinity expression"
            )
        thresholds = (
            self.minimum_shifted_advantage,
            self.minimum_interaction_advantage,
        )
        if any(not math.isfinite(value) or value < 0 for value in thresholds):
            raise ValueError("adaptation development thresholds must be non-negative")

    @property
    def document(self) -> bytes:
        return _canonical_json(self.to_dict())

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.document).hexdigest()

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": ADAPTATION_DEVELOPMENT_SCHEMA,
            "source_split_index": self.source_split_index,
            "clone_child_index": self.clone_child_index,
            "performance_parameter_name": self.performance_parameter_name,
            "horizon": self.horizon,
            "home_environment": self.home_environment,
            "shifted_environment": self.shifted_environment,
            "minimum_shifted_advantage": self.minimum_shifted_advantage,
            "minimum_interaction_advantage": self.minimum_interaction_advantage,
            "environments": [item.to_dict() for item in self.environments],
            "development_only": True,
        }

    @classmethod
    def from_dict(cls, values: Mapping[str, Any]) -> AdaptationDevelopmentSpec:
        expected = {
            "schema_version",
            "source_split_index",
            "clone_child_index",
            "performance_parameter_name",
            "horizon",
            "home_environment",
            "shifted_environment",
            "minimum_shifted_advantage",
            "minimum_interaction_advantage",
            "environments",
            "development_only",
        }
        if (
            set(values) != expected
            or values["schema_version"] != ADAPTATION_DEVELOPMENT_SCHEMA
            or values["development_only"] is not True
            or not isinstance(values["environments"], list)
        ):
            raise ValueError("unsupported adaptation development specification")
        result = cls(
            source_split_index=int(values["source_split_index"]),
            clone_child_index=int(values["clone_child_index"]),
            performance_parameter_name=str(values["performance_parameter_name"]),
            horizon=int(values["horizon"]),
            home_environment=str(values["home_environment"]),
            shifted_environment=str(values["shifted_environment"]),
            minimum_shifted_advantage=float(values["minimum_shifted_advantage"]),
            minimum_interaction_advantage=float(
                values["minimum_interaction_advantage"]
            ),
            environments=tuple(
                SpatialResourceEnvironment.from_dict(item)
                for item in values["environments"]
            ),
        )
        if result.to_dict() != dict(values):
            raise ValueError("adaptation development specification is not canonical")
        return result


@dataclass(frozen=True, slots=True)
class CommonGardenSnapshot:
    source_artifact_sha256: str
    source_run_id: str
    source_step: int
    source_component_id: str
    source_mask_sha256: str
    source_split_index: int
    parent_was_prior_split_child: bool
    parent_packet: tuple[float, ...]
    child_packets_after_copy: tuple[tuple[float, ...], ...]
    matter: WorldState
    packet_names: tuple[str, ...]
    low_packet: tuple[float, ...]
    high_packet: tuple[float, ...]
    performance_parameter_index: int


def load_adaptation_development_spec(
    path: str | Path,
) -> AdaptationDevelopmentSpec:
    try:
        values = json.loads(Path(path).read_bytes())
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError(
            "adaptation development spec must contain UTF-8 JSON"
        ) from error
    if not isinstance(values, dict):
        raise ValueError("adaptation development spec must be one JSON object")
    return AdaptationDevelopmentSpec.from_dict(values)


def run_adaptation_development(
    source_artifact: str | Path,
    specification: AdaptationDevelopmentSpec,
) -> dict[str, Any]:
    """Run matched common-garden assays from one strict saved-split replay."""

    source = Path(source_artifact)
    payloads = _artifact_payloads(source)
    source_result = read_natural_functional_v2_artifact(source)
    case = parse_reference_case(payloads["case.json"])
    run_specification = NaturalFunctionalRunSpec.from_dict(
        _json_object(payloads["run_spec.json"], "v0.2 run spec")
    )
    functional_specification = FunctionalHeritageSpec.from_dict(
        _json_object(payloads["functional_spec.json"], "v0.2 functional spec")
    )
    parameter_specification = HeritableParameterSpec.from_dict(
        _json_object(payloads["parameter_spec.json"], "v0.2 parameter spec")
    )
    lineage_specification = LineageObservationSpec.from_dict(
        _json_object(payloads["lineage_spec.json"], "v0.2 lineage spec")
    )
    identity_specification = DominantIdentityTrackingSpec.from_dict(
        _json_object(payloads["identity_spec.json"], "v0.2 identity spec")
    )
    snapshot = _split_snapshot(
        source_result=source_result,
        source_artifact_sha256=artifact_sha256(source),
        case_document=payloads["case.json"],
        run_specification=run_specification,
        functional_specification=functional_specification,
        parameter_specification=parameter_specification,
        lineage_specification=lineage_specification,
        identity_specification=identity_specification,
        source_split_index=specification.source_split_index,
        clone_child_index=specification.clone_child_index,
        performance_parameter_name=specification.performance_parameter_name,
    )
    engines = {
        "numpy_reference": ReferenceFlowLenia,
        "numpy_optimized": OptimizedNumpyFlowLenia,
    }
    engine_type = engines[run_specification.backend]
    assays: list[dict[str, Any]] = []
    for environment in specification.environments:
        resource_field = _resource_disk(snapshot.matter, environment)
        resource_sha256 = hashlib.sha256(resource_field.tobytes(order="C")).hexdigest()
        for label, packet in (
            ("low_variant", snapshot.low_packet),
            ("high_variant", snapshot.high_packet),
        ):
            assays.append(
                _run_common_garden(
                    label=label,
                    packet=packet,
                    snapshot=snapshot,
                    environment=environment,
                    resource_field=resource_field,
                    resource_field_sha256=resource_sha256,
                    engine=engine_type(case.config, case.rule),
                    parameter_specification=parameter_specification,
                    behavior_parameter_name=(
                        functional_specification.behavior_parameter_name
                    ),
                    affinity_parameter_name="resource_affinity",
                    horizon=specification.horizon,
                )
            )
    neutral_packet = tuple(
        (low + high) / 2.0
        for low, high in zip(snapshot.low_packet, snapshot.high_packet, strict=True)
    )
    shifted = next(
        item
        for item in specification.environments
        if item.name == specification.shifted_environment
    )
    shifted_field = _resource_disk(snapshot.matter, shifted)
    neutral_first = _run_common_garden(
        label="neutral_repeat_a",
        packet=neutral_packet,
        snapshot=snapshot,
        environment=shifted,
        resource_field=shifted_field,
        resource_field_sha256=hashlib.sha256(
            shifted_field.tobytes(order="C")
        ).hexdigest(),
        engine=engine_type(case.config, case.rule),
        parameter_specification=parameter_specification,
        behavior_parameter_name=functional_specification.behavior_parameter_name,
        affinity_parameter_name="resource_affinity",
        horizon=specification.horizon,
    )
    neutral_second = _run_common_garden(
        label="neutral_repeat_b",
        packet=neutral_packet,
        snapshot=snapshot,
        environment=shifted,
        resource_field=shifted_field,
        resource_field_sha256=neutral_first["resource_field_sha256"],
        engine=engine_type(case.config, case.rule),
        parameter_specification=parameter_specification,
        behavior_parameter_name=functional_specification.behavior_parameter_name,
        affinity_parameter_name="resource_affinity",
        horizon=specification.horizon,
    )
    by_key = {(item["environment"], item["variant"]): item for item in assays}
    home_difference = (
        by_key[(specification.home_environment, "high_variant")]["final_mass_ratio"]
        - by_key[(specification.home_environment, "low_variant")]["final_mass_ratio"]
    )
    shifted_difference = (
        by_key[(specification.shifted_environment, "high_variant")]["final_mass_ratio"]
        - by_key[(specification.shifted_environment, "low_variant")]["final_mass_ratio"]
    )
    interaction = shifted_difference - home_difference
    other_indices = tuple(
        index
        for index in range(len(snapshot.low_packet))
        if index != snapshot.performance_parameter_index
    )
    checks = [
        {
            "check_id": "source_artifact_strictly_replays",
            "passed": True,
        },
        {
            "check_id": "selected_parent_was_a_prior_split_child",
            "passed": snapshot.parent_was_prior_split_child,
        },
        {
            "check_id": "variants_share_identical_starting_matter",
            "passed": len({item["initial_matter_sha256"] for item in assays}) == 1,
        },
        {
            "check_id": "observed_inherited_parameter_variants_differ",
            "passed": snapshot.low_packet[snapshot.performance_parameter_index]
            < snapshot.high_packet[snapshot.performance_parameter_index],
        },
        {
            "check_id": "non_performance_packet_values_match",
            "passed": all(
                snapshot.low_packet[index] == snapshot.high_packet[index]
                for index in other_indices
            ),
        },
        {
            "check_id": "matched_resource_budget_within_environment",
            "passed": all(
                by_key[(environment.name, "low_variant")]["initial_resource_total"]
                == by_key[(environment.name, "high_variant")]["initial_resource_total"]
                for environment in specification.environments
            ),
        },
        {
            "check_id": "shifted_environment_advantage_reaches_threshold",
            "passed": shifted_difference >= specification.minimum_shifted_advantage,
        },
        {
            "check_id": "environment_interaction_reaches_threshold",
            "passed": interaction >= specification.minimum_interaction_advantage,
        },
        {
            "check_id": "neutralized_packet_repeat_is_exact",
            "passed": neutral_first["final_matter_sha256"]
            == neutral_second["final_matter_sha256"]
            and neutral_first["final_parameter_sha256"]
            == neutral_second["final_parameter_sha256"]
            and neutral_first["final_resource_sha256"]
            == neutral_second["final_resource_sha256"],
        },
    ]
    scientific = {
        "source_artifact_sha256": snapshot.source_artifact_sha256,
        "source_run_id": snapshot.source_run_id,
        "source_step": snapshot.source_step,
        "source_component_id": snapshot.source_component_id,
        "source_mask_sha256": snapshot.source_mask_sha256,
        "source_split_index": snapshot.source_split_index,
        "parent_was_prior_split_child": snapshot.parent_was_prior_split_child,
        "parent_packet": list(snapshot.parent_packet),
        "child_packets_after_copy": [
            list(packet) for packet in snapshot.child_packets_after_copy
        ],
        "specification_sha256": specification.sha256,
        "packet_names": list(snapshot.packet_names),
        "performance_parameter_name": specification.performance_parameter_name,
        "low_packet": list(snapshot.low_packet),
        "high_packet": list(snapshot.high_packet),
        "assays": assays,
        "neutralized_packet_repeat": {
            "packet": list(neutral_packet),
            "first": neutral_first,
            "second": neutral_second,
        },
        "contrasts": {
            "home_high_minus_low_mass_ratio": home_difference,
            "shifted_high_minus_low_mass_ratio": shifted_difference,
            "environment_interaction": interaction,
        },
        "checks": checks,
    }
    return {
        "schema_version": ADAPTATION_RESULT_SCHEMA,
        **scientific,
        "scientific_payload_sha256": hashlib.sha256(
            _canonical_json(scientific)
        ).hexdigest(),
        "all_development_gates_passed": all(item["passed"] for item in checks),
        "development_only": True,
        "adaptation_supported": False,
        "proof_boundary": PROOF_BOUNDARY,
    }


def write_adaptation_development_result(
    path: str | Path, result: Mapping[str, Any]
) -> Path:
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("xb") as stream:
        stream.write(_canonical_json(dict(result)))
    return destination


def _split_snapshot(
    *,
    source_result: Any,
    source_artifact_sha256: str,
    case_document: bytes,
    run_specification: NaturalFunctionalRunSpec,
    functional_specification: FunctionalHeritageSpec,
    parameter_specification: HeritableParameterSpec,
    lineage_specification: LineageObservationSpec,
    identity_specification: DominantIdentityTrackingSpec,
    source_split_index: int,
    clone_child_index: int,
    performance_parameter_name: str,
) -> CommonGardenSnapshot:
    del (
        identity_specification
    )  # Strict artifact replay already validated this declaration.
    try:
        record = source_result.split_copy_records[source_split_index]
    except IndexError as error:
        raise ValueError(
            "source split index is outside the saved split records"
        ) from error
    if clone_child_index >= len(record.child_component_ids):
        raise ValueError("clone child index is outside the selected split")
    if performance_parameter_name not in parameter_specification.names:
        raise ValueError("performance parameter is not declared in the source artifact")
    case = parse_reference_case(case_document)
    engines = {
        "numpy_reference": ReferenceFlowLenia,
        "numpy_optimized": OptimizedNumpyFlowLenia,
    }
    engine = engines[run_specification.backend](case.config, case.rule)
    matter = seeded_patch_state(
        case.config, patch_size=case.patch_size, amplitude=case.initial_amplitude
    )
    parameters = initialize_parameter_state(
        matter, run_specification.initial_packet, parameter_specification
    )
    records_by_step: dict[int, list[Any]] = {}
    for saved_record in source_result.split_copy_records:
        if saved_record.child_step > record.child_step:
            continue
        records_by_step.setdefault(saved_record.child_step, []).append(saved_record)
    stored_mutations = {
        (item.step, item.component_id): item for item in source_result.mutation_records
    }
    for step in range(1, record.child_step + 1):
        previous_matter = matter
        previous_parameters = parameters
        matter, parameters = advance_behavioral_state(
            engine,
            matter,
            parameters,
            parameter_specification,
            mobility_parameter_name=functional_specification.behavior_parameter_name,
        )
        step_records = records_by_step.get(step, ())
        if not step_records:
            continue
        parent_components = {
            item.observation.component_id: item
            for item in segment_components(
                previous_matter, source_result.run_id, lineage_specification
            )
        }
        child_components = {
            item.observation.component_id: item
            for item in segment_components(
                matter, source_result.run_id, lineage_specification
            )
        }
        for saved_record in step_records:
            try:
                parent = parent_components[saved_record.parent_component_id]
                children = tuple(
                    SplitChild(
                        component_id=component_id,
                        persistent_id=persistent_id,
                        mask=child_components[component_id].mask,
                    )
                    for component_id, persistent_id in zip(
                        saved_record.child_component_ids,
                        saved_record.child_persistent_ids,
                        strict=True,
                    )
                )
            except KeyError as error:
                raise ValueError("saved split components do not replay") from error
            parameters, replayed_copy = copy_parent_packet_to_split_children(
                parent_parameters=previous_parameters,
                parent_matter=previous_matter,
                parent_mask=parent.mask,
                parent_component_id=saved_record.parent_component_id,
                parent_persistent_id=saved_record.parent_persistent_id,
                child_parameters=parameters,
                child_matter=matter,
                children=children,
                specification=parameter_specification,
            )
            if replayed_copy.to_dict() != saved_record.to_dict():
                raise ValueError("saved split copy does not reproduce its record")
            for child in children:
                try:
                    stored = stored_mutations[(step, child.component_id)]
                except KeyError as error:
                    raise ValueError(
                        "saved split mutation record is missing"
                    ) from error
                parameters, replayed_mutation = mutate_component_packet(
                    parameters,
                    matter,
                    child.mask,
                    child.component_id,
                    stored.requested_delta,
                    parameter_specification,
                )
                if replayed_mutation.to_dict() != stored.to_dict():
                    raise ValueError(
                        "saved split mutation does not reproduce its record"
                    )
    digest = next(
        item for item in source_result.step_digests if item.step == matter.step
    )
    components = {
        item.observation.component_id: item
        for item in segment_components(
            matter, source_result.run_id, lineage_specification
        )
    }
    if (
        matter.state_sha256 != digest.matter_sha256
        or parameters.state_sha256 != digest.parameter_sha256
        or tuple(sorted(components)) != digest.component_ids
    ):
        raise ValueError(
            "selected split snapshot hashes do not match the strict artifact"
        )
    selected_id = record.child_component_ids[clone_child_index]
    selected_mask = components[selected_id].mask
    isolated_fields = matter.fields * selected_mask[None, :, :]
    clone = WorldState(step=0, fields=isolated_fields)
    packets = tuple(
        component_packet(
            parameters,
            matter,
            components[component_id].mask,
            parameter_specification,
        )
        for component_id in record.child_component_ids
    )
    performance_index = parameter_specification.names.index(performance_parameter_name)
    low_packet = min(packets, key=lambda item: item[performance_index])
    high_packet = max(packets, key=lambda item: item[performance_index])
    return CommonGardenSnapshot(
        source_artifact_sha256=source_artifact_sha256,
        source_run_id=source_result.run_id,
        source_step=matter.step,
        source_component_id=selected_id,
        source_mask_sha256=hashlib.sha256(
            np.ascontiguousarray(selected_mask).tobytes(order="C")
        ).hexdigest(),
        source_split_index=source_split_index,
        parent_was_prior_split_child=record.parent_persistent_id
        in {
            child_persistent_id
            for prior_record in source_result.split_copy_records[:source_split_index]
            for child_persistent_id in prior_record.child_persistent_ids
        },
        parent_packet=record.parent_packet,
        child_packets_after_copy=record.child_packets_after_copy,
        matter=clone,
        packet_names=parameter_specification.names,
        low_packet=low_packet,
        high_packet=high_packet,
        performance_parameter_index=performance_index,
    )


def _run_common_garden(
    *,
    label: str,
    packet: tuple[float, ...],
    snapshot: CommonGardenSnapshot,
    environment: SpatialResourceEnvironment,
    resource_field: np.ndarray,
    resource_field_sha256: str,
    engine: Any,
    parameter_specification: HeritableParameterSpec,
    behavior_parameter_name: str,
    affinity_parameter_name: str,
    horizon: int,
) -> dict[str, Any]:
    matter = snapshot.matter
    parameters = initialize_parameter_state(matter, packet, parameter_specification)
    ecology = EcologySpec(
        condition=ResourceCondition.STATIC_CONSUMABLE,
        resource="nutrient",
        input_schedule=(),
        consumable=True,
        regeneration_rate=0.0,
        loss_rate=0.0,
        consumption_rate=environment.consumption_rate,
        capacity=environment.capacity,
        coupling_activation_step=1,
        matter_growth_rate=environment.matter_growth_rate,
        matter_growth_cap=environment.matter_growth_cap,
        matter_metabolic_cost_rate=environment.metabolic_cost_rate,
    )
    dynamics = ResourceDynamics(ecology, matter.fields.shape[1:])
    resource = ResourceFieldState(step=0, field=resource_field)
    equations = []
    consumed = 0.0
    total_growth = 0.0
    total_metabolic_cost = 0.0
    minimum_demand_scale = math.inf
    maximum_demand_scale = -math.inf
    initial_mass = _matter_total(matter)
    initial_hash = matter.state_sha256
    for _ in range(horizon):
        demand_scale = _resource_demand_scale(
            matter,
            parameters,
            parameter_specification,
            affinity_parameter_name=affinity_parameter_name,
            effect_strength=environment.affinity_effect_strength,
        )
        minimum_demand_scale = min(minimum_demand_scale, float(demand_scale.min()))
        maximum_demand_scale = max(maximum_demand_scale, float(demand_scale.max()))
        resource, equation, consumption = dynamics.advance(
            resource, matter, demand_scale=demand_scale
        )
        consumed += float(consumption.sum(dtype=np.float64))
        previous = matter
        affinity = engine.affinity(previous.fields)
        base_velocity = engine.flow(previous.fields, affinity)
        velocity = apply_mobility_parameter(
            base_velocity,
            previous,
            parameters,
            parameter_specification,
            parameter_name=behavior_parameter_name,
        )
        transported = WorldState(
            step=previous.step + 1,
            fields=engine.transport(previous.fields, velocity),
        )
        matter, growth, metabolic_cost = dynamics.coupled_matter_fields(
            previous, transported, consumption
        )
        total_growth += float(growth.sum(dtype=np.float64))
        total_metabolic_cost += float(metabolic_cost.sum(dtype=np.float64))
        parameters = advance_parameter_state(
            parameters,
            previous,
            transported,
            matter,
            velocity,
            engine.transport,
            growth,
            metabolic_cost,
            parameter_specification,
        )
        equations.append(
            equation.with_matter_accounting(
                previous=previous,
                transported=transported,
                growth_total=float(growth.sum(dtype=np.float64)),
                metabolic_cost_total=float(metabolic_cost.sum(dtype=np.float64)),
                next_state=matter,
            )
        )
    validate_equations(tuple(equations), horizon)
    final_mass = _matter_total(matter)
    return {
        "environment": environment.name,
        "variant": label,
        "packet": list(packet),
        "initial_matter_sha256": initial_hash,
        "initial_mass": initial_mass,
        "initial_resource_total": float(resource_field.sum(dtype=np.float64)),
        "resource_field_sha256": resource_field_sha256,
        "resource_consumed_total": consumed,
        "matter_growth_total": total_growth,
        "matter_metabolic_cost_total": total_metabolic_cost,
        "minimum_resource_demand_scale": minimum_demand_scale,
        "maximum_resource_demand_scale": maximum_demand_scale,
        "final_mass": final_mass,
        "final_mass_ratio": final_mass / initial_mass,
        "final_matter_sha256": matter.state_sha256,
        "final_parameter_sha256": parameters.state_sha256,
        "final_resource_sha256": resource.state_sha256,
        "maximum_resource_residual": max(abs(item.residual) for item in equations),
        "maximum_matter_residual": max(
            abs(item.matter_residual or 0.0) for item in equations
        ),
    }


def _resource_demand_scale(
    matter: WorldState,
    parameters: Any,
    specification: HeritableParameterSpec,
    *,
    affinity_parameter_name: str,
    effect_strength: float,
) -> np.ndarray:
    """Convert local affinity in [-1, 1] to a non-negative uptake multiplier."""

    try:
        affinity_index = specification.names.index(affinity_parameter_name)
    except ValueError as error:
        raise ValueError("resource affinity parameter is not declared") from error
    if effect_strength == 0:
        return np.ones(matter.fields.shape[1:], dtype=np.float32)
    density = matter.fields.sum(axis=0, dtype=np.float32)
    values = parameters.values(matter, specification)[affinity_index]
    weighted = (values * matter.fields).sum(axis=0, dtype=np.float32)
    local_affinity = np.divide(
        weighted,
        density,
        out=np.zeros_like(density),
        where=density > 0,
    )
    scale = np.float32(1.0) + np.float32(effect_strength) * local_affinity
    return np.ascontiguousarray(np.maximum(scale, 0.0), dtype=np.float32)


def _resource_disk(
    matter: WorldState, environment: SpatialResourceEnvironment
) -> np.ndarray:
    density = matter.fields.sum(axis=0, dtype=np.float64)
    center_y, center_x = _periodic_centroid(density)
    height, width = density.shape
    target_y = (center_y + environment.offset_y) % height
    target_x = (center_x + environment.offset_x) % width
    y, x = np.indices((height, width), dtype=np.float64)
    distance_y = np.minimum(abs(y - target_y), height - abs(y - target_y))
    distance_x = np.minimum(abs(x - target_x), width - abs(x - target_x))
    mask = distance_y**2 + distance_x**2 <= environment.radius**2
    return np.ascontiguousarray(mask, dtype=np.float32) * np.float32(
        environment.capacity
    )


def _matter_total(matter: WorldState) -> float:
    return float(matter.fields.sum(dtype=np.float64))


def _periodic_centroid(weights: np.ndarray) -> tuple[float, float]:
    values = np.asarray(weights, dtype=np.float64)
    total = float(values.sum())
    if values.ndim != 2 or total <= 0 or not np.isfinite(values).all():
        raise ValueError("common-garden matter needs finite positive density")
    result = []
    for axis, size in enumerate(values.shape):
        coordinates = np.arange(size, dtype=np.float64)
        marginal = values.sum(axis=1 - axis)
        angles = 2.0 * np.pi * coordinates / size
        sine = float(np.sum(marginal * np.sin(angles)))
        cosine = float(np.sum(marginal * np.cos(angles)))
        angle = math.atan2(sine, cosine) % (2.0 * math.pi)
        result.append(angle * size / (2.0 * math.pi))
    return result[0], result[1]


def _artifact_payloads(path: Path) -> dict[str, bytes]:
    with zipfile.ZipFile(path, "r") as archive:
        return {
            name: archive.read(name)
            for name in (
                "case.json",
                "run_spec.json",
                "functional_spec.json",
                "parameter_spec.json",
                "identity_spec.json",
                "lineage_spec.json",
            )
        }


def _json_object(payload: bytes, label: str) -> dict[str, Any]:
    try:
        values = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError(f"{label} must contain UTF-8 JSON") from error
    if not isinstance(values, dict):
        raise ValueError(f"{label} must be one JSON object")
    return values
