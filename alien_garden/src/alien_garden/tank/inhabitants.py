"""Persistent names for component shapes observed in the living tank."""

from __future__ import annotations

import hashlib
import threading
from dataclasses import asdict, dataclass, replace

from alien_garden.contracts import WorldState
from alien_garden.identity import (
    IdentityTrackingSpec,
    PersistentComponentIdentity,
    root_identities,
    track_identity_transition,
)
from alien_garden.lineage import (
    LineageObservationSpec,
    SegmentedComponent,
    segment_components,
)
from alien_garden.search.forms import VISUAL_SPEC, robust_state
from alien_garden.tank.events import AlienNamer

# How many consecutive missed observations before a name is retired.
#
# Three was too tight. Even with hot cells capped, a body sitting near the
# segmentation threshold drops out for an observation or two and returns
# unchanged, and at three the journal answered that with a collapse and then a
# fresh seed under a new name. Measured over fourteen observations of the live
# multi-basin tank, the visible body count oscillated between two and four
# while nothing left the frame, producing eight seeds and six collapses.
#
# Eight spans that flicker without hiding a real departure: at the default
# cadence a name survives roughly 480 steps of absence, which is far shorter
# than any body has ever persisted.
_ABSENCE_GRACE_UPDATES = 8

_SEED_PHRASES = (
    "{name} first came into view {region}, a distinct form among the currents.",
    "I have begun calling a clear form {name}; it is moving {region}.",
    "A new outline gathered {region}; in these notes it will be {name}.",
)
_SPLIT_PHRASES = (
    "{parent} divided {region}; I now distinguish {names}.",
    "The single outline of {parent} parted {region}; {names} remain in view.",
    "Where {parent} had been, separate forms now drift {region}: {names}.",
)
_MERGE_PHRASES = (
    "{joined} drew together {region}; I will continue the joined form under {name}'s name.",
    "The outlines of {joined} met {region} and now move as one; my notes retain {name}.",
    "A close pass {region} left {joined} joined in one form, still marked {name}.",
)
_COLLAPSE_PHRASES = (
    "{name} has faded from view {region}; I will keep watch for its return.",
    "After several rounds without a clear outline, {name} is no longer visible {region}.",
    "I can no longer distinguish {name} {region}; the current has closed over the trace.",
)


@dataclass(frozen=True, slots=True)
class Inhabitant:
    """One recurring name bound to a persistent component identity."""

    identity_id: str
    name: str
    stem: str
    born_step: int
    last_seen_step: int
    parent_name: str | None
    generation: int
    center: tuple[float, float]
    mass: float


