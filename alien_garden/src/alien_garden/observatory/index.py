"""Artifact-only pattern descriptors and immutable candidate archives."""

from __future__ import annotations

import hashlib
import json
import math
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence, cast

import numpy as np

from alien_garden.run_artifact import RunArtifact, read_run_artifact

DESCRIPTOR_SCHEMA = "alien-garden-observatory-descriptor-v0.1"
DESCRIPTOR_DISTANCE_SCHEMA = "alien-garden-observatory-distance-v0.1"
ARCHIVE_SCHEMA = "alien-garden-observatory-candidate-archive-v0.1"
CURRENT_COHORT_SUMMARY_SCHEMA = "alien-garden-matched-cohort-summary-v0.2"
DEFAULT_DESCRIPTOR_DISTANCE_TOLERANCE = 1e-6


@dataclass(frozen=True, slots=True)
class PatternDescriptor:
    """Numeric checkpoint summary with no interpretation beyond recorded patterns."""

    world_shape: tuple[int, int, int]
    checkpoint_steps: tuple[int, ...]
    terminal_matter_state_sha256: str
    terminal_scientific_state_sha256: str
    initial_bounded_mass_fraction: float
    terminal_bounded_mass_fraction: float
    matter_persistence_fraction: float
    initial_occupied_fraction: float
    terminal_occupied_fraction: float
    initial_centroid: tuple[float, float]
    terminal_centroid: tuple[float, float]
    centroid_defined: bool
    centroid_displacement: float
    mean_temporal_change: float
    event_count: int
    events_by_kind: tuple[tuple[str, int], ...]
    events_by_resource: tuple[tuple[str, int], ...]
    resource_accounts: tuple[tuple[str, float, float, float, float, float, float], ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": DESCRIPTOR_SCHEMA,
            "world_shape": list(self.world_shape),
            "checkpoint_steps": list(self.checkpoint_steps),
            "terminal_matter_state_sha256": self.terminal_matter_state_sha256,
            "terminal_scientific_state_sha256": (self.terminal_scientific_state_sha256),
            "bounded_matter": {
                "initial_mass_fraction": self.initial_bounded_mass_fraction,
                "terminal_mass_fraction": self.terminal_bounded_mass_fraction,
                "persistence_fraction": self.matter_persistence_fraction,
            },
            "footprint": {
                "initial_occupied_fraction": self.initial_occupied_fraction,
                "terminal_occupied_fraction": self.terminal_occupied_fraction,
            },
            "centroid": {
                "defined": self.centroid_defined,
                "initial": list(self.initial_centroid),
                "terminal": list(self.terminal_centroid),
                "displacement": self.centroid_displacement,
            },
            "temporal_change": {
                "mean_absolute_change": self.mean_temporal_change,
            },
            "events": {
                "count": self.event_count,
                "by_kind": [
                    {"kind": kind, "count": count}
                    for kind, count in self.events_by_kind
                ],
                "by_resource": [
                    {"resource": resource, "count": count}
                    for resource, count in self.events_by_resource
                ],
            },
            "resource_accounts": [
                {
                    "resource": resource,
                    "initial": initial,
                    "inputs": inputs,
                    "regeneration": regeneration,
                    "consumed": consumed,
                    "lost": lost,
                    "final": final,
                }
                for (
                    resource,
                    initial,
                    inputs,
                    regeneration,
                    consumed,
                    lost,
                    final,
                ) in self.resource_accounts
            ],
        }


