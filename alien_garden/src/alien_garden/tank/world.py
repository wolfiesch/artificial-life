"""Always-on Flow-Lenia world and pre-encoded frame ring."""

from __future__ import annotations

import hashlib
import logging
import math
import struct
import threading
import time
import uuid
from collections import deque
from dataclasses import dataclass
from typing import cast
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from alien_garden.contracts import WorldState
from alien_garden.flow_lenia import FlowLeniaConfig, FlowLeniaRule
from alien_garden.search.native_engine import best_available

from alien_garden.search.stock import read_stock, stock_rule, stocked_state

from .ecosystem import (
    DEFAULT_CASE,
    load_tank_rule,
    multi_patch_state,
    scatter_centers,
    season_phase,
    seasoned_rule,
)
from .events import AlienNamer, EventKind, EventLog
from . import persistence
from .inhabitants import InhabitantTracker
from .traits import TraitField

# Version 1 appends an optional trait plane after the matter planes, so a
# viewer can colour matter by the heritable value it carries. The trait is
# normalized against its *declared* bounds rather than the live population
# range: a colour then means the same value for the life of the world, instead
# of silently rescaling as the population evolves.
_FRAME_HEADER = struct.Struct("<4sHHHHIIfHHff")
_FRAME_MAGIC = b"AGTF"
_FRAME_VERSION = 1
LOGGER = logging.getLogger(__name__)
_MAX_DENSITY_EPSILON = 1.0e-6
_RATE_WINDOW_SECONDS = 5.0


