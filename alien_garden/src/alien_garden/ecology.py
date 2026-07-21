"""Deterministic scientific resource fields and pattern-persistence metrics.

This module is deliberately independent of visual state and of the Flow-Lenia
reference equation.  Resource dynamics are applied around that equation by the
experiment runner; rendering continues to consume only :class:`WorldState`.
"""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass, replace
from enum import StrEnum
from pathlib import Path
from typing import Any, Mapping

import numpy as np

from .contracts import WorldState

ECOLOGY_SPEC_SCHEMA_V1 = "alien-garden-resource-ecology-v0.1"
ECOLOGY_SPEC_SCHEMA = "alien-garden-resource-ecology-v0.2"
METRIC_DECLARATION_SCHEMA = "alien-garden-pattern-metrics-v0.1"
METRIC_RESULTS_SCHEMA = "alien-garden-pattern-metric-results-v0.1"
EQUATION_TOLERANCE = 1e-3


class ResourceCondition(StrEnum):
    """Declared causal role of a resource condition; not a biological claim."""

    UNCOUPLED_CONTROL = "uncoupled_control"
    INERT = "inert_resource"
    STATIC_CONSUMABLE = "static_consumable_resource"
    DYNAMIC_CONSUMABLE = "dynamic_consumable_resource"


@dataclass(frozen=True, slots=True)
class ResourceInput:
    """A spatially uniform scheduled input, in units per field cell."""

    step: int
    amount_per_cell: float

    def __post_init__(self) -> None:
        if self.step < 1:
            raise ValueError("resource input steps must be positive")
        if not math.isfinite(self.amount_per_cell) or self.amount_per_cell < 0:
            raise ValueError("resource input must be finite and non-negative")

    def to_dict(self) -> dict[str, Any]:
        return {"step": self.step, "amount_per_cell": self.amount_per_cell}

    @classmethod
    def from_dict(cls, values: Mapping[str, Any]) -> ResourceInput:
        _require_keys(values, {"step", "amount_per_cell"}, "resource input")
        return cls(
            step=int(values["step"]), amount_per_cell=float(values["amount_per_cell"])
        )


