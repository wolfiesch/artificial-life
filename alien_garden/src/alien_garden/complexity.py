"""Deterministic multi-axis measurements for large coordinated patterns.

The descriptor is an engineering search instrument over saved scientific state.
It does not establish biological modules, organismhood, or open-ended evolution.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any, Mapping, Sequence

import numpy as np

from .contracts import WorldState
from .exploration import load_archive
from .run_artifact import RunArtifact, read_run_artifact
from .trajectory import artifact_sha256

COMPLEXITY_DESCRIPTOR_SCHEMA = "alien-garden-complexity-descriptor-v0.2"
COMPLEXITY_INDEX_SCHEMA = "alien-garden-complexity-index-v0.1"
COMPLEXITY_COMPONENTS = (
    "macro_extent",
    "module_diversity",
    "multiscale_richness",
    "regional_channel_differentiation",
    "coordinated_dynamics",
    "temporal_sustainment",
)
COMPLEXITY_GATES = (
    "non_collapse",
    "large_enough",
    "non_uniform",
    "not_pixel_noise",
    "nontrivial_geometry",
    "meaningful_structure",
    "organized_activity",
    "sustained_activity",
    "sufficient_sampling",
)
GATE_THRESHOLDS: Mapping[str, float] = MappingProxyType(
    {
        "minimum_late_mass_ratio": 0.5,
        "minimum_macro_extent": 0.02,
        "maximum_cell_mass_fraction": 0.01,
        "minimum_density_coefficient_of_variation": 0.25,
        "maximum_finest_band_energy_fraction": 0.60,
        "minimum_boundary_shape_complexity": 0.30,
        "minimum_module_diversity": 0.05,
        "minimum_multiscale_richness": 0.15,
        "minimum_structured_late_checkpoints": 2.0,
        "minimum_coordinated_dynamics": 0.20,
        "minimum_total_coordinated_activity": 0.03,
        "minimum_sustained_transitions": 2.0,
        "minimum_transition_activity": 0.005,
        "minimum_temporal_sustainment": 0.55,
        "minimum_dynamic_transitions": 3.0,
        "minimum_late_checkpoints": 2.0,
    }
)
PROOF_BOUNDARY = (
    "Search descriptor over saved matter fields only. Candidate regions and "
    "coordinated changes are measurement proxies, not biological modules, organs, "
    "organismhood, reproduction, adaptation, evolution, or open-endedness."
)


def _canonical_json(values: Mapping[str, Any]) -> bytes:
    return (
        json.dumps(values, sort_keys=True, separators=(",", ":"), allow_nan=False)
        + "\n"
    ).encode("utf-8")


def _bounded(value: float) -> float:
    if not math.isfinite(value):
        raise ValueError("complexity measurement must be finite")
    return min(1.0, max(0.0, float(value)))


@dataclass(frozen=True, slots=True)
class ComplexityDescriptor:
    """Six independent axes plus explicit anti-gaming gates."""

    source_run_id: str
    final_state_sha256: str
    checkpoint_steps: tuple[int, ...]
    phase_schedule_sha256: str
    components: Mapping[str, float]
    measurements: Mapping[str, float]
    gates: Mapping[str, bool]

    def __post_init__(self) -> None:
        object.__setattr__(self, "checkpoint_steps", tuple(self.checkpoint_steps))
        components = {
            str(name): float(value) for name, value in self.components.items()
        }
        measurements = {
            str(name): float(value) for name, value in self.measurements.items()
        }
        gates = {str(name): bool(value) for name, value in self.gates.items()}
        if tuple(components) != COMPLEXITY_COMPONENTS:
            raise ValueError("complexity components must use the declared order")
        if tuple(gates) != COMPLEXITY_GATES:
            raise ValueError("complexity gates must use the declared order")
        if any(not 0.0 <= value <= 1.0 for value in components.values()):
            raise ValueError("complexity components must be finite values in [0, 1]")
        if any(not math.isfinite(value) for value in measurements.values()):
            raise ValueError("complexity measurements must be finite")
        if (
            len(self.source_run_id) != 64
            or len(self.final_state_sha256) != 64
            or len(self.phase_schedule_sha256) != 64
            or any(
                character not in "0123456789abcdef"
                for value in (
                    self.source_run_id,
                    self.final_state_sha256,
                    self.phase_schedule_sha256,
                )
                for character in value
            )
        ):
            raise ValueError("complexity identities must be lowercase SHA-256 values")
        if len(self.checkpoint_steps) < 2 or self.checkpoint_steps != tuple(
            sorted(set(self.checkpoint_steps))
        ):
            raise ValueError("complexity checkpoints must be unique and ordered")
        object.__setattr__(self, "components", MappingProxyType(components))
        object.__setattr__(self, "measurements", MappingProxyType(measurements))
        object.__setattr__(self, "gates", MappingProxyType(gates))

    @property
    def eligible(self) -> bool:
        return all(self.gates.values())

    @property
    def large_coordinated_interest(self) -> float:
        """Presentation sort value, deliberately not named a complexity score."""

        if not self.eligible:
            return 0.0
        extent = min(1.0, self.components["macro_extent"] / 0.10)
        structure = max(
            self.components["module_diversity"],
            self.components["multiscale_richness"],
        )
        product = (
            extent
            * structure
            * self.components["coordinated_dynamics"]
            * self.components["temporal_sustainment"]
        )
        return _bounded(product**0.25)

    @property
    def document(self) -> bytes:
        return _canonical_json(self.to_dict())

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.document).hexdigest()

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": COMPLEXITY_DESCRIPTOR_SCHEMA,
            "source_run_id": self.source_run_id,
            "final_state_sha256": self.final_state_sha256,
            "checkpoint_steps": list(self.checkpoint_steps),
            "phase_schedule_sha256": self.phase_schedule_sha256,
            "components": dict(self.components),
            "measurements": dict(self.measurements),
            "gates": dict(self.gates),
            "eligible": self.eligible,
            "large_coordinated_interest": self.large_coordinated_interest,
            "gate_thresholds": dict(GATE_THRESHOLDS),
            "proof_boundary": PROOF_BOUNDARY,
        }


def descriptor_from_artifact(artifact: RunArtifact) -> ComplexityDescriptor:
    """Measure one already-validated run artifact without using rendered pixels."""

    return descriptor_from_states(
        artifact.states,
        source_run_id=artifact.spec.run_id,
    )


def descriptor_from_states(
    states: Sequence[WorldState], *, source_run_id: str
) -> ComplexityDescriptor:
    """Measure normalized size, structure, channel roles, and coordinated change."""

    sequence = tuple(states)
    if len(sequence) < 2:
        raise ValueError("complexity analysis requires at least two checkpoints")
    shape = sequence[0].fields.shape
    if any(state.fields.shape != shape for state in sequence):
        raise ValueError("complexity checkpoints must share one world shape")
    steps = tuple(state.step for state in sequence)
    if steps != tuple(sorted(set(steps))):
        raise ValueError("complexity checkpoint steps must be unique and ordered")
    duration = steps[-1] - steps[0]
    if duration <= 0:
        raise ValueError("complexity analysis requires a positive duration")
    phases = np.asarray([(step - steps[0]) / duration for step in steps])
    phase_document = _canonical_json(
        {"normalized_checkpoint_phases": [float(value) for value in phases]}
    )
    phase_hash = hashlib.sha256(phase_document).hexdigest()

    densities = tuple(
        state.fields.astype(np.float64, copy=False).sum(axis=0) for state in sequence
    )
    masses = np.asarray([float(density.sum()) for density in densities])
    if np.any(masses <= 0.0):
        raise ValueError(
            "complexity analysis requires positive matter at every checkpoint"
        )
    probabilities = tuple(density / mass for density, mass in zip(densities, masses))
    late_indices = tuple(int(index) for index in np.flatnonzero(phases >= 0.25))
    transition_indices = tuple(
        index for index in range(len(sequence) - 1) if phases[index] >= 0.125
    )
    height, width = shape[1:]
    cell_count = height * width

    extents = np.asarray(
        [
            1.0 / (cell_count * float(np.square(probabilities[i]).sum()))
            for i in late_indices
        ]
    )
    module_values = np.asarray(
        [_module_diversity(probabilities[i]) for i in late_indices]
    )
    richness_and_noise = tuple(
        _multiscale_richness(probabilities[i]) for i in late_indices
    )
    richness_values = np.asarray([value[0] for value in richness_and_noise])
    finest_band_values = np.asarray([value[1] for value in richness_and_noise])
    differentiations = np.asarray(
        [_channel_differentiation(sequence[i].fields) for i in late_indices]
    )
    macro_extent = _phase_weighted_mean(extents, phases[list(late_indices)])
    module_diversity = _phase_weighted_mean(module_values, phases[list(late_indices)])
    multiscale_richness = _phase_weighted_mean(
        richness_values, phases[list(late_indices)]
    )
    channel_differentiation = _phase_weighted_mean(
        differentiations, phases[list(late_indices)]
    )

    activities: list[float] = []
    coordination: list[float] = []
    durations: list[float] = []
    for index in transition_indices:
        activity, coordinated = _coordinated_transition(
            probabilities[index], probabilities[index + 1]
        )
        activities.append(activity)
        coordination.append(coordinated)
        durations.append(float(phases[index + 1] - phases[index]))
    activity_values = np.asarray(activities, dtype=np.float64)
    coordination_values = np.asarray(coordination, dtype=np.float64)
    coordinated_values = activity_values * coordination_values
    coordinated_dynamics = (
        float(coordinated_values.sum() / activity_values.sum())
        if activity_values.sum() > 0.0
        else 0.0
    )
    temporal_sustainment = _temporal_sustainment(
        coordinated_values, np.asarray(durations, dtype=np.float64)
    )

    late_mass_ratio = float(np.mean(masses[list(late_indices)]) / masses[0])
    late_density_cv = float(
        np.mean(
            [
                densities[index].std() / densities[index].mean()
                for index in late_indices
                if densities[index].mean() > 0.0
            ]
        )
    )
    maximum_cell_fraction = float(
        max(probabilities[index].max(initial=0.0) for index in late_indices)
    )
    finest_band_fraction = float(np.mean(finest_band_values))
    boundary_shape_complexity = _phase_weighted_mean(
        np.asarray(
            [_boundary_shape_complexity(probabilities[i]) for i in late_indices]
        ),
        phases[list(late_indices)],
    )
    structured_late_checkpoints = float(
        np.count_nonzero(
            (module_values >= GATE_THRESHOLDS["minimum_module_diversity"])
            | (richness_values >= GATE_THRESHOLDS["minimum_multiscale_richness"])
        )
    )
    total_coordinated_activity = float(coordinated_values.sum())
    sustained_transitions = float(
        np.count_nonzero(
            coordinated_values >= GATE_THRESHOLDS["minimum_transition_activity"]
        )
    )
    components = {
        "macro_extent": _bounded(macro_extent),
        "module_diversity": _bounded(module_diversity),
        "multiscale_richness": _bounded(multiscale_richness),
        "regional_channel_differentiation": _bounded(channel_differentiation),
        "coordinated_dynamics": _bounded(coordinated_dynamics),
        "temporal_sustainment": _bounded(temporal_sustainment),
    }
    measurements = {
        "initial_mass": masses[0],
        "late_mass_ratio": late_mass_ratio,
        "maximum_cell_mass_fraction": maximum_cell_fraction,
        "late_density_coefficient_of_variation": late_density_cv,
        "finest_band_energy_fraction": finest_band_fraction,
        "boundary_shape_complexity": boundary_shape_complexity,
        "structured_late_checkpoints": structured_late_checkpoints,
        "total_coordinated_activity": total_coordinated_activity,
        "sustained_transition_count": sustained_transitions,
        "dynamic_transition_count": float(len(transition_indices)),
        "late_checkpoint_count": float(len(late_indices)),
        "world_height": float(height),
        "world_width": float(width),
        "channel_count": float(shape[0]),
    }
    gates = {
        "non_collapse": late_mass_ratio >= GATE_THRESHOLDS["minimum_late_mass_ratio"],
        "large_enough": macro_extent >= GATE_THRESHOLDS["minimum_macro_extent"]
        and maximum_cell_fraction <= GATE_THRESHOLDS["maximum_cell_mass_fraction"],
        "non_uniform": late_density_cv
        >= GATE_THRESHOLDS["minimum_density_coefficient_of_variation"],
        "not_pixel_noise": finest_band_fraction
        <= GATE_THRESHOLDS["maximum_finest_band_energy_fraction"],
        "nontrivial_geometry": boundary_shape_complexity
        >= GATE_THRESHOLDS["minimum_boundary_shape_complexity"],
        "meaningful_structure": structured_late_checkpoints
        >= GATE_THRESHOLDS["minimum_structured_late_checkpoints"],
        "organized_activity": coordinated_dynamics
        >= GATE_THRESHOLDS["minimum_coordinated_dynamics"]
        and total_coordinated_activity
        >= GATE_THRESHOLDS["minimum_total_coordinated_activity"],
        "sustained_activity": sustained_transitions
        >= GATE_THRESHOLDS["minimum_sustained_transitions"]
        and temporal_sustainment >= GATE_THRESHOLDS["minimum_temporal_sustainment"],
        "sufficient_sampling": len(transition_indices)
        >= GATE_THRESHOLDS["minimum_dynamic_transitions"]
        and len(late_indices) >= GATE_THRESHOLDS["minimum_late_checkpoints"],
    }
    return ComplexityDescriptor(
        source_run_id=source_run_id,
        final_state_sha256=sequence[-1].state_sha256,
        checkpoint_steps=steps,
        phase_schedule_sha256=phase_hash,
        components=components,
        measurements=measurements,
        gates=gates,
    )


def build_complexity_index(workspace: str | Path, output_path: str | Path) -> Path:
    """Build a no-clobber, hash-bound quality-diversity index for one expedition."""

    root = Path(workspace).resolve()
    archive_path = root / "archive.json"
    archive = load_archive(archive_path)
    records: list[dict[str, Any]] = []
    for record in archive.records:
        run_path = (root / record.run_path).resolve()
        if not run_path.is_relative_to(root) or not run_path.is_file():
            raise ValueError("complexity index references an unavailable run artifact")
        if artifact_sha256(run_path) != record.run_sha256:
            raise ValueError("complexity source run hash does not match its archive")
        descriptor = descriptor_from_artifact(read_run_artifact(run_path))
        records.append(
            {
                "candidate_id": record.candidate_id,
                "run_path": record.run_path,
                "run_sha256": record.run_sha256,
                "descriptor": descriptor.to_dict(),
                "descriptor_sha256": descriptor.sha256,
                "cell": _archive_cell(descriptor),
            }
        )
    champions: dict[str, dict[str, Any]] = {}
    for record in records:
        key = record["cell"]["cell_id"]
        incumbent = champions.get(key)
        if incumbent is None or _record_rank(record) > _record_rank(incumbent):
            champions[key] = record
    phase_schedules = sorted(
        {record["descriptor"]["phase_schedule_sha256"] for record in records}
    )
    document = {
        "schema_version": COMPLEXITY_INDEX_SCHEMA,
        "descriptor_schema_version": COMPLEXITY_DESCRIPTOR_SCHEMA,
        "source_archive_sha256": artifact_sha256(archive_path),
        "expedition_id": archive.expedition_id,
        "evaluated_count": archive.evaluated_count,
        "indexed_count": len(records),
        "eligible_count": sum(record["descriptor"]["eligible"] for record in records),
        "comparable_sampling": len(phase_schedules) <= 1,
        "phase_schedule_sha256": phase_schedules,
        "records": records,
        "champion_candidate_ids": [
            champions[key]["candidate_id"] for key in sorted(champions)
        ],
        "gate_thresholds": dict(GATE_THRESHOLDS),
        "proof_boundary": PROOF_BOUNDARY,
    }
    destination = Path(output_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    _write_no_clobber(destination, _canonical_json(document))
    return destination


def _phase_weighted_mean(values: np.ndarray, phases: np.ndarray) -> float:
    if values.size == 0:
        return 0.0
    if values.size == 1:
        return float(values[0])
    widths = np.diff(phases)
    area = float(np.sum(widths * (values[:-1] + values[1:]) * 0.5))
    duration = float(phases[-1] - phases[0])
    return area / duration if duration > 0.0 else float(values.mean())


def _module_diversity(probability: np.ndarray) -> float:
    cell_count = probability.size
    minimum_area = max(4, math.ceil(0.001 * cell_count))
    values: list[float] = []
    for multiplier in (2.0, 4.0, 8.0, 16.0):
        masses = []
        active = probability >= multiplier / cell_count
        for cells in _periodic_components(active):
            if len(cells) < minimum_area:
                continue
            mass = float(probability[cells[:, 0], cells[:, 1]].sum())
            if mass >= 0.01:
                masses.append(mass)
        if not masses:
            values.append(0.0)
            continue
        total = sum(masses)
        weights = np.asarray(masses) / total
        effective = math.exp(-float(np.sum(weights * np.log(weights))))
        values.append(_bounded((effective - 1.0) / 5.0) * min(1.0, total / 0.5))
    return float(np.mean(values))


def _periodic_components(mask: np.ndarray) -> tuple[np.ndarray, ...]:
    height, width = mask.shape
    seen = np.zeros_like(mask, dtype=bool)
    result: list[np.ndarray] = []
    for start_y, start_x in np.argwhere(mask):
        if seen[start_y, start_x]:
            continue
        stack = [(int(start_y), int(start_x))]
        seen[start_y, start_x] = True
        cells: list[tuple[int, int]] = []
        while stack:
            y, x = stack.pop()
            cells.append((y, x))
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    if dy == 0 and dx == 0:
                        continue
                    neighbor_y = (y + dy) % height
                    neighbor_x = (x + dx) % width
                    if (
                        mask[neighbor_y, neighbor_x]
                        and not seen[neighbor_y, neighbor_x]
                    ):
                        seen[neighbor_y, neighbor_x] = True
                        stack.append((neighbor_y, neighbor_x))
        result.append(np.asarray(cells, dtype=np.int64))
    return tuple(result)


def _periodic_gaussian(field: np.ndarray, sigma: float) -> np.ndarray:
    fy = np.fft.fftfreq(field.shape[0])[:, None]
    fx = np.fft.fftfreq(field.shape[1])[None, :]
    transfer = np.exp(-2.0 * math.pi**2 * sigma**2 * (fy**2 + fx**2))
    return np.fft.ifft2(np.fft.fft2(field) * transfer).real


def _multiscale_richness(probability: np.ndarray) -> tuple[float, float]:
    centered = probability - 1.0 / probability.size
    length = min(probability.shape)
    blurred = [
        _periodic_gaussian(centered, max(0.5, length * fraction))
        for fraction in (1 / 64, 1 / 32, 1 / 16, 1 / 8)
    ]
    bands = [centered - blurred[0]] + [
        left - right for left, right in zip(blurred[:-1], blurred[1:], strict=True)
    ]
    energies = np.asarray([float(np.square(band).sum()) for band in bands])
    total = float(energies.sum())
    if total <= 0.0:
        return 0.0, 0.0
    fractions = energies / total
    positive = fractions[fractions > 0.0]
    effective = math.exp(-float(np.sum(positive * np.log(positive))))
    return _bounded((effective - 1.0) / 3.0), float(fractions[0])


def _boundary_shape_complexity(probability: np.ndarray) -> float:
    """Measure departure from one smooth compact silhouette at a fixed threshold."""

    active = probability >= 4.0 / probability.size
    area = int(np.count_nonzero(active))
    if area == 0 or area == active.size:
        return 0.0
    perimeter = float(
        np.count_nonzero(active != np.roll(active, 1, axis=0))
        + np.count_nonzero(active != np.roll(active, 1, axis=1))
    )
    if perimeter <= 0.0:
        return 0.0
    isoperimetric_quotient = min(1.0, 4.0 * math.pi * area / perimeter**2)
    return _bounded(1.0 - isoperimetric_quotient)


def _channel_differentiation(fields: np.ndarray) -> float:
    values = np.asarray(fields, dtype=np.float64)
    total = float(values.sum())
    if total <= 0.0 or values.shape[0] <= 1:
        return 0.0
    sigma = max(0.5, min(values.shape[1:]) / 64)
    joint = np.stack([_periodic_gaussian(channel, sigma) for channel in values])
    joint = np.maximum(joint, 0.0)
    joint /= float(joint.sum())
    channel_marginal = joint.sum(axis=(1, 2))
    spatial_marginal = joint.sum(axis=0)
    channel_entropy = -float(
        np.sum(
            channel_marginal[channel_marginal > 0]
            * np.log(channel_marginal[channel_marginal > 0])
        )
    )
    if channel_entropy <= 0.0:
        return 0.0
    independent = channel_marginal[:, None, None] * spatial_marginal[None, :, :]
    positive = (joint > 0.0) & (independent > 0.0)
    mutual_information = float(
        np.sum(joint[positive] * np.log(joint[positive] / independent[positive]))
    )
    return _bounded(mutual_information / channel_entropy)


def _coordinated_transition(
    previous: np.ndarray, current: np.ndarray
) -> tuple[float, float]:
    activity = 0.5 * float(np.abs(current - previous).sum())
    if activity <= 0.0:
        return 0.0, 0.0
    correlation = np.fft.ifft2(
        np.conj(np.fft.fft2(previous)) * np.fft.fft2(current)
    ).real
    y, x = np.unravel_index(int(np.argmax(correlation)), correlation.shape)
    shifts = (
        (int(y), int(x)),
        (-int(y), -int(x)),
    )
    aligned_options = [np.roll(previous, shift, axis=(0, 1)) for shift in shifts]
    aligned = min(
        aligned_options, key=lambda value: float(np.abs(current - value).sum())
    )
    residual_activity = 0.5 * float(np.abs(current - aligned).sum())
    translation = _bounded((activity - residual_activity) / activity)
    residual = current - aligned
    spectrum = np.fft.fft2(residual)
    energy = np.abs(spectrum) ** 2
    fy = np.fft.fftfreq(previous.shape[0])[:, None]
    fx = np.fft.fftfreq(previous.shape[1])[None, :]
    radius = np.hypot(fy, fx)
    non_dc = radius > 0.0
    total_energy = float(energy[non_dc].sum())
    low_frequency = (
        float(energy[non_dc & (radius <= 1 / 8)].sum()) / total_energy
        if total_energy > 0.0
        else 0.0
    )
    coordination = 1.0 - (1.0 - translation) * (1.0 - low_frequency)
    return activity, _bounded(coordination)


def _temporal_sustainment(activity: np.ndarray, durations: np.ndarray) -> float:
    total_activity = float(activity.sum())
    total_duration = float(durations.sum())
    if total_activity <= 0.0 or total_duration <= 0.0:
        return 0.0
    observed = activity / total_activity
    expected = durations / total_duration
    positive = observed > 0.0
    divergence = float(
        np.sum(observed[positive] * np.log(observed[positive] / expected[positive]))
    )
    return _bounded(math.exp(-divergence))


def _archive_cell(descriptor: ComplexityDescriptor) -> dict[str, Any]:
    extent = min(7, int(descriptor.components["macro_extent"] / 0.025))
    structure = max(
        descriptor.components["module_diversity"],
        descriptor.components["multiscale_richness"],
    )
    structure_bin = min(7, int(structure / 0.125))
    dynamics = min(7, int(descriptor.components["coordinated_dynamics"] / 0.125))
    return {
        "extent_bin": extent,
        "structure_bin": structure_bin,
        "dynamics_bin": dynamics,
        "cell_id": (
            f"extent-{extent:02d}-structure-{structure_bin:02d}-dynamics-{dynamics:02d}"
        ),
    }


def complexity_archive_cell(descriptor: ComplexityDescriptor) -> dict[str, Any]:
    """Return the frozen three-axis cell used by the v0.1 complexity index."""

    return _archive_cell(descriptor)


def complexity_distance(
    left: ComplexityDescriptor, right: ComplexityDescriptor
) -> float:
    """Return normalized Euclidean distance across all six declared axes."""

    return math.sqrt(
        sum(
            (left.components[name] - right.components[name]) ** 2
            for name in COMPLEXITY_COMPONENTS
        )
        / len(COMPLEXITY_COMPONENTS)
    )


def regional_channel_differentiation(state: WorldState) -> float:
    """Measure one state's smoothed spatial channel-role differentiation."""

    return _channel_differentiation(state.fields)


def _record_rank(record: Mapping[str, Any]) -> tuple[float | str, ...]:
    descriptor = record["descriptor"]
    return (
        float(descriptor["eligible"]),
        float(descriptor["large_coordinated_interest"]),
        float(descriptor["components"]["temporal_sustainment"]),
        str(record["candidate_id"]),
    )


def _write_no_clobber(path: Path, payload: bytes) -> None:
    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            prefix=f".{path.name}.", suffix=".tmp", dir=path.parent, delete=False
        ) as temporary:
            temporary.write(payload)
            temporary.flush()
            os.fsync(temporary.fileno())
            temporary_path = Path(temporary.name)
        os.link(temporary_path, path)
    except FileExistsError as error:
        raise FileExistsError(
            f"refusing to overwrite complexity index: {path}"
        ) from error
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