@dataclass(frozen=True, slots=True)
class TankConfig:
    """Runtime, stewardship, and publication settings for one living tank."""

    # Measured, not guessed. Radius sets body scale and costs nothing per step,
    # because the kernel is a full-grid array transformed once at construction:
    # 2.2 ms/step at 288 and about 5.2 ms at 512, flat from radius 13 to 32.
    # Radius needs room to pay off. On 288 the bodies it grows are squeezed
    # round (anisotropy 0.86 down to 0.45 from radius 13 to 32); on 512 they
    # stay elongated (0.79 at radius 24) and roughly quadruple in area.
    height: int = 512
    width: int = 512
    channels: int = 2
    kernel_radius: int = 24
    time_step: float = 0.2
    seed: int = 101
    target_steps_per_second: float = 30.0
    publish_fps: float = 8.0
    ring_capacity: int = 120
    mass_floor_density: float = 0.002
    mass_ceiling_density: float = 0.15
    # The density a tank is steered back toward. Separate from the ceiling,
    # which is a hard bound on a pathological world. Measured against body
    # count at 288x288: 0.01 holds 12 separate bodies, 0.04 holds 4, 0.10 holds
    # 3, and 0.1425 holds 2 that have merged into blobs of 8,744 cells. Matter
    # added above this band lands in the water between bodies and welds them
    # together, so a tank that keeps rising stops being a tank of creatures.
    working_density: float = 0.05
    activity_threshold: float = 1.0e-4
    inactivity_window_steps: int = 900
    bloom_density: float = 0.01
    bloom_radius: float = 0.06
    max_density_decay: float = 0.98
    case_name: str = DEFAULT_CASE
    season_period_steps: int = 900
    season_depth: float = 0.45
    season_refresh_steps: int = 25
    patch_count: int = 5
    patch_size: int = 30
    patch_amplitude: float = 0.45
    stock_path: str | Path | None = None
    inhabitant_interval_steps: int = 60
    heritable_traits: bool = True
    initial_mobility: float = 0.70
    state_dir: str | Path = Path("alien_garden/output/tank-v0")
    # How often the world is written to disk. A tank people check in on has
    # to survive its process; at the default rate this costs one write of a
    # few megabytes every couple of minutes, and bounds what a crash loses.
    snapshot_interval_steps: int = 4000
    resume: bool = True

    def __post_init__(self) -> None:
        if not math.isfinite(self.target_steps_per_second) or self.target_steps_per_second <= 0:
            raise ValueError("target_steps_per_second must be positive")
        if not math.isfinite(self.publish_fps) or self.publish_fps <= 0:
            raise ValueError("publish_fps must be positive")
        if self.ring_capacity < 1:
            raise ValueError("ring_capacity must be positive")
        if not math.isfinite(self.mass_floor_density) or self.mass_floor_density < 0:
            raise ValueError("mass_floor_density must be finite and non-negative")
        if (
            not math.isfinite(self.mass_ceiling_density)
            or self.mass_ceiling_density <= self.mass_floor_density
        ):
            raise ValueError(
                "mass_ceiling_density must be finite and above mass_floor_density"
            )
        if not (
            self.mass_floor_density
            < self.working_density
            <= self.mass_ceiling_density
        ):
            raise ValueError(
                "working_density must sit between the floor and the ceiling"
            )
        if not math.isfinite(self.activity_threshold) or self.activity_threshold < 0:
            raise ValueError("activity_threshold must be finite and non-negative")
        if self.inactivity_window_steps < 1:
            raise ValueError("inactivity_window_steps must be positive")
        if not math.isfinite(self.bloom_density) or self.bloom_density <= 0:
            raise ValueError("bloom_density must be positive")
        if not math.isfinite(self.bloom_radius) or not 0 < self.bloom_radius <= 0.5:
            raise ValueError("bloom_radius must be in (0, 0.5]")
        if not math.isfinite(self.max_density_decay) or not 0 < self.max_density_decay < 1:
            raise ValueError("max_density_decay must be in (0, 1)")
        if self.season_period_steps < 1:
            raise ValueError("season_period_steps must be positive")
        if not math.isfinite(self.season_depth) or not 0 <= self.season_depth < 1:
            raise ValueError("season_depth must be in [0, 1)")
        if self.season_refresh_steps < 1:
            raise ValueError("season_refresh_steps must be positive")
        if self.patch_count < 1:
            raise ValueError("patch_count must be positive")
        if not 1 <= self.patch_size <= min(self.height, self.width):
            raise ValueError("patch_size must fit inside the world")
        if not math.isfinite(self.patch_amplitude) or self.patch_amplitude <= 0:
            raise ValueError("patch_amplitude must be positive")
        FlowLeniaConfig(
            height=self.height,
            width=self.width,
            channels=self.channels,
            time_step=self.time_step,
            kernel_radius=self.kernel_radius,
            seed=self.seed,
        )


