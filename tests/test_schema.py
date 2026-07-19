from __future__ import annotations

import numpy as np
import pytest
from types import MappingProxyType

from amst.fixtures import build_smoke_fixtures
from amst.hashing import array_sha256, canonical_json_sha256, json_compatible
from amst.schema import MetricResult


def test_array_hash_includes_shape_and_dtype() -> None:
    values = np.arange(8, dtype=np.uint8)
    assert array_sha256(values) != array_sha256(values.reshape(2, 4))
    assert array_sha256(values) != array_sha256(values.astype(np.uint16))


def test_canonical_json_hash_is_key_order_independent() -> None:
    assert canonical_json_sha256({"a": 1, "b": 2}) == canonical_json_sha256(
        {"b": 2, "a": 1}
    )


def test_canonical_json_hash_accepts_nested_read_only_mappings() -> None:
    mutable = {"labels": {"R": "absent"}, "shape": [128, 64, 64]}
    read_only = {"labels": MappingProxyType({"R": "absent"}), "shape": (128, 64, 64)}
    assert canonical_json_sha256(read_only) == canonical_json_sha256(mutable)


def test_json_compatible_recurses_through_lists_and_read_only_mappings() -> None:
    value = [MappingProxyType({"R": "absent"}), (np.int64(7),)]
    assert json_compatible(value) == [{"R": "absent"}, [7]]


def test_trajectory_arrays_are_read_only() -> None:
    trajectory = build_smoke_fixtures()[0]
    with pytest.raises(ValueError):
        trajectory.states[0, 0, 0] = 1
    assert trajectory.frames is not None
    with pytest.raises(ValueError):
        trajectory.frames[0, 0, 0, 0] = 1


def test_metric_result_requires_score_or_reason() -> None:
    with pytest.raises(ValueError):
        MetricResult(
            metric_id="bad",
            metric_version="0",
            run_id="run",
            status="ok",
            score=None,
            score_direction="higher",
        )
    with pytest.raises(ValueError):
        MetricResult(
            metric_id="bad",
            metric_version="0",
            run_id="run",
            status="unsupported",
            score=None,
            score_direction="higher",
        )
