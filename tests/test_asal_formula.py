from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from amst.metrics.asal import (
    ASAL_UPSTREAM_COMMIT,
    asal_canonical_novelty,
    asal_open_endedness_raw,
)


def golden() -> dict:
    path = Path(__file__).parent / "fixtures" / "asal_open_endedness_golden.json"
    return json.loads(path.read_text())


def test_numpy_formula_matches_upstream_golden_cases() -> None:
    fixture = golden()
    assert fixture["upstream_commit"] == ASAL_UPSTREAM_COMMIT
    for case in fixture["cases"]:
        embeddings = np.asarray(case["embeddings"], dtype=case["dtype"])
        assert asal_open_endedness_raw(embeddings) == pytest.approx(
            case["upstream_raw_score"], abs=1e-7
        ), case["case_id"]


def test_reference_edge_cases_are_preserved() -> None:
    fixture = {case["case_id"]: case for case in golden()["cases"]}
    assert fixture["identical"]["upstream_raw_score"] == pytest.approx(0.75)
    assert fixture["orthogonal"]["upstream_raw_score"] == pytest.approx(0.0)
    assert fixture["alternating_antipodal"]["upstream_raw_score"] == pytest.approx(0.5)


def test_canonical_view_only_reverses_direction() -> None:
    embeddings = np.eye(4, dtype=np.float32)
    assert asal_canonical_novelty(embeddings) == pytest.approx(
        1.0 - asal_open_endedness_raw(embeddings)
    )


@pytest.mark.parametrize(
    "embeddings, message",
    [
        (np.zeros(4), "shape"),
        (np.empty((0, 4)), "empty"),
        (np.array([[np.nan, 0.0]]), "finite"),
    ],
)
def test_invalid_embeddings_are_rejected(embeddings: np.ndarray, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        asal_open_endedness_raw(embeddings)
