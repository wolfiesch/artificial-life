"""Optional native backend, with a NumPy fallback.

`alien_garden.flow_lenia` stays the source of truth. This is a measured backend
in the sense `AGENTS.md` already uses for Metal, JAX, and MLX: faster, verified
against the reference, and never the definition of correctness.

It cannot be bit-exact. A different FFT implementation and a different summation
order diverge in the last bits, so the contract here is bounded divergence over
a fixed horizon rather than an identical state hash. Use `divergence_report` to
measure it for a given world before trusting a long run.
"""

from __future__ import annotations

import numpy as np

from alien_garden.contracts import WorldState
from alien_garden.flow_lenia import FlowLeniaConfig, FlowLeniaRule
from alien_garden.flow_lenia.kernels import radial_kernel

from .fast_engine import FastFlowLenia

try:  # pragma: no cover - presence depends on whether the crate was built
    import alien_garden_native as _native
except ImportError:  # pragma: no cover
    _native = None

NATIVE_AVAILABLE = _native is not None


class NativeFlowLenia:
    """Flow-Lenia stepping in Rust, with the same surface as the NumPy engines."""

    backend_name = "rust_native"

    def __init__(self, config: FlowLeniaConfig, rule: FlowLeniaRule) -> None:
        if _native is None:
            raise RuntimeError(
                "alien_garden_native is not installed; build native/ or use FastFlowLenia"
            )
        for spec in rule.kernels:
            if max(spec.source_channel, spec.target_channel) >= config.channels:
                raise ValueError("kernel channel falls outside the configured world")
        self.config = config
        self.rule = rule
        kernel_fields = [
            np.ascontiguousarray(
                radial_kernel(
                    config.height,
                    config.width,
                    max_radius=config.kernel_radius,
                    spec=spec,
                ),
                dtype=np.float64,
            )
            for spec in rule.kernels
        ]
        kernel_meta = [
            (
                spec.source_channel,
                spec.target_channel,
                float(spec.growth_center),
                float(spec.growth_width),
                float(spec.growth_weight),
            )
            for spec in rule.kernels
        ]
        self._engine = _native.NativeFlowLenia(
            config.height,
            config.width,
            config.channels,
            float(config.time_step),
            float(rule.temperature),
            float(rule.concentration_threshold),
            float(rule.concentration_power),
            kernel_fields,
            kernel_meta,
        )

    def step(self, state: WorldState) -> WorldState:
        """Advance one step."""

        fields = np.ascontiguousarray(state.fields, dtype=np.float64)
        result = self._engine.step(fields)
        return WorldState(
            step=state.step + 1,
            fields=np.ascontiguousarray(result, dtype=np.float32),
        )

    # The three methods below satisfy `heredity.BehavioralTransportEngine`.
    # Localized parameter fields need the stages separately, because they scale
    # the velocity by a per-cell mobility packet between flow and transport.
    # Without them the parameter path silently falls back to NumPy, which is
    # exactly where the speedup is worth the most.

    def affinity(self, fields: np.ndarray) -> np.ndarray:
        """Return the growth landscape per target channel."""

        return np.asarray(
            self._engine.affinity(np.ascontiguousarray(fields, dtype=np.float64))
        )

    def flow(
        self, fields: np.ndarray, affinity: np.ndarray | None = None
    ) -> np.ndarray:
        """Return the velocity field, computing affinity when not supplied."""

        landscape = (
            None if affinity is None
            else np.ascontiguousarray(affinity, dtype=np.float64)
        )
        return np.asarray(
            self._engine.flow(
                np.ascontiguousarray(fields, dtype=np.float64), landscape
            )
        )

    def transport(self, fields: np.ndarray, velocity: np.ndarray) -> np.ndarray:
        """Move matter through a supplied velocity field."""

        return np.asarray(
            self._engine.transport(
                np.ascontiguousarray(fields, dtype=np.float64),
                np.ascontiguousarray(velocity, dtype=np.float64),
            )
        )

    def run(self, initial: WorldState, steps: int) -> tuple[WorldState, ...]:
        """Return the initial state followed by every requested step."""

        if steps < 0:
            raise ValueError("steps must be non-negative")
        trajectory = [initial]
        for _ in range(steps):
            trajectory.append(self.step(trajectory[-1]))
        return tuple(trajectory)


def best_available(config: FlowLeniaConfig, rule: FlowLeniaRule):
    """Return the fastest engine that will actually run here."""

    if NATIVE_AVAILABLE:
        return NativeFlowLenia(config=config, rule=rule)
    return FastFlowLenia(config=config, rule=rule)


def divergence_report(
    config: FlowLeniaConfig,
    rule: FlowLeniaRule,
    initial: WorldState,
    steps: int,
) -> dict[str, float]:
    """Measure how far the native backend drifts from the NumPy reference."""

    reference = FastFlowLenia(config=config, rule=rule)
    native = NativeFlowLenia(config=config, rule=rule)
    reference_state = initial
    native_state = initial
    worst_relative = 0.0
    for _ in range(steps):
        reference_state = reference.step(reference_state)
        native_state = native.step(native_state)
        peak = max(float(reference_state.fields.max()), 1e-12)
        difference = float(
            np.abs(
                reference_state.fields.astype(np.float64)
                - native_state.fields.astype(np.float64)
            ).max()
        )
        worst_relative = max(worst_relative, difference / peak)

    reference_mass = float(reference_state.fields.sum(dtype=np.float64))
    native_mass = float(native_state.fields.sum(dtype=np.float64))
    return {
        "steps": float(steps),
        "worst_relative_cell": worst_relative,
        "final_relative_cell": difference / peak,
        "reference_mass": reference_mass,
        "native_mass": native_mass,
        "mass_relative_difference": abs(native_mass - reference_mass)
        / max(reference_mass, 1e-12),
    }


__all__ = [
    "NATIVE_AVAILABLE",
    "NativeFlowLenia",
    "best_available",
    "divergence_report",
]