def describe_run(artifact: RunArtifact) -> PatternDescriptor:
    """Describe only the validated scientific checkpoints in one run artifact."""

    states = artifact.states
    initial = _bounded_fields(states[0].fields)
    terminal = _bounded_fields(states[-1].fields)
    initial_mass = _mass_fraction(initial)
    terminal_mass = _mass_fraction(terminal)
    initial_centroid, initial_has_matter = _centroid(initial)
    terminal_centroid, terminal_has_matter = _centroid(terminal)
    centroid_defined = initial_has_matter and terminal_has_matter
    displacement = (
        math.dist(initial_centroid, terminal_centroid) if centroid_defined else 0.0
    )
    transition_count = len(states) - 1
    temporal_change = (
        sum(
            _mean_absolute_change(
                _bounded_fields(previous.fields), _bounded_fields(current.fields)
            )
            for previous, current in zip(states, states[1:])
        )
        / transition_count
        if transition_count
        else 0.0
    )
    events_by_kind = _count_values(event.kind.value for event in artifact.events)
    events_by_resource = _count_values(event.resource for event in artifact.events)
    resource_accounts = tuple(
        (
            name,
            account.initial,
            account.inputs,
            account.regeneration,
            account.consumed,
            account.lost,
            account.final,
        )
        for name, account in sorted(artifact.accounting.accounts.items())
    )
    shape = states[-1].fields.shape
    return PatternDescriptor(
        world_shape=(int(shape[0]), int(shape[1]), int(shape[2])),
        checkpoint_steps=tuple(state.step for state in states),
        terminal_matter_state_sha256=states[-1].state_sha256,
        terminal_scientific_state_sha256=str(
            artifact.manifest["frames"][-1]["scientific_state_sha256"]
        ),
        initial_bounded_mass_fraction=initial_mass,
        terminal_bounded_mass_fraction=terminal_mass,
        matter_persistence_fraction=(
            min(terminal_mass / initial_mass, 1.0) if initial_mass else 0.0
        ),
        initial_occupied_fraction=_occupied_fraction(initial),
        terminal_occupied_fraction=_occupied_fraction(terminal),
        initial_centroid=initial_centroid,
        terminal_centroid=terminal_centroid,
        centroid_defined=centroid_defined,
        centroid_displacement=displacement,
        mean_temporal_change=temporal_change,
        event_count=len(artifact.events),
        events_by_kind=events_by_kind,
        events_by_resource=events_by_resource,
        resource_accounts=resource_accounts,
    )


def descriptor_distance(first: PatternDescriptor, second: PatternDescriptor) -> float:
    """Return the versioned descriptor distance, or infinity for incompatible worlds."""

    if first.world_shape != second.world_shape:
        return math.inf
    if first.centroid_defined != second.centroid_defined:
        return math.inf
    if tuple(item[0] for item in first.resource_accounts) != tuple(
        item[0] for item in second.resource_accounts
    ):
        return math.inf
    first_values = _distance_values(first)
    second_values = _distance_values(second)
    return math.sqrt(
        sum(
            (first_value - second_value) ** 2
            for first_value, second_value in zip(
                first_values, second_values, strict=True
            )
        )
    )


def build_candidate_archive(
    cohort_summary_paths: Sequence[str | Path],
    archive_path: str | Path,
    *,
    project_root: str | Path,
    descriptor_distance_tolerance: float = DEFAULT_DESCRIPTOR_DISTANCE_TOLERANCE,
) -> Path:
    """Index validated cohort artifacts without rerunning their recorded replay."""

    if not cohort_summary_paths:
        raise ValueError("at least one cohort summary path is required")
    if (
        not math.isfinite(descriptor_distance_tolerance)
        or descriptor_distance_tolerance < 0
    ):
        raise ValueError(
            "descriptor distance tolerance must be finite and non-negative"
        )
    root = Path(project_root).resolve()
    if not root.is_dir():
        raise ValueError("project_root must be an existing directory")

    indexed_runs = []
    for summary_path in cohort_summary_paths:
        indexed_runs.extend(_read_summary(Path(summary_path), root))
    indexed_runs.sort(key=lambda item: (item["cohort_id"], item["run_id"]))
    run_ids = [item["run_id"] for item in indexed_runs]
    if len(run_ids) != len(set(run_ids)):
        raise ValueError("candidate archive input contains duplicate run IDs")

    entries = _deduplicate(indexed_runs, descriptor_distance_tolerance)
    archive = {
        "schema_version": ARCHIVE_SCHEMA,
        "descriptor_distance": {
            "schema_version": DESCRIPTOR_DISTANCE_SCHEMA,
            "tolerance": descriptor_distance_tolerance,
        },
        "candidates": entries,
    }
    destination = Path(archive_path)
    _write_new(destination, _canonical_json(archive))
    return destination


