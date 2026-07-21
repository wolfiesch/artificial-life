"""Localized, mass-bound behavioral information for heredity experiments.

The parameter packet is stored as a numerator attached to each matter channel.
Dividing that numerator by the colocated matter recovers the local parameter
value.  Moving numerator and matter through the same transport equation makes
the information travel with matter instead of living in an unrelated overlay.
"""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Mapping, Protocol

import numpy as np

from .contracts import WorldState

HERITABLE_PARAMETER_SCHEMA = "alien-garden-heritable-parameter-spec-v0.1"


def _canonical_json(values: object) -> bytes:
    return (
        json.dumps(values, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
        + "\n"
    ).encode("utf-8")


@dataclass(frozen=True, slots=True)
class ParameterBound:
    """One named behavioral value and its allowed numeric interval."""

    name: str
    minimum: float
    maximum: float

    def __post_init__(self) -> None:
        if not self.name or not self.name.isidentifier():
            raise ValueError("parameter name must be a non-empty identifier")
        if (
            not math.isfinite(self.minimum)
            or not math.isfinite(self.maximum)
            or self.minimum >= self.maximum
        ):
            raise ValueError("parameter bounds must be finite and ordered")

    def to_dict(self) -> dict[str, object]:
        return {"name": self.name, "minimum": self.minimum, "maximum": self.maximum}

    @classmethod
    def from_dict(cls, values: Mapping[str, Any]) -> ParameterBound:
        if set(values) != {"name", "minimum", "maximum"}:
            raise ValueError("parameter bound has unexpected or missing keys")
        return cls(
            name=str(values["name"]),
            minimum=float(values["minimum"]),
            maximum=float(values["maximum"]),
        )


@dataclass(frozen=True, slots=True)
class HeritableParameterSpec:
    """Versioned declaration for localized parameters and mutation limits."""

    parameters: tuple[ParameterBound, ...]
    maximum_mutation_delta: tuple[float, ...]
    matter_match_tolerance: float = 2e-5

    def __post_init__(self) -> None:
        object.__setattr__(self, "parameters", tuple(self.parameters))
        object.__setattr__(
            self, "maximum_mutation_delta", tuple(self.maximum_mutation_delta)
        )
        if not self.parameters or len(self.parameters) != len(
            self.maximum_mutation_delta
        ):
            raise ValueError("every heritable parameter needs one mutation bound")
        if len({item.name for item in self.parameters}) != len(self.parameters):
            raise ValueError("heritable parameter names must be unique")
        if any(
            not math.isfinite(value) or value < 0
            for value in self.maximum_mutation_delta
        ):
            raise ValueError("mutation bounds must be finite and non-negative")
        if not math.isfinite(self.matter_match_tolerance) or not (
            0 < self.matter_match_tolerance <= 1e-3
        ):
            raise ValueError("matter match tolerance must be in (0, 1e-3]")

    @property
    def names(self) -> tuple[str, ...]:
        return tuple(item.name for item in self.parameters)

    @property
    def document(self) -> bytes:
        return _canonical_json(self.to_dict())

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.document).hexdigest()

    def to_dict(self) -> dict[str, object]:
        return {
            "schema_version": HERITABLE_PARAMETER_SCHEMA,
            "parameters": [item.to_dict() for item in self.parameters],
            "maximum_mutation_delta": list(self.maximum_mutation_delta),
            "matter_match_tolerance": self.matter_match_tolerance,
        }

    @classmethod
    def from_dict(cls, values: Mapping[str, Any]) -> HeritableParameterSpec:
        if set(values) != {
            "schema_version",
            "parameters",
            "maximum_mutation_delta",
            "matter_match_tolerance",
        }:
            raise ValueError(
                "heritable parameter specification has unexpected or missing keys"
            )
        if values["schema_version"] != HERITABLE_PARAMETER_SCHEMA:
            raise ValueError("unsupported heritable parameter specification")
        result = cls(
            parameters=tuple(
                ParameterBound.from_dict(item) for item in values["parameters"]
            ),
            maximum_mutation_delta=tuple(
                float(value) for value in values["maximum_mutation_delta"]
            ),
            matter_match_tolerance=float(values["matter_match_tolerance"]),
        )
        if result.to_dict() != dict(values):
            raise ValueError("heritable parameter specification is not canonical")
        return result


def load_heritable_parameter_spec(path: str | Path) -> HeritableParameterSpec:
    """Load one strict localized behavioral-parameter declaration."""

    try:
        values = json.loads(Path(path).read_bytes())
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError(
            "heritable parameter specification must contain UTF-8 JSON"
        ) from error
    if not isinstance(values, dict):
        raise ValueError("heritable parameter specification must be a JSON object")
    return HeritableParameterSpec.from_dict(values)


