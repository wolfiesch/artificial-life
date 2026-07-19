"""A capability probe proving that missing lineage is not silently scored as zero."""

from __future__ import annotations

from amst.schema import Trajectory

from .base import MetricAdapter


class LineageEventCountProbe(MetricAdapter):
    metric_id = "lineage_event_count_probe"
    version = "0.1.0-probe"
    required_fields = frozenset({"lineage"})
    score_direction = "higher"

    def _score(self, trajectory: Trajectory) -> tuple[float, dict[str, float]]:
        assert trajectory.lineage is not None
        count = float(len(trajectory.lineage))
        return count, {"lineage_event_count": count}
