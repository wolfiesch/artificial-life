"""Translate saved experiment artifacts into a stable browser view model."""

from __future__ import annotations

import json
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

import numpy as np

from amst.hashing import array_sha256, json_compatible
from amst.reaction_diffusion import FIELD_PALETTE, QUANTIZATION_MAX

LAB_CATALOG_SCHEMA = "alife-lab-catalog-v0.1"
LAB_RUN_SCHEMA = "alife-lab-run-view-v0.1"
FRAME_TRANSPORT = "raw-little-endian-v0.1"
DEFAULT_FRAME_CHUNK_SIZE = 16
MAX_FRAME_CHUNK_SIZE = 64
TARGET_CHUNK_CELLS = 262_144

GENOME_PALETTE = (
    "#75f0c1",
    "#b6f13f",
    "#f5dc48",
    "#ff9f43",
    "#ff664f",
    "#f4476b",
    "#dd4fc4",
    "#9d5cf5",
    "#6475ff",
    "#3287ff",
    "#22bde8",
    "#27d5d0",
    "#53c98b",
    "#9bd16f",
    "#d7d59b",
    "#f1f3ec",
)


class UnsupportedArtifactError(ValueError):
    """Raised when no registered adapter recognizes an artifact."""


class ExperimentAdapter(Protocol):
    """One experiment's translation boundary into the generic lab model."""

    adapter_id: str
    experiment_id: str
    display_name: str

    def recognizes(self, manifest: dict[str, Any]) -> bool: ...

    def run_summary(self, source: RunSource) -> dict[str, Any]: ...

    def run_view(self, source: RunSource) -> dict[str, Any]: ...


@dataclass(frozen=True, slots=True)
class RunSource:
    """All saved inputs needed to adapt one immutable trajectory."""

    ref: str
    artifact_id: str
    artifact_root: Path
    fixture_root: Path
    manifest: dict[str, Any]
    summary: dict[str, Any]
    scores: tuple[dict[str, Any], ...]
    modes_profile: dict[str, Any] | None


def _read_json(path: Path, default: Any = None) -> Any:
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def _humanize(identifier: str) -> str:
    names = {
        "raw_state_entropy": "State entropy",
        "compression_resistance": "Compression",
        "handcrafted_visual_novelty": "Visual placeholder",
        "lineage_event_count_probe": "Lineage events",
        "dinov2_asal_historical_novelty": "DINO novelty",
        "asal_clip_historical_novelty": "CLIP novelty",
        "modes_exact_change": "MODES change",
        "modes_exact_novelty": "MODES novelty",
        "modes_exact_ecology": "MODES ecology",
        "modes_exact_complexity": "MODES complexity",
    }
    return names.get(identifier, identifier.replace("_", " ").title())


def _numeric_series(events: np.ndarray, field: str) -> list[float] | None:
    names = events.dtype.names or ()
    if field not in names:
        return None
    return [float(value) for value in events[field]]


