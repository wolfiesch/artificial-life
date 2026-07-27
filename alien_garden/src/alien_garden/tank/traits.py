"""Heritable traits carried by the matter, mutated when a body divides.

Every piece of this existed and none of it ran continuously. `heredity.py`
advects a per-cell parameter packet with the matter and lets it modulate
movement; `identity.py` detects divisions; the tank already tracks named
inhabitants. Wiring them together is what turns a fixed cast of bodies into a
population whose composition can change.

The selection pressure is deliberately the one already present rather than a new
mechanism. Stewardship drops nutrient blooms at random locations, so a lineage
that moves further samples more of the world, gains more mass, and divides more
often. `mobility` is exactly the trait `apply_mobility_parameter` already scales
movement by, so faster lineages spread their own packet.

What this establishes is narrow and worth stating plainly: matter carries a
value, the value changes movement, division copies it with bounded noise, and
differential division changes its distribution. That is variation, inheritance,
and differential reproduction of a **parameter**. It is not an organism, and a
component split is a shape observation, not biological reproduction.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from alien_garden.contracts import WorldState
from alien_garden.heredity import (
    HeritableParameterSpec,
    LocalizedParameterState,
    ParameterBound,
    initialize_parameter_state,
)
from alien_garden.lineage import SegmentedComponent

MOBILITY = "mobility"

# Matches the range `heredity.apply_mobility_parameter` scales movement over.
_MINIMUM_MOBILITY_SCALE = 0.5
_MAXIMUM_MOBILITY_SCALE = 1.5

# Below this a cell holds no meaningful matter, so dividing by it to recover a
# trait value produces noise rather than information.
_MINIMUM_CARRIER_MASS = 1.0e-9

DEFAULT_SPEC = HeritableParameterSpec(
    parameters=(ParameterBound(name=MOBILITY, minimum=0.20, maximum=1.40),),
    maximum_mutation_delta=(0.06,),
)


@dataclass(frozen=True, slots=True)
class TraitSummary:
    """Population statistics for one heritable value.

    Variance is the number that matters. A loop where variance collapses has
    stopped evolving and is only decorating, so this is reported rather than
    assumed.
    """

    name: str
    mean: float
    minimum: float
    maximum: float
    variance: float
    carriers: int

    def to_dict(self) -> dict[str, float | int | str]:
        return {
            "name": self.name,
            "mean": self.mean,
            "minimum": self.minimum,
            "maximum": self.maximum,
            "variance": self.variance,
            "carriers": self.carriers,
        }


class TraitField:
    """A localized parameter packet advanced alongside the world's matter."""

    def __init__(
        self,
        state: WorldState,
        *,
        spec: HeritableParameterSpec | None = None,
        initial: float = 0.70,
        seed: int = 0,
    ) -> None:
        self.spec = spec or DEFAULT_SPEC
        bound = self.spec.parameters[0]
        if not bound.minimum <= initial <= bound.maximum:
            raise ValueError("initial trait value falls outside its bounds")
        self._random = np.random.default_rng(seed ^ 0x71A17)
        self.parameters = initialize_parameter_state(
            state, tuple(initial for _ in self.spec.parameters), self.spec
        )
        self.mutations = 0

    def advance(self, engine, state: WorldState) -> WorldState:
        """Advance matter and packet together, with movement scaled by the trait.

        This does not use `heredity.advance_behavioral_state`. That function was
        built for short controlled pedigrees and validates the recovered packet
        on every step, which is right for evidence and fatal for a tank. The
        packet is stored as `value * matter` and recovered by dividing, so a cell
        holding a vanishing amount of matter, still "occupied" as far as
        validation is concerned, can recover an enormous value from ordinary
        transport rounding. In practice it raised within a few thousand steps,
        and the tank answered by resetting the world and erasing every inherited
        value.

        The advection here is the same operation: move the numerators with the
        same velocity and the same mass-conserving transport that moves the
        matter, so the two stay proportional. The difference is that recovery
        floors the denominator and clips to the declared bounds instead of
        raising, which makes the representation self-correcting.
        """

        fields = np.ascontiguousarray(state.fields, dtype=np.float64)
        mobility = self._recover(fields)
        affinity = engine.affinity(fields)
        velocity = np.asarray(engine.flow(fields, affinity), dtype=np.float64)

        # Map the trait onto a movement multiplier over the same range
        # `heredity.apply_mobility_parameter` uses, so a higher value moves
        # further per step and therefore samples more of the world.
        bound = self.spec.parameters[0]
        span = max(bound.maximum - bound.minimum, 1e-12)
        normalized = (mobility[0] - bound.minimum) / span
        scale = _MINIMUM_MOBILITY_SCALE + normalized * (
            _MAXIMUM_MOBILITY_SCALE - _MINIMUM_MOBILITY_SCALE
        )
        velocity *= scale[:, None, :, :]

        next_fields = np.asarray(
            engine.transport(fields, np.ascontiguousarray(velocity)),
            dtype=np.float64,
        )
        carried = np.stack(
            [
                np.asarray(
                    engine.transport(
                        np.ascontiguousarray(self.parameters.numerators[index]),
                        np.ascontiguousarray(velocity),
                    ),
                    dtype=np.float64,
                )
                for index in range(len(self.spec.parameters))
            ]
        )

        next_state = WorldState(
            step=state.step + 1,
            fields=np.ascontiguousarray(next_fields, dtype=np.float32),
        )
        self._store(next_state, carried)
        return next_state

    def _recover(self, fields: np.ndarray) -> np.ndarray:
        """Per-cell trait values, floored and clipped rather than validated."""

        bound = self.spec.parameters[0]
        denominator = np.maximum(fields[None, :, :, :], _MINIMUM_CARRIER_MASS)
        recovered = self.parameters.numerators / denominator
        return np.clip(recovered, bound.minimum, bound.maximum)

    def _store(self, state: WorldState, numerators: np.ndarray) -> None:
        """Rebuild the packet from clipped values bound to this exact matter."""

        fields = state.fields.astype(np.float64)[None, :, :, :]
        bound = self.spec.parameters[0]
        recovered = numerators / np.maximum(fields, _MINIMUM_CARRIER_MASS)
        clipped = np.where(
            fields > 0.0, np.clip(recovered, bound.minimum, bound.maximum), 0.0
        )
        self.parameters = LocalizedParameterState(
            step=state.step,
            matter_sha256=state.state_sha256,
            numerators=(clipped * fields).astype(np.float32),
            specification_sha256=self.parameters.specification_sha256,
        )

    def snapshot(self) -> np.ndarray:
        """Return the packet's numerators for saving alongside the matter."""

        return np.asarray(self.parameters.numerators, dtype=np.float64)

    def restore(self, state: WorldState, numerators: np.ndarray) -> None:
        """Rebind a saved packet onto the matter it was saved with.

        Restoring is the same operation as rebinding after stewardship: the
        numerators are per-cell `value * matter`, so they only mean anything
        paired with the matter that produced them. `_store` clips through the
        declared bounds on the way in, which also rejects a packet that no
        longer matches its world instead of letting an impossible value through.
        """

        if numerators.shape != self.parameters.numerators.shape:
            raise ValueError(
                f"saved packet is {numerators.shape}, this tank is "
                f"{self.parameters.numerators.shape}"
            )
        self._store(state, np.asarray(numerators, dtype=np.float64))

    def reseed(self, state: WorldState, initial: float = 0.70) -> None:
        """Rebind the packet after stewardship replaces the world."""

        self.parameters = initialize_parameter_state(
            state, tuple(initial for _ in self.spec.parameters), self.spec
        )

    def rebind(self, previous: WorldState, current: WorldState) -> None:
        """Rebind the packet after stewardship changed matter behind our back.

        Stewardship scales the whole field or injects a bloom without touching
        the packet, which breaks the matter binding `heredity` validates. Both
        states are required because a per-cell value can only be recovered from
        the numerators using the matter they were bound to.

        Cells that gained matter from a bloom inherit the current mass-weighted
        mean rather than a zero, which would otherwise drag the trait toward the
        lower bound every time the tank was rescued.
        """

        before = previous.fields.astype(np.float64)[None, :, :, :]
        after = current.fields.astype(np.float64)[None, :, :, :]
        mean = self.summary(previous).mean
        per_cell = np.divide(
            self.parameters.numerators,
            before,
            out=np.full_like(self.parameters.numerators, mean, dtype=np.float64),
            where=before > 0.0,
        )
        bound = self.spec.parameters[0]
        per_cell = np.clip(per_cell, bound.minimum, bound.maximum)
        self.parameters = LocalizedParameterState(
            step=current.step,
            matter_sha256=current.state_sha256,
            numerators=(per_cell * after).astype(np.float32),
            specification_sha256=self.parameters.specification_sha256,
        )

    def mutate_children(
        self,
        state: WorldState,
        children: tuple[SegmentedComponent, ...],
    ) -> int:
        """Apply one bounded, independent change per newly divided body.

        Not `heredity.mutate_component_packet`, for the same reason `advance`
        avoids `advance_behavioral_state`: it recovers the packet through the
        validating accessor, so in a long run it raises instead of mutating, and
        a caller that swallows the error silently stops introducing variation.
        The arithmetic is the same, applied to clipped values.
        """

        if not children:
            return 0
        fields = state.fields.astype(np.float64)
        values = self._recover(fields)
        bound = self.spec.parameters[0]
        applied = 0

        for child in children:
            mask = np.asarray(child.mask, dtype=np.bool_)
            if not mask.any():
                continue
            delta = float(
                np.clip(
                    self._random.normal(
                        0.0, self.spec.maximum_mutation_delta[0] / 2.0
                    ),
                    -self.spec.maximum_mutation_delta[0],
                    self.spec.maximum_mutation_delta[0],
                )
            )
            if abs(delta) < 1.0e-9:
                continue
            # One draw per body, applied to every cell it occupies, so a
            # division produces two daughters that differ from each other and
            # from the parent rather than a cloud of per-cell noise.
            values[0, :, mask] = np.clip(
                values[0, :, mask] + delta, bound.minimum, bound.maximum
            )
            applied += 1

        if applied:
            self.parameters = LocalizedParameterState(
                step=state.step,
                matter_sha256=state.state_sha256,
                numerators=(values * fields[None, :, :, :]).astype(np.float32),
                specification_sha256=self.parameters.specification_sha256,
            )
            self.mutations += applied
        return applied

    def trait_plane(self, state: WorldState) -> np.ndarray:
        """Collapse the packet to one `[height, width]` plane for display.

        A cell's trait is carried by all of its matter, so the per-channel
        copies agree wherever matter exists. Weighting by mass rather than
        plain averaging keeps a channel that happens to be empty in one cell
        from dragging that cell toward the lower bound.
        """

        fields = state.fields.astype(np.float64)
        values = self._recover(fields)[0]
        total = fields.sum(axis=0)
        bound = self.spec.parameters[0]
        # Gate on the floor, not on zero. Dividing by `max(total, floor)` when
        # total is *below* the floor scales the result down toward zero, so a
        # cell holding 1e-14 of matter reported a trait of 0.003 against a
        # declared minimum of 0.20. Such a cell carries no readable value.
        carried = total > _MINIMUM_CARRIER_MASS
        return np.where(
            carried,
            (values * fields).sum(axis=0) / np.where(carried, total, 1.0),
            bound.minimum,
        )

    def summary(self, state: WorldState) -> TraitSummary:
        """Mass-weighted statistics over cells that actually carry matter."""

        values = self._recover(state.fields.astype(np.float64))[0]
        weights = state.fields.astype(np.float64)
        live = weights > 0.0
        carriers = int(np.count_nonzero(live))
        if carriers == 0:
            bound = self.spec.parameters[0]
            middle = 0.5 * (bound.minimum + bound.maximum)
            return TraitSummary(MOBILITY, middle, middle, middle, 0.0, 0)
        selected = values[live]
        mass = weights[live]
        mean = float(np.average(selected, weights=mass))
        variance = float(np.average((selected - mean) ** 2, weights=mass))
        return TraitSummary(
            name=self.spec.parameters[0].name,
            mean=mean,
            minimum=float(selected.min()),
            maximum=float(selected.max()),
            variance=variance,
            carriers=carriers,
        )


__all__ = [
    "DEFAULT_SPEC",
    "MOBILITY",
    "TraitField",
    "TraitSummary",
]
