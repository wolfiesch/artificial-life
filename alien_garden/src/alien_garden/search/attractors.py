"""Search for one rule that supports several different creatures at once.

`stock.py` records the constraint this search exists to break:

    Flow-Lenia applies a single rule to the whole world, so different genomes
    cannot keep their own physics on one torus. Seeding five genomes' bodies and
    running them under one genome's rule was tried and it froze the tank within
    a few thousand steps.

The tank therefore stocks one confirmed creature, replicated with rotated seed
asymmetry, and every body in the frame is the same body. That is the structural
cause of the visual monotony, and no shader fixes it.

The way out is to stop asking "which creature travels?" and ask "which *rule*
holds more than one creature?" A rule with several basins of attraction can host
several genuinely different bodies, all of which are real solutions of that one
rule, so none of them collapse into a neighbour's attractor.

Concretely, one candidate here is a **rule**, and it is evaluated by running a
fixed set of initial conditions under it and measuring how many distinct
persistent shapes come out. That differs from the motion search in three ways:

* The unit of evaluation is a rule plus a probe set, not a single world, so one
  evaluation costs `len(probes)` runs.
* The probe set is fixed across the entire search. Drawing fresh probes per rule
  would make a rule's form count depend on its luck rather than its physics.
* Only the rule mutates. `Genome.mutated_rule` exists for exactly this.

The objective mixes a smooth term and a staircase term on purpose. Cluster count
alone is an integer, so a search steered by it climbs a flat landscape until it
stumbles onto a boundary. Mean pairwise form distance gives the gradient; the
cluster count supplies the reward for actually crossing the threshold.
"""

from __future__ import annotations

# `runner` sets the single-thread environment variables NumPy reads at import
# time. It must be imported before anything here pulls NumPy in, including in a
# spawned worker that imports this module fresh.
from .runner import (  # isort: skip
    DEFAULT_WORKERS,
    Horizons,
    map_workers,
)

import argparse  # noqa: E402
import hashlib  # noqa: E402
import json  # noqa: E402
import math  # noqa: E402
import time  # noqa: E402
from dataclasses import dataclass, field, replace  # noqa: E402
from pathlib import Path  # noqa: E402

import numpy as np  # noqa: E402

from alien_garden.contracts import WorldState  # noqa: E402
from alien_garden.flow_lenia import FlowLeniaConfig  # noqa: E402
from alien_garden.reference_case import load_reference_case  # noqa: E402

from .fast_engine import FastFlowLenia  # noqa: E402
from .forms import (  # noqa: E402
    DEFAULT_THRESHOLD,
    FEATURE_NAMES,
    FormDescriptor,
    cluster_forms,
    dead_form,
    describe_form,
    form_distance,
    mean_pairwise,
    separation,
)
from .genome import Genome  # noqa: E402

CONFIG_ROOT = Path(__file__).resolve().parents[3] / "configs"

# Cluster separation, not raw spread, is the quality term: raw spread is
# inflated by variation *within* one creature's cluster. Measured separations
# for the two rules already in hand are 0.1225 (unsearched reference) and 0.1374
# (the motion-searched rule the tank runs today), so 0.25 leaves the search room
# above the baseline without saturating immediately.
SEPARATION_REFERENCE = 0.25
SEPARATION_EDGES: tuple[float, ...] = (0.11, 0.14, 0.18, 0.23, 0.30)
MAX_FORM_BIN = 8