@dataclass(frozen=True, slots=True)
class EcologySpec:
    """Explicit, deterministic parameters for one resource condition."""

    condition: ResourceCondition
    resource: str
    input_schedule: tuple[ResourceInput, ...]
    consumable: bool
    regeneration_rate: float
    loss_rate: float
    consumption_rate: float
    capacity: float
    coupling_activation_step: int | None
    matter_growth_rate: float
    matter_growth_cap: float
    matter_metabolic_cost_rate: float = 0.0
    schema_version: str = ECOLOGY_SPEC_SCHEMA

    def __post_init__(self) -> None:
        object.__setattr__(self, "input_schedule", tuple(self.input_schedule))
        if not self.resource or not self.resource.isidentifier():
            raise ValueError("ecology resource must be an identifier")
        if tuple(item.step for item in self.input_schedule) != tuple(
            sorted(item.step for item in self.input_schedule)
        ):
            raise ValueError("resource input schedule must be ordered by step")
        finite_non_negative = (
            self.regeneration_rate,
            self.loss_rate,
            self.consumption_rate,
            self.capacity,
            self.matter_growth_rate,
            self.matter_growth_cap,
            self.matter_metabolic_cost_rate,
        )
        if any(not math.isfinite(value) or value < 0 for value in finite_non_negative):
            raise ValueError("ecology rates and bounds must be finite and non-negative")
        if self.regeneration_rate > 1 or self.loss_rate > 1:
            raise ValueError("regeneration and loss rates must be at most one")
        if self.matter_metabolic_cost_rate > 1:
            raise ValueError("matter metabolic cost rate must be at most one")
        if (
            self.coupling_activation_step is not None
            and self.coupling_activation_step < 1
        ):
            raise ValueError("coupling activation step must be positive")
        if not self.consumable and self.consumption_rate != 0:
            raise ValueError("non-consumable resources must have zero consumption rate")
        if (
            self.matter_growth_rate or self.matter_metabolic_cost_rate
        ) and self.coupling_activation_step is None:
            raise ValueError(
                "matter growth or metabolic cost requires an explicit coupling activation step"
            )
        if self.schema_version not in {ECOLOGY_SPEC_SCHEMA_V1, ECOLOGY_SPEC_SCHEMA}:
            raise ValueError("unsupported ecology specification schema_version")
        if (
            self.schema_version == ECOLOGY_SPEC_SCHEMA_V1
            and self.matter_metabolic_cost_rate != 0
        ):
            raise ValueError(
                "v0.1 ecology specifications cannot declare metabolic cost"
            )

    @classmethod
    def disabled(cls) -> EcologySpec:
        return cls(
            condition=ResourceCondition.UNCOUPLED_CONTROL,
            resource="resource",
            input_schedule=(),
            consumable=False,
            regeneration_rate=0.0,
            loss_rate=0.0,
            consumption_rate=0.0,
            capacity=0.0,
            coupling_activation_step=None,
            matter_growth_rate=0.0,
            matter_growth_cap=0.0,
            matter_metabolic_cost_rate=0.0,
        )

    def to_dict(self) -> dict[str, Any]:
        values = {
            "schema_version": self.schema_version,
            "condition": self.condition.value,
            "resource": self.resource,
            "input_schedule": [item.to_dict() for item in self.input_schedule],
            "consumable": self.consumable,
            "regeneration_rate": self.regeneration_rate,
            "loss_rate": self.loss_rate,
            "consumption_rate": self.consumption_rate,
            "capacity": self.capacity,
            "coupling_activation_step": self.coupling_activation_step,
            "matter_growth_rate": self.matter_growth_rate,
            "matter_growth_cap": self.matter_growth_cap,
        }
        if self.schema_version == ECOLOGY_SPEC_SCHEMA:
            values["matter_metabolic_cost_rate"] = self.matter_metabolic_cost_rate
        return values

    @classmethod
    def from_dict(cls, values: Mapping[str, Any]) -> EcologySpec:
        schema_version = str(values.get("schema_version", ""))
        expected = {
            "schema_version",
            "condition",
            "resource",
            "input_schedule",
            "consumable",
            "regeneration_rate",
            "loss_rate",
            "consumption_rate",
            "capacity",
            "coupling_activation_step",
            "matter_growth_rate",
            "matter_growth_cap",
        }
        if schema_version == ECOLOGY_SPEC_SCHEMA:
            expected.add("matter_metabolic_cost_rate")
        elif schema_version != ECOLOGY_SPEC_SCHEMA_V1:
            raise ValueError("unsupported ecology specification schema_version")
        _require_keys(values, expected, "ecology specification")
        activation = values["coupling_activation_step"]
        return cls(
            condition=ResourceCondition(str(values["condition"])),
            resource=str(values["resource"]),
            input_schedule=tuple(
                ResourceInput.from_dict(item) for item in values["input_schedule"]
            ),
            consumable=bool(values["consumable"]),
            regeneration_rate=float(values["regeneration_rate"]),
            loss_rate=float(values["loss_rate"]),
            consumption_rate=float(values["consumption_rate"]),
            capacity=float(values["capacity"]),
            coupling_activation_step=None if activation is None else int(activation),
            matter_growth_rate=float(values["matter_growth_rate"]),
            matter_growth_cap=float(values["matter_growth_cap"]),
            matter_metabolic_cost_rate=float(
                values.get("matter_metabolic_cost_rate", 0.0)
            ),
            schema_version=schema_version,
        )


@dataclass(frozen=True, slots=True)
class ResourceFieldState:
    """One immutable resource field at the same step as a scientific world state."""

    step: int
    field: np.ndarray

    def __post_init__(self) -> None:
        if self.step < 0:
            raise ValueError("resource state step must be non-negative")
        field = np.array(self.field, dtype=np.float32, order="C", copy=True)
        if field.ndim != 2 or min(field.shape) < 1:
            raise ValueError("resource field must have positive [height, width] shape")
        if not np.isfinite(field).all() or np.any(field < 0):
            raise ValueError("resource field must be finite and non-negative")
        field.setflags(write=False)
        object.__setattr__(self, "field", field)

    @property
    def total(self) -> float:
        return float(self.field.sum(dtype=np.float64))

    @property
    def state_sha256(self) -> str:
        digest = hashlib.sha256()
        digest.update(str(self.step).encode("ascii"))
        digest.update(self.field.dtype.str.encode("utf-8"))
        digest.update(
            json.dumps(self.field.shape, separators=(",", ":")).encode("utf-8")
        )
        digest.update(self.field.tobytes(order="C"))
        return digest.hexdigest()


