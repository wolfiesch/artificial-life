"""Thread-safe live EvoGrid sessions for the local browser laboratory."""

from __future__ import annotations

import secrets
import threading
import time
from dataclasses import asdict
from pathlib import Path
from collections.abc import Callable
from typing import Any

import numpy as np

from amst.artifacts import result_record, source_revision
from amst.evaluate import score_all, smoke_metrics
from amst.evogrid import (
    CONDITIONS,
    DEVELOPMENT_WORLD_CONFIGS,
    GENOME_VALUES,
    GRID_SIZE,
    STEPS,
    EvoGridCondition,
    EvoGridWorldConfig,
    run_evogrid_condition,
)
from amst.hashing import json_compatible
from amst.metrics import evogrid_modes_metrics
from amst.schema import Trajectory

from .catalog import GENOME_PALETTE
from .export import export_trajectory

LIVE_VIEW_SCHEMA = "alife-lab-live-view-v0.1"
MAX_LIVE_SESSIONS = 8


class LiveSessionStopped(RuntimeError):
    """Internal signal used to leave a stopped simulation callback."""


def _event_value(record: np.void, name: str) -> float:
    return float(record[name])


class EvoGridLiveSession:
    """One real EvoGrid run controlled at generation boundaries."""

    def __init__(
        self,
        condition: EvoGridCondition,
        seed: int,
        world_config: EvoGridWorldConfig,
    ) -> None:
        self.session_id = secrets.token_hex(8)
        self.condition = condition
        self.seed = seed
        self.world_config = world_config
        self.created_at = time.time()
        self._condition = threading.Condition()
        self._frames: list[np.ndarray] = []
        self._events: list[np.ndarray] = []
        self._status = "starting"
        self._error: str | None = None
        self._playing = False
        self._step_budget = 0
        self._steps_per_second = 4.0
        self._stop_requested = False
        self._trajectory: Trajectory | None = None
        self._metric_records: list[dict[str, Any]] = []
        self._source_revision = source_revision()
        self._thread = threading.Thread(
            target=self._run,
            name=f"evogrid-live-{self.session_id}",
            daemon=True,
        )
        self._thread.start()
        self.wait_until_ready()

    def wait_until_ready(self, timeout: float = 2.0) -> None:
        with self._condition:
            ready = self._condition.wait_for(
                lambda: bool(self._frames)
                or self._error is not None
                or self._status == "stopped",
                timeout=timeout,
            )
            if not ready:
                raise TimeoutError("live session did not publish its initial state")
            if self._error is not None:
                raise RuntimeError(self._error)

    def wait_for_step(self, step: int, timeout: float = 2.0) -> bool:
        with self._condition:
            return self._condition.wait_for(
                lambda: len(self._frames) - 1 >= step
                or self._status in {"completed", "stopped", "error"},
                timeout=timeout,
            )

    def control(self, action: str, speed: float | None = None) -> None:
        with self._condition:
            if speed is not None:
                if not 0.25 <= speed <= 120.0:
                    raise ValueError("live speed must be between 0.25 and 120 steps/s")
                self._steps_per_second = float(speed)
            if action == "play":
                if self._status not in {"completed", "stopped", "error"}:
                    self._playing = True
                    self._status = "running"
            elif action == "pause":
                self._playing = False
                if self._status not in {"completed", "stopped", "error"}:
                    self._status = "paused"
            elif action == "step":
                if self._status not in {"completed", "stopped", "error"}:
                    self._playing = False
                    self._step_budget += 1
                    self._status = "running"
            elif action == "stop":
                if self._status not in {"completed", "stopped", "error"}:
                    self._stop_requested = True
                    self._playing = False
                    self._status = "stopped"
            else:
                raise ValueError(f"unknown live action: {action}")
            self._condition.notify_all()

    def _observe(self, time_step: int, state: np.ndarray, event: np.ndarray) -> None:
        with self._condition:
            self._frames.append(state.copy())
            self._events.append(event.copy())
            self._status = "running" if self._playing else "paused"
            self._condition.notify_all()
            while (
                not self._stop_requested
                and not self._playing
                and self._step_budget == 0
            ):
                self._condition.wait()
            if self._stop_requested:
                raise LiveSessionStopped
            single_step = not self._playing and self._step_budget > 0
            if single_step:
                self._step_budget -= 1
            rate = self._steps_per_second
            playing = self._playing
        if playing:
            time.sleep(1.0 / rate)

    def _run(self) -> None:
        try:
            trajectory = run_evogrid_condition(
                self.condition,
                self.seed,
                self.world_config,
                on_step=self._observe,
            )
            metrics = score_all(
                (trajectory,), (*smoke_metrics(), *evogrid_modes_metrics())
            )
            with self._condition:
                self._trajectory = trajectory
                self._metric_records = [result_record(result) for result in metrics]
                self._playing = False
                self._status = "completed"
                self._condition.notify_all()
        except LiveSessionStopped:
            with self._condition:
                self._playing = False
                self._status = "stopped"
                self._condition.notify_all()
        except Exception as error:  # pragma: no cover - defensive thread boundary
            with self._condition:
                self._playing = False
                self._status = "error"
                self._error = f"{type(error).__name__}: {error}"
                self._condition.notify_all()

    def snapshot(self) -> dict[str, Any]:
        with self._condition:
            frames = [frame.tolist() for frame in self._frames]
            events = [event.copy() for event in self._events]
            status = self._status
            error = self._error
            trajectory = self._trajectory
            metrics = list(self._metric_records)
            speed = self._steps_per_second

        labels = (
            dict(trajectory.labels)
            if trajectory is not None
            else {code: "pending" for code in ("R", "H", "M", "S", "A")}
        )
        names = {
            "R": "Reproduction",
            "H": "Heredity",
            "M": "Heritable mutation",
            "S": "Selection",
            "A": "Adaptation",
            "N": "Novelty",
            "E": "Open-endedness",
        }
        audit = [
            {"code": code, "label": names[code], "status": value}
            for code, value in labels.items()
        ]
        latest_step = len(frames) - 1
        lineage_count = int(
            sum(int(event[0]["births"]) for event in events)
        )
        diagnostics = (
            dict(trajectory.metadata.get("label_diagnostics", {}))
            if trajectory is not None
            else {}
        )
        provenance = {
            "manifest_sha256": None,
            "state_sha256": (
                trajectory.state_sha256 if trajectory is not None else None
            ),
            "event_sha256": (
                trajectory.event_sha256 if trajectory is not None else None
            ),
            "lineage_sha256": (
                trajectory.lineage_sha256 if trajectory is not None else None
            ),
            "source_commit": self._source_revision.get("commit"),
            "source_dirty": self._source_revision.get("dirty"),
            "artifact_schema": "in-memory-live-session",
        }
        return json_compatible(
            {
                "schema_version": LIVE_VIEW_SCHEMA,
                "mode": "live",
                "session": {
                    "session_id": self.session_id,
                    "status": status,
                    "error": error,
                    "steps_per_second": speed,
                    "latest_step": latest_step,
                },
                "identity": {
                    "ref": f"live:{self.session_id}",
                    "experiment_id": "evogrid",
                    "experiment_name": "EvoGrid",
                    "adapter_id": "evogrid-live-v0.1",
                    "artifact_id": "live-memory",
                    "run_id": (
                        f"live-{self.world_config.configuration_id}-"
                        f"{self.condition.condition_id}-seed-{self.seed}"
                    ),
                    "configuration_id": self.world_config.configuration_id,
                    "condition_id": self.condition.condition_id,
                    "seed": self.seed,
                },
                "timeline": {
                    "start": 0,
                    "end": STEPS - 1,
                    "available_end": latest_step,
                    "unit": "generation",
                    "markers": [
                        {
                            "step": self.world_config.shift_step,
                            "label": "Environment shift",
                            "kind": "intervention",
                        }
                    ],
                },
                "viewport": {
                    "kind": "categorical-grid",
                    "dimensions": [GRID_SIZE, GRID_SIZE],
                    "frame_count": len(frames),
                    "transport": "live-poll-v0.1",
                    "palette": list(GENOME_PALETTE[:GENOME_VALUES]),
                    "frames": frames,
                    "value_label": "Genome",
                },
                "charts": _charts(events),
                "metrics": [
                    {
                        "metric_id": item["metric_id"],
                        "label": _metric_label(str(item["metric_id"])),
                        "status": item["status"],
                        "score": item["score"],
                        "score_direction": item["score_direction"],
                        "reason": item["reason"],
                        "components": item["components"],
                    }
                    for item in metrics
                ],
                "audit": audit,
                "capabilities": {
                    "replay": True,
                    "live_control": True,
                    "cell_inspection": True,
                    "event_charts": True,
                    "genealogy_summary": lineage_count > 0,
                    "spatial_organism_identity": False,
                    "per_cell_ancestry": False,
                },
                "inspection": {
                    "lineage_event_count": lineage_count,
                    "per_cell_ancestry_reason": (
                        "Per-cell ancestry unavailable because live EvoGrid does "
                        "not publish spatial organism identity."
                    ),
                    "label_diagnostics": diagnostics,
                },
                "provenance": provenance,
            }
        )

    def export_payload(
        self,
    ) -> tuple[Trajectory, list[dict[str, Any]], dict[str, str | bool]]:
        with self._condition:
            if self._status != "completed" or self._trajectory is None:
                raise RuntimeError("only a completed live session can be exported")
            return (
                self._trajectory,
                list(self._metric_records),
                dict(self._source_revision),
            )