@dataclass(frozen=True, slots=True)
class Probe:
    """One initial condition applied identically to every candidate rule."""

    label: str
    patch_size: int
    amplitude: float
    asymmetry: float
    asymmetry_angle: float
    seed: int

    def to_dict(self) -> dict[str, object]:
        """Return the serialized form the stock builder reseeds from."""

        return {
            "label": self.label,
            "patch_size": self.patch_size,
            "amplitude": self.amplitude,
            "asymmetry": self.asymmetry,
            "asymmetry_angle": self.asymmetry_angle,
            "seed": self.seed,
        }

    @classmethod
    def from_dict(cls, values: dict) -> Probe:
        """Rebuild a probe from its serialized form."""

        return cls(
            label=str(values["label"]),
            patch_size=int(values["patch_size"]),
            amplitude=float(values["amplitude"]),
            asymmetry=float(values["asymmetry"]),
            asymmetry_angle=float(values["asymmetry_angle"]),
            seed=int(values["seed"]),
        )

    def applied_to(self, genome: Genome) -> Genome:
        """Return the rule under this probe's initial condition."""

        return replace(
            genome,
            patch_size=self.patch_size,
            amplitude=self.amplitude,
            asymmetry=self.asymmetry,
            asymmetry_angle=self.asymmetry_angle,
        )


@dataclass(frozen=True, slots=True)
class ProbeDesign:
    """A fixed, rule-independent set of initial conditions.

    Flow-Lenia conserves mass, so the matter a seed carries is the strongest
    single selector of which basin a world falls into: one rule can hold a small
    dense soliton and a large ragged colony. The design spans seeded mass first,
    through patch size, and seed shape second, through asymmetry.

    Asymmetry angle varies too, but it cannot manufacture diversity: the form
    descriptor is rotation invariant by construction, so two probes differing
    only in angle score as the same creature.
    """

    patch_scales: tuple[float, ...] = (0.4, 0.7, 1.0, 1.4)
    asymmetries: tuple[float, ...] = (0.0, 0.7)
    seed: int = 7717

    def __post_init__(self) -> None:
        if not self.patch_scales or not self.asymmetries:
            raise ValueError("probe design needs a scale and an asymmetry")
        if any(scale <= 0.0 for scale in self.patch_scales):
            raise ValueError("patch scales must be positive")
        if any(not 0.0 <= value <= 1.0 for value in self.asymmetries):
            raise ValueError("asymmetries must be in [0, 1]")

    @property
    def count(self) -> int:
        """Return how many runs one rule evaluation costs."""

        return len(self.patch_scales) * len(self.asymmetries)

    def probes(self, root: Genome) -> tuple[Probe, ...]:
        """Return the probe set, ordered cheapest seed first."""

        generator = np.random.default_rng(self.seed)
        probes = []
        for scale in self.patch_scales:
            size = max(4, int(round(root.patch_size * scale)))
            for asymmetry in self.asymmetries:
                probes.append(
                    Probe(
                        label=f"s{size}a{asymmetry:.2f}",
                        patch_size=size,
                        amplitude=root.amplitude,
                        asymmetry=asymmetry,
                        asymmetry_angle=float(
                            generator.uniform(0.0, 2.0 * math.pi)
                        ),
                        seed=int(generator.integers(0, 2**31 - 1)),
                    )
                )
        return tuple(probes)

    def to_dict(self) -> dict[str, object]:
        """Return the JSON-compatible design record."""

        return {
            "patch_scales": list(self.patch_scales),
            "asymmetries": list(self.asymmetries),
            "seed": self.seed,
        }


@dataclass(frozen=True, slots=True)
class RuleReport:
    """What one rule did to the whole probe set."""

    probes: tuple[Probe, ...]
    forms: tuple[FormDescriptor, ...]
    clusters: tuple[int, ...]
    persistences: tuple[float, ...]
    probe_count: int
    survival: float
    persistence: float
    spread: float
    separation: float
    distinct_forms: int
    score: float
    horizon: int

    def to_dict(self) -> dict[str, object]:
        """Return the archive record, including per-probe reseeding data."""

        return {
            "probe_count": self.probe_count,
            "survival": self.survival,
            "persistence": self.persistence,
            "spread": self.spread,
            "separation": self.separation,
            "distinct_forms": self.distinct_forms,
            "score": self.score,
            "horizon": self.horizon,
            "probes": [
                {
                    **probe.to_dict(),
                    "cluster": cluster,
                    "persistence": persistence,
                    "form": form.to_dict(),
                }
                for probe, form, cluster, persistence in zip(
                    self.probes,
                    self.forms,
                    self.clusters,
                    self.persistences,
                    strict=True,
                )
            ],
        }