@dataclass(frozen=True, slots=True)
class ResourceEquation:
    """Auditable totals for one transition ``step - 1 -> step``."""

    step: int
    previous_state_sha256: str
    next_state_sha256: str
    previous_total: float
    input_total: float
    regeneration_total: float
    consumption_total: float
    loss_total: float
    next_total: float
    tolerance: float = EQUATION_TOLERANCE
    previous_matter_total: float | None = None
    transported_matter_total: float | None = None
    matter_growth_total: float | None = None
    matter_metabolic_cost_total: float | None = None
    next_matter_total: float | None = None

    def __post_init__(self) -> None:
        if self.step < 1:
            raise ValueError("resource equation step must be positive")
        values = (
            self.previous_total,
            self.input_total,
            self.regeneration_total,
            self.consumption_total,
            self.loss_total,
            self.next_total,
            self.tolerance,
        )
        if any(not math.isfinite(value) or value < 0 for value in values):
            raise ValueError("resource equation values must be finite and non-negative")
        if len(self.previous_state_sha256) != 64 or len(self.next_state_sha256) != 64:
            raise ValueError("resource equation state hashes must be SHA-256 values")
        if abs(self.next_total - self.expected_next_total) > self.tolerance:
            raise ValueError("resource equation totals do not reconcile")
        matter_values = (
            self.previous_matter_total,
            self.transported_matter_total,
            self.matter_growth_total,
            self.matter_metabolic_cost_total,
            self.next_matter_total,
        )
        if any(value is None for value in matter_values):
            if any(value is not None for value in matter_values):
                raise ValueError(
                    "matter equation values must be all present or all absent"
                )
        else:
            present = tuple(
                float(value) for value in matter_values if value is not None
            )
            if any(not math.isfinite(value) or value < 0 for value in present):
                raise ValueError(
                    "matter equation values must be finite and non-negative"
                )
            if abs(self.matter_transport_residual or 0.0) > self.tolerance:
                raise ValueError("Flow-Lenia transport does not conserve matter")
            if abs(self.matter_residual or 0.0) > self.tolerance:
                raise ValueError("matter growth and metabolic cost do not reconcile")

    @property
    def expected_next_total(self) -> float:
        return (
            self.previous_total
            + self.input_total
            + self.regeneration_total
            - self.consumption_total
            - self.loss_total
        )

    @property
    def residual(self) -> float:
        return self.next_total - self.expected_next_total

    @property
    def matter_accounting_available(self) -> bool:
        return self.previous_matter_total is not None

    @property
    def matter_transport_residual(self) -> float | None:
        if not self.matter_accounting_available:
            return None
        assert self.transported_matter_total is not None
        assert self.previous_matter_total is not None
        return self.transported_matter_total - self.previous_matter_total

    @property
    def expected_next_matter_total(self) -> float | None:
        if not self.matter_accounting_available:
            return None
        assert self.transported_matter_total is not None
        assert self.matter_growth_total is not None
        assert self.matter_metabolic_cost_total is not None
        return (
            self.transported_matter_total
            + self.matter_growth_total
            - self.matter_metabolic_cost_total
        )

    @property
    def matter_residual(self) -> float | None:
        expected = self.expected_next_matter_total
        if expected is None:
            return None
        assert self.next_matter_total is not None
        return self.next_matter_total - expected

    def with_matter_accounting(
        self,
        *,
        previous: WorldState,
        transported: WorldState,
        growth_total: float,
        metabolic_cost_total: float,
        next_state: WorldState,
    ) -> ResourceEquation:
        """Attach the matter-side balance for the same transition."""

        if not (previous.step + 1 == transported.step == next_state.step == self.step):
            raise ValueError("matter accounting states must match the equation step")
        return replace(
            self,
            previous_matter_total=_matter_total(previous),
            transported_matter_total=_matter_total(transported),
            matter_growth_total=float(growth_total),
            matter_metabolic_cost_total=float(metabolic_cost_total),
            next_matter_total=_matter_total(next_state),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "step": self.step,
            "previous_state_sha256": self.previous_state_sha256,
            "next_state_sha256": self.next_state_sha256,
            "previous_total": self.previous_total,
            "input_total": self.input_total,
            "regeneration_total": self.regeneration_total,
            "consumption_total": self.consumption_total,
            "loss_total": self.loss_total,
            "next_total": self.next_total,
            "tolerance": self.tolerance,
            "residual": self.residual,
            "previous_matter_total": self.previous_matter_total,
            "transported_matter_total": self.transported_matter_total,
            "matter_growth_total": self.matter_growth_total,
            "matter_metabolic_cost_total": self.matter_metabolic_cost_total,
            "next_matter_total": self.next_matter_total,
            "matter_transport_residual": self.matter_transport_residual,
            "matter_residual": self.matter_residual,
        }

    @classmethod
    def from_dict(cls, values: Mapping[str, Any]) -> ResourceEquation:
        legacy = {
            "step",
            "previous_state_sha256",
            "next_state_sha256",
            "previous_total",
            "input_total",
            "regeneration_total",
            "consumption_total",
            "loss_total",
            "next_total",
            "tolerance",
            "residual",
        }
        matter = {
            "previous_matter_total",
            "transported_matter_total",
            "matter_growth_total",
            "matter_metabolic_cost_total",
            "next_matter_total",
            "matter_transport_residual",
            "matter_residual",
        }
        keys = frozenset(values)
        if keys not in {frozenset(legacy), frozenset(legacy | matter)}:
            raise ValueError("resource equation has unexpected or missing keys")
        has_matter = keys == frozenset(legacy | matter)

        def optional_float(name: str) -> float | None:
            value = values[name] if has_matter else None
            return None if value is None else float(value)

        result = cls(
            step=int(values["step"]),
            previous_state_sha256=str(values["previous_state_sha256"]),
            next_state_sha256=str(values["next_state_sha256"]),
            previous_total=float(values["previous_total"]),
            input_total=float(values["input_total"]),
            regeneration_total=float(values["regeneration_total"]),
            consumption_total=float(values["consumption_total"]),
            loss_total=float(values["loss_total"]),
            next_total=float(values["next_total"]),
            tolerance=float(values["tolerance"]),
            previous_matter_total=optional_float("previous_matter_total"),
            transported_matter_total=optional_float("transported_matter_total"),
            matter_growth_total=optional_float("matter_growth_total"),
            matter_metabolic_cost_total=optional_float("matter_metabolic_cost_total"),
            next_matter_total=optional_float("next_matter_total"),
        )
        if float(values["residual"]) != result.residual:
            raise ValueError("resource equation residual does not match totals")
        if has_matter:
            for name, actual in (
                ("matter_transport_residual", result.matter_transport_residual),
                ("matter_residual", result.matter_residual),
            ):
                stored = values[name]
                if stored is None and actual is None:
                    continue
                if float(stored) != actual:
                    raise ValueError(f"resource equation {name} does not match totals")
        return result