class InhabitantTracker:
    """Track named component shapes at a bounded observation cadence."""

    def __init__(
        self,
        namer: AlienNamer,
        *,
        run_id: str,
        lineage_spec: LineageObservationSpec | None = None,
        identity_spec: IdentityTrackingSpec | None = None,
        minimum_steps_between_updates: int = 60,
    ) -> None:
        if len(run_id) != 64 or any(
            character not in "0123456789abcdefABCDEF" for character in run_id
        ):
            raise ValueError("run_id must be a 64-character hexadecimal string")
        if minimum_steps_between_updates < 1:
            raise ValueError("minimum_steps_between_updates must be positive")

        self._namer = namer
        self._run_id = run_id
        # The journal reports what a viewer sees, so it segments at the visual
        # threshold, not the strict cut the heredity work uses to make a split
        # claim defensible. On the multi-basin tank the strict 0.20 cut reports
        # zero components while four bodies are plainly on screen, which made
        # the tracker flicker and emit spurious collapse and seed pairs.
        self._lineage_spec = lineage_spec or VISUAL_SPEC
        self._identity_spec = identity_spec or IdentityTrackingSpec()
        self._minimum_steps_between_updates = minimum_steps_between_updates
        self._grace_steps = (
            minimum_steps_between_updates * _ABSENCE_GRACE_UPDATES
        )
        self._last_update_step: int | None = None
        self._components: tuple[SegmentedComponent, ...] = ()
        self._identities: tuple[PersistentComponentIdentity, ...] = ()
        self._inhabitants: dict[str, Inhabitant] = {}
        self._lineage_counts: dict[str, int] = {}
        self._recent_divisions: list[SegmentedComponent] = []
        self._next_name_index = 0
        self._assigned_names: set[str] = set()
        self._initialized = False
        self._lock = threading.RLock()

    def naming_state(self) -> dict[str, object]:
        """Return the naming state, so a restart does not rename everything.

        The components themselves are deliberately absent. They are a pure
        function of the matter, which is saved beside this, and re-segmenting
        the restored world reproduces them exactly. Names, their lineage
        counters, and the identities they are bound to cannot be recovered that
        way: nothing in the field says a body was ever called Vorelyx XIV.
        """

        with self._lock:
            return {
                "last_update_step": self._last_update_step,
                "lineage_counts": dict(self._lineage_counts),
                "next_name_index": self._next_name_index,
                "assigned_names": sorted(self._assigned_names),
                "identities": [asdict(item) for item in self._identities],
                "inhabitants": [
                    asdict(item) for item in self._inhabitants.values()
                ],
            }

    def restore_naming(self, payload: dict[str, object], state: WorldState) -> bool:
        """Rebind saved names onto a restored world.

        Returns False and leaves the tracker untouched when the restored matter
        does not segment into the same bodies the names were bound to, which
        happens if the snapshot and the field ever drift apart. A tracker that
        accepted a mismatch would attach old names to new shapes, which is a
        worse failure than starting the naming over and saying so.
        """

        with self._lock:
            identities = tuple(
                PersistentComponentIdentity(**item)
                for item in payload.get("identities", [])  # type: ignore[union-attr]
            )
            components = segment_components(
                robust_state(state), self._run_id, self._lineage_spec
            )
            # Match on identity, not position. `root_identities` sorts by
            # component id while segmentation returns its own order, so the two
            # tuples are not index-aligned and never were.
            present = {
                component.observation.component_id for component in components
            }
            if present != {identity.component_id for identity in identities}:
                return False

            self._components = components
            self._identities = identities
            self._inhabitants = {
                record["identity_id"]: Inhabitant(**record)
                for record in payload.get("inhabitants", [])  # type: ignore[union-attr]
            }
            self._lineage_counts = dict(payload.get("lineage_counts", {}))  # type: ignore[arg-type]
            self._next_name_index = int(payload.get("next_name_index", 0))  # type: ignore[arg-type]
            self._assigned_names = set(payload.get("assigned_names", []))  # type: ignore[arg-type]
            self._last_update_step = payload.get("last_update_step")  # type: ignore[assignment]
            self._initialized = True
            return True

    def update(
        self, state: WorldState
    ) -> tuple[tuple[str, str, float | None, float | None], ...]:
        """Observe a due checkpoint and return journal-ready descriptions."""

        with self._lock:
            if self._last_update_step is not None:
                if state.step < self._last_update_step:
                    raise ValueError("inhabitant tracking steps must not move backward")
                if (
                    state.step - self._last_update_step
                    < self._minimum_steps_between_updates
                ):
                    return ()

            # Cap hot cells first. Segmentation thresholds at a fraction of the
            # peak, so a few very hot cells raise the bar for every body at
            # once. Measured on the multi-basin tank the peak swung between 7.9
            # and 9.0 while the median live cell sat near 0.3, which moved the
            # cut under the bodies and produced collapse and seed pairs for
            # creatures that never moved.
            self._recent_divisions.clear()
            components = segment_components(
                robust_state(state), self._run_id, self._lineage_spec
            )
            self._last_update_step = state.step

            if not self._initialized:
                self._initialized = True
                identities = root_identities(components)
                observations = self._seed_roots(components, identities)
                self._components = components
                self._identities = identities
                return tuple(observations)

            if not components:
                observations = self._expire_absent(state.step, set())
                previous_ids = {item.persistent_id for item in self._identities}
                if not previous_ids.intersection(self._inhabitants):
                    self._components = ()
                    self._identities = ()
                return tuple(observations)

            if not self._components:
                identities = root_identities(components)
                observations = self._seed_roots(components, identities)
                self._components = components
                self._identities = identities
                observations.extend(
                    self._expire_absent(
                        state.step,
                        {item.persistent_id for item in identities},
                    )
                )
                return tuple(observations)

            transition = track_identity_transition(
                self._components,
                components,
                self._identities,
                self._identity_spec,
            )
            observations = self._apply_transition(
                state.step, components, transition.child_identities
            )
            present_ids = {
                identity.persistent_id for identity in transition.child_identities
            }
            observations.extend(self._expire_absent(state.step, present_ids))
            self._components = components
            self._identities = transition.child_identities
            return tuple(observations)

    def recent_divisions(self) -> tuple[SegmentedComponent, ...]:
        """Components created by a division during the most recent update.

        The caller mutates their packets, so this is the exact set of bodies
        that just came into existence rather than every component present.
        """

        with self._lock:
            return tuple(self._recent_divisions)

    @property
    def inhabitants(self) -> tuple[Inhabitant, ...]:
        """Return an immutable, stable-order view of the tracked names."""

        with self._lock:
            return tuple(
                sorted(
                    self._inhabitants.values(),
                    key=lambda item: (item.born_step, item.name, item.identity_id),
                )
            )

    def snapshot(self) -> list[dict]:
        """Return detached dictionaries suitable for the tank state response."""

        return [asdict(item) for item in self.inhabitants]

    def _seed_roots(
        self,
        components: tuple[SegmentedComponent, ...],
        identities: tuple[PersistentComponentIdentity, ...],
    ) -> list[tuple[str, str, float | None, float | None]]:
        component_by_id = {
            item.observation.component_id: item for item in components
        }
        observations = []
        for identity in identities:
            component = component_by_id[identity.component_id]
            inhabitant = self._new_inhabitant(identity, component)
            self._inhabitants[identity.persistent_id] = inhabitant
            observations.append(
                (
                    "seed",
                    _seed_text(inhabitant, component.observation.step),
                    inhabitant.center[0],
                    inhabitant.center[1],
                )
            )
        return observations

    def _apply_transition(
        self,
        step: int,
        components: tuple[SegmentedComponent, ...],
        identities: tuple[PersistentComponentIdentity, ...],
    ) -> list[tuple[str, str, float | None, float | None]]:
        component_by_id = {
            item.observation.component_id: item for item in components
        }
        observations: list[tuple[str, str, float | None, float | None]] = []

        for identity in identities:
            if identity.relation != "continuation":
                continue
            component = component_by_id[identity.component_id]
            inhabitant = self._inhabitants.get(identity.persistent_id)
            if inhabitant is None:
                inhabitant = self._new_inhabitant(identity, component)
                observations.append(
                    (
                        "seed",
                        _seed_text(inhabitant, step),
                        inhabitant.center[0],
                        inhabitant.center[1],
                    )
                )
            else:
                inhabitant = replace(
                    inhabitant,
                    last_seen_step=step,
                    center=_component_center(component),
                    mass=component.observation.mass,
                )
            self._inhabitants[identity.persistent_id] = inhabitant

        split_groups: dict[str, list[PersistentComponentIdentity]] = {}
        for identity in identities:
            if identity.relation == "split_child" and identity.parent_persistent_ids:
                split_groups.setdefault(identity.parent_persistent_ids[0], []).append(
                    identity
                )
        for parent_id, children in sorted(split_groups.items()):
            parent = self._inhabitants.pop(parent_id, None)
            ordered = sorted(
                children,
                key=lambda item: (
                    component_by_id[item.component_id].observation.rank,
                    item.component_id,
                ),
            )
            if parent is None:
                for identity in ordered:
                    component = component_by_id[identity.component_id]
                    inhabitant = self._new_inhabitant(identity, component)
                    self._inhabitants[identity.persistent_id] = inhabitant
                    observations.append(
                        (
                            "seed",
                            _seed_text(inhabitant, step),
                            inhabitant.center[0],
                            inhabitant.center[1],
                        )
                    )
                continue

            if len(ordered) < 2:
                # A "split" that yields one child is a continuation that merely
                # changed identity key. Renaming it would burn a lineage number
                # and read as a division that never happened.
                identity = ordered[0]
                component = component_by_id[identity.component_id]
                self._inhabitants[identity.persistent_id] = replace(
                    parent,
                    identity_id=identity.persistent_id,
                    last_seen_step=step,
                    center=_component_center(component),
                    mass=component.observation.mass,
                )
                continue

            child_names = []
            event_center = _component_center(component_by_id[ordered[0].component_id])
            for identity in ordered:
                component = component_by_id[identity.component_id]
                self._recent_divisions.append(component)
                # Number within the lineage stem, not by appending to the
                # parent's display name. Suffixing the full name compounds into
                # "Vorelyx II II II"; a per-stem counter reads like a catalogue.
                self._lineage_counts[parent.stem] = (
                    self._lineage_counts.get(parent.stem, 1) + 1
                )
                name = f"{parent.stem} {_roman_numeral(self._lineage_counts[parent.stem])}"
                child_names.append(name)
                self._inhabitants[identity.persistent_id] = Inhabitant(
                    identity_id=identity.persistent_id,
                    name=name,
                    stem=parent.stem,
                    born_step=step,
                    last_seen_step=step,
                    parent_name=parent.name,
                    generation=parent.generation + 1,
                    center=_component_center(component),
                    mass=component.observation.mass,
                )
            observations.append(
                (
                    "split",
                    _split_text(parent, child_names, event_center, step),
                    event_center[0],
                    event_center[1],
                )
            )

        for identity in identities:
            if identity.relation not in {"merge_child", "complex_child"}:
                continue
            component = component_by_id[identity.component_id]
            parents = [
                self._inhabitants[parent_id]
                for parent_id in identity.parent_persistent_ids
                if parent_id in self._inhabitants
            ]
            if not parents:
                inhabitant = self._new_inhabitant(identity, component)
                self._inhabitants[identity.persistent_id] = inhabitant
                observations.append(
                    (
                        "seed",
                        _seed_text(inhabitant, step),
                        inhabitant.center[0],
                        inhabitant.center[1],
                    )
                )
                continue
            winner = min(
                parents,
                key=lambda item: (item.born_step, item.name, item.identity_id),
            )
            for parent_id in identity.parent_persistent_ids:
                self._inhabitants.pop(parent_id, None)
            center = _component_center(component)
            inhabitant = replace(
                winner,
                identity_id=identity.persistent_id,
                last_seen_step=step,
                center=center,
                mass=component.observation.mass,
            )
            self._inhabitants[identity.persistent_id] = inhabitant
            if len(parents) < 2:
                # Only one prior form fed this component, so nothing joined.
                # Reporting it as a meeting would invent an event.
                continue
            observations.append(
                (
                    "calm",
                    _merge_text(parents, winner, center, step, identity.persistent_id),
                    center[0],
                    center[1],
                )
            )

        for identity in identities:
            if identity.relation != "new":
                continue
            component = component_by_id[identity.component_id]
            inhabitant = self._new_inhabitant(identity, component)
            self._inhabitants[identity.persistent_id] = inhabitant
            observations.append(
                (
                    "seed",
                    _seed_text(inhabitant, step),
                    inhabitant.center[0],
                    inhabitant.center[1],
                )
            )
        return observations

    def _new_inhabitant(
        self,
        identity: PersistentComponentIdentity,
        component: SegmentedComponent,
    ) -> Inhabitant:
        name = self._namer.name(self._next_name_index)
        self._next_name_index += 1
        while name in self._assigned_names:
            name = self._namer.name(self._next_name_index)
            self._next_name_index += 1
        self._assigned_names.add(name)
        return Inhabitant(
            identity_id=identity.persistent_id,
            name=name,
            stem=name,
            born_step=component.observation.step,
            last_seen_step=component.observation.step,
            parent_name=None,
            generation=0,
            center=_component_center(component),
            mass=component.observation.mass,
        )

    def _expire_absent(
        self, step: int, present_ids: set[str]
    ) -> list[tuple[str, str, float | None, float | None]]:
        observations = []
        for identity_id, inhabitant in sorted(tuple(self._inhabitants.items())):
            if identity_id in present_ids:
                continue
            if step - inhabitant.last_seen_step <= self._grace_steps:
                continue
            del self._inhabitants[identity_id]
            observations.append(
                (
                    "collapse",
                    _collapse_text(inhabitant, step),
                    inhabitant.center[0],
                    inhabitant.center[1],
                )
            )
        return observations


