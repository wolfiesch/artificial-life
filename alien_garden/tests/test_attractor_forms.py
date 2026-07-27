"""Contracts the multi-attractor search rests on.

Every test here defends a property that would fail silently. A descriptor that
quietly stopped being rotation invariant would report seed-angle variation as
species diversity, and the search would happily optimize for it.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from alien_garden.contracts import WorldState
from alien_garden.flow_lenia import FlowLeniaConfig
from alien_garden.reference_case import load_reference_case
from alien_garden.search.attractors import (
    ProbeDesign,
    attractor_score,
    evaluate_rule,
)
from alien_garden.search.forms import (
    DEFAULT_THRESHOLD,
    cluster_forms,
    describe_form,
    form_distance,
    separation,
)
from alien_garden.search.genome import Genome

PROJECT = Path(__file__).resolve().parents[1]
CASE_PATH = PROJECT / "configs/reference_world.json"
RUN_ID = "a" * 64

_SIZE = 96


def _blob(kind: str) -> WorldState:
    """Build a world holding one shape with a known appearance."""

    rows, columns = np.ogrid[:_SIZE, :_SIZE]
    offset_y = np.minimum(abs(rows - 48), _SIZE - abs(rows - 48))
    offset_x = np.minimum(abs(columns - 48), _SIZE - abs(columns - 48))
    radius = np.hypot(offset_y, offset_x)
    if kind == "disc":
        mask = radius <= 10
    elif kind == "large_disc":
        mask = radius <= 16
    elif kind == "ring":
        mask = (radius <= 12) & (radius >= 7)
    elif kind == "bar":
        mask = (abs(offset_y) <= 3) & (abs(offset_x) <= 16)
    elif kind == "colony":
        mask = np.zeros((_SIZE, _SIZE), dtype=bool)
        for center_y, center_x in ((30, 30), (30, 62), (62, 30), (62, 62)):
            distance = np.hypot(
                np.minimum(abs(rows - center_y), _SIZE - abs(rows - center_y)),
                np.minimum(abs(columns - center_x), _SIZE - abs(columns - center_x)),
            )
            mask |= distance <= 6
    else:
        raise ValueError(f"unknown shape {kind!r}")
    fields = np.zeros((2, _SIZE, _SIZE), dtype=np.float32)
    fields[0] = mask * 0.5
    fields[1] = mask * 0.2
    return WorldState(step=0, fields=np.ascontiguousarray(fields))


def test_form_descriptor_is_invariant_under_rotation() -> None:
    base = _blob("bar")
    for turns in (1, 2, 3):
        rotated = WorldState(
            step=0,
            fields=np.ascontiguousarray(np.rot90(base.fields, turns, axes=(1, 2))),
        )
        assert form_distance(
            describe_form(base, run_id=RUN_ID),
            describe_form(rotated, run_id=RUN_ID),
        ) == pytest.approx(0.0, abs=1e-12)


def test_form_descriptor_is_invariant_across_the_periodic_seam() -> None:
    base = _blob("disc")
    # Straddles both seams, so a non-periodic centroid would tear the component.
    rolled = WorldState(
        step=0,
        fields=np.ascontiguousarray(np.roll(base.fields, (48, 48), axis=(1, 2))),
    )
    assert form_distance(
        describe_form(base, run_id=RUN_ID), describe_form(rolled, run_id=RUN_ID)
    ) == pytest.approx(0.0, abs=1e-12)


def test_scale_is_not_diversity() -> None:
    """Mass conservation makes size free, so it must not read as a new form."""

    small = describe_form(_blob("disc"), run_id=RUN_ID)
    large = describe_form(_blob("large_disc"), run_id=RUN_ID)
    assert large.size > small.size * 1.4
    assert form_distance(small, large) < 0.02


@pytest.mark.parametrize(
    "left, right",
    [("disc", "bar"), ("disc", "colony"), ("bar", "colony")],
)
def test_visibly_different_shapes_clear_the_default_threshold(
    left: str, right: str
) -> None:
    distance = form_distance(
        describe_form(_blob(left), run_id=RUN_ID),
        describe_form(_blob(right), run_id=RUN_ID),
    )
    assert distance > DEFAULT_THRESHOLD


def test_uniform_synthetic_masks_understate_real_distance() -> None:
    """Guards the reason the threshold is not calibrated on synthetic shapes.

    A disc and a ring are obviously different to look at, yet as uniform binary
    masks they differ in only two of the seven shape features and land below the
    threshold. Real Flow-Lenia bodies differ in several features at once and
    span a far wider range, which is why `DEFAULT_THRESHOLD` is anchored on
    rendered outcomes instead. If this ever stops holding, the calibration note
    in `forms.py` is stale.
    """

    distance = form_distance(
        describe_form(_blob("disc"), run_id=RUN_ID),
        describe_form(_blob("ring"), run_id=RUN_ID),
    )
    assert 0.0 < distance < DEFAULT_THRESHOLD


def test_clustering_is_single_linkage_over_a_chain() -> None:
    """A chain of near-identical shapes is one creature, not three."""

    descriptors = [
        describe_form(_blob(kind), run_id=RUN_ID)
        for kind in ("disc", "large_disc", "disc")
    ]
    assert len(cluster_forms(descriptors, DEFAULT_THRESHOLD)) == 1

    mixed = descriptors + [describe_form(_blob("bar"), run_id=RUN_ID)]
    groups = cluster_forms(mixed, DEFAULT_THRESHOLD)
    assert len(groups) == 2
    assert separation(mixed, groups) > DEFAULT_THRESHOLD


def test_score_rejects_a_single_form_however_far_apart() -> None:
    assert (
        attractor_score(
            survival=1.0,
            persistence=1.0,
            cluster_separation=0.9,
            distinct_forms=1,
            target_forms=4,
        )
        == 0.0
    )


def test_score_gates_on_survival_and_persistence() -> None:
    full = attractor_score(
        survival=1.0,
        persistence=1.0,
        cluster_separation=0.15,
        distinct_forms=3,
        target_forms=4,
    )
    half_dead = attractor_score(
        survival=0.5,
        persistence=1.0,
        cluster_separation=0.15,
        distinct_forms=3,
        target_forms=4,
    )
    morphing = attractor_score(
        survival=1.0,
        persistence=0.2,
        cluster_separation=0.15,
        distinct_forms=3,
        target_forms=4,
    )
    assert half_dead == pytest.approx(full * 0.5)
    assert morphing == pytest.approx(full * 0.2)
    assert full > attractor_score(
        survival=1.0,
        persistence=1.0,
        cluster_separation=0.15,
        distinct_forms=2,
        target_forms=4,
    )


def test_probe_design_is_identical_for_every_rule() -> None:
    """Comparability depends on this: probes must not be redrawn per rule."""

    case = load_reference_case(CASE_PATH)
    root = Genome.from_case(case)
    design = ProbeDesign()
    first = design.probes(root)
    second = design.probes(root)
    assert first == second
    assert len(first) == design.count
    assert len({probe.seed for probe in first}) == design.count


def test_evaluate_rule_survives_a_rule_that_kills_every_probe() -> None:
    case = load_reference_case(CASE_PATH)
    config = FlowLeniaConfig(
        height=48,
        width=48,
        channels=case.config.channels,
        time_step=case.config.time_step,
        kernel_radius=case.config.kernel_radius,
        seed=case.config.seed,
    )
    root = Genome.from_case(case)
    # Zero amplitude seeds an empty world, so nothing can survive and the report
    # must still be well formed rather than raising out of the worker.
    empty = Genome(
        rule=root.rule,
        patch_size=8,
        amplitude=0.20,
        asymmetry=0.0,
        asymmetry_angle=0.0,
    )
    design = ProbeDesign(patch_scales=(0.25,), asymmetries=(0.0,))
    report = evaluate_rule(
        empty,
        config,
        design.probes(empty),
        64,
        threshold=0.06,
        target_forms=4,
    )
    assert report.score == 0.0
    assert report.distinct_forms == 0
    assert len(report.forms) == len(report.probes)
    assert len(report.clusters) == len(report.probes)