class ResourceDynamics:
    """Pure NumPy implementation of declared per-step resource equations."""

    def __init__(self, spec: EcologySpec, shape: tuple[int, int]) -> None:
        self.spec = spec
        self.shape = shape
        self._inputs = {item.step: item.amount_per_cell for item in spec.input_schedule}

    def initial_state(self) -> ResourceFieldState:
        return ResourceFieldState(step=0, field=np.zeros(self.shape, dtype=np.float32))

    def advance(
        self,
        previous: ResourceFieldState,
        matter: WorldState,
        *,
        demand_scale: np.ndarray | None = None,
    ) -> tuple[ResourceFieldState, ResourceEquation, np.ndarray]:
        step = previous.step + 1
        if matter.step != previous.step or matter.fields.shape[1:] != self.shape:
            raise ValueError(
                "resource and matter states must describe the same world step"
            )
        input_field = np.full(self.shape, self._inputs.get(step, 0.0), dtype=np.float32)
        pre_capacity = previous.field + input_field
        overflow = np.maximum(pre_capacity - np.float32(self.spec.capacity), 0.0)
        pre_regeneration = pre_capacity - overflow
        regeneration = np.float32(self.spec.regeneration_rate) * np.maximum(
            np.float32(self.spec.capacity) - pre_regeneration, 0.0
        )
        available = pre_regeneration + regeneration
        if demand_scale is None:
            scale = np.ones(self.shape, dtype=np.float32)
        else:
            scale = np.asarray(demand_scale, dtype=np.float32)
            if scale.shape != self.shape:
                raise ValueError("resource demand scale must match the world shape")
            if not np.isfinite(scale).all() or np.any(scale < 0):
                raise ValueError(
                    "resource demand scale must be finite and non-negative"
                )
        demand = (
            np.float32(self.spec.consumption_rate)
            * matter.fields.sum(axis=0, dtype=np.float32)
            * scale
        )
        consumption = (
            np.minimum(available, demand)
            if self.spec.consumable
            else np.zeros_like(available)
        )
        after_consumption = available - consumption
        field_loss = np.float32(self.spec.loss_rate) * after_consumption
        next_field = after_consumption - field_loss
        next_state = ResourceFieldState(step=step, field=next_field)
        equation = ResourceEquation(
            step=step,
            previous_state_sha256=previous.state_sha256,
            next_state_sha256=next_state.state_sha256,
            previous_total=previous.total,
            input_total=_total(input_field),
            regeneration_total=_total(regeneration),
            consumption_total=_total(consumption),
            loss_total=_total(overflow) + _total(field_loss),
            next_total=next_state.total,
        )
        return next_state, equation, consumption

    def coupled_matter(
        self,
        previous: WorldState,
        transported: WorldState,
        consumption: np.ndarray,
    ) -> tuple[WorldState, float, float]:
        """Apply shared metabolic cost and resource-funded bounded growth."""

        next_state, growth, metabolic_cost = self.coupled_matter_fields(
            previous,
            transported,
            consumption,
        )
        return next_state, _total(growth), _total(metabolic_cost)

    def coupled_matter_fields(
        self,
        previous: WorldState,
        transported: WorldState,
        consumption: np.ndarray,
    ) -> tuple[WorldState, np.ndarray, np.ndarray]:
        """Return the next matter plus the exact local growth and cost fields."""

        if (
            self.spec.coupling_activation_step is None
            or transported.step < self.spec.coupling_activation_step
        ):
            zeros = np.zeros_like(transported.fields)
            return transported, zeros, zeros
        if (
            previous.step + 1 != transported.step
            or previous.fields.shape != transported.fields.shape
            or consumption.shape != self.shape
        ):
            raise ValueError(
                "matter metabolism inputs must describe one world transition"
            )
        metabolic_cost = (
            np.float32(self.spec.matter_metabolic_cost_rate) * transported.fields
        )
        growth_total_field = np.minimum(
            np.float32(self.spec.matter_growth_cap),
            np.float32(self.spec.matter_growth_rate) * consumption,
        )
        previous_density = previous.fields.sum(axis=0, dtype=np.float32)
        shares = np.divide(
            previous.fields,
            previous_density[None, :, :],
            out=np.zeros_like(previous.fields),
            where=previous_density[None, :, :] > 0,
        )
        growth = shares * growth_total_field[None, :, :]
        fields = transported.fields - metabolic_cost + growth
        next_state = WorldState(step=transported.step, fields=fields)
        return next_state, growth, metabolic_cost