def _component_center(component: SegmentedComponent) -> tuple[float, float]:
    return (
        component.observation.center_x,
        component.observation.center_y,
    )


def _seed_text(inhabitant: Inhabitant, step: int) -> str:
    template = _select_phrase(_SEED_PHRASES, step, inhabitant.identity_id)
    return template.format(
        name=inhabitant.name,
        region=_region_phrase(inhabitant.center),
    )


def _split_text(
    parent: Inhabitant,
    child_names: list[str],
    center: tuple[float, float],
    step: int,
) -> str:
    template = _select_phrase(_SPLIT_PHRASES, step, parent.identity_id)
    return template.format(
        parent=parent.name,
        names=_join_names(child_names),
        region=_region_phrase(center),
    )


def _merge_text(
    parents: list[Inhabitant],
    winner: Inhabitant,
    center: tuple[float, float],
    step: int,
    identity_id: str,
) -> str:
    template = _select_phrase(_MERGE_PHRASES, step, identity_id)
    return template.format(
        joined=_join_names([item.name for item in parents]),
        name=winner.name,
        region=_region_phrase(center),
    )


def _collapse_text(inhabitant: Inhabitant, step: int) -> str:
    template = _select_phrase(_COLLAPSE_PHRASES, step, inhabitant.identity_id)
    return template.format(
        name=inhabitant.name,
        region=_region_phrase(inhabitant.center),
    )


