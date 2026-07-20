from __future__ import annotations

import pytest

from amst.visual_evaluate import spearman_rank_correlation


def test_spearman_rank_correlation_handles_order_reversal_and_ties() -> None:
    assert spearman_rank_correlation([1, 2, 3], [1, 2, 3]) == pytest.approx(1.0)
    assert spearman_rank_correlation([1, 2, 3], [3, 2, 1]) == pytest.approx(-1.0)
    assert spearman_rank_correlation([1, 1, 2], [3, 3, 4]) == pytest.approx(1.0)


def test_spearman_rank_correlation_refuses_degenerate_inputs() -> None:
    assert spearman_rank_correlation([1], [1]) is None
    assert spearman_rank_correlation([1, 1], [2, 3]) is None
    assert spearman_rank_correlation([1, 2], [1]) is None