def _read_summary(summary_path: Path, project_root: Path) -> list[dict[str, Any]]:
    source = summary_path.resolve()
    _require_within(source, project_root, "cohort summary")
    values = _load_json(source, "cohort summary")
    expected = {
        "schema_version",
        "cohort_id",
        "matched_seeds",
        "conditions",
        "metric_declaration_sha256",
        "pre_coupling_matter_identity",
        "runs",
    }
    if set(values) != expected:
        raise ValueError("cohort summary has unexpected or missing keys")
    if values["schema_version"] != CURRENT_COHORT_SUMMARY_SCHEMA:
        raise ValueError("unsupported cohort summary schema_version")
    cohort_id = _require_sha256(values["cohort_id"], "cohort_id")
    seeds = _validated_seeds(values["matched_seeds"])
    conditions = _validated_conditions(values["conditions"])
    metric_declaration_sha256 = _require_sha256(
        values["metric_declaration_sha256"], "metric_declaration_sha256"
    )
    if values["pre_coupling_matter_identity"] is not True:
        raise ValueError("cohort summary must prove pre-coupling matter identity")
    runs = values["runs"]
    if not isinstance(runs, list):
        raise ValueError("cohort summary runs must be a list")
    expected_pairs = {(seed, condition) for seed in seeds for condition in conditions}
    if len(runs) != len(expected_pairs):
        raise ValueError(
            "cohort summary does not contain one run for every seed and condition"
        )

    entries = []
    observed_pairs = set()
    for run in runs:
        _validate_summary_run(run)
        pair = (run["seed"], run["condition"])
        if pair not in expected_pairs or pair in observed_pairs:
            raise ValueError(
                "cohort summary run pairs do not match declared seeds and conditions"
            )
        observed_pairs.add(pair)
        declared_path = Path(run["artifact"])
        if declared_path.is_absolute() or ".." in declared_path.parts:
            raise ValueError("cohort artifact path must be a direct relative path")
        artifact_path = (source.parent / declared_path).resolve()
        _require_within(artifact_path, source.parent, "cohort artifact")
        _require_within(artifact_path, project_root, "cohort artifact")
        artifact = read_run_artifact(artifact_path)
        actual_artifact_hash = _sha256_file(artifact_path)
        if actual_artifact_hash != run["artifact_sha256"]:
            raise ValueError("cohort artifact SHA-256 does not match its summary")
        if artifact.spec.run_id != run["run_id"]:
            raise ValueError("cohort artifact run_id does not match its summary")
        if (
            artifact.spec.condition != run["condition"]
            or artifact.spec.seed != run["seed"]
        ):
            raise ValueError(
                "cohort artifact condition or seed does not match its summary"
            )
        if artifact.states[-1].state_sha256 != run["final_state_sha256"]:
            raise ValueError(
                "cohort artifact terminal state hash does not match its summary"
            )
        if artifact.evidence.level.value != run["evidence_level"]:
            raise ValueError(
                "cohort artifact evidence level does not match its summary"
            )
        if artifact.metric_declaration.sha256 != metric_declaration_sha256:
            raise ValueError(
                "cohort artifact metric declaration does not match its summary"
            )
        expected_metrics = {
            "pattern_persistence_ratio": artifact.metrics.mass_persistence_ratio,
            "pattern_persistence": artifact.metrics.pattern_persistence,
            "pattern_collapse": artifact.metrics.pattern_collapse,
        }
        if any(run[name] != value for name, value in expected_metrics.items()):
            raise ValueError("cohort artifact pattern metrics do not match its summary")
        descriptor = describe_run(artifact)
        entries.append(
            {
                "cohort_id": cohort_id,
                "cohort_summary": _relative_path(source, project_root),
                "run_id": artifact.spec.run_id,
                "condition": artifact.spec.condition,
                "seed": artifact.spec.seed,
                "artifact_path": _relative_path(artifact_path, project_root),
                "artifact_sha256": actual_artifact_hash,
                "evidence_level": artifact.evidence.level.value,
                "pattern_metrics": expected_metrics,
                "replay": {
                    "checkpoint_steps": [state.step for state in artifact.states],
                    "matter_state_sha256": [
                        state.state_sha256 for state in artifact.states
                    ],
                    "resource_state_sha256": [
                        state.state_sha256 for state in artifact.resource_states
                    ],
                    "scientific_state_sha256": [
                        frame["scientific_state_sha256"]
                        for frame in artifact.manifest["frames"]
                    ],
                },
                "descriptor": descriptor,
            }
        )
    if observed_pairs != expected_pairs:
        raise ValueError(
            "cohort summary run pairs do not match declared seeds and conditions"
        )
    _validate_common_run_shape(entries)
    return entries