def dead_report(probes: tuple[Probe, ...], horizon: int) -> RuleReport:
    """Return the report for a rule that produced nothing measurable."""

    return RuleReport(
        probes=probes,
        forms=tuple(dead_form() for _ in probes),
        clusters=tuple(-1 for _ in probes),
        persistences=tuple(0.0 for _ in probes),
        probe_count=len(probes),
        survival=0.0,
        persistence=0.0,
        spread=0.0,
        separation=0.0,
        distinct_forms=0,
        score=0.0,
        horizon=horizon,
    )


def attractor_score(
    *,
    survival: float,
    persistence: float,
    cluster_separation: float,
    distinct_forms: int,
    target_forms: int,
) -> float:
    """Blend the smooth separation gradient with the cluster-count reward.

    Survival and persistence gate multiplicatively. A rule that shreds half its
    probes, or whose shapes are still morphing at the horizon, has not shown an
    attractor no matter how different the snapshots look.
    """

    if distinct_forms < 2:
        # One cluster means one creature. The smooth term has to be zero here
        # too, otherwise noise between near-identical shapes reads as variety.
        return 0.0
    separation_term = min(1.0, cluster_separation / SEPARATION_REFERENCE)
    forms_term = min(1.0, (distinct_forms - 1) / max(1, target_forms - 1))
    return survival * persistence * (0.55 * separation_term + 0.45 * forms_term)