def _charts(events: list[np.ndarray]) -> list[dict[str, Any]]:
    if not events:
        return []
    records = [event[0] for event in events]
    times = [_event_value(record, "time") for record in records]
    definitions = (
        ("mean_reward", "Mean reward", "#36d6d1"),
        ("unique_genomes", "Genome diversity", "#ff725c"),
        ("mutations", "Mutations", "#b6f13f"),
        (
            "reward_descendant_correlation",
            "Selection correlation",
            "#f3b54a",
        ),
    )
    return [
        {
            "chart_id": field,
            "label": label,
            "color": color,
            "times": times,
            "values": [_event_value(record, field) for record in records],
        }
        for field, label, color in definitions
    ]


def _metric_label(metric_id: str) -> str:
    names = {
        "raw_state_entropy": "State entropy",
        "compression_resistance": "Compression",
        "handcrafted_visual_novelty": "Visual placeholder",
        "lineage_event_count_probe": "Lineage events",
        "modes_exact_change": "MODES change",
        "modes_exact_novelty": "MODES novelty",
        "modes_exact_ecology": "MODES ecology",
        "modes_exact_complexity": "MODES complexity",
    }
    return names.get(metric_id, metric_id.replace("_", " ").title())


class LiveSessionManager:
    """Own bounded in-memory sessions and validate browser control requests."""

    def __init__(
        self,
        export_root: Path | None = None,
        on_export: Callable[[Path], None] | None = None,
    ) -> None:
        self._sessions: dict[str, EvoGridLiveSession] = {}
        self._lock = threading.Lock()
        self._conditions = {item.condition_id: item for item in CONDITIONS}
        self._world_configs = {
            item.configuration_id: item for item in DEVELOPMENT_WORLD_CONFIGS
        }
        self._export_root = export_root
        self._on_export = on_export

    def options(self) -> dict[str, Any]:
        return {
            "schema_version": "alife-lab-live-options-v0.1",
            "experiment_id": "evogrid",
            "conditions": [asdict(item) for item in CONDITIONS],
            "world_configurations": [
                asdict(item) for item in DEVELOPMENT_WORLD_CONFIGS
            ],
            "seed_suggestions": [101, 202, 303],
            "steps": STEPS,
            "grid_size": GRID_SIZE,
        }

    def create(
        self,
        *,
        condition_id: str,
        seed: int,
        configuration_id: str,
    ) -> dict[str, Any]:
        if condition_id not in self._conditions:
            raise ValueError(f"unknown EvoGrid condition: {condition_id}")
        if configuration_id not in self._world_configs:
            raise ValueError(f"unknown EvoGrid configuration: {configuration_id}")
        if not 0 <= seed <= np.iinfo(np.uint32).max:
            raise ValueError("seed must be between 0 and 4294967295")
        with self._lock:
            if len(self._sessions) >= MAX_LIVE_SESSIONS:
                removable = sorted(
                    (
                        session
                        for session in self._sessions.values()
                        if session.snapshot()["session"]["status"]
                        in {"completed", "stopped", "error"}
                    ),
                    key=lambda session: session.created_at,
                )
                if not removable:
                    raise RuntimeError(
                        "live session limit reached; stop a session before starting another"
                    )
                del self._sessions[removable[0].session_id]
            session = EvoGridLiveSession(
                self._conditions[condition_id],
                seed,
                self._world_configs[configuration_id],
            )
            self._sessions[session.session_id] = session
        return session.snapshot()

    def snapshot(self, session_id: str) -> dict[str, Any]:
        return self._get(session_id).snapshot()

    def control(
        self, session_id: str, action: str, speed: float | None = None
    ) -> dict[str, Any]:
        session = self._get(session_id)
        session.control(action, speed)
        return session.snapshot()

    def export(self, session_id: str) -> dict[str, Any]:
        if self._export_root is None:
            raise RuntimeError("live export is not configured for this server")
        trajectory, metrics, revision = self._get(session_id).export_payload()
        result = export_trajectory(
            self._export_root,
            trajectory,
            metrics,
            revision,
        )
        if result["created"] and self._on_export is not None:
            self._on_export(Path(str(result["artifact_path"])))
        return result

    def shutdown(self) -> None:
        with self._lock:
            sessions = list(self._sessions.values())
        for session in sessions:
            session.control("stop")

    def _get(self, session_id: str) -> EvoGridLiveSession:
        with self._lock:
            try:
                return self._sessions[session_id]
            except KeyError as error:
                raise KeyError(f"unknown live session: {session_id}") from error