class LivingTank:
    """A self-stewarding Flow-Lenia world advanced by one daemon thread."""

    def __init__(self, config: TankConfig) -> None:
        self.config = config
        self._stock = (
            read_stock(Path(config.stock_path)) if config.stock_path else []
        )
        if self._stock:
            # Searched creatures bring their own physics. One torus runs one
            # rule, so the strongest mover's rule governs and the rest
            # contribute starting bodies.
            self._base_rule = stock_rule(self._stock)
            case_channels = config.channels
            self.case_id = f"tank-stock:{len(self._stock)}"
        else:
            self._base_rule, case_channels, self.case_id = load_tank_rule(
                config.case_name
            )
        if case_channels != config.channels:
            raise ValueError(
                f"case {self.case_id!r} declares {case_channels} channels, "
                f"but the tank is configured for {config.channels}"
            )
        engine_config = FlowLeniaConfig(
            height=config.height,
            width=config.width,
            channels=config.channels,
            time_step=config.time_step,
            kernel_radius=config.kernel_radius,
            seed=config.seed,
        )
        self._engine_config = engine_config
        self._season_index = -1
        self.rule = self._season_rule(0)
        self._engine = best_available(engine_config, self.rule)
        self._random = np.random.default_rng(config.seed ^ 0xA11E_6A4D)
        self._state = (
            stocked_state(self._stock, engine_config, config.seed)
            if self._stock
            else multi_patch_state(
                engine_config,
                config.seed,
                config.patch_size,
                config.patch_amplitude,
                scatter_centers(self._random, config.patch_count),
            )
        )
        self._lock = threading.Lock()
        self._stop_requested = threading.Event()
        self._thread: threading.Thread | None = None
        self._ring: deque[tuple[int, bytes]] = deque(maxlen=config.ring_capacity)
        self._frame_seq = -1
        self._steps_per_second = 0.0
        self._rate_samples: deque[tuple[float, int]] = deque()
        self._activity = 0.0
        self._trait_summary: dict[str, float | int | str] | None = None
        self._inactive_steps = 0
        self._last_published_fields: np.ndarray | None = None
        self._last_published_step = 0
        self._max_density = max(float(np.max(self._state.fields)), _MAX_DENSITY_EPSILON)
        self._born_monotonic = time.monotonic()
        self.born_at = _utc_now()
        self.world_id = uuid.uuid4().hex
        self._events = EventLog(config.state_dir)
        self._namer = AlienNamer(config.seed)
        self._axis_y = np.arange(config.height, dtype=np.float64)
        self._axis_x = np.arange(config.width, dtype=np.float64)
        self._inhabitants = InhabitantTracker(
            self._namer,
            run_id=hashlib.sha256(self.world_id.encode("ascii")).hexdigest(),
            minimum_steps_between_updates=config.inhabitant_interval_steps,
        )
        self._traits = (
            TraitField(self._state, initial=config.initial_mobility, seed=config.seed)
            if config.heritable_traits
            else None
        )
        self.resumed_from_step: int | None = None
        self._last_snapshot_step = 0
        if config.resume:
            self._restore()
        self._publish(self._state)
        self._observe_inhabitants(self._state)

    @property
    def frame_interval_steps(self) -> int:
        """Return the current effective number of simulation steps per frame."""

        with self._lock:
            rate = self._steps_per_second or self.config.target_steps_per_second
        return max(1, round(rate / self.config.publish_fps))

    def start(self) -> None:
        """Start advancing the world, unless it is already running."""

        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return
            self._stop_requested.clear()
            thread = threading.Thread(
                target=self._run,
                name=f"alien-tank-{self.world_id[:8]}",
                daemon=True,
            )
            self._thread = thread
            thread.start()

    def stop(self) -> None:
        """Request shutdown and wait for the simulation thread to finish."""

        self._stop_requested.set()
        with self._lock:
            thread = self._thread
        if thread is not None and thread is not threading.current_thread():
            thread.join()
        with self._lock:
            if self._thread is thread:
                self._thread = None
        # A clean shutdown is the one chance to save without losing anything.
        self.save()

    def _season_rule(self, step: int) -> FlowLeniaRule:
        """Return the rule for the environmental phase covering this step."""

        return seasoned_rule(
            self._base_rule,
            season_phase(step, self.config.season_period_steps),
            self.config.season_depth,
        )

    def _advance_season(self, step: int) -> None:
        """Rebuild the engine when the world crosses into a new season slice.

        Rebuilding recomputes one FFT per kernel. At the default refresh of
        every 25 steps that costs under two percent of throughput, which is why
        a perpetually drifting environment is affordable.
        """

        if self.config.season_depth <= 0.0:
            return
        index = step // self.config.season_refresh_steps
        if index == self._season_index:
            return
        self._season_index = index
        self.rule = self._season_rule(step)
        self._engine = best_available(self._engine_config, self.rule)

    def _run(self) -> None:
        step_period = 1.0 / self.config.target_steps_per_second
        publish_period = 1.0 / self.config.publish_fps
        next_step_at = time.monotonic()
        next_publish_at = next_step_at + publish_period
        state = self._state
        while not self._stop_requested.is_set():
            now = time.monotonic()
            delay = next_step_at - now
            if delay > 0 and self._stop_requested.wait(delay):
                break
            started_at = time.monotonic()
            previous = state
            self._advance_season(previous.step)
            try:
                state = (
                    self._traits.advance(self._engine, previous)
                    if self._traits is not None
                    else self._engine.step(previous)
                )
            except (FloatingPointError, OverflowError, ValueError):
                state = self._replacement_state(previous.step + 1)
                self._inactive_steps = 0
                if self._traits is not None:
                    self._traits.reseed(state)
                self._record_event(
                    state.step,
                    "collapse",
                    f"{self._namer.name(state.step)} reformed after a broken current.",
                )
            step_activity = float(np.mean(np.abs(state.fields - previous.fields))) / max(
                self._max_density, _MAX_DENSITY_EPSILON
            )
            before_steward = state
            state = self._steward(state, step_activity)
            if self._traits is not None and state is not before_steward:
                # Stewardship rescaled or injected matter without touching the
                # packet, so the binding has to be restored before the next step.
                self._traits.rebind(before_steward, state)
            self._observe_inhabitants(state)
            measured_at = time.monotonic()
            self._record_step(state, measured_at)
            if measured_at >= next_publish_at:
                self._publish(state)
                next_publish_at += publish_period
                if next_publish_at <= measured_at:
                    next_publish_at = measured_at + publish_period
            if state.step - self._last_snapshot_step >= self.config.snapshot_interval_steps:
                self.save()
            next_step_at += step_period
            if next_step_at <= started_at:
                next_step_at = measured_at

    def _record_step(self, state: WorldState, measured_at: float) -> None:
        self._rate_samples.append((measured_at, state.step))
        cutoff = measured_at - _RATE_WINDOW_SECONDS
        while len(self._rate_samples) > 2 and self._rate_samples[0][0] < cutoff:
            self._rate_samples.popleft()
        if len(self._rate_samples) >= 2:
            first_time, first_step = self._rate_samples[0]
            elapsed = measured_at - first_time
            rate = (state.step - first_step) / elapsed if elapsed > 0 else 0.0
        else:
            rate = 0.0
        with self._lock:
            self._state = state
            self._steps_per_second = rate

    @property
    def _field_cells(self) -> int:
        """Total scalar cells, so mass limits can be expressed as densities."""

        return self.config.channels * self.config.height * self.config.width

    def _steward(self, state: WorldState, step_activity: float) -> WorldState:
        # Limits are mean densities rather than absolute totals. An absolute
        # ceiling silently changes meaning with grid size: 10000 units of matter
        # is an overgrown 128x128 world and an almost empty 512x512 one.
        cells = self._field_cells
        total_mass = float(np.sum(state.fields, dtype=np.float64))
        density = total_mass / cells
        ceiling = self.config.mass_ceiling_density
        floor = self.config.mass_floor_density

        if density > ceiling:
            state = WorldState(
                step=state.step,
                fields=state.fields * np.float32(ceiling * 0.95 / density),
            )
            self._inactive_steps = 0
            self._record_event(
                state.step,
                "surge",
                f"A bright surge around {self._namer.name(state.step)} settled back into balance.",
            )
            return state
        if density < floor:
            self._inactive_steps = 0
            return self._inject_bloom(state, total_mass, "the thinning water")
        if step_activity < self.config.activity_threshold:
            self._inactive_steps += 1
        else:
            self._inactive_steps = 0
        if self._inactive_steps < self.config.inactivity_window_steps:
            return state

        self._inactive_steps = 0
        # A calm does not always mean the water is thin. Injecting on every calm
        # regardless of how much matter is already present ratchets density
        # upward forever: blooms add, nothing removes, and the one removal path
        # sits above the level blooms stop at, so it can never fire. A 288 tank
        # ran that ladder to 0.1425 over 56,000 steps and arrived with its
        # bodies welded into a single mass and no inhabitants left to track.
        if density < self.config.working_density:
            return self._inject_bloom(state, total_mass, "a long calm")
        # Full and still calm. More matter cannot help, and measurably hurts,
        # because it lands in the water between bodies. Thin instead.
        return self._thin_water(state, density)

    def _thin_water(self, state: WorldState, density: float) -> WorldState:
        """Draw the water back down toward the working density.

        The counterpart to a bloom, and the piece stewardship never had. Without
        it every inflow is permanent and the tank can only fill up.

        Scaling the whole field is deliberate: it takes the same fraction from
        every cell, so it thins the film between bodies at the same rate as the
        bodies, and preserves relative structure. Carving matter out spatially
        would decide which creatures die, which is a much larger claim than
        stewardship should be making.
        """

        target = self.config.working_density
        # Approach rather than snap. A step change in total mass is visible as a
        # flicker across the whole frame; a tenth of the gap is not.
        scale = 1.0 - 0.1 * (1.0 - target / density)
        thinned = WorldState(
            step=state.step,
            fields=np.ascontiguousarray(state.fields * np.float32(scale)),
        )
        self._record_event(
            state.step,
            "ebb",
            f"The water thinned around {self._namer.name(state.step)} after a long calm.",
        )
        return thinned

    def _inject_bloom(self, state: WorldState, total_mass: float, reason: str) -> WorldState:
        x = float(self._random.random())
        y = float(self._random.random())
        channel = int(self._random.integers(0, self.config.channels))
        center_x = x * self.config.width
        center_y = y * self.config.height
        distance_x = np.abs(self._axis_x - center_x)
        distance_y = np.abs(self._axis_y - center_y)
        distance_x = np.minimum(distance_x, self.config.width - distance_x)
        distance_y = np.minimum(distance_y, self.config.height - distance_y)
        sigma = self.config.bloom_radius * min(self.config.height, self.config.width)
        gaussian = np.exp(
            -(distance_y[:, None] ** 2 + distance_x[None, :] ** 2) / (2.0 * sigma**2)
        )
        gaussian_sum = float(np.sum(gaussian, dtype=np.float64))
        cells = self._field_cells
        ceiling_target = self.config.mass_ceiling_density * cells * 0.95
        desired_target = max(
            self.config.mass_floor_density * cells * 1.1,
            total_mass + self.config.bloom_density * cells,
        )
        target_mass = min(desired_target, ceiling_target)
        added_mass = max(target_mass - total_mass, _MAX_DENSITY_EPSILON)
        fields = state.fields.copy()
        fields[channel] += np.asarray(gaussian * (added_mass / gaussian_sum), dtype=np.float32)
        result = WorldState(step=state.step, fields=fields)
        name = self._namer.name(channel)
        self._record_event(
            state.step,
            "bloom",
            f"A nutrient bloom for {name} opened in {reason}.",
            x=x,
            y=y,
        )
        return result

    def _replacement_state(self, step: int) -> WorldState:
        replacement = multi_patch_state(
            self._engine_config,
            int(self._random.integers(0, 2**31 - 1)),
            self.config.patch_size,
            self.config.patch_amplitude,
            scatter_centers(self._random, self.config.patch_count),
        )
        return WorldState(step=step, fields=replacement.fields)

    def _snapshot_identity(self) -> dict[str, object]:
        """Describe the world a snapshot belongs to, for compatibility checks."""

        return {
            "shape": [
                self.config.channels,
                self.config.height,
                self.config.width,
            ],
            "kernel_radius": self.config.kernel_radius,
            "case_name": self.config.case_name,
            "trait_spec": (
                persistence.specification_fingerprint(self._traits.spec)
                if self._traits is not None
                else None
            ),
        }

    def save(self) -> Path | None:
        """Write the world to disk so a restart resumes instead of restarting.

        Taken under the lock against a consistent state. The trait packet is
        `value * matter` per cell and only means anything paired with the matter
        it was bound to, so the two have to be captured together or the packet
        restores onto a world it never described.
        """

        with self._lock:
            state = self._state
            numerators = self._traits.snapshot() if self._traits is not None else None
            names = self._inhabitants.naming_state()
            meta = self._snapshot_identity()
            meta["world_id"] = self.world_id
            meta["born_at"] = self.born_at
        written = persistence.write(
            self.config.state_dir,
            state=state,
            meta=meta,
            trait_numerators=numerators,
            inhabitants=names,
        )
        self._last_snapshot_step = state.step
        return written

    def _restore(self) -> None:
        """Resume a saved world, or start fresh and say why."""

        try:
            saved = persistence.read(
                self.config.state_dir, expected=self._snapshot_identity()
            )
        except persistence.IncompatibleSnapshot as mismatch:
            # Loud, because the alternative is a tank that quietly claims to be
            # a continuation of a world it has nothing to do with.
            LOGGER.warning("starting a new world: %s", mismatch)
            return
        except (OSError, ValueError, KeyError) as damage:
            LOGGER.warning("starting a new world: snapshot unreadable (%s)", damage)
            return
        if saved is None:
            return

        state = saved["state"]
        self._state = state
        self._last_snapshot_step = state.step
        self.resumed_from_step = state.step
        if saved["world_id"]:
            self.world_id = str(saved["world_id"])
        if saved["born_at"]:
            self.born_at = str(saved["born_at"])
        self._max_density = max(float(np.max(state.fields)), _MAX_DENSITY_EPSILON)
        self._advance_season(state.step)

        numerators = saved["trait_numerators"]
        if self._traits is not None and numerators is not None:
            self._traits.restore(state, numerators)

        names = saved["inhabitants"]
        if names and not self._inhabitants.restore_naming(names, state):
            LOGGER.warning(
                "resumed the world but not its names: the saved bodies do not "
                "match the restored matter"
            )
        LOGGER.info("resumed world %s at step %d", self.world_id, state.step)

    def _observe_inhabitants(self, state: WorldState) -> None:
        """Fold tracked-identity observations into the field journal.

        The tracker self-throttles, so calling this every step is safe; it
        segments only when its own interval has elapsed.

        A division is also where heritable variation enters. Each newly parted
        body gets one bounded, independent change to its packet, so the two
        daughters of a division start from the same value and immediately stop
        being identical.
        """

        observations = self._inhabitants.update(state)
        if not observations:
            return
        for kind, text, x, y in observations:
            self._events.record(
                step=state.step, kind=cast(EventKind, kind), text=text, x=x, y=y
            )
        if self._traits is None:
            return
        if any(kind == "split" for kind, _, _, _ in observations):
            divided = self._inhabitants.recent_divisions()
            if divided:
                self._traits.mutate_children(state, divided)

    def _record_event(
        self,
        step: int,
        kind: EventKind,
        text: str,
        *,
        x: float | None = None,
        y: float | None = None,
    ) -> None:
        self._events.record(step=step, kind=kind, text=text, x=x, y=y)

    def _publish(self, state: WorldState) -> None:
        trait_summary = (
            self._traits.summary(state).to_dict() if self._traits is not None else None
        )
        # A single hot cell must not crush the whole display, so the scale
        # tracks a high percentile rather than the raw maximum. That percentile
        # has to be taken over living matter only: on a sparse 512x512 world the
        # top 0.1 percent of *all* cells still lands in empty background, so a
        # whole-grid quantile collapses toward zero as the world grows and every
        # reading derived from it inflates.
        raw_peak = float(state.fields.max())
        living = state.fields[state.fields > 0.02 * raw_peak] if raw_peak > 0 else None
        peak = (
            float(np.quantile(living, 0.995))
            if living is not None and living.size
            else raw_peak
        )
        max_density = max(
            peak,
            self._max_density * self.config.max_density_decay,
            _MAX_DENSITY_EPSILON,
        )
        # Activity must mean the same thing at every grid size and step rate,
        # because stewardship compares it against a fixed threshold. Averaging
        # over the whole grid divides by area, so quadrupling the world quarters
        # the reading with no change in behaviour; measuring per publish rather
        # than per step makes it sag whenever the host is busy. Normalize by
        # occupied cells and elapsed steps instead: mean per-cell per-step
        # change within living matter, relative to the display scale.
        density_map = state.fields.sum(axis=0)
        activity = self._activity
        if self._last_published_fields is not None:
            steps_elapsed = state.step - self._last_published_step
            occupied = int(np.count_nonzero(density_map > 0.05 * density_map.max()))
            if steps_elapsed > 0 and occupied > 0:
                changed = float(
                    np.abs(density_map - self._last_published_fields.sum(axis=0)).sum()
                )
                activity = changed / (occupied * max_density * steps_elapsed)
        self._last_published_fields = state.fields
        self._last_published_step = state.step
        scaled = np.clip(state.fields / max_density, 0.0, 1.0)
        planes = [np.rint(scaled * 255.0).astype(np.uint8, copy=False)]
        trait_planes = 0
        trait_minimum = 0.0
        trait_maximum = 0.0
        if self._traits is not None:
            bound = self._traits.spec.parameters[0]
            trait_minimum = float(bound.minimum)
            trait_maximum = float(bound.maximum)
            span = max(trait_maximum - trait_minimum, 1e-12)
            # Collapse to one plane: a cell's trait is carried by all of its
            # matter, so the per-channel copies are identical where matter
            # exists. Mass-weighting keeps empty channels from dragging it.
            values = self._traits.trait_plane(state)
            trait_planes = 1
            planes.append(
                np.rint(
                    np.clip((values - trait_minimum) / span, 0.0, 1.0) * 255.0
                ).astype(np.uint8, copy=False)[None, :, :]
            )
        payload = np.concatenate(planes, axis=0).tobytes(order="C")
        with self._lock:
            self._frame_seq += 1
            seq = self._frame_seq
            header = _FRAME_HEADER.pack(
                _FRAME_MAGIC,
                _FRAME_VERSION,
                self.config.channels,
                self.config.height,
                self.config.width,
                state.step & 0xFFFF_FFFF,
                seq & 0xFFFF_FFFF,
                max_density,
                trait_planes,
                0,
                trait_minimum,
                trait_maximum,
            )
            self._ring.append((seq, header + payload))
            self._max_density = max_density
            self._activity = activity
            # Computed here rather than in snapshot(): the packet is only
            # guaranteed to bind this exact matter on the simulation thread,
            # and an API reader would otherwise catch them a step apart.
            self._trait_summary = trait_summary

    def snapshot(self) -> dict[str, object]:
        """Return the current plain state document for the HTTP API."""

        with self._lock:
            state = self._state
            steps_per_second = self._steps_per_second
            frame_seq = self._frame_seq
            max_density = self._max_density
            activity = self._activity
            trait_summary = self._trait_summary
        return {
            "schema": "alien-tank-state-v0",
            "world_id": self.world_id,
            "born_at": self.born_at,
            "age_seconds": time.monotonic() - self._born_monotonic,
            "step": state.step,
            "grid": {
                "height": self.config.height,
                "width": self.config.width,
                "channels": self.config.channels,
            },
            "max_density": max_density,
            "channel_mass": list(state.channel_mass),
            "activity": activity,
            "steps_per_second": steps_per_second,
            "frame_seq": frame_seq,
            "trait": trait_summary,
            "events": self._events.snapshot(),
            # Who lives here now, as opposed to what has happened. The journal
            # is a history and scrolls away; a visitor arriving cold wants the
            # current cast, with how long each has been around.
            "inhabitants": self._inhabitants.snapshot(),
        }

    def frame(self, seq: int | None = None) -> bytes | None:
        """Return the latest frame or an immutable buffered frame by sequence."""

        with self._lock:
            if not self._ring:
                return None
            if seq is None:
                return self._ring[-1][1]
            for frame_seq, frame_bytes in reversed(self._ring):
                if frame_seq == seq:
                    return frame_bytes
        return None


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
