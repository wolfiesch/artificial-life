from __future__ import annotations

from math import log2

import numpy as np
import pytest

from amst.evogrid import LINEAGE_DTYPE, build_evogrid_panel
from amst.metrics import (
    ModesExactComplexity,
    ModesExactNovelty,
    evogrid_modes_metrics,
    exact_modes_profile,
    validate_lineage_integrity,
)
from amst.schema import Trajectory


def _trajectory(lineage_rows: list[tuple[object, ...]]) -> Trajectory:
    lineage = np.array(lineage_rows, dtype=LINEAGE_DTYPE)
    steps = int(lineage["time"].max()) + 1 if len(lineage) else 2
    return Trajectory(
        run_id="analytic-genealogy",
        fixture_id="analytic-genealogy",
        condition_id="analytic",
        seed=1,
        states=np.zeros((steps, 1, 3), dtype=np.uint8),
        frames=None,
        sample_steps=(),
        labels={},
        metadata={},
        lineage=lineage,
    )


def _recurrent_component_trajectory() -> Trajectory:
    # Three non-overlapping organisms per generation. Genome 2 disappears from
    # the persistent set at time 2, then independently reappears at time 3.
    rows = [
        (1, 0, 3, 1, 1, False, 0.0),
        (1, 1, 4, 1, 3, True, 0.0),
        (1, 2, 5, 2, 2, False, 0.0),
        (2, 3, 6, 1, 1, False, 0.0),
        (2, 4, 7, 3, 3, False, 0.0),
        (2, 5, 8, 2, 2, False, 0.0),
        (3, 6, 9, 1, 2, True, 0.0),
        (3, 7, 10, 3, 3, False, 0.0),
        (3, 7, 11, 3, 3, False, 0.0),
        (4, 9, 12, 2, 2, False, 0.0),
        (4, 10, 13, 3, 3, False, 0.0),
        (4, 11, 14, 3, 3, False, 0.0),
    ]
    return _trajectory(rows)


def test_exact_modes_profile_matches_analytic_genealogy() -> None:
    profile = exact_modes_profile(
        _recurrent_component_trajectory(), filter_length=1, resolution=1
    )
    assert profile.observation_times == (0, 1, 2, 3)
    assert profile.persistent_component_counts == (
        ((1, 2), (2, 1)),
        ((1, 1), (3, 1), (2, 1)),
        ((1, 1), (3, 1)),
        ((2, 1), (3, 2)),
    )
    assert profile.change == (2.0, 1.0, 0.0, 1.0)
    assert profile.novelty == (2.0, 1.0, 0.0, 0.0)
    assert profile.ecology == pytest.approx(
        (
            -(2 / 3) * log2(2 / 3) - (1 / 3) * log2(1 / 3),
            log2(3),
            1.0,
            -(1 / 3) * log2(1 / 3) - (2 / 3) * log2(2 / 3),
        )
    )


def test_reappearing_component_adds_change_but_not_novelty() -> None:
    trajectory = _recurrent_component_trajectory()
    profile = exact_modes_profile(trajectory, filter_length=1)
    assert profile.change[-1] == 1.0
    assert profile.novelty[-1] == 0.0
    novelty = ModesExactNovelty(filter_length=1).score(trajectory)
    assert novelty.status == "ok"
    assert novelty.components["total"] == 3.0
    assert novelty.score == pytest.approx(0.75)


def test_complexity_is_user_defined_and_takes_persistent_maximum() -> None:
    result = ModesExactComplexity(
        component_complexity=float,
        complexity_id="analytic_component_value",
        filter_length=1,
    ).score(_recurrent_component_trajectory())
    assert result.status == "ok"
    assert result.score == pytest.approx(2.75)
    assert result.components["final"] == 3.0
    assert result.implementation["complexity_function"] == "analytic_component_value"


def test_modes_refuses_missing_or_too_short_genealogy() -> None:
    trajectory = _recurrent_component_trajectory()
    missing = Trajectory(
        run_id="missing-lineage",
        fixture_id=trajectory.fixture_id,
        condition_id=trajectory.condition_id,
        seed=trajectory.seed,
        states=trajectory.states,
        frames=None,
        sample_steps=(),
        labels={},
        metadata={},
    )
    missing_result = ModesExactNovelty(filter_length=1).score(missing)
    short_result = ModesExactNovelty(filter_length=5).score(trajectory)
    assert missing_result.status == "unsupported"
    assert missing_result.reason == "missing required fields: lineage"
    assert short_result.status == "unsupported"
    assert short_result.reason == "lineage horizon 4 is shorter than filter length 5"


def test_modes_reports_malformed_ancestry_as_error() -> None:
    trajectory = _trajectory(
        [
            (1, 0, 2, 1, 1, False, 0.0),
            (2, 999, 3, 1, 1, False, 0.0),
        ]
    )
    result = ModesExactNovelty(filter_length=1).score(trajectory)
    assert result.status == "error"
    assert result.reason == (
        "ValueError: every parent must be active in the immediately previous generation"
    )
    with pytest.raises(ValueError, match="immediately previous generation"):
        validate_lineage_integrity(trajectory)


def test_modes_rejects_reused_child_identity() -> None:
    trajectory = _trajectory(
        [
            (1, 0, 0, 1, 1, False, 0.0),
            (2, 0, 2, 1, 1, False, 0.0),
        ]
    )
    result = ModesExactNovelty(filter_length=1).score(trajectory)
    assert result.status == "error"
    assert result.reason == "ValueError: each birth must assign a new organism ID"


def test_evogrid_modes_score_reproduction_and_refuse_frozen_world() -> None:
    panel = build_evogrid_panel(101)
    metrics = evogrid_modes_metrics()
    evolving = panel[0]
    frozen = panel[-1]
    evolving_results = [metric.score(evolving) for metric in metrics]
    frozen_results = [metric.score(frozen) for metric in metrics]
    assert all(result.status == "ok" for result in evolving_results)
    assert all(result.status == "unsupported" for result in frozen_results)
    complexity = next(
        result
        for result in evolving_results
        if result.metric_id == "modes_exact_complexity"
    )
    assert complexity.score == 1.0