def validate_equations(equations: tuple[ResourceEquation, ...], steps: int) -> None:
    """Validate complete ordered scalar reconciliation without a runner invocation."""

    if len(equations) != steps:
        raise ValueError("resource equation records must cover every simulation step")
    availability = {equation.matter_accounting_available for equation in equations}
    if len(availability) > 1:
        raise ValueError("matter accounting must cover all steps or no steps")
    for expected_step, equation in enumerate(equations, start=1):
        if equation.step != expected_step:
            raise ValueError("resource equation records must be consecutive")
        if expected_step > 1:
            previous = equations[expected_step - 2]
            if equation.previous_state_sha256 != previous.next_state_sha256:
                raise ValueError("resource equation state hashes are not continuous")
            if abs(equation.previous_total - previous.next_total) > equation.tolerance:
                raise ValueError("resource equation totals are not continuous")
            if equation.matter_accounting_available:
                assert equation.previous_matter_total is not None
                assert previous.next_matter_total is not None
                if (
                    abs(equation.previous_matter_total - previous.next_matter_total)
                    > equation.tolerance
                ):
                    raise ValueError("matter equation totals are not continuous")


@dataclass(frozen=True, slots=True)
class MetricDeclaration:
    """Versioned formula declaration for non-biological pattern persistence/collapse."""

    name: str
    checkpoint_policy: str
    persistence_threshold: float
    collapse_threshold: float

    def __post_init__(self) -> None:
        if (
            not self.name
            or self.checkpoint_policy != "initial_and_final_declared_checkpoints"
        ):
            raise ValueError("metric declaration has an unsupported checkpoint policy")
        if not 0 <= self.collapse_threshold <= self.persistence_threshold:
            raise ValueError(
                "metric thresholds must satisfy 0 <= collapse <= persistence"
            )

    @property
    def document(self) -> bytes:
        return _canonical_json(self.to_dict())

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.document).hexdigest()

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": METRIC_DECLARATION_SCHEMA,
            "name": self.name,
            "subject": "pattern persistence/collapse",
            "checkpoint_policy": self.checkpoint_policy,
            "metrics": [
                {
                    "name": "mass_persistence_ratio",
                    "formula": (
                        "0 if sum(initial_matter_fields) == 0 else "
                        "sum(final_matter_fields) / sum(initial_matter_fields)"
                    ),
                    "direction": "higher_is_more_persistent",
                },
                {
                    "name": "pattern_persistence",
                    "formula": "mass_persistence_ratio >= persistence_threshold",
                    "direction": "true_means_persistent",
                    "threshold": self.persistence_threshold,
                },
                {
                    "name": "pattern_collapse",
                    "formula": "mass_persistence_ratio <= collapse_threshold",
                    "direction": "true_means_collapse",
                    "threshold": self.collapse_threshold,
                },
            ],
        }

    @classmethod
    def from_dict(cls, values: Mapping[str, Any]) -> MetricDeclaration:
        _require_keys(
            values,
            {"schema_version", "name", "subject", "checkpoint_policy", "metrics"},
            "metric declaration",
        )
        if values["schema_version"] != METRIC_DECLARATION_SCHEMA:
            raise ValueError("unsupported metric declaration schema_version")
        if values["subject"] != "pattern persistence/collapse":
            raise ValueError(
                "metric declaration subject must be pattern persistence/collapse"
            )
        metrics = values["metrics"]
        if not isinstance(metrics, list) or len(metrics) != 3:
            raise ValueError("metric declaration must contain exactly three metrics")
        ratio, persistence, collapse = metrics
        expected_ratio = {
            "name": "mass_persistence_ratio",
            "formula": (
                "0 if sum(initial_matter_fields) == 0 else "
                "sum(final_matter_fields) / sum(initial_matter_fields)"
            ),
            "direction": "higher_is_more_persistent",
        }
        expected_persistence = {
            "name": "pattern_persistence",
            "formula": "mass_persistence_ratio >= persistence_threshold",
            "direction": "true_means_persistent",
        }
        expected_collapse = {
            "name": "pattern_collapse",
            "formula": "mass_persistence_ratio <= collapse_threshold",
            "direction": "true_means_collapse",
        }
        if {key: ratio.get(key) for key in expected_ratio} != expected_ratio:
            raise ValueError("metric declaration ratio formula is unsupported")
        if {
            key: persistence.get(key) for key in expected_persistence
        } != expected_persistence:
            raise ValueError("metric declaration persistence formula is unsupported")
        if {key: collapse.get(key) for key in expected_collapse} != expected_collapse:
            raise ValueError("metric declaration collapse formula is unsupported")
        return cls(
            name=str(values["name"]),
            checkpoint_policy=str(values["checkpoint_policy"]),
            persistence_threshold=float(persistence["threshold"]),
            collapse_threshold=float(collapse["threshold"]),
        )