def _viewport_transport(manifest: dict[str, Any]) -> dict[str, Any]:
    frame_count, rows, columns = (int(value) for value in manifest["state_shape"])
    stored = manifest.get("state_transport") or {}
    stored_size = int(stored.get("chunk_size", DEFAULT_FRAME_CHUNK_SIZE))
    browser_size = max(1, TARGET_CHUNK_CELLS // max(1, rows * columns))
    return {
        "dimensions": [rows, columns],
        "frame_count": frame_count,
        "transport": FRAME_TRANSPORT,
        "encoding": "little-endian-raw",
        "dtype": str(manifest["state_dtype"]),
        "chunk_size": min(stored_size, DEFAULT_FRAME_CHUNK_SIZE, browser_size),
        "chunk_endpoint": "/api/run/frames",
        "frames": [],
    }


class EvoGridAdapter:
    """Adapter for the current categorical two-dimensional EvoGrid fixture."""

    adapter_id = "evogrid-artifact-v0.1"
    experiment_id = "evogrid"
    display_name = "EvoGrid"

    def recognizes(self, manifest: dict[str, Any]) -> bool:
        metadata = manifest.get("metadata", {})
        return manifest.get("fixture_id") == "evogrid" or str(
            metadata.get("fixture_version", "")
        ).startswith("evogrid-")

    def run_summary(self, source: RunSource) -> dict[str, Any]:
        manifest = source.manifest
        metadata = manifest.get("metadata", {})
        return {
            "ref": source.ref,
            "artifact_id": source.artifact_id,
            "experiment_id": self.experiment_id,
            "experiment_name": self.display_name,
            "adapter_id": self.adapter_id,
            "run_id": manifest["run_id"],
            "configuration_id": str(metadata.get("configuration_id", "default")),
            "condition_id": str(manifest.get("condition_id", "unknown")),
            "seed": int(manifest.get("seed", 0)),
            "generation_count": int(manifest["state_shape"][0]),
            "viewport_kind": "categorical-grid",
            "labels": dict(manifest.get("labels", {})),
        }

    def run_view(self, source: RunSource) -> dict[str, Any]:
        manifest = source.manifest
        metadata = manifest.get("metadata", {})
        events_path = source.fixture_root / "events.npz"
        lineage_path = source.fixture_root / "lineage.npz"

        events: np.ndarray | None = None
        if events_path.exists():
            with np.load(events_path, allow_pickle=False) as archive:
                events = np.asarray(archive["events"])

        charts = self._charts(events, source.modes_profile)
        metrics = [
            {
                "metric_id": item.get("metric_id"),
                "label": _humanize(str(item.get("metric_id", "metric"))),
                "status": item.get("status"),
                "score": item.get("score"),
                "score_direction": item.get("score_direction"),
                "reason": item.get("reason"),
                "components": item.get("components", {}),
            }
            for item in source.scores
        ]
        shift_step = int(
            metadata.get(
                "shift_step", metadata.get("world_config", {}).get("shift_step", 0)
            )
        )
        timeline_markers = []
        if 0 < shift_step < int(manifest["state_shape"][0]):
            timeline_markers.append(
                {
                    "step": shift_step,
                    "label": "Environment shift",
                    "kind": "intervention",
                }
            )

        labels = dict(manifest.get("labels", {}))
        audit_names = {
            "R": "Reproduction",
            "H": "Heredity",
            "M": "Heritable mutation",
            "S": "Selection",
            "A": "Adaptation",
            "N": "Novelty",
            "E": "Open-endedness",
        }
        audit = [
            {"code": code, "label": audit_names[code], "status": labels[code]}
            for code in ("R", "H", "M", "S", "A", "N", "E")
            if code in labels
        ]

        source_revision = manifest.get("source_revision", {})
        lineage_count = 0
        if lineage_path.exists():
            with np.load(lineage_path, allow_pickle=False) as archive:
                lineage_count = int(len(archive["lineage"]))

        return json_compatible(
            {
                "schema_version": LAB_RUN_SCHEMA,
                "identity": {
                    "ref": source.ref,
                    "experiment_id": self.experiment_id,
                    "experiment_name": self.display_name,
                    "adapter_id": self.adapter_id,
                    "artifact_id": source.artifact_id,
                    "run_id": manifest["run_id"],
                    "configuration_id": str(
                        metadata.get("configuration_id", "default")
                    ),
                    "condition_id": str(manifest.get("condition_id", "unknown")),
                    "seed": int(manifest.get("seed", 0)),
                },
                "timeline": {
                    "start": 0,
                    "end": int(manifest["state_shape"][0] - 1),
                    "unit": "generation",
                    "markers": timeline_markers,
                },
                "viewport": {
                    "kind": "categorical-grid",
                    **_viewport_transport(manifest),
                    "palette": list(GENOME_PALETTE),
                    "value_label": "Genome",
                },
                "charts": charts,
                "metrics": metrics,
                "audit": audit,
                "capabilities": {
                    "replay": True,
                    "live_control": False,
                    "cell_inspection": True,
                    "event_charts": events is not None,
                    "genealogy_summary": lineage_count > 0,
                    "spatial_organism_identity": False,
                    "per_cell_ancestry": False,
                },
                "inspection": {
                    "lineage_event_count": lineage_count,
                    "per_cell_ancestry_reason": (
                        "Per-cell ancestry unavailable in this artifact because "
                        "spatial organism identity was not saved."
                    ),
                    "label_diagnostics": metadata.get("label_diagnostics", {}),
                },
                "provenance": {
                    "manifest_sha256": manifest.get("manifest_sha256"),
                    "state_sha256": manifest.get("state_sha256"),
                    "event_sha256": manifest.get("event_sha256"),
                    "lineage_sha256": manifest.get("lineage_sha256"),
                    "source_commit": source_revision.get("commit"),
                    "source_dirty": source_revision.get("dirty"),
                    "artifact_schema": source.summary.get("schema_version"),
                },
            }
        )

    def _charts(
        self, events: np.ndarray | None, modes_profile: dict[str, Any] | None
    ) -> list[dict[str, Any]]:
        charts: list[dict[str, Any]] = []
        if events is not None:
            time = _numeric_series(events, "time") or list(range(len(events)))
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
            for field, label, color in definitions:
                values = _numeric_series(events, field)
                if values is not None:
                    charts.append(
                        {
                            "chart_id": field,
                            "label": label,
                            "color": color,
                            "times": time,
                            "values": values,
                        }
                    )
        if modes_profile is not None:
            times = [float(value) for value in modes_profile["observation_times"]]
            definitions = (
                ("change", "MODES change", "#b6f13f"),
                ("novelty", "MODES novelty", "#36d6d1"),
                ("ecology", "MODES ecology", "#ff725c"),
                ("complexity", "MODES complexity", "#f3b54a"),
            )
            for field, label, color in definitions:
                charts.append(
                    {
                        "chart_id": f"modes_{field}",
                        "label": label,
                        "color": color,
                        "times": times,
                        "values": [
                            float(value) for value in modes_profile.get(field, [])
                        ],
                    }
                )
        return charts


class ReactionDiffusionAdapter:
    """Adapter for continuous Gray-Scott reaction-diffusion fields."""

    adapter_id = "reaction-diffusion-artifact-v0.1"
    experiment_id = "reaction_diffusion"
    display_name = "Reaction–Diffusion"

    def recognizes(self, manifest: dict[str, Any]) -> bool:
        metadata = manifest.get("metadata", {})
        return manifest.get("fixture_id") == "reaction_diffusion" or str(
            metadata.get("fixture_version", "")
        ).startswith("reaction-diffusion-")

    def run_summary(self, source: RunSource) -> dict[str, Any]:
        manifest = source.manifest
        metadata = manifest.get("metadata", {})
        return {
            "ref": source.ref,
            "artifact_id": source.artifact_id,
            "experiment_id": self.experiment_id,
            "experiment_name": self.display_name,
            "adapter_id": self.adapter_id,
            "run_id": manifest["run_id"],
            "configuration_id": str(metadata.get("configuration_id", "default")),
            "condition_id": str(manifest.get("condition_id", "unknown")),
            "seed": int(manifest.get("seed", 0)),
            "generation_count": int(manifest["state_shape"][0]),
            "viewport_kind": "continuous-field",
            "labels": dict(manifest.get("labels", {})),
        }

    def run_view(self, source: RunSource) -> dict[str, Any]:
        manifest = source.manifest
        metadata = manifest.get("metadata", {})
        events: np.ndarray | None = None
        events_path = source.fixture_root / "events.npz"
        if events_path.exists():
            with np.load(events_path, allow_pickle=False) as archive:
                events = np.asarray(archive["events"])

        chart_definitions = (
            ("mean_activity", "Mean activity", "#36d6d1"),
            ("spatial_variance", "Spatial variance", "#f3b54a"),
            ("temporal_change", "Temporal change", "#ff725c"),
        )
        charts: list[dict[str, Any]] = []
        if events is not None:
            times = _numeric_series(events, "time") or list(range(len(events)))
            for field, label, color in chart_definitions:
                values = _numeric_series(events, field)
                if values is not None:
                    charts.append(
                        {
                            "chart_id": field,
                            "label": label,
                            "color": color,
                            "times": times,
                            "values": values,
                        }
                    )

        labels = dict(manifest.get("labels", {}))
        audit_names = {
            "R": "Reproduction",
            "H": "Heredity",
            "M": "Heritable mutation",
            "S": "Selection",
            "A": "Adaptation",
            "N": "Novelty",
            "E": "Open-endedness",
        }
        metrics = [
            {
                "metric_id": item.get("metric_id"),
                "label": _humanize(str(item.get("metric_id", "metric"))),
                "status": item.get("status"),
                "score": item.get("score"),
                "score_direction": item.get("score_direction"),
                "reason": item.get("reason"),
                "components": item.get("components", {}),
            }
            for item in source.scores
        ]
        source_revision = manifest.get("source_revision", {})
        return json_compatible(
            {
                "schema_version": LAB_RUN_SCHEMA,
                "identity": {
                    "ref": source.ref,
                    "experiment_id": self.experiment_id,
                    "experiment_name": self.display_name,
                    "adapter_id": self.adapter_id,
                    "artifact_id": source.artifact_id,
                    "run_id": manifest["run_id"],
                    "configuration_id": str(
                        metadata.get("configuration_id", "default")
                    ),
                    "condition_id": str(manifest.get("condition_id", "unknown")),
                    "seed": int(manifest.get("seed", 0)),
                },
                "timeline": {
                    "start": 0,
                    "end": int(manifest["state_shape"][0] - 1),
                    "unit": "step",
                    "markers": [],
                },
                "viewport": {
                    "kind": "continuous-field",
                    **_viewport_transport(manifest),
                    "palette": list(FIELD_PALETTE),
                    "value_label": "Activity",
                    "value_range": [0, int(QUANTIZATION_MAX)],
                    "display_range": [0.0, 1.0],
                },
                "charts": charts,
                "metrics": metrics,
                "audit": [
                    {"code": code, "label": audit_names[code], "status": labels[code]}
                    for code in ("R", "H", "M", "S", "A", "N", "E")
                    if code in labels
                ],
                "capabilities": {
                    "replay": True,
                    "live_control": False,
                    "cell_inspection": True,
                    "event_charts": events is not None,
                    "genealogy_summary": False,
                    "spatial_organism_identity": False,
                    "per_cell_ancestry": False,
                },
                "inspection": {
                    "lineage_event_count": 0,
                    "per_cell_ancestry_reason": (
                        "Reaction-diffusion cells are field locations, not organisms, "
                        "so organism ancestry does not apply."
                    ),
                    "label_diagnostics": {
                        "scientific_scope": metadata.get("scientific_scope")
                    },
                },
                "provenance": {
                    "manifest_sha256": manifest.get("manifest_sha256"),
                    "state_sha256": manifest.get("state_sha256"),
                    "event_sha256": manifest.get("event_sha256"),
                    "lineage_sha256": None,
                    "source_commit": source_revision.get("commit"),
                    "source_dirty": source_revision.get("dirty"),
                    "artifact_schema": source.summary.get("schema_version"),
                },
            }
        )


class ArtifactCatalog:
    """Discover supported runs without mutating their artifact directories."""

    def __init__(
        self,
        artifact_dirs: tuple[Path, ...],
        adapters: tuple[ExperimentAdapter, ...] | None = None,
    ) -> None:
        if not artifact_dirs:
            raise ValueError("at least one artifact directory is required")
        self.adapters = adapters or (EvoGridAdapter(), ReactionDiffusionAdapter())
        self._sources: dict[str, tuple[RunSource, ExperimentAdapter]] = {}
        self._artifact_records: list[dict[str, Any]] = []
        self._artifact_ids: set[str] = set()
        self._lock = threading.RLock()
        self._discover(tuple(path.resolve() for path in artifact_dirs))
        if not self._sources:
            raise UnsupportedArtifactError(
                "no supported trajectory manifests found in the artifact directories"
            )

    def _discover(self, artifact_dirs: tuple[Path, ...]) -> None:
        for artifact_root in artifact_dirs:
            if not artifact_root.is_dir():
                raise FileNotFoundError(
                    f"artifact directory not found: {artifact_root}"
                )
            artifact_id = artifact_root.name
            if artifact_id in self._artifact_ids:
                raise ValueError(f"duplicate artifact ID: {artifact_id}")
            summary = _read_json(artifact_root / "summary.json", {})
            scores = _read_json(artifact_root / "scores.json", [])
            scores_by_run: dict[str, list[dict[str, Any]]] = {}
            for item in scores:
                scores_by_run.setdefault(str(item.get("run_id")), []).append(item)
            profiles = _read_json(artifact_root / "modes_profiles.json", [])
            profiles_by_run = {
                str(item["run_id"]): item for item in profiles if "run_id" in item
            }
            supported_count = 0
            for manifest_path in sorted(
                (artifact_root / "fixtures").glob("*/manifest.json")
            ):
                manifest = _read_json(manifest_path, {})
                adapter = next(
                    (
                        candidate
                        for candidate in self.adapters
                        if candidate.recognizes(manifest)
                    ),
                    None,
                )
                if adapter is None:
                    continue
                run_id = str(manifest["run_id"])
                ref = f"{artifact_id}:{run_id}"
                source = RunSource(
                    ref=ref,
                    artifact_id=artifact_id,
                    artifact_root=artifact_root,
                    fixture_root=manifest_path.parent,
                    manifest=manifest,
                    summary=summary,
                    scores=tuple(scores_by_run.get(run_id, ())),
                    modes_profile=profiles_by_run.get(run_id),
                )
                self._sources[ref] = (source, adapter)
                supported_count += 1
            self._artifact_records.append(
                {
                    "artifact_id": artifact_id,
                    "schema_version": summary.get("schema_version"),
                    "source_commit": summary.get("environment", {}).get(
                        "source_commit"
                    ),
                    "run_count": supported_count,
                }
            )
            self._artifact_ids.add(artifact_id)

    def add_artifact(self, artifact_root: Path) -> None:
        """Register one newly published immutable artifact."""

        with self._lock:
            self._discover((artifact_root.resolve(),))

    def catalog(self) -> dict[str, Any]:
        with self._lock:
            sources = list(self._sources.values())
            artifact_records = list(self._artifact_records)
        runs = [adapter.run_summary(source) for source, adapter in sources]
        runs.sort(
            key=lambda item: (
                item["experiment_name"],
                item["configuration_id"],
                item["condition_id"],
                item["seed"],
            )
        )
        experiments: dict[str, dict[str, Any]] = {}
        for item in runs:
            record = experiments.setdefault(
                item["experiment_id"],
                {
                    "experiment_id": item["experiment_id"],
                    "display_name": item["experiment_name"],
                    "adapter_id": item["adapter_id"],
                    "run_count": 0,
                    "viewport_kinds": set(),
                },
            )
            record["run_count"] += 1
            record["viewport_kinds"].add(item["viewport_kind"])
        experiment_records = []
        for record in experiments.values():
            record["viewport_kinds"] = sorted(record["viewport_kinds"])
            experiment_records.append(record)
        return {
            "schema_version": LAB_CATALOG_SCHEMA,
            "mode": "replay",
            "local_only": True,
            "experiments": experiment_records,
            "artifacts": artifact_records,
            "runs": runs,
        }

    def run_view(self, ref: str) -> dict[str, Any]:
        with self._lock:
            if ref not in self._sources:
                raise KeyError(f"unknown run reference: {ref}")
            source, adapter = self._sources[ref]
        return adapter.run_view(source)

    def frame_chunk(self, ref: str, start: int, count: int) -> np.ndarray:
        """Read a bounded saved-state slice, preferring physical chunk files."""

        if start < 0:
            raise ValueError("frame start must be non-negative")
        if not 1 <= count <= MAX_FRAME_CHUNK_SIZE:
            raise ValueError(
                f"frame count must be between 1 and {MAX_FRAME_CHUNK_SIZE}"
            )
        with self._lock:
            if ref not in self._sources:
                raise KeyError(f"unknown run reference: {ref}")
            source, _adapter = self._sources[ref]
        frame_count = int(source.manifest["state_shape"][0])
        if start >= frame_count:
            raise ValueError(f"frame start must be less than {frame_count}")
        end = min(start + count, frame_count)
        transport = source.manifest.get("state_transport") or {}
        if transport.get("kind") != "npz-chunks-v0.1":
            with np.load(
                source.fixture_root / "states.npz", allow_pickle=False
            ) as archive:
                return np.ascontiguousarray(archive["states"][start:end])

        chunk_size = int(transport["chunk_size"])
        directory = str(transport.get("directory", "state_chunks"))
        if Path(directory).name != directory:
            raise ValueError("invalid state chunk directory in manifest")
        pieces: list[np.ndarray] = []
        records = transport.get("chunks") or []
        if len(records) != int(transport.get("chunk_count", -1)):
            raise ValueError("state chunk manifest has an invalid chunk list")
        first_chunk = start // chunk_size
        last_chunk = (end - 1) // chunk_size
        for chunk_index in range(first_chunk, last_chunk + 1):
            record = records[chunk_index]
            filename = str(record["file"])
            if Path(filename).name != filename:
                raise ValueError("invalid state chunk filename in manifest")
            path = source.fixture_root / directory / filename
            try:
                with np.load(path, allow_pickle=False) as archive:
                    chunk = np.asarray(archive["states"])
            except (OSError, ValueError) as error:
                raise ValueError(f"unable to read state chunk: {filename}") from error
            if array_sha256(chunk) != record["state_sha256"]:
                raise ValueError(f"state chunk failed integrity check: {filename}")
            absolute_start = chunk_index * chunk_size
            if int(record["start"]) != absolute_start or int(
                record["end"]
            ) != absolute_start + len(chunk):
                raise ValueError(f"state chunk has invalid bounds: {filename}")
            local_start = max(start, absolute_start) - absolute_start
            local_end = min(end, absolute_start + len(chunk)) - absolute_start
            pieces.append(chunk[local_start:local_end])
        return np.ascontiguousarray(np.concatenate(pieces, axis=0))
