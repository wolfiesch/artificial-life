from __future__ import annotations

from amst.fixtures import build_smoke_fixtures
from amst.metrics import (
    CompressionResistance,
    HandcraftedVisualNovelty,
    LineageEventCountProbe,
    MetricAdapter,
    RawStateEntropy,
)
from amst.schema import Trajectory


def _fixtures():
    return {item.fixture_id: item for item in build_smoke_fixtures()}


def test_noise_exceeds_static_entropy_and_compression() -> None:
    fixtures = _fixtures()
    static = fixtures["smoke_static"]
    noise = fixtures["smoke_noise"]
    assert RawStateEntropy().score(noise).score > RawStateEntropy().score(static).score
    assert (
        CompressionResistance().score(noise).score
        > CompressionResistance().score(static).score
    )


def test_palette_cycle_increases_placeholder_visual_novelty() -> None:
    fixtures = _fixtures()
    metric = HandcraftedVisualNovelty()
    motion = metric.score(fixtures["smoke_motion"])
    palette = metric.score(fixtures["smoke_palette_cycle"])
    assert motion.score is not None
    assert palette.score is not None
    assert palette.score > motion.score


def test_lineage_probe_returns_unsupported() -> None:
    result = LineageEventCountProbe().score(_fixtures()["smoke_motion"])
    assert result.status == "unsupported"
    assert result.score is None
    assert result.reason == "missing required fields: lineage"


def test_adapter_failure_is_recorded_as_infrastructure_error() -> None:
    class BrokenMetric(MetricAdapter):
        metric_id = "broken_test_metric"
        version = "test"
        required_fields = frozenset({"states"})
        score_direction = "higher"

        def _score(self, trajectory: Trajectory) -> tuple[float, dict[str, float]]:
            del trajectory
            raise RuntimeError("deliberate adapter failure")

    result = BrokenMetric().score(_fixtures()["smoke_static"])
    assert result.status == "error"
    assert result.score is None
    assert result.reason == "RuntimeError: deliberate adapter failure"