def run_probe(
    genome: Genome, config: FlowLeniaConfig, seed: int, steps: int
) -> tuple[WorldState, WorldState]:
    """Return the half-horizon and full-horizon states for one probe.

    Public because `evaluate_rule` deliberately returns measurements rather than
    worlds, so a search wave never holds a state per candidate in memory. Tools
    that need the fields themselves, such as the contact-sheet renderer, re-run
    the probe through this.
    """

    engine = FastFlowLenia(config=config, rule=genome.rule)
    state = genome.seeded_state(config, seed)
    middle = state
    half = max(1, steps // 2)
    for index in range(steps):
        state = engine.step(state)
        if index + 1 == half:
            middle = state
    return middle, state


def _run_id(genome: Genome, seed: int) -> str:
    payload = repr(genome.to_dict()).encode("utf-8") + str(seed).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def evaluate_rule(
    genome: Genome,
    config: FlowLeniaConfig,
    probes: tuple[Probe, ...],
    steps: int,
    *,
    threshold: float,
    target_forms: int,
) -> RuleReport:
    """Run every probe under one rule and report the distinct forms it holds.

    Survival is measured against the full probe count even when the sweep exits
    early, so an abort can never flatter a rule.
    """

    forms: list[FormDescriptor] = []
    persistences: list[float] = []
    dead = 0

    for probe in probes:
        seeded = probe.applied_to(genome)
        run_id = _run_id(seeded, probe.seed)
        try:
            middle, final = run_probe(seeded, config, probe.seed, steps)
        except (FloatingPointError, OverflowError, ValueError):
            forms.append(dead_form())
            persistences.append(0.0)
            dead += 1
        else:
            middle_form = describe_form(middle, run_id=run_id)
            final_form = describe_form(final, run_id=run_id)
            forms.append(final_form)
            persistences.append(
                max(0.0, 1.0 - form_distance(middle_form, final_form))
                if middle_form.alive and final_form.alive
                else 0.0
            )
            if not final_form.alive:
                dead += 1
        # Two survivors are the minimum that can show more than one form, so
        # once that is out of reach the remaining probes cannot change the
        # score. This exits early without discarding a reachable candidate.
        if dead > len(probes) - 2:
            break

    while len(forms) < len(probes):
        forms.append(dead_form())
        persistences.append(0.0)

    alive = [index for index, form in enumerate(forms) if form.alive]
    if len(alive) < 2:
        return dead_report(probes, steps)

    living = [forms[index] for index in alive]
    groups = cluster_forms(living, threshold)
    clusters = [-1] * len(forms)
    for cluster_index, members in enumerate(groups):
        for member in members:
            clusters[alive[member]] = cluster_index

    survival = len(alive) / len(probes)
    persistence = sum(persistences[index] for index in alive) / len(alive)
    spread = mean_pairwise(living)
    cluster_separation = separation(living, groups)
    return RuleReport(
        probes=probes,
        forms=tuple(forms),
        clusters=tuple(clusters),
        persistences=tuple(persistences),
        probe_count=len(probes),
        survival=survival,
        persistence=persistence,
        spread=spread,
        separation=cluster_separation,
        distinct_forms=len(groups),
        score=attractor_score(
            survival=survival,
            persistence=persistence,
            cluster_separation=cluster_separation,
            distinct_forms=len(groups),
            target_forms=target_forms,
        ),
        horizon=steps,
    )


@dataclass(frozen=True, slots=True)
class RuleTrial:
    """One candidate rule and the wave it was drawn in."""

    genome: Genome
    generation: int


@dataclass(frozen=True, slots=True)
class RuleOutcome:
    """The result of evaluating one candidate rule."""

    trial: RuleTrial
    report: RuleReport
    promoted: bool


_Argument = tuple[RuleTrial, FlowLeniaConfig, tuple[Probe, ...], int, float, int]


def evaluate_trial(argument: _Argument) -> RuleOutcome:
    """Evaluate one rule. Executed in a worker process."""

    trial, config, probes, steps, threshold, target_forms = argument
    report = evaluate_rule(
        trial.genome,
        config,
        probes,
        steps,
        threshold=threshold,
        target_forms=target_forms,
    )
    return RuleOutcome(trial, report, report.horizon > 0)


def evaluate_rule_batch(
    trials: list[RuleTrial],
    config: FlowLeniaConfig,
    probes: tuple[Probe, ...],
    horizons: Horizons,
    *,
    threshold: float,
    target_forms: int,
    workers: int = DEFAULT_WORKERS,
) -> tuple[list[RuleOutcome], int]:
    """Screen every rule cheaply, then confirm the wave's most varied ones."""

    if not trials:
        return [], 0

    screened = map_workers(
        evaluate_trial,
        [
            (trial, config, probes, horizons.screen_steps, threshold, target_forms)
            for trial in trials
        ],
        workers,
    )
    living = sorted(
        (outcome for outcome in screened if outcome.report.score > 0.0),
        key=lambda outcome: outcome.report.score,
        reverse=True,
    )
    quota = max(
        horizons.minimum_promoted,
        int(round(len(trials) * horizons.promote_fraction)),
    )
    promoted = living[:quota]
    promoted_ids = {id(outcome) for outcome in promoted}
    rejected = [
        replace(outcome, promoted=False)
        for outcome in screened
        if id(outcome) not in promoted_ids
    ]

    confirmed = map_workers(
        evaluate_trial,
        [
            (
                outcome.trial,
                config,
                probes,
                horizons.confirm_steps,
                threshold,
                target_forms,
            )
            for outcome in promoted
        ],
        workers,
    )
    return confirmed + rejected, len(confirmed)


def attractor_cell(report: RuleReport) -> tuple[int, int]:
    """Return the discrete archive bin for one rule."""

    forms = min(report.distinct_forms, MAX_FORM_BIN)
    band = int(np.searchsorted(SEPARATION_EDGES, report.separation, side="right"))
    return forms, band


@dataclass(frozen=True, slots=True)
class RuleOccupant:
    """One retained rule and the probe evidence that earned its cell."""

    genome: Genome
    report: RuleReport
    generation: int

    def to_dict(self) -> dict[str, object]:
        return {
            "genome": self.genome.to_dict(),
            "generation": self.generation,
            "attractors": self.report.to_dict(),
        }


@dataclass
class RuleArchive:
    """Best-per-cell archive over the form-count and separation grid."""

    cells: dict[tuple[int, int], RuleOccupant] = field(default_factory=dict)
    considered: int = 0
    survived: int = 0

    def consider(self, occupant: RuleOccupant) -> bool:
        """Insert the occupant if its cell is empty or it beats the resident."""

        self.considered += 1
        if occupant.report.score <= 0.0:
            return False
        self.survived += 1
        key = attractor_cell(occupant.report)
        resident = self.cells.get(key)
        if resident is None or occupant.report.score > resident.report.score:
            self.cells[key] = occupant
            return True
        return False

    def parents(
        self, generator: np.random.Generator, count: int
    ) -> list[RuleOccupant]:
        """Sample parents, biased toward the objective rather than form count.

        Form count is bounded above by the probe count, and measured runs
        saturate it in the first wave: the motion-searched rule already reaches
        7 of 8 and mutants of it reach 8 of 8. Weighting by form count therefore
        makes almost every archived rule equally likely to breed, which is no
        selection pressure at all. Score keeps discriminating after the count
        tops out, because separation is 55 percent of it.
        """

        occupants = list(self.cells.values())
        if not occupants or count <= 0:
            return []
        weights = np.array(
            [occupant.report.score for occupant in occupants], dtype=np.float64
        )
        total = float(weights.sum())
        if total <= 0.0:
            weights = np.ones(len(occupants), dtype=np.float64)
            total = float(weights.sum())
        weights /= total
        picks = generator.choice(len(occupants), size=count, p=weights)
        return [occupants[int(index)] for index in picks]

    def best(self, limit: int = 10) -> list[RuleOccupant]:
        """Return the strongest rules by the objective they were selected on."""

        return sorted(
            self.cells.values(),
            key=lambda occupant: (
                occupant.report.score,
                occupant.report.distinct_forms,
            ),
            reverse=True,
        )[:limit]

    def save(self, path: Path) -> None:
        """Write the archive in the schema the stock builder reads."""

        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "schema": "alien-garden-attractor-archive-v0",
            "considered": self.considered,
            "survived": self.survived,
            "features": list(FEATURE_NAMES),
            "separation_edges": list(SEPARATION_EDGES),
            "cells": [
                {"cell": list(key), **occupant.to_dict()}
                for key, occupant in sorted(self.cells.items())
            ],
        }
        path.write_text(json.dumps(payload, indent=2, sort_keys=True))