@dataclass(frozen=True, slots=True)
class MetricResults:
    """Deterministic results under one immutable metric declaration."""

    declaration_sha256: str
    initial_mass: float
    final_mass: float
    mass_persistence_ratio: float
    pattern_persistence: bool
    pattern_collapse: bool

    def __post_init__(self) -> None:
        if len(self.declaration_sha256) != 64:
            raise ValueError("metric declaration hash must be SHA-256")
        if any(
            not math.isfinite(value) or value < 0
            for value in (
                self.initial_mass,
                self.final_mass,
                self.mass_persistence_ratio,
            )
        ):
            raise ValueError("metric results must be finite and non-negative")

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": METRIC_RESULTS_SCHEMA,
            "metric_declaration_sha256": self.declaration_sha256,
            "initial_mass": self.initial_mass,
            "final_mass": self.final_mass,
            "mass_persistence_ratio": self.mass_persistence_ratio,
            "pattern_persistence": self.pattern_persistence,
            "pattern_collapse": self.pattern_collapse,
        }

    @classmethod
    def from_dict(cls, values: Mapping[str, Any]) -> MetricResults:
        _require_keys(
            values,
            {
                "schema_version",
                "metric_declaration_sha256",
                "initial_mass",
                "final_mass",
                "mass_persistence_ratio",
                "pattern_persistence",
                "pattern_collapse",
            },
            "metric results",
        )
        if values["schema_version"] != METRIC_RESULTS_SCHEMA:
            raise ValueError("unsupported metric results schema_version")
        return cls(
            declaration_sha256=str(values["metric_declaration_sha256"]),
            initial_mass=float(values["initial_mass"]),
            final_mass=float(values["final_mass"]),
            mass_persistence_ratio=float(values["mass_persistence_ratio"]),
            pattern_collapse=bool(values["pattern_collapse"]),
            pattern_persistence=bool(values["pattern_persistence"]),
        )


