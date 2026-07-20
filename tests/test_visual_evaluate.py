from __future__ import annotations

from dataclasses import replace

import pytest

from amst.fixtures import build_smoke_fixtures
from amst.integrity import appearance_provenance_checks
from amst.transforms import build_appearance_panel
from amst.visual_evaluate import spearman_rank_correlation


def test_spearman_rank_correlation_handles_order_reversal_and_ties() -> None:
    assert spearman_rank_correlation([1, 2, 3], [1, 2, 3]) == pytest.approx(1.0)
    assert spearman_rank_correlation([1, 2, 3], [3, 2, 1]) == pytest.approx(-1.0)
    assert spearman_rank_correlation([1, 1, 2], [3, 3, 4]) == pytest.approx(1.0)


def test_spearman_rank_correlation_refuses_degenerate_inputs() -> None:
    assert spearman_rank_correlation([1], [1]) is None
    assert spearman_rank_correlation([1, 1], [2, 3]) is None
    assert spearman_rank_correlation([1, 2], [1]) is None


def test_appearance_provenance_rejects_a_false_source_hash() -> None:
    panel = build_appearance_panel(build_smoke_fixtures(17))
    assert all(check["passed"] for check in appearance_provenance_checks(panel))
    target = next(
        trajectory
        for trajectory in panel
        if trajectory.metadata["appearance_transform"]["transform_id"]
        == "brightness_85"
    )
    metadata = dict(target.metadata)
    metadata["source_state_sha256"] = "0" * 64
    corrupted = replace(target, metadata=metadata)
    mutated = tuple(
        corrupted if trajectory is target else trajectory for trajectory in panel
    )
    failed = [
        check["check_id"]
        for check in appearance_provenance_checks(mutated)
        if not check["passed"]
    ]
    assert failed == [
        f"{target.metadata['source_run_id']}_source_hashes_truthful"
    ]