@dataclass(frozen=True, slots=True)
class AttractorSpec:
    """Everything that determines one reproducible multi-attractor search."""

    case_name: str = "reference_world.json"
    waves: int = 10
    wave_size: int = 32
    mutation_scale: float = 0.15
    exploration_fraction: float = 0.20
    exploration_boost: float = 3.0
    workers: int = DEFAULT_WORKERS
    seed: int = 20260727
    threshold: float = DEFAULT_THRESHOLD
    target_forms: int = 6
    design: ProbeDesign = ProbeDesign()
    horizons: Horizons = Horizons(screen_steps=192, confirm_steps=768)

    def __post_init__(self) -> None:
        if self.waves < 1 or self.wave_size < 1:
            raise ValueError("waves and wave_size must be positive")
        if not 0.0 <= self.exploration_fraction <= 1.0:
            raise ValueError("exploration_fraction must be in [0, 1]")
        if self.mutation_scale <= 0.0:
            raise ValueError("mutation_scale must be positive")
        if self.exploration_boost < 1.0:
            raise ValueError("exploration_boost must be at least 1")
        if not 0.0 < self.threshold < 1.0:
            raise ValueError("threshold must be in (0, 1)")
        if self.target_forms < 2:
            raise ValueError("target_forms must be at least 2")