@dataclass(frozen=True, slots=True)
class LocalizedParameterState:
    """Immutable parameter numerators bound to one exact matter state."""

    step: int
    matter_sha256: str
    numerators: np.ndarray
    specification_sha256: str

    def __post_init__(self) -> None:
        if self.step < 0:
            raise ValueError("parameter state step must be non-negative")
        if len(self.matter_sha256) != 64 or len(self.specification_sha256) != 64:
            raise ValueError("parameter state hashes must be SHA-256 values")
        numerators = np.ascontiguousarray(self.numerators, dtype=np.float32)
        if numerators.ndim != 4 or min(numerators.shape) < 1:
            raise ValueError(
                "parameter numerators must have shape [parameters, channels, height, width]"
            )
        if not np.isfinite(numerators).all():
            raise ValueError("parameter numerators must contain finite values")
        numerators.setflags(write=False)
        object.__setattr__(self, "numerators", numerators)

    @property
    def state_sha256(self) -> str:
        digest = hashlib.sha256()
        digest.update(str(self.step).encode("ascii"))
        digest.update(self.matter_sha256.encode("ascii"))
        digest.update(self.specification_sha256.encode("ascii"))
        digest.update(self.numerators.dtype.str.encode("ascii"))
        digest.update(_canonical_json(list(self.numerators.shape)))
        digest.update(self.numerators.tobytes(order="C"))
        return digest.hexdigest()

    def values(
        self, matter: WorldState, specification: HeritableParameterSpec
    ) -> np.ndarray:
        """Recover local parameter values after checking the bound matter state."""

        _validate_binding(self, matter, specification)
        values = np.divide(
            self.numerators,
            matter.fields[None, :, :, :],
            out=np.zeros_like(self.numerators),
            where=matter.fields[None, :, :, :] > 0,
        )
        return _validated_values(values, matter, specification)


@dataclass(frozen=True, slots=True)
class MutationRecord:
    """Hash-bound record of one bounded mutation inside a declared component."""

    component_id: str
    step: int
    mask_sha256: str
    requested_delta: tuple[float, ...]
    realized_delta: tuple[float, ...]
    before_state_sha256: str
    after_state_sha256: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "requested_delta", tuple(self.requested_delta))
        object.__setattr__(self, "realized_delta", tuple(self.realized_delta))
        if self.step < 0:
            raise ValueError("mutation step must be non-negative")
        hashes = (
            self.component_id,
            self.mask_sha256,
            self.before_state_sha256,
            self.after_state_sha256,
        )
        if any(len(value) != 64 for value in hashes):
            raise ValueError("mutation identities must be SHA-256 values")
        if len(self.requested_delta) != len(self.realized_delta):
            raise ValueError("mutation delta vectors must have equal length")

    def to_dict(self) -> dict[str, object]:
        return {
            "component_id": self.component_id,
            "step": self.step,
            "mask_sha256": self.mask_sha256,
            "requested_delta": list(self.requested_delta),
            "realized_delta": list(self.realized_delta),
            "before_state_sha256": self.before_state_sha256,
            "after_state_sha256": self.after_state_sha256,
        }

    @classmethod
    def from_dict(cls, values: Mapping[str, Any]) -> MutationRecord:
        expected = {
            "component_id",
            "step",
            "mask_sha256",
            "requested_delta",
            "realized_delta",
            "before_state_sha256",
            "after_state_sha256",
        }
        if set(values) != expected:
            raise ValueError("mutation record has unexpected or missing keys")
        return cls(
            component_id=str(values["component_id"]),
            step=int(values["step"]),
            mask_sha256=str(values["mask_sha256"]),
            requested_delta=tuple(float(item) for item in values["requested_delta"]),
            realized_delta=tuple(float(item) for item in values["realized_delta"]),
            before_state_sha256=str(values["before_state_sha256"]),
            after_state_sha256=str(values["after_state_sha256"]),
        )


Transport = Callable[[np.ndarray, np.ndarray], np.ndarray]


class BehavioralTransportEngine(Protocol):
    """Small engine surface needed for localized behavior experiments."""

    def affinity(self, fields: np.ndarray) -> np.ndarray: ...

    def flow(
        self, fields: np.ndarray, affinity: np.ndarray | None = None
    ) -> np.ndarray: ...

    def transport(self, fields: np.ndarray, velocity: np.ndarray) -> np.ndarray: ...


def initialize_parameter_state(
    matter: WorldState,
    packet: tuple[float, ...],
    specification: HeritableParameterSpec,
) -> LocalizedParameterState:
    """Attach one declared packet to every occupied unit of initial matter."""

    if len(packet) != len(specification.parameters):
        raise ValueError("initial packet does not match the parameter specification")
    for value, bound in zip(packet, specification.parameters, strict=True):
        if not math.isfinite(value) or not bound.minimum <= value <= bound.maximum:
            raise ValueError(f"initial {bound.name} falls outside its bounds")
    values = np.asarray(packet, dtype=np.float32)[:, None, None, None]
    numerators = values * matter.fields[None, :, :, :]
    return LocalizedParameterState(
        step=matter.step,
        matter_sha256=matter.state_sha256,
        numerators=numerators,
        specification_sha256=specification.sha256,
    )