def _select_phrase(bank: tuple[str, ...], step: int, identity_id: str) -> str:
    digest = hashlib.sha256(f"{step}:{identity_id}".encode("ascii")).digest()
    return bank[int.from_bytes(digest[:4], "big") % len(bank)]


def _region_phrase(center: tuple[float, float]) -> str:
    x, y = center
    vertical = "northern" if y < 1.0 / 3.0 else "southern" if y >= 2.0 / 3.0 else ""
    horizontal = "western" if x < 1.0 / 3.0 else "eastern" if x >= 2.0 / 3.0 else ""
    if vertical and horizontal:
        corner = {
            ("northern", "western"): "northwest",
            ("northern", "eastern"): "northeast",
            ("southern", "western"): "southwest",
            ("southern", "eastern"): "southeast",
        }[(vertical, horizontal)]
        return f"in the {corner} reaches"
    if vertical:
        return f"in the {vertical} reaches"
    if horizontal:
        return f"in the {horizontal} reaches"
    return "near the center"


def _join_names(names: list[str]) -> str:
    if not names:
        return "the forms"
    if len(names) == 1:
        return names[0]
    if len(names) == 2:
        return f"{names[0]} and {names[1]}"
    return f"{', '.join(names[:-1])}, and {names[-1]}"


def _roman_numeral(value: int) -> str:
    if value < 1:
        raise ValueError("Roman numeral values must be positive")
    numerals = (
        (1000, "M"),
        (900, "CM"),
        (500, "D"),
        (400, "CD"),
        (100, "C"),
        (90, "XC"),
        (50, "L"),
        (40, "XL"),
        (10, "X"),
        (9, "IX"),
        (5, "V"),
        (4, "IV"),
        (1, "I"),
    )
    parts = []
    remainder = value
    for amount, numeral in numerals:
        count, remainder = divmod(remainder, amount)
        parts.append(numeral * count)
    return "".join(parts)


__all__ = ["Inhabitant", "InhabitantTracker"]
