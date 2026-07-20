"""Shared adapter behavior and unsupported-input handling."""

from __future__ import annotations

from abc import ABC, abstractmethod
from time import perf_counter

from amst.schema import MetricResult, ScoreDirection, Trajectory


class UnsupportedMetricInput(ValueError):
    """Raised when a present input cannot support a metric's declared method."""


class MetricAdapter(ABC):
    metric_id: str
    version: str
    required_fields: frozenset[str]
    score_direction: ScoreDirection

    def implementation_metadata(self) -> dict[str, str]:
        return {"adapter": type(self).__name__}

    def score(self, trajectory: Trajectory) -> MetricResult:
        missing = self.required_fields - trajectory.available_fields
        hashes = {"states": trajectory.state_sha256}
        if trajectory.frame_sha256 is not None:
            hashes["frames"] = trajectory.frame_sha256
        if trajectory.event_sha256 is not None:
            hashes["events"] = trajectory.event_sha256
        if trajectory.lineage_sha256 is not None:
            hashes["lineage"] = trajectory.lineage_sha256
        if missing:
            return MetricResult(
                metric_id=self.metric_id,
                metric_version=self.version,
                run_id=trajectory.run_id,
                status="unsupported",
                score=None,
                score_direction=self.score_direction,
                reason=f"missing required fields: {', '.join(sorted(missing))}",
                input_hashes=hashes,
                implementation=self.implementation_metadata(),
            )

        started = perf_counter()
        try:
            value, components = self._score(trajectory)
        except UnsupportedMetricInput as error:
            return MetricResult(
                metric_id=self.metric_id,
                metric_version=self.version,
                run_id=trajectory.run_id,
                status="unsupported",
                score=None,
                score_direction=self.score_direction,
                reason=str(error),
                runtime_seconds=perf_counter() - started,
                input_hashes=hashes,
                implementation=self.implementation_metadata(),
            )
        except Exception as error:
            return MetricResult(
                metric_id=self.metric_id,
                metric_version=self.version,
                run_id=trajectory.run_id,
                status="error",
                score=None,
                score_direction=self.score_direction,
                reason=f"{type(error).__name__}: {error}",
                runtime_seconds=perf_counter() - started,
                input_hashes=hashes,
                implementation=self.implementation_metadata(),
            )
        return MetricResult(
            metric_id=self.metric_id,
            metric_version=self.version,
            run_id=trajectory.run_id,
            status="ok",
            score=float(value),
            score_direction=self.score_direction,
            components=components,
            runtime_seconds=perf_counter() - started,
            input_hashes=hashes,
            implementation=self.implementation_metadata(),
        )

    @abstractmethod
    def _score(self, trajectory: Trajectory) -> tuple[float, dict[str, float]]:
        raise NotImplementedError