def _deduplicate(
    indexed_runs: Iterable[dict[str, Any]], tolerance: float
) -> list[dict[str, Any]]:
    exact_matches: dict[str, str] = {}
    representatives: list[tuple[str, PatternDescriptor]] = []
    entries = []
    for indexed in indexed_runs:
        descriptor = indexed.pop("descriptor")
        duplicate: dict[str, Any] | None = None
        exact_match = exact_matches.get(descriptor.terminal_scientific_state_sha256)
        if exact_match is not None:
            duplicate = {
                "duplicate_of": exact_match,
                "match_run_id": exact_match,
                "reason": "exact_terminal_scientific_state_sha256",
            }
        else:
            for representative_id, representative_descriptor in representatives:
                distance = descriptor_distance(descriptor, representative_descriptor)
                if distance <= tolerance:
                    duplicate = {
                        "duplicate_of": representative_id,
                        "match_run_id": representative_id,
                        "reason": "descriptor_distance",
                        "distance_schema_version": DESCRIPTOR_DISTANCE_SCHEMA,
                        "distance": distance,
                        "tolerance": tolerance,
                    }
                    break
        exact_matches.setdefault(
            descriptor.terminal_scientific_state_sha256, indexed["run_id"]
        )
        if duplicate is None:
            representatives.append((indexed["run_id"], descriptor))
        entries.append(
            {
                **indexed,
                "descriptor": descriptor.to_dict(),
                "duplicate": duplicate,
            }
        )
    return entries


def _bounded_fields(fields: np.ndarray) -> np.ndarray:
    if np.all(fields <= 1.0):
        return fields
    return np.minimum(fields, 1.0)


def _mass_fraction(fields: np.ndarray) -> float:
    return float(np.sum(fields, dtype=np.float64) / fields.size)


def _occupied_fraction(fields: np.ndarray) -> float:
    return float(
        np.count_nonzero(np.sum(fields, axis=0, dtype=np.float64) > 0.0)
        / fields.shape[1]
        / fields.shape[2]
    )


def _centroid(fields: np.ndarray) -> tuple[tuple[float, float], bool]:
    plane = np.sum(fields, axis=0, dtype=np.float64)
    total = float(np.sum(plane, dtype=np.float64))
    if total == 0.0:
        return (0.0, 0.0), False
    height, width = cast(tuple[int, int], plane.shape)
    row_weights = np.sum(plane, axis=1, dtype=np.float64)
    column_weights = np.sum(plane, axis=0, dtype=np.float64)
    row = float(np.dot(np.arange(height, dtype=np.float64), row_weights) / total)
    column = float(np.dot(np.arange(width, dtype=np.float64), column_weights) / total)
    return (
        row / max(height - 1, 1),
        column / max(width - 1, 1),
    ), True


def _mean_absolute_change(first: np.ndarray, second: np.ndarray) -> float:
    return float(np.mean(np.abs(second - first), dtype=np.float64))


def _count_values(values: Iterable[str]) -> tuple[tuple[str, int], ...]:
    counts: dict[str, int] = {}
    for value in values:
        counts[value] = counts.get(value, 0) + 1
    return tuple(sorted(counts.items()))


def _distance_values(descriptor: PatternDescriptor) -> tuple[float, ...]:
    values = (
        descriptor.initial_bounded_mass_fraction,
        descriptor.terminal_bounded_mass_fraction,
        descriptor.matter_persistence_fraction,
        descriptor.initial_occupied_fraction,
        descriptor.terminal_occupied_fraction,
        descriptor.centroid_displacement,
        descriptor.mean_temporal_change,
    )
    centroid_values = (
        descriptor.initial_centroid + descriptor.terminal_centroid
        if descriptor.centroid_defined
        else ()
    )
    resource_values = tuple(
        value for account in descriptor.resource_accounts for value in account[1:]
    )
    return values + centroid_values + resource_values