def advance_behavioral_state(
    engine: BehavioralTransportEngine,
    matter: WorldState,
    parameters: LocalizedParameterState,
    specification: HeritableParameterSpec,
    *,
    mobility_parameter_name: str = "mobility",
    minimum_mobility_scale: float = 0.5,
    maximum_mobility_scale: float = 1.5,
) -> tuple[WorldState, LocalizedParameterState]:
    """Advance matter and its packet using packet-modulated local movement."""

    _validate_binding(parameters, matter, specification)
    affinity = engine.affinity(matter.fields)
    base_velocity = engine.flow(matter.fields, affinity)
    velocity = apply_mobility_parameter(
        base_velocity,
        matter,
        parameters,
        specification,
        parameter_name=mobility_parameter_name,
        minimum_scale=minimum_mobility_scale,
        maximum_scale=maximum_mobility_scale,
    )
    next_matter = WorldState(
        step=matter.step + 1,
        fields=engine.transport(matter.fields, velocity),
    )
    zeros = np.zeros_like(next_matter.fields)
    next_parameters = advance_parameter_state(
        parameters,
        matter,
        next_matter,
        next_matter,
        velocity,
        engine.transport,
        zeros,
        zeros,
        specification,
    )
    return next_matter, next_parameters


def advance_parameter_state(
    previous: LocalizedParameterState,
    previous_matter: WorldState,
    transported_matter: WorldState,
    next_matter: WorldState,
    velocity: np.ndarray,
    transport: Transport,
    growth: np.ndarray,
    metabolic_cost: np.ndarray,
    specification: HeritableParameterSpec,
) -> LocalizedParameterState:
    """Move information with matter, then copy/remove it with growth and cost."""

    _validate_binding(previous, previous_matter, specification)
    if not (
        transported_matter.step == next_matter.step == previous_matter.step + 1
        and previous_matter.fields.shape
        == transported_matter.fields.shape
        == next_matter.fields.shape
    ):
        raise ValueError("parameter advancement requires one aligned matter transition")
    for label, field in (("growth", growth), ("metabolic cost", metabolic_cost)):
        values = np.asarray(field, dtype=np.float64)
        if values.shape != next_matter.fields.shape or not np.isfinite(values).all():
            raise ValueError(f"{label} must be finite and matter-shaped")
        if np.any(values < 0):
            raise ValueError(f"{label} must be non-negative")
    expected_next = transported_matter.fields - metabolic_cost + growth
    if not np.allclose(
        expected_next,
        next_matter.fields,
        rtol=0.0,
        atol=specification.matter_match_tolerance,
    ):
        raise ValueError("matter growth and cost fields do not reconcile")

    transported_numerators = np.stack(
        [
            transport(
                np.maximum(
                    previous.numerators[index]
                    - np.float32(bound.minimum) * previous_matter.fields,
                    0.0,
                ),
                velocity,
            )
            + np.float32(bound.minimum) * transported_matter.fields
            for index, bound in enumerate(specification.parameters)
        ]
    )
    transported_values = np.divide(
        transported_numerators,
        transported_matter.fields[None, :, :, :],
        out=np.zeros_like(transported_numerators),
        where=transported_matter.fields[None, :, :, :] > 0,
    )
    retained_fraction = np.divide(
        np.maximum(transported_matter.fields - metabolic_cost, 0.0),
        transported_matter.fields,
        out=np.zeros_like(transported_matter.fields, dtype=np.float64),
        where=transported_matter.fields > 0,
    )
    numerators = (
        transported_numerators * retained_fraction[None, :, :, :]
        + transported_values * growth[None, :, :, :]
    )
    result = LocalizedParameterState(
        step=next_matter.step,
        matter_sha256=next_matter.state_sha256,
        numerators=numerators,
        specification_sha256=specification.sha256,
    )
    result.values(next_matter, specification)
    return result