def compute_metrics(
    declaration: MetricDeclaration, states: tuple[WorldState, ...]
) -> MetricResults:
    """Compute declared persistence/collapse metrics from immutable matter states."""

    if len(states) < 2:
        raise ValueError("pattern metrics require initial and final checkpoints")
    initial_mass = float(states[0].fields.sum(dtype=np.float64))
    final_mass = float(states[-1].fields.sum(dtype=np.float64))
    ratio = 0.0 if initial_mass == 0 else final_mass / initial_mass
    return MetricResults(
        declaration_sha256=declaration.sha256,
        initial_mass=initial_mass,
        final_mass=final_mass,
        mass_persistence_ratio=ratio,
        pattern_collapse=ratio <= declaration.collapse_threshold,
        pattern_persistence=ratio >= declaration.persistence_threshold,
    )


def load_metric_declaration(path: str | Path) -> MetricDeclaration:
    """Parse a metric declaration file before a cohort can execute."""

    try:
        values = json.loads(Path(path).read_bytes())
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError("metric declaration must contain UTF-8 JSON") from error
    if not isinstance(values, dict):
        raise ValueError("metric declaration must be a JSON object")
    return MetricDeclaration.from_dict(values)


def default_metric_declaration() -> MetricDeclaration:
    """Stable fallback for direct runs that do not declare a cohort configuration."""

    return MetricDeclaration(
        name="default-pattern-persistence-v0.1",
        checkpoint_policy="initial_and_final_declared_checkpoints",
        persistence_threshold=0.9,
        collapse_threshold=0.05,
    )


def scientific_state_sha256(matter: WorldState, resource: ResourceFieldState) -> str:
    if matter.step != resource.step:
        raise ValueError("scientific state hashes require matching simulation steps")
    return hashlib.sha256(
        f"{matter.state_sha256}:{resource.state_sha256}".encode("ascii")
    ).hexdigest()


def _total(field: np.ndarray) -> float:
    return float(field.sum(dtype=np.float64))


def _matter_total(state: WorldState) -> float:
    return float(state.fields.sum(dtype=np.float64))


def _canonical_json(values: Mapping[str, Any]) -> bytes:
    return (json.dumps(values, sort_keys=True, separators=(",", ":")) + "\n").encode(
        "utf-8"
    )


def _require_keys(values: Mapping[str, Any], expected: set[str], label: str) -> None:
    if set(values) != expected:
        raise ValueError(f"{label} keys must be exactly {sorted(expected)}")
