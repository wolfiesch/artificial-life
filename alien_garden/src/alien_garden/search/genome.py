"""The parameter space the old expedition never explored.

`default_expedition.json` mutated exactly three scalars: `initial_state.amplitude`,
`rule.concentration_threshold`, and `rule.temperature`. Every kernel stayed
pinned at the reference values for all 96 evaluations, so the search could only
ever wander a three-dimensional slice around one hand-found case.

This genome exposes the kernel parameters as well, plus seed asymmetry, which
was the single strongest effect in the reachability spike: eleven of the top
twelve movers used an asymmetric seed, and the unmodified reference rule travels
1.63 cells with one versus under 0.43 with a symmetric one.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from typing import Any

import numpy as np

from alien_garden.contracts import WorldState
from alien_garden.flow_lenia import FlowLeniaConfig, FlowLeniaRule, KernelSpec
from alien_garden.reference_case import ReferenceCase

# Bounds mirror the validation in flow_lenia/kernels.py and reference.py.
BOUNDS: dict[str, tuple[float, float]] = {
    "radius_scale": (0.15, 1.0),
    "ring_center": (0.05, 0.98),
    "ring_width": (0.02, 0.30),
    "ring_weight": (0.05, 1.0),
    "growth_center": (0.05, 0.45),
    "growth_width": (0.02, 0.20),
    "growth_weight": (0.05, 1.0),
    "temperature": (0.20, 1.40),
    "concentration_threshold": (0.50, 1.60),
    "concentration_power": (1.00, 3.00),
    "amplitude": (0.20, 0.75),
    "asymmetry": (0.0, 1.0),
}


def _clamp(value: float, key: str) -> float:
    low, high = BOUNDS[key]
    return float(min(max(value, low), high))


@dataclass(frozen=True, slots=True)
class Genome:
    """A complete searchable specification for one candidate world."""

    rule: FlowLeniaRule
    patch_size: int
    amplitude: float
    asymmetry: float
    asymmetry_angle: float

    @classmethod
    def from_case(cls, case: ReferenceCase) -> Genome:
        """Start from a curated case, which is a known-survivable point."""

        return cls(
            rule=case.rule,
            patch_size=case.patch_size,
            amplitude=_clamp(case.initial_amplitude, "amplitude"),
            asymmetry=0.0,
            asymmetry_angle=0.0,
        )

    def with_random_seeding(self, generator: np.random.Generator) -> Genome:
        """Return this genome with freshly drawn seed asymmetry.

        Seed asymmetry was the strongest single effect in the reachability
        spike, so exploration restarts sample it across its whole range instead
        of random-walking up from zero over many generations.
        """

        return replace(
            self,
            asymmetry=float(generator.uniform(*BOUNDS["asymmetry"])),
            asymmetry_angle=float(generator.uniform(0.0, 2.0 * math.pi)),
        )

    def mutated_rule(
        self, generator: np.random.Generator, scale: float
    ) -> FlowLeniaRule:
        """Return a gaussian perturbation of the physics only.

        The multi-attractor search holds the seeding fixed while it mutates the
        rule, because its probe set is the experiment: the same probes have to
        be applied to every candidate rule for the resulting form counts to be
        comparable across the search.
        """

        def jitter(value: float, key: str) -> float:
            return _clamp(value * (1.0 + generator.normal(0.0, scale)), key)

        kernels = tuple(
            replace(
                spec,
                radius_scale=jitter(spec.radius_scale, "radius_scale"),
                ring_centers=tuple(
                    jitter(value, "ring_center") for value in spec.ring_centers
                ),
                ring_widths=tuple(
                    jitter(value, "ring_width") for value in spec.ring_widths
                ),
                ring_weights=tuple(
                    jitter(value, "ring_weight") for value in spec.ring_weights
                ),
                growth_center=jitter(spec.growth_center, "growth_center"),
                growth_width=jitter(spec.growth_width, "growth_width"),
                growth_weight=jitter(spec.growth_weight, "growth_weight"),
            )
            for spec in self.rule.kernels
        )
        return replace(
            self.rule,
            kernels=kernels,
            temperature=jitter(self.rule.temperature, "temperature"),
            concentration_threshold=jitter(
                self.rule.concentration_threshold, "concentration_threshold"
            ),
        )

    def mutated(self, generator: np.random.Generator, scale: float) -> Genome:
        """Return a gaussian perturbation of this genome.

        The spike found scale 0.15 produced almost every mover while 0.60 mostly
        destroyed the pattern, so callers should stay gentle.

        Draw order matches `mutated_rule` followed by the three seeding fields,
        so the motion expedition reproduces bit-for-bit across this split.
        """

        rule = self.mutated_rule(generator, scale)
        return Genome(
            rule=rule,
            patch_size=self.patch_size,
            amplitude=_clamp(
                self.amplitude * (1.0 + generator.normal(0.0, scale)), "amplitude"
            ),
            asymmetry=_clamp(
                self.asymmetry + generator.normal(0.0, scale), "asymmetry"
            ),
            asymmetry_angle=float(
                (self.asymmetry_angle + generator.normal(0.0, scale * math.pi))
                % (2.0 * math.pi)
            ),
        )

    def seeded_state(
        self, config: FlowLeniaConfig, seed: int
    ) -> WorldState:
        """Build the initial patch, optionally with a directional density ramp."""

        generator = np.random.default_rng(seed)
        size = min(self.patch_size, config.height, config.width)
        patch = generator.uniform(
            0.0, self.amplitude, size=(config.channels, size, size)
        )
        if self.asymmetry > 0.0:
            axis = np.linspace(-1.0, 1.0, size, dtype=np.float64)
            rows, columns = np.meshgrid(axis, axis, indexing="ij")
            projection = (
                math.cos(self.asymmetry_angle) * rows
                + math.sin(self.asymmetry_angle) * columns
            )
            ramp = 1.0 + self.asymmetry * projection
            patch = patch * np.clip(ramp, 0.05, 2.0)[None, :, :]
        fields = np.zeros(
            (config.channels, config.height, config.width), dtype=np.float32
        )
        top = config.height // 2 - size // 2
        left = config.width // 2 - size // 2
        fields[:, top : top + size, left : left + size] = patch.astype(np.float32)
        return WorldState(step=0, fields=np.ascontiguousarray(fields))

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serializable form for archives and tank cases."""

        return {
            "patch_size": self.patch_size,
            "amplitude": self.amplitude,
            "asymmetry": self.asymmetry,
            "asymmetry_angle": self.asymmetry_angle,
            "rule": {
                "temperature": self.rule.temperature,
                "concentration_threshold": self.rule.concentration_threshold,
                "concentration_power": self.rule.concentration_power,
                "kernels": [
                    {
                        "source_channel": spec.source_channel,
                        "target_channel": spec.target_channel,
                        "radius_scale": spec.radius_scale,
                        "ring_centers": list(spec.ring_centers),
                        "ring_weights": list(spec.ring_weights),
                        "ring_widths": list(spec.ring_widths),
                        "growth_center": spec.growth_center,
                        "growth_width": spec.growth_width,
                        "growth_weight": spec.growth_weight,
                    }
                    for spec in self.rule.kernels
                ],
            },
        }

    @classmethod
    def from_dict(cls, values: dict[str, Any]) -> Genome:
        """Rebuild a genome from its serialized form."""

        rule_values = values["rule"]
        kernels = tuple(
            KernelSpec(
                source_channel=int(entry["source_channel"]),
                target_channel=int(entry["target_channel"]),
                radius_scale=float(entry["radius_scale"]),
                ring_centers=tuple(float(v) for v in entry["ring_centers"]),
                ring_weights=tuple(float(v) for v in entry["ring_weights"]),
                ring_widths=tuple(float(v) for v in entry["ring_widths"]),
                growth_center=float(entry["growth_center"]),
                growth_width=float(entry["growth_width"]),
                growth_weight=float(entry["growth_weight"]),
            )
            for entry in rule_values["kernels"]
        )
        return cls(
            rule=FlowLeniaRule(
                kernels=kernels,
                temperature=float(rule_values["temperature"]),
                concentration_threshold=float(
                    rule_values["concentration_threshold"]
                ),
                concentration_power=float(rule_values["concentration_power"]),
            ),
            patch_size=int(values["patch_size"]),
            amplitude=float(values["amplitude"]),
            asymmetry=float(values["asymmetry"]),
            asymmetry_angle=float(values["asymmetry_angle"]),
        )


__all__ = ["BOUNDS", "Genome"]