def apply_mobility_parameter(
    velocity: np.ndarray,
    matter: WorldState,
    parameters: LocalizedParameterState,
    specification: HeritableParameterSpec,
    *,
    parameter_name: str = "mobility",
    minimum_scale: float = 0.5,
    maximum_scale: float = 1.5,
) -> np.ndarray:
    """Make one localized packet value change the matter's movement speed."""

    if not (0 < minimum_scale <= maximum_scale) or not all(
        math.isfinite(value) for value in (minimum_scale, maximum_scale)
    ):
        raise ValueError("mobility scale bounds must be finite, positive, and ordered")
    try:
        index = specification.names.index(parameter_name)
    except ValueError as error:
        raise ValueError(f"unknown mobility parameter: {parameter_name}") from error
    bound = specification.parameters[index]
    local = parameters.values(matter, specification)[index]
    fraction = (local - bound.minimum) / (bound.maximum - bound.minimum)
    scale = minimum_scale + np.clip(fraction, 0.0, 1.0) * (
        maximum_scale - minimum_scale
    )
    occupied = matter.fields > 0
    scale = np.where(occupied, scale, 1.0)
    source = np.asarray(velocity, dtype=np.float64)
    if source.shape != (matter.fields.shape[0], 2, *matter.fields.shape[1:]):
        raise ValueError("velocity must have shape [channels, 2, height, width]")
    return source * scale[:, None, :, :]


def component_packet(
    parameters: LocalizedParameterState,
    matter: WorldState,
    mask: np.ndarray,
    specification: HeritableParameterSpec,
) -> tuple[float, ...]:
    """Return the matter-weighted parameter packet inside one component mask."""

    _validate_binding(parameters, matter, specification)
    component_mask = np.asarray(mask, dtype=np.bool_)
    if component_mask.shape != matter.fields.shape[1:] or not component_mask.any():
        raise ValueError("component mask must be non-empty and match the world")
    support = float(matter.fields[:, component_mask].sum(dtype=np.float64))
    if support <= 0:
        raise ValueError("component mask contains no matter")
    return tuple(
        float(
            parameters.numerators[index, :, component_mask].sum(dtype=np.float64)
            / support
        )
        for index in range(len(specification.parameters))
    )


def mutate_component_packet(
    parameters: LocalizedParameterState,
    matter: WorldState,
    mask: np.ndarray,
    component_id: str,
    delta: tuple[float, ...],
    specification: HeritableParameterSpec,
) -> tuple[LocalizedParameterState, MutationRecord]:
    """Apply one bounded packet change only to matter inside a declared child."""

    if len(component_id) != 64:
        raise ValueError("mutation component_id must be a SHA-256 value")
    if len(delta) != len(specification.parameters):
        raise ValueError("mutation delta does not match the parameter specification")
    for value, maximum in zip(delta, specification.maximum_mutation_delta, strict=True):
        if not math.isfinite(value) or abs(value) > maximum:
            raise ValueError("requested mutation exceeds its declared bound")
    component_mask = np.asarray(mask, dtype=np.bool_)
    before_packet = component_packet(parameters, matter, component_mask, specification)
    values = parameters.values(matter, specification).copy()
    for index, (requested, bound) in enumerate(
        zip(delta, specification.parameters, strict=True)
    ):
        selected = values[index, :, component_mask]
        values[index, :, component_mask] = np.clip(
            selected + requested, bound.minimum, bound.maximum
        )
    numerators = values * matter.fields[None, :, :, :]
    result = LocalizedParameterState(
        step=parameters.step,
        matter_sha256=parameters.matter_sha256,
        numerators=numerators,
        specification_sha256=parameters.specification_sha256,
    )
    after_packet = component_packet(result, matter, component_mask, specification)
    mask_sha256 = hashlib.sha256(
        np.ascontiguousarray(component_mask).tobytes(order="C")
    ).hexdigest()
    record = MutationRecord(
        component_id=component_id,
        step=matter.step,
        mask_sha256=mask_sha256,
        requested_delta=delta,
        realized_delta=tuple(
            after - before
            for before, after in zip(before_packet, after_packet, strict=True)
        ),
        before_state_sha256=parameters.state_sha256,
        after_state_sha256=result.state_sha256,
    )
    return result, record


def _validate_binding(
    parameters: LocalizedParameterState,
    matter: WorldState,
    specification: HeritableParameterSpec,
) -> None:
    if (
        parameters.step != matter.step
        or parameters.matter_sha256 != matter.state_sha256
    ):
        raise ValueError("localized parameters do not bind this matter state")
    if parameters.specification_sha256 != specification.sha256:
        raise ValueError("localized parameters use a different specification")
    expected = (len(specification.parameters), *matter.fields.shape)
    if parameters.numerators.shape != expected:
        raise ValueError(f"parameter numerators must have shape {expected}")


def _validated_values(
    values: np.ndarray,
    matter: WorldState,
    specification: HeritableParameterSpec,
) -> np.ndarray:
    occupied = matter.fields > 0
    for index, bound in enumerate(specification.parameters):
        selected = values[index][occupied]
        if selected.size and (
            np.any(selected < bound.minimum - specification.matter_match_tolerance)
            or np.any(selected > bound.maximum + specification.matter_match_tolerance)
        ):
            raise ValueError(f"localized {bound.name} falls outside its bounds")
    return values