def run_attractor_search(
    spec: AttractorSpec, output: Path, quiet: bool = False
) -> RuleArchive:
    """Search for rules whose probe set settles into several distinct forms."""

    case = load_reference_case(CONFIG_ROOT / spec.case_name)
    config = FlowLeniaConfig(
        height=case.config.height,
        width=case.config.width,
        channels=case.config.channels,
        time_step=case.config.time_step,
        kernel_radius=case.config.kernel_radius,
        seed=case.config.seed,
    )
    root = Genome.from_case(case)
    probes = spec.design.probes(root)
    generator = np.random.default_rng(spec.seed)
    archive = RuleArchive()
    started = time.perf_counter()

    if not quiet:
        print(
            f"case {case.identifier}  grid {config.height}x{config.width}"
            f"x{config.channels}  workers {spec.workers}"
        )
        print(
            f"{len(probes)} probes/rule  "
            f"screen {spec.horizons.screen_steps} steps, "
            f"confirm {spec.horizons.confirm_steps} steps, "
            f"{spec.waves} waves x {spec.wave_size}"
        )
        print(f"probe set: {', '.join(probe.label for probe in probes)}")
        header = (
            f"{'wave':>5}{'evaluated':>11}{'confirmed':>11}{'cells':>7}"
            f"{'forms':>7}{'separate':>10}{'persist':>9}{'sec':>8}"
        )
        print(header)
        print("-" * len(header))

    explore_count = max(1, int(spec.wave_size * spec.exploration_fraction))
    for wave in range(spec.waves):
        parents = archive.parents(generator, spec.wave_size - explore_count)
        # Only the rule mutates here, so an exploration restart has no seeding
        # randomness to carry it away from the reference. A restart at the
        # exploitation scale would sit one gentle step from the same rule every
        # wave, which is not exploration. Restarts therefore take a wider jump
        # and are expected to die often; the survival gate filters them.
        exploration_scale = spec.mutation_scale * spec.exploration_boost
        scaled = [(root, exploration_scale) for _ in range(explore_count)]
        scaled.extend((parent.genome, spec.mutation_scale) for parent in parents)
        while len(scaled) < spec.wave_size:
            scaled.append((root, exploration_scale))

        trials = [
            RuleTrial(
                genome=replace(
                    genome, rule=genome.mutated_rule(generator, scale)
                ),
                generation=wave,
            )
            for genome, scale in scaled
        ]

        wave_started = time.perf_counter()
        outcomes, confirmed = evaluate_rule_batch(
            trials,
            config,
            probes,
            spec.horizons,
            threshold=spec.threshold,
            target_forms=spec.target_forms,
            workers=spec.workers,
        )
        for outcome in outcomes:
            # Only confirmed rules ran the long horizon. Screened-out ones keep
            # their short-horizon score, which the archive treats as provisional
            # evidence and a confirmed rule will outrank in the same cell.
            if not outcome.promoted:
                continue
            archive.consider(
                RuleOccupant(
                    genome=outcome.trial.genome,
                    report=outcome.report,
                    generation=outcome.trial.generation,
                )
            )
        best = archive.best(1)
        if not quiet:
            report = best[0].report if best else None
            print(
                f"{wave:>5}{archive.considered:>11}{confirmed:>11}"
                f"{len(archive.cells):>7}"
                f"{(report.distinct_forms if report else 0):>7}"
                f"{(report.separation if report else 0.0):>10.3f}"
                f"{(report.persistence if report else 0.0):>9.3f}"
                f"{time.perf_counter() - wave_started:>8.1f}"
            )
        archive.save(output / "archive.json")

    elapsed = time.perf_counter() - started
    summary = {
        "schema": "alien-garden-attractor-expedition-v0",
        "case": case.identifier,
        "waves": spec.waves,
        "wave_size": spec.wave_size,
        "mutation_scale": spec.mutation_scale,
        "exploration_fraction": spec.exploration_fraction,
        "exploration_boost": spec.exploration_boost,
        "workers": spec.workers,
        "seed": spec.seed,
        "threshold": spec.threshold,
        "target_forms": spec.target_forms,
        "design": spec.design.to_dict(),
        "probes": [probe.to_dict() for probe in probes],
        "screen_steps": spec.horizons.screen_steps,
        "confirm_steps": spec.horizons.confirm_steps,
        "evaluated": archive.considered,
        "survived": archive.survived,
        "cells_filled": len(archive.cells),
        "elapsed_seconds": elapsed,
        "rules_per_second": archive.considered / elapsed if elapsed > 0 else 0.0,
        "best": [occupant.to_dict() for occupant in archive.best(10)],
    }
    (output / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True))

    if not quiet:
        print(
            f"\n{archive.considered} rules in {elapsed:.1f}s, "
            f"{len(archive.cells)} cells filled"
        )
        header = (
            f"{'rank':>5}{'forms':>7}{'spread':>9}{'separation':>12}"
            f"{'survival':>10}{'persist':>9}{'score':>8}"
        )
        print(f"\n{header}")
        for rank, occupant in enumerate(archive.best(10), start=1):
            report = occupant.report
            print(
                f"{rank:>5}{report.distinct_forms:>7}{report.spread:>9.3f}"
                f"{report.separation:>12.3f}{report.survival:>10.2f}"
                f"{report.persistence:>9.3f}{report.score:>8.3f}"
            )
    return archive


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Search for a Flow-Lenia rule that holds several creatures."
    )
    parser.add_argument("--case", default="reference_world.json")
    parser.add_argument("--waves", type=int, default=10)
    parser.add_argument("--wave-size", type=int, default=32)
    parser.add_argument("--mutation-scale", type=float, default=0.15)
    parser.add_argument("--exploration-fraction", type=float, default=0.20)
    parser.add_argument(
        "--exploration-boost",
        type=float,
        default=3.0,
        help="mutation-scale multiplier for exploration restarts",
    )
    parser.add_argument("--workers", type=int, default=DEFAULT_WORKERS)
    parser.add_argument("--seed", type=int, default=20260727)
    parser.add_argument("--screen-steps", type=int, default=192)
    parser.add_argument("--confirm-steps", type=int, default=768)
    parser.add_argument("--promote-fraction", type=float, default=0.25)
    parser.add_argument(
        "--threshold",
        type=float,
        default=DEFAULT_THRESHOLD,
        help=(
            "shape distance above which two forms count as different creatures. "
            "See forms.DEFAULT_THRESHOLD for the calibration: it is anchored on "
            "human reading of a rendered contact sheet, which reported roughly "
            "five kinds where the metric at 0.06 reported seven."
        ),
    )
    parser.add_argument("--target-forms", type=int, default=6)
    parser.add_argument(
        "--patch-scales",
        type=float,
        nargs="+",
        default=[0.4, 0.7, 1.0, 1.4],
        help="seed sizes as multiples of the case patch, the main basin selector",
    )
    parser.add_argument(
        "--asymmetries", type=float, nargs="+", default=[0.0, 0.7]
    )
    parser.add_argument("--probe-seed", type=int, default=7717)
    parser.add_argument(
        "--output", type=Path, default=Path("artifacts/attractor-expedition-v0")
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run one multi-attractor search from the command line."""

    arguments = _parser().parse_args(argv)
    arguments.output.mkdir(parents=True, exist_ok=True)
    spec = AttractorSpec(
        case_name=arguments.case,
        waves=arguments.waves,
        wave_size=arguments.wave_size,
        mutation_scale=arguments.mutation_scale,
        exploration_fraction=arguments.exploration_fraction,
        exploration_boost=arguments.exploration_boost,
        workers=arguments.workers,
        seed=arguments.seed,
        threshold=arguments.threshold,
        target_forms=arguments.target_forms,
        design=ProbeDesign(
            patch_scales=tuple(arguments.patch_scales),
            asymmetries=tuple(arguments.asymmetries),
            seed=arguments.probe_seed,
        ),
        horizons=Horizons(
            screen_steps=arguments.screen_steps,
            confirm_steps=arguments.confirm_steps,
            promote_fraction=arguments.promote_fraction,
        ),
    )
    run_attractor_search(spec, arguments.output)
    return 0


__all__ = [
    "AttractorSpec",
    "CONFIG_ROOT",
    "Probe",
    "ProbeDesign",
    "RuleArchive",
    "RuleOccupant",
    "RuleOutcome",
    "RuleReport",
    "RuleTrial",
    "attractor_cell",
    "attractor_score",
    "evaluate_rule",
    "evaluate_rule_batch",
    "evaluate_trial",
    "main",
    "run_attractor_search",
    "run_probe",
]


if __name__ == "__main__":
    raise SystemExit(main())