def _validate_summary_run(run: object) -> None:
    if not isinstance(run, dict):
        raise ValueError("cohort summary run must be an object")
    expected = {
        "run_id",
        "condition",
        "seed",
        "artifact",
        "artifact_sha256",
        "final_state_sha256",
        "evidence_level",
        "pattern_persistence_ratio",
        "pattern_persistence",
        "pattern_collapse",
    }
    if set(run) != expected:
        raise ValueError("cohort summary run has unexpected or missing keys")
    _require_sha256(run["run_id"], "run_id")
    _require_sha256(run["artifact_sha256"], "artifact_sha256")
    _require_sha256(run["final_state_sha256"], "final_state_sha256")
    if not isinstance(run["condition"], str) or not run["condition"]:
        raise ValueError("cohort summary condition must be a non-empty string")
    if not isinstance(run["seed"], int) or run["seed"] < 0:
        raise ValueError("cohort summary seed must be a non-negative integer")
    if not isinstance(run["artifact"], str) or not run["artifact"]:
        raise ValueError("cohort summary artifact must be a non-empty path")
    if not isinstance(run["evidence_level"], str) or not run["evidence_level"]:
        raise ValueError("cohort summary evidence_level must be a non-empty string")
    ratio = run["pattern_persistence_ratio"]
    if not isinstance(ratio, (int, float)) or not math.isfinite(ratio) or ratio < 0:
        raise ValueError(
            "cohort summary pattern_persistence_ratio must be finite and non-negative"
        )
    if not isinstance(run["pattern_persistence"], bool) or not isinstance(
        run["pattern_collapse"], bool
    ):
        raise ValueError("cohort summary pattern status values must be booleans")


def _validated_seeds(values: object) -> tuple[int, ...]:
    if not isinstance(values, list) or not values:
        raise ValueError("cohort summary matched_seeds must be a non-empty list")
    seeds = tuple(values)
    if any(not isinstance(seed, int) or seed < 0 for seed in seeds):
        raise ValueError("cohort summary matched_seeds must be non-negative integers")
    if seeds != tuple(sorted(set(seeds))):
        raise ValueError("cohort summary matched_seeds must be unique and ordered")
    return seeds


def _validated_conditions(values: object) -> tuple[str, ...]:
    if not isinstance(values, list) or not values:
        raise ValueError("cohort summary conditions must be a non-empty list")
    conditions = tuple(values)
    if any(not isinstance(condition, str) or not condition for condition in conditions):
        raise ValueError("cohort summary conditions must be non-empty strings")
    if len(set(conditions)) != len(conditions):
        raise ValueError("cohort summary conditions must be unique")
    return conditions


def _validate_common_run_shape(entries: Sequence[dict[str, Any]]) -> None:
    first = entries[0]
    expected = (
        first["descriptor"].world_shape,
        tuple(first["replay"]["checkpoint_steps"]),
    )
    for entry in entries[1:]:
        observed = (
            entry["descriptor"].world_shape,
            tuple(entry["replay"]["checkpoint_steps"]),
        )
        if observed != expected:
            raise ValueError(
                "cohort artifact replay checkpoints or world shapes disagree"
            )


def _load_json(path: Path, label: str) -> dict[str, Any]:
    try:
        values = json.loads(path.read_bytes())
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError(f"{label} must contain UTF-8 JSON") from error
    if not isinstance(values, dict):
        raise ValueError(f"{label} must be a JSON object")
    return values


def _require_sha256(value: object, label: str) -> str:
    if (
        not isinstance(value, str)
        or len(value) != 64
        or any(character not in "0123456789abcdef" for character in value)
    ):
        raise ValueError(f"{label} must be a lowercase SHA-256 value")
    return value


def _require_within(path: Path, root: Path, label: str) -> None:
    try:
        path.relative_to(root)
    except ValueError as error:
        raise ValueError(f"{label} must be inside its declared root") from error


def _relative_path(path: Path, root: Path) -> str:
    return path.relative_to(root).as_posix()


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _canonical_json(values: Mapping[str, Any]) -> bytes:
    return (json.dumps(values, sort_keys=True, separators=(",", ":")) + "\n").encode(
        "utf-8"
    )


def _write_new(destination: Path, payload: bytes) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        raise FileExistsError(f"refusing to overwrite candidate archive: {destination}")
    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            prefix=f".{destination.name}.",
            suffix=".tmp",
            dir=destination.parent,
            delete=False,
        ) as temporary:
            temporary.write(payload)
            temporary.flush()
            os.fsync(temporary.fileno())
            temporary_path = Path(temporary.name)
        os.link(temporary_path, destination)
    except FileExistsError as error:
        raise FileExistsError(
            f"refusing to overwrite candidate archive: {destination}"
        ) from error
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
