"""Declarative experiment planning, execution, and held-out evaluation."""

from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from statistics import median
from typing import Any, Literal, Mapping

from .artifacts import (
    environment_record,
    prepare_output,
    source_revision,
    write_json,
    write_trajectory,
)
from .evaluate import score_all
from .evogrid import (
    CONDITIONS,
    EVOGRID_VERSION,
    EvoGridWorldConfig,
    run_evogrid_condition,
)
from .hashing import canonical_json_sha256
from .metrics.base import MetricAdapter
from .metrics.behavioral import EvoGridAdaptiveResponseV2, EvoGridStateDynamicsNoveltyV2
from .schema import MetricResult, Trajectory

EXPERIMENT_SCHEMA = "amst-experiment-v0.1"
SPLIT_SCHEMA = "amst-experiment-split-v0.1"
PLAN_SCHEMA = "amst-experiment-plan-v0.1"
SELECTION_SCHEMA = "amst-model-selection-freeze-v0.1"
SUMMARY_SCHEMA = "amst-experiment-evaluation-v0.1"
SCIENTIFIC_PAYLOAD_SCHEMA = "amst-experiment-scientific-payload-v0.1"

Lane = Literal["dev_public", "qualification_hidden", "sealed_confirmation"]
SelectionPolicy = Literal["model_selection_allowed", "evaluation_only"]

_LANE_POLICIES: dict[Lane, SelectionPolicy] = {
    "dev_public": "model_selection_allowed",
    "qualification_hidden": "evaluation_only",
    "sealed_confirmation": "evaluation_only",
}
_CONDITIONS = {condition.condition_id: condition for condition in CONDITIONS}
_METRICS: dict[tuple[str, str], type[MetricAdapter]] = {
    (
        EvoGridStateDynamicsNoveltyV2.metric_id,
        EvoGridStateDynamicsNoveltyV2.version,
    ): EvoGridStateDynamicsNoveltyV2,
    (
        EvoGridAdaptiveResponseV2.metric_id,
        EvoGridAdaptiveResponseV2.version,
    ): EvoGridAdaptiveResponseV2,
}
_WORLD_KEYS = frozenset(
    {
        "configuration_id",
        "shift_step",
        "pre_shift_target",
        "post_shift_target",
        "reward_sigma",
        "selection_power",
        "step_mutation_rate_multiplier",
        "initial_center",
        "initial_radius",
    }
)


def _json_hash(value: Any) -> str:
    return canonical_json_sha256({"value": value})


def _load_json(path: Path, context: str) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ValueError(f"{context} is not valid JSON: {path}: {error.msg}") from error
    if not isinstance(value, dict):
        raise ValueError(f"{context} must be a JSON object: {path}")
    return value


def _object(value: Any, context: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ValueError(f"{context} must be an object")
    return value


def _list(value: Any, context: str) -> list[Any]:
    if not isinstance(value, list):
        raise ValueError(f"{context} must be an array")
    return value


def _strict_keys(value: Mapping[str, Any], expected: set[str], context: str) -> None:
    actual = set(value)
    if actual != expected:
        missing = sorted(expected - actual)
        unexpected = sorted(actual - expected)
        details = []
        if missing:
            details.append(f"missing {missing}")
        if unexpected:
            details.append(f"unexpected {unexpected}")
        raise ValueError(f"{context} keys are invalid: {'; '.join(details)}")


def _string(value: Any, context: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{context} must be a non-empty string")
    return value


def _integer(value: Any, context: str, *, minimum: int | None = None) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{context} must be an integer")
    if minimum is not None and value < minimum:
        raise ValueError(f"{context} must be at least {minimum}")
    return value


def _number(value: Any, context: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{context} must be numeric")
    result = float(value)
    if not math.isfinite(result):
        raise ValueError(f"{context} must be finite")
    return result


def _boolean(value: Any, context: str) -> bool:
    if not isinstance(value, bool):
        raise ValueError(f"{context} must be a boolean")
    return value


def _sha256(value: Any, context: str) -> str:
    text = _string(value, context)
    if len(text) != 64 or any(
        character not in "0123456789abcdef" for character in text
    ):
        raise ValueError(f"{context} must be a lowercase SHA-256 digest")
    return text


def _unique_strings(value: Any, context: str) -> tuple[str, ...]:
    items = tuple(_string(item, f"{context} item") for item in _list(value, context))
    if not items:
        raise ValueError(f"{context} must not be empty")
    if len(items) != len(set(items)):
        raise ValueError(f"{context} must not contain duplicates")
    return items


@dataclass(frozen=True, slots=True)
class MetricDeclaration:
    metric_id: str
    metric_version: str

    @classmethod
    def from_record(cls, value: Any, context: str) -> MetricDeclaration:
        record = _object(value, context)
        _strict_keys(record, {"metric_id", "metric_version"}, context)
        declaration = cls(
            metric_id=_string(record["metric_id"], f"{context}.metric_id"),
            metric_version=_string(
                record["metric_version"], f"{context}.metric_version"
            ),
        )
        if (declaration.metric_id, declaration.metric_version) not in _METRICS:
            raise ValueError(
                f"{context} names unsupported metric/version "
                f"{declaration.metric_id}@{declaration.metric_version}"
            )
        return declaration

    def to_record(self) -> dict[str, str]:
        return {"metric_id": self.metric_id, "metric_version": self.metric_version}


@dataclass(frozen=True, slots=True)
class ExperimentDefinition:
    experiment_id: str
    substrate_id: str
    substrate_version: str
    condition_ids: tuple[str, ...]
    metrics: tuple[MetricDeclaration, ...]
    primary_condition_id: str
    comparison_condition_ids: tuple[str, ...]
    aggregate: str

    @classmethod
    def from_record(cls, value: Any) -> ExperimentDefinition:
        record = _object(value, "experiment")
        _strict_keys(
            record,
            {
                "schema_version",
                "experiment_id",
                "substrate",
                "condition_ids",
                "metrics",
                "evaluation",
            },
            "experiment",
        )
        if record["schema_version"] != EXPERIMENT_SCHEMA:
            raise ValueError(
                f"experiment.schema_version must equal {EXPERIMENT_SCHEMA}"
            )
        substrate = _object(record["substrate"], "experiment.substrate")
        _strict_keys(substrate, {"id", "version"}, "experiment.substrate")
        substrate_id = _string(substrate["id"], "experiment.substrate.id")
        substrate_version = _string(
            substrate["version"], "experiment.substrate.version"
        )
        if substrate_id != "evogrid" or substrate_version != EVOGRID_VERSION:
            raise ValueError(
                f"experiment substrate must be the supported evogrid@{EVOGRID_VERSION}"
            )
        condition_ids = _unique_strings(
            record["condition_ids"], "experiment.condition_ids"
        )
        unknown_conditions = sorted(set(condition_ids) - set(_CONDITIONS))
        if unknown_conditions:
            raise ValueError(
                f"experiment.condition_ids contain unknown values: {unknown_conditions}"
            )
        metric_values = _list(record["metrics"], "experiment.metrics")
        if not metric_values:
            raise ValueError("experiment.metrics must not be empty")
        metrics = tuple(
            MetricDeclaration.from_record(item, f"experiment.metrics[{index}]")
            for index, item in enumerate(metric_values)
        )
        metric_keys = [(item.metric_id, item.metric_version) for item in metrics]
        metric_ids = [item.metric_id for item in metrics]
        if len(metric_keys) != len(set(metric_keys)) or len(metric_ids) != len(
            set(metric_ids)
        ):
            raise ValueError(
                "experiment.metrics must have unique metric_id and version values"
            )
        evaluation = _object(record["evaluation"], "experiment.evaluation")
        _strict_keys(
            evaluation,
            {"primary_condition_id", "comparison_condition_ids", "aggregate"},
            "experiment.evaluation",
        )
        primary = _string(
            evaluation["primary_condition_id"],
            "experiment.evaluation.primary_condition_id",
        )
        comparisons = _unique_strings(
            evaluation["comparison_condition_ids"],
            "experiment.evaluation.comparison_condition_ids",
        )
        if primary not in condition_ids:
            raise ValueError(
                "primary condition must appear in experiment.condition_ids"
            )
        if primary in comparisons:
            raise ValueError("primary condition cannot also be a comparison condition")
        if not set(comparisons).issubset(condition_ids):
            raise ValueError(
                "every comparison condition must appear in experiment.condition_ids"
            )
        aggregate = _string(evaluation["aggregate"], "experiment.evaluation.aggregate")
        if aggregate != "mean_by_condition":
            raise ValueError(
                "experiment.evaluation.aggregate must equal mean_by_condition"
            )
        return cls(
            experiment_id=_string(record["experiment_id"], "experiment.experiment_id"),
            substrate_id=substrate_id,
            substrate_version=substrate_version,
            condition_ids=condition_ids,
            metrics=metrics,
            primary_condition_id=primary,
            comparison_condition_ids=comparisons,
            aggregate=aggregate,
        )

    @classmethod
    def load(cls, path: Path) -> ExperimentDefinition:
        return cls.from_record(_load_json(path, "experiment"))

    def to_record(self) -> dict[str, Any]:
        return {
            "schema_version": EXPERIMENT_SCHEMA,
            "experiment_id": self.experiment_id,
            "substrate": {"id": self.substrate_id, "version": self.substrate_version},
            "condition_ids": list(self.condition_ids),
            "metrics": [item.to_record() for item in self.metrics],
            "evaluation": {
                "primary_condition_id": self.primary_condition_id,
                "comparison_condition_ids": list(self.comparison_condition_ids),
                "aggregate": self.aggregate,
            },
        }

    @property
    def sha256(self) -> str:
        return _json_hash(self.to_record())


@dataclass(frozen=True, slots=True)
class SplitManifest:
    split_id: str
    lane: Lane
    selection_policy: SelectionPolicy
    control_level: str
    feedback_policy: str
    performance_based_filtering: bool
    worlds: tuple[EvoGridWorldConfig, ...]
    seeds: tuple[int, ...]

    @classmethod
    def from_record(cls, value: Any) -> SplitManifest:
        record = _object(value, "split")
        _strict_keys(
            record,
            {
                "schema_version",
                "split_id",
                "lane",
                "selection_policy",
                "control_level",
                "feedback_policy",
                "performance_based_filtering",
                "worlds",
                "seeds",
            },
            "split",
        )
        if record["schema_version"] != SPLIT_SCHEMA:
            raise ValueError(f"split.schema_version must equal {SPLIT_SCHEMA}")
        lane_value = _string(record["lane"], "split.lane")
        if lane_value not in _LANE_POLICIES:
            raise ValueError(
                "split.lane must be dev_public, qualification_hidden, or "
                "sealed_confirmation"
            )
        lane: Lane = lane_value  # type: ignore[assignment]
        selection_policy_value = _string(
            record["selection_policy"], "split.selection_policy"
        )
        expected_policy = _LANE_POLICIES[lane]
        if selection_policy_value != expected_policy:
            raise ValueError(
                f"split.selection_policy for {lane} must equal {expected_policy}"
            )
        selection_policy: SelectionPolicy = selection_policy_value  # type: ignore[assignment]
        filtering = _boolean(
            record["performance_based_filtering"],
            "split.performance_based_filtering",
        )
        if filtering:
            raise ValueError(
                "split.performance_based_filtering must be false; split membership "
                "cannot depend on observed outcomes"
            )
        world_values = _list(record["worlds"], "split.worlds")
        if not world_values:
            raise ValueError("split.worlds must not be empty")
        worlds = tuple(
            _world_from_record(item, f"split.worlds[{index}]")
            for index, item in enumerate(world_values)
        )
        configuration_ids = [world.configuration_id for world in worlds]
        if len(configuration_ids) != len(set(configuration_ids)):
            raise ValueError("split world configuration_id values must be unique")
        world_hashes = [_world_sha256(world) for world in worlds]
        if len(world_hashes) != len(set(world_hashes)):
            raise ValueError(
                "split worlds must have unique parameter vectors, even when renamed"
            )
        seed_values = _list(record["seeds"], "split.seeds")
        seeds = tuple(
            _integer(item, f"split.seeds[{index}]", minimum=0)
            for index, item in enumerate(seed_values)
        )
        if not seeds:
            raise ValueError("split.seeds must not be empty")
        if len(seeds) != len(set(seeds)):
            raise ValueError("split.seeds must not contain duplicates")
        return cls(
            split_id=_string(record["split_id"], "split.split_id"),
            lane=lane,
            selection_policy=selection_policy,
            control_level=_string(record["control_level"], "split.control_level"),
            feedback_policy=_string(record["feedback_policy"], "split.feedback_policy"),
            performance_based_filtering=filtering,
            worlds=worlds,
            seeds=seeds,
        )

    @classmethod
    def load(cls, path: Path) -> SplitManifest:
        return cls.from_record(_load_json(path, "split"))

    def to_record(self) -> dict[str, Any]:
        return {
            "schema_version": SPLIT_SCHEMA,
            "split_id": self.split_id,
            "lane": self.lane,
            "selection_policy": self.selection_policy,
            "control_level": self.control_level,
            "feedback_policy": self.feedback_policy,
            "performance_based_filtering": self.performance_based_filtering,
            "worlds": [asdict(world) for world in self.worlds],
            "seeds": list(self.seeds),
        }

    @property
    def sha256(self) -> str:
        return _json_hash(self.to_record())

    @property
    def world_sha256s(self) -> tuple[str, ...]:
        return tuple(_world_sha256(world) for world in self.worlds)


@dataclass(frozen=True, slots=True)
class SelectionFreeze:
    experiment_id: str
    experiment_sha256: str
    development_split_id: str
    development_split_sha256: str
    development_world_sha256s: tuple[str, ...]
    development_seeds: tuple[int, ...]
    development_scientific_payload_sha256: str
    selected_metrics: tuple[MetricDeclaration, ...]
    selection_policy: str
    selection_sha256: str

    @classmethod
    def from_record(cls, value: Any) -> SelectionFreeze:
        record = _object(value, "selection")
        _strict_keys(
            record,
            {
                "schema_version",
                "experiment_id",
                "experiment_sha256",
                "development_split_id",
                "development_split_sha256",
                "development_world_sha256s",
                "development_seeds",
                "development_scientific_payload_sha256",
                "selected_metrics",
                "selection_policy",
                "selection_sha256",
            },
            "selection",
        )
        if record["schema_version"] != SELECTION_SCHEMA:
            raise ValueError(f"selection.schema_version must equal {SELECTION_SCHEMA}")
        metric_values = _list(record["selected_metrics"], "selection.selected_metrics")
        if not metric_values:
            raise ValueError("selection.selected_metrics must not be empty")
        metrics = tuple(
            MetricDeclaration.from_record(item, f"selection.selected_metrics[{index}]")
            for index, item in enumerate(metric_values)
        )
        metric_keys = [(item.metric_id, item.metric_version) for item in metrics]
        if len(metric_keys) != len(set(metric_keys)):
            raise ValueError("selection.selected_metrics must not contain duplicates")
        world_hashes = tuple(
            _sha256(item, f"selection.development_world_sha256s[{index}]")
            for index, item in enumerate(
                _list(
                    record["development_world_sha256s"],
                    "selection.development_world_sha256s",
                )
            )
        )
        if not world_hashes or len(world_hashes) != len(set(world_hashes)):
            raise ValueError(
                "selection.development_world_sha256s must be non-empty and unique"
            )
        seeds = tuple(
            _integer(item, f"selection.development_seeds[{index}]", minimum=0)
            for index, item in enumerate(
                _list(record["development_seeds"], "selection.development_seeds")
            )
        )
        if not seeds or len(seeds) != len(set(seeds)):
            raise ValueError("selection.development_seeds must be non-empty and unique")
        selection_sha256 = _sha256(
            record["selection_sha256"], "selection.selection_sha256"
        )
        unsigned = dict(record)
        del unsigned["selection_sha256"]
        if _json_hash(unsigned) != selection_sha256:
            raise ValueError("selection.selection_sha256 does not match its contents")
        policy = _string(record["selection_policy"], "selection.selection_policy")
        if policy != "frozen_after_development_before_held_out":
            raise ValueError(
                "selection.selection_policy must equal "
                "frozen_after_development_before_held_out"
            )
        return cls(
            experiment_id=_string(record["experiment_id"], "selection.experiment_id"),
            experiment_sha256=_sha256(
                record["experiment_sha256"], "selection.experiment_sha256"
            ),
            development_split_id=_string(
                record["development_split_id"], "selection.development_split_id"
            ),
            development_split_sha256=_sha256(
                record["development_split_sha256"],
                "selection.development_split_sha256",
            ),
            development_world_sha256s=world_hashes,
            development_seeds=seeds,
            development_scientific_payload_sha256=_sha256(
                record["development_scientific_payload_sha256"],
                "selection.development_scientific_payload_sha256",
            ),
            selected_metrics=metrics,
            selection_policy=policy,
            selection_sha256=selection_sha256,
        )

    @classmethod
    def load(cls, path: Path) -> SelectionFreeze:
        return cls.from_record(_load_json(path, "selection"))

    def to_record(self) -> dict[str, Any]:
        return {
            "schema_version": SELECTION_SCHEMA,
            "experiment_id": self.experiment_id,
            "experiment_sha256": self.experiment_sha256,
            "development_split_id": self.development_split_id,
            "development_split_sha256": self.development_split_sha256,
            "development_world_sha256s": list(self.development_world_sha256s),
            "development_seeds": list(self.development_seeds),
            "development_scientific_payload_sha256": (
                self.development_scientific_payload_sha256
            ),
            "selected_metrics": [item.to_record() for item in self.selected_metrics],
            "selection_policy": self.selection_policy,
            "selection_sha256": self.selection_sha256,
        }


def _world_from_record(value: Any, context: str) -> EvoGridWorldConfig:
    record = _object(value, context)
    _strict_keys(record, set(_WORLD_KEYS), context)
    return EvoGridWorldConfig(
        configuration_id=_string(
            record["configuration_id"], f"{context}.configuration_id"
        ),
        shift_step=_integer(record["shift_step"], f"{context}.shift_step"),
        pre_shift_target=_integer(
            record["pre_shift_target"], f"{context}.pre_shift_target"
        ),
        post_shift_target=_integer(
            record["post_shift_target"], f"{context}.post_shift_target"
        ),
        reward_sigma=_number(record["reward_sigma"], f"{context}.reward_sigma"),
        selection_power=_number(
            record["selection_power"], f"{context}.selection_power"
        ),
        step_mutation_rate_multiplier=_number(
            record["step_mutation_rate_multiplier"],
            f"{context}.step_mutation_rate_multiplier",
        ),
        initial_center=_integer(record["initial_center"], f"{context}.initial_center"),
        initial_radius=_integer(record["initial_radius"], f"{context}.initial_radius"),
    )


def _world_sha256(world: EvoGridWorldConfig) -> str:
    record = asdict(world)
    del record["configuration_id"]
    return _json_hash(record)


def _validate_selection_for_experiment(
    selection: SelectionFreeze, definition: ExperimentDefinition
) -> None:
    if selection.experiment_id != definition.experiment_id:
        raise ValueError("selection experiment_id does not match the experiment")
    if selection.experiment_sha256 != definition.sha256:
        raise ValueError("selection experiment hash does not match the experiment")
    available = {
        (metric.metric_id, metric.metric_version) for metric in definition.metrics
    }
    selected = {
        (metric.metric_id, metric.metric_version)
        for metric in selection.selected_metrics
    }
    if not selected.issubset(available):
        raise ValueError("selection contains metrics not declared by the experiment")


def _isolation_record(
    split: SplitManifest, selection: SelectionFreeze | None
) -> dict[str, Any]:
    if split.lane == "dev_public":
        if selection is not None:
            raise ValueError("dev_public plans must not receive a selection artifact")
        return {
            "status": "not_applicable",
            "development_split_id": None,
            "overlapping_world_sha256s": [],
            "overlapping_seeds": [],
        }
    if selection is None:
        raise ValueError(
            f"{split.lane} plans require a frozen development selection artifact"
        )
    overlapping_worlds = sorted(
        set(split.world_sha256s) & set(selection.development_world_sha256s)
    )
    overlapping_seeds = sorted(set(split.seeds) & set(selection.development_seeds))
    if overlapping_worlds or overlapping_seeds:
        details = []
        if overlapping_worlds:
            details.append(f"world parameter overlap {overlapping_worlds}")
        if overlapping_seeds:
            details.append(f"seed overlap {overlapping_seeds}")
        raise ValueError("held-out split leakage detected: " + "; ".join(details))
    return {
        "status": "verified_disjoint",
        "development_split_id": selection.development_split_id,
        "overlapping_world_sha256s": [],
        "overlapping_seeds": [],
    }


def build_experiment_plan(
    definition: ExperimentDefinition,
    split: SplitManifest,
    selection: SelectionFreeze | None = None,
) -> dict[str, Any]:
    if selection is not None:
        _validate_selection_for_experiment(selection, definition)
    isolation = _isolation_record(split, selection)
    plan = {
        "schema_version": PLAN_SCHEMA,
        "experiment": definition.to_record(),
        "experiment_sha256": definition.sha256,
        "split": split.to_record(),
        "split_sha256": split.sha256,
        "selection": None if selection is None else selection.to_record(),
        "selection_sha256": (None if selection is None else selection.selection_sha256),
        "isolation": isolation,
    }
    plan["plan_sha256"] = _json_hash(plan)
    return plan


def validate_experiment_plan(
    value: Any,
) -> tuple[dict[str, Any], ExperimentDefinition, SplitManifest, SelectionFreeze | None]:
    plan = _object(value, "plan")
    _strict_keys(
        plan,
        {
            "schema_version",
            "experiment",
            "experiment_sha256",
            "split",
            "split_sha256",
            "selection",
            "selection_sha256",
            "isolation",
            "plan_sha256",
        },
        "plan",
    )
    if plan["schema_version"] != PLAN_SCHEMA:
        raise ValueError(f"plan.schema_version must equal {PLAN_SCHEMA}")
    expected_plan_sha256 = _sha256(plan["plan_sha256"], "plan.plan_sha256")
    unsigned = dict(plan)
    del unsigned["plan_sha256"]
    if _json_hash(unsigned) != expected_plan_sha256:
        raise ValueError("plan.plan_sha256 does not match its contents")
    definition = ExperimentDefinition.from_record(plan["experiment"])
    if (
        _sha256(plan["experiment_sha256"], "plan.experiment_sha256")
        != definition.sha256
    ):
        raise ValueError("plan experiment hash does not match its embedded experiment")
    split = SplitManifest.from_record(plan["split"])
    if _sha256(plan["split_sha256"], "plan.split_sha256") != split.sha256:
        raise ValueError("plan split hash does not match its embedded split")
    selection_value = plan["selection"]
    if selection_value is None:
        if plan["selection_sha256"] is not None:
            raise ValueError("plan.selection_sha256 must be null without a selection")
        selection = None
    else:
        selection = SelectionFreeze.from_record(selection_value)
        if (
            _sha256(plan["selection_sha256"], "plan.selection_sha256")
            != selection.selection_sha256
        ):
            raise ValueError(
                "plan selection hash does not match its embedded selection"
            )
        _validate_selection_for_experiment(selection, definition)
    expected_isolation = _isolation_record(split, selection)
    if plan["isolation"] != expected_isolation:
        raise ValueError("plan isolation record does not match the split and selection")
    return dict(plan), definition, split, selection


def write_experiment_plan(
    experiment_path: Path,
    split_path: Path,
    output: Path,
    *,
    selection_path: Path | None = None,
) -> dict[str, Any]:
    definition = ExperimentDefinition.load(experiment_path)
    split = SplitManifest.load(split_path)
    selection = None if selection_path is None else SelectionFreeze.load(selection_path)
    plan = build_experiment_plan(definition, split, selection)
    _write_json_exclusive(output, plan, "experiment plan")
    return plan


def _metric_adapters(
    declarations: tuple[MetricDeclaration, ...],
) -> tuple[MetricAdapter, ...]:
    return tuple(
        _METRICS[(declaration.metric_id, declaration.metric_version)]()
        for declaration in declarations
    )


def _trajectory_with_context(
    trajectory: Trajectory,
    *,
    definition: ExperimentDefinition,
    split: SplitManifest,
    plan_sha256: str,
    selection_sha256: str | None,
) -> Trajectory:
    return replace(
        trajectory,
        metadata={
            **trajectory.metadata,
            "experiment_context": {
                "experiment_id": definition.experiment_id,
                "experiment_sha256": definition.sha256,
                "split_id": split.split_id,
                "split_sha256": split.sha256,
                "evaluation_lane": split.lane,
                "plan_sha256": plan_sha256,
                "selection_sha256": selection_sha256,
            },
        },
    )


def _score_record(
    result: MetricResult,
    trajectory: Trajectory,
    *,
    definition: ExperimentDefinition,
    split: SplitManifest,
    plan_sha256: str,
    selection_sha256: str | None,
) -> dict[str, Any]:
    return {
        "experiment_id": definition.experiment_id,
        "experiment_sha256": definition.sha256,
        "split_id": split.split_id,
        "split_sha256": split.sha256,
        "evaluation_lane": split.lane,
        "control_level": split.control_level,
        "plan_sha256": plan_sha256,
        "selection_sha256": selection_sha256,
        "run_id": result.run_id,
        "configuration_id": trajectory.metadata["configuration_id"],
        "condition_id": trajectory.condition_id,
        "seed": trajectory.seed,
        "metric_id": result.metric_id,
        "metric_version": result.metric_version,
        "status": result.status,
        "score": result.score,
        "score_direction": result.score_direction,
        "components": dict(result.components),
        "reason": result.reason,
        "input_hashes": dict(result.input_hashes),
        "implementation": dict(result.implementation),
    }


def _runtime_record(result: MetricResult) -> dict[str, Any]:
    return {
        "run_id": result.run_id,
        "metric_id": result.metric_id,
        "metric_version": result.metric_version,
        "runtime_seconds": result.runtime_seconds,
        "excluded_from_scientific_payload": True,
    }


def _aggregate_scores(
    scores: list[dict[str, Any]],
    definition: ExperimentDefinition,
    declarations: tuple[MetricDeclaration, ...],
) -> list[dict[str, Any]]:
    aggregates = []
    for metric in declarations:
        for condition_id in definition.condition_ids:
            records = [
                record
                for record in scores
                if record["metric_id"] == metric.metric_id
                and record["metric_version"] == metric.metric_version
                and record["condition_id"] == condition_id
            ]
            values = [
                float(record["score"]) for record in records if record["status"] == "ok"
            ]
            aggregates.append(
                {
                    "metric_id": metric.metric_id,
                    "metric_version": metric.metric_version,
                    "condition_id": condition_id,
                    "score_direction": records[0]["score_direction"],
                    "result_count": len(records),
                    "ok_result_count": len(values),
                    "mean_score": None
                    if len(values) != len(records)
                    else sum(values) / len(values),
                }
            )
    return aggregates


def _paired_effects(
    scores: list[dict[str, Any]],
    definition: ExperimentDefinition,
    declarations: tuple[MetricDeclaration, ...],
) -> list[dict[str, Any]]:
    by_key = {
        (
            record["configuration_id"],
            record["seed"],
            record["condition_id"],
            record["metric_id"],
            record["metric_version"],
        ): record
        for record in scores
    }
    units = sorted(
        {(record["configuration_id"], int(record["seed"])) for record in scores}
    )
    effects = []
    for metric in declarations:
        for comparison in definition.comparison_condition_ids:
            differences = []
            complete = True
            direction: str | None = None
            for configuration_id, seed in units:
                primary = by_key.get(
                    (
                        configuration_id,
                        seed,
                        definition.primary_condition_id,
                        metric.metric_id,
                        metric.metric_version,
                    )
                )
                control = by_key.get(
                    (
                        configuration_id,
                        seed,
                        comparison,
                        metric.metric_id,
                        metric.metric_version,
                    )
                )
                if (
                    primary is None
                    or control is None
                    or primary["status"] != "ok"
                    or control["status"] != "ok"
                ):
                    complete = False
                    continue
                direction = str(primary["score_direction"])
                primary_score = float(primary["score"])
                control_score = float(control["score"])
                differences.append(
                    primary_score - control_score
                    if direction == "higher"
                    else control_score - primary_score
                )
            effects.append(
                {
                    "metric_id": metric.metric_id,
                    "metric_version": metric.metric_version,
                    "primary_condition_id": definition.primary_condition_id,
                    "comparison_condition_id": comparison,
                    "score_direction": direction,
                    "paired_unit_count": len(differences),
                    "complete": complete and len(differences) == len(units),
                    "mean_direction_normalized_difference": (
                        None if not differences else sum(differences) / len(differences)
                    ),
                    "median_direction_normalized_difference": (
                        None if not differences else median(differences)
                    ),
                    "interpretation": (
                        "positive values favor the primary condition in the declared "
                        "metric direction"
                    ),
                }
            )
    return effects


def _run_checks(
    *,
    split: SplitManifest,
    selection: SelectionFreeze | None,
    trajectories: tuple[Trajectory, ...],
    results: list[MetricResult],
    effects: list[dict[str, Any]],
    expected_count: int,
) -> list[dict[str, Any]]:
    checks = [
        {
            "check_id": "complete_run_matrix",
            "passed": len(trajectories) == expected_count,
            "detail": f"observed={len(trajectories)} expected={expected_count}",
        },
        {
            "check_id": "all_metric_results_ok",
            "passed": all(result.status == "ok" for result in results),
            "detail": f"errors={sum(result.status == 'error' for result in results)} unsupported={sum(result.status == 'unsupported' for result in results)}",
        },
        {
            "check_id": "paired_effects_complete",
            "passed": all(bool(effect["complete"]) for effect in effects),
            "detail": f"complete={sum(bool(effect['complete']) for effect in effects)} total={len(effects)}",
        },
        {
            "check_id": "held_out_isolation",
            "passed": split.lane == "dev_public" or selection is not None,
            "detail": (
                "not_applicable_dev_public"
                if split.lane == "dev_public"
                else "verified_against_frozen_development_fingerprints"
            ),
        },
    ]
    return checks


def _report(
    summary: dict[str, Any],
    aggregates: list[dict[str, Any]],
    effects: list[dict[str, Any]],
    checks: list[dict[str, Any]],
) -> str:
    lines = [
        f"# {summary['experiment_id']} evaluation",
        "",
        f"Lane: `{summary['evaluation_lane']}`",
        "",
        f"Control level: `{summary['control_level']}`",
        "",
        f"Experiment hash: `{summary['experiment_sha256']}`",
        "",
        f"Split hash: `{summary['split_sha256']}`",
        "",
        f"Plan hash: `{summary['plan_sha256']}`",
        "",
        "## Validation",
        "",
        "| Check | Status | Detail |",
        "|---|---|---|",
    ]
    lines.extend(
        f"| `{check['check_id']}` | {'PASS' if check['passed'] else 'FAIL'} | {check['detail']} |"
        for check in checks
    )
    lines.extend(
        [
            "",
            "## Condition means",
            "",
            "| Metric | Condition | Results | Mean |",
            "|---|---|---:|---:|",
        ]
    )
    for aggregate in aggregates:
        mean = (
            "-" if aggregate["mean_score"] is None else f"{aggregate['mean_score']:.8f}"
        )
        lines.append(
            f"| `{aggregate['metric_id']}@{aggregate['metric_version']}` | "
            f"`{aggregate['condition_id']}` | {aggregate['ok_result_count']}/"
            f"{aggregate['result_count']} | {mean} |"
        )
    lines.extend(
        [
            "",
            "## Paired effects",
            "",
            "| Metric | Primary | Comparison | Pairs | Mean normalized difference |",
            "|---|---|---|---:|---:|",
        ]
    )
    for effect in effects:
        difference = effect["mean_direction_normalized_difference"]
        display = "-" if difference is None else f"{difference:.8f}"
        lines.append(
            f"| `{effect['metric_id']}@{effect['metric_version']}` | "
            f"`{effect['primary_condition_id']}` | "
            f"`{effect['comparison_condition_id']}` | "
            f"{effect['paired_unit_count']} | {display} |"
        )
    lines.extend(
        [
            "",
            "## Interpretation boundary",
            "",
            "This artifact reports frozen metric behavior on the declared split. "
            "It does not by itself establish open-ended evolution or metric validity.",
            "",
        ]
    )
    return "\n".join(lines)


def run_experiment_plan(
    plan_path: Path, output: Path
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    plan, definition, split, selection = validate_experiment_plan(
        _load_json(plan_path, "plan")
    )
    declarations = (
        definition.metrics if selection is None else selection.selected_metrics
    )
    metrics = _metric_adapters(declarations)
    revision = source_revision()
    trajectories = tuple(
        _trajectory_with_context(
            run_evogrid_condition(_CONDITIONS[condition_id], seed, world),
            definition=definition,
            split=split,
            plan_sha256=plan["plan_sha256"],
            selection_sha256=None if selection is None else selection.selection_sha256,
        )
        for world in split.worlds
        for seed in split.seeds
        for condition_id in definition.condition_ids
    )
    results = score_all(trajectories, metrics)
    trajectory_by_run = {trajectory.run_id: trajectory for trajectory in trajectories}
    scores = [
        _score_record(
            result,
            trajectory_by_run[result.run_id],
            definition=definition,
            split=split,
            plan_sha256=plan["plan_sha256"],
            selection_sha256=None if selection is None else selection.selection_sha256,
        )
        for result in results
    ]
    runtimes = [_runtime_record(result) for result in results]
    aggregates = _aggregate_scores(scores, definition, declarations)
    effects = _paired_effects(scores, definition, declarations)
    expected_count = (
        len(split.worlds) * len(split.seeds) * len(definition.condition_ids)
    )
    checks = _run_checks(
        split=split,
        selection=selection,
        trajectories=trajectories,
        results=results,
        effects=effects,
        expected_count=expected_count,
    )
    trajectory_hashes = [
        {
            "run_id": trajectory.run_id,
            "state_sha256": trajectory.state_sha256,
            "frame_sha256": trajectory.frame_sha256,
            "event_sha256": trajectory.event_sha256,
            "lineage_sha256": trajectory.lineage_sha256,
        }
        for trajectory in trajectories
    ]
    scientific_payload = {
        "schema_version": SCIENTIFIC_PAYLOAD_SCHEMA,
        "experiment_sha256": definition.sha256,
        "split_sha256": split.sha256,
        "plan_sha256": plan["plan_sha256"],
        "selection_sha256": None if selection is None else selection.selection_sha256,
        "evaluation_lane": split.lane,
        "trajectory_hashes": trajectory_hashes,
        "scores": scores,
        "aggregates": aggregates,
        "paired_effects": effects,
        "checks": checks,
    }
    scientific_payload_sha256 = _json_hash(scientific_payload)
    component_sha256 = {
        "experiment.json": _json_hash(definition.to_record()),
        "split.json": _json_hash(split.to_record()),
        "plan.json": _json_hash(plan),
        "scores.json": _json_hash(scores),
        "aggregates.json": _json_hash(aggregates),
        "paired_effects.json": _json_hash(effects),
        "checks.json": _json_hash(checks),
        "scientific_payload.json": scientific_payload_sha256,
    }
    if selection is not None:
        component_sha256["selection.json"] = _json_hash(selection.to_record())
    summary = {
        "schema_version": SUMMARY_SCHEMA,
        "experiment_id": definition.experiment_id,
        "experiment_sha256": definition.sha256,
        "split_id": split.split_id,
        "split_sha256": split.sha256,
        "evaluation_lane": split.lane,
        "selection_policy": split.selection_policy,
        "control_level": split.control_level,
        "feedback_policy": split.feedback_policy,
        "plan_sha256": plan["plan_sha256"],
        "selection_sha256": None if selection is None else selection.selection_sha256,
        "isolation_status": plan["isolation"]["status"],
        "source_revision": revision,
        "environment": environment_record(),
        "trajectory_count": len(trajectories),
        "metric_result_count": len(results),
        "failed_check_count": sum(not bool(check["passed"]) for check in checks),
        "scientific_payload_sha256": scientific_payload_sha256,
        "component_sha256": component_sha256,
    }
    summary["summary_sha256"] = _json_hash(summary)

    prepare_output(output)
    write_json(output / "experiment.json", definition.to_record())
    write_json(output / "split.json", split.to_record())
    write_json(output / "plan.json", plan)
    if selection is not None:
        write_json(output / "selection.json", selection.to_record())
    manifests = [
        write_trajectory(output, trajectory, revision=revision)
        for trajectory in trajectories
    ]
    write_json(
        output / "trajectory_manifest_hashes.json",
        [
            {
                "run_id": manifest["run_id"],
                "manifest_sha256": manifest["manifest_sha256"],
            }
            for manifest in manifests
        ],
    )
    write_json(output / "scores.json", scores)
    write_json(output / "runtime_diagnostics.json", runtimes)
    write_json(output / "aggregates.json", aggregates)
    write_json(output / "paired_effects.json", effects)
    write_json(output / "checks.json", checks)
    write_json(output / "scientific_payload.json", scientific_payload)
    write_json(output / "summary.json", summary)
    (output / "report.md").write_text(
        _report(summary, aggregates, effects, checks), encoding="utf-8"
    )
    return summary, checks


def _verify_development_artifact(
    root: Path,
) -> tuple[dict[str, Any], ExperimentDefinition, SplitManifest]:
    summary = _load_json(root / "summary.json", "development summary")
    stored_summary_hash = _sha256(
        summary.get("summary_sha256"), "development summary.summary_sha256"
    )
    unsigned_summary = dict(summary)
    del unsigned_summary["summary_sha256"]
    if _json_hash(unsigned_summary) != stored_summary_hash:
        raise ValueError("development summary hash does not match its contents")
    plan, definition, split, selection = validate_experiment_plan(
        _load_json(root / "plan.json", "development plan")
    )
    if split.lane != "dev_public" or selection is not None:
        raise ValueError("model selection can be frozen only from a dev_public run")
    if summary.get("evaluation_lane") != "dev_public":
        raise ValueError("development summary is not labeled dev_public")
    if summary.get("failed_check_count") != 0:
        raise ValueError("development run has failed checks")
    if summary.get("experiment_sha256") != definition.sha256:
        raise ValueError("development summary experiment hash is inconsistent")
    if summary.get("split_sha256") != split.sha256:
        raise ValueError("development summary split hash is inconsistent")
    if summary.get("plan_sha256") != plan["plan_sha256"]:
        raise ValueError("development summary plan hash is inconsistent")
    component_hashes = _object(
        summary.get("component_sha256"), "development summary.component_sha256"
    )
    files = {
        "experiment.json": _load_json(
            root / "experiment.json", "development experiment"
        ),
        "split.json": _load_json(root / "split.json", "development split"),
        "plan.json": plan,
        "scores.json": _load_json_or_array(root / "scores.json", "development scores"),
        "aggregates.json": _load_json_or_array(
            root / "aggregates.json", "development aggregates"
        ),
        "paired_effects.json": _load_json_or_array(
            root / "paired_effects.json", "development paired effects"
        ),
        "checks.json": _load_json_or_array(root / "checks.json", "development checks"),
        "scientific_payload.json": _load_json(
            root / "scientific_payload.json", "development scientific payload"
        ),
    }
    for filename, value in files.items():
        expected = _sha256(
            component_hashes.get(filename),
            f"development summary.component_sha256[{filename}]",
        )
        if _json_hash(value) != expected:
            raise ValueError(
                f"development artifact component hash mismatch: {filename}"
            )
    if summary.get("scientific_payload_sha256") != component_hashes.get(
        "scientific_payload.json"
    ):
        raise ValueError("development scientific payload hash is inconsistent")
    return summary, definition, split


def freeze_model_selection(
    development_artifact: Path,
    output: Path,
    *,
    metric_ids: tuple[str, ...] | None = None,
) -> dict[str, Any]:
    summary, definition, split = _verify_development_artifact(development_artifact)
    available = {metric.metric_id: metric for metric in definition.metrics}
    if metric_ids is None:
        selected_metrics = definition.metrics
    else:
        if not metric_ids:
            raise ValueError("at least one metric_id must be selected")
        if len(metric_ids) != len(set(metric_ids)):
            raise ValueError("metric_id selections must not contain duplicates")
        unknown = sorted(set(metric_ids) - set(available))
        if unknown:
            raise ValueError(
                f"selected metric_ids are not in the experiment: {unknown}"
            )
        selected_metrics = tuple(available[metric_id] for metric_id in metric_ids)
    unsigned = {
        "schema_version": SELECTION_SCHEMA,
        "experiment_id": definition.experiment_id,
        "experiment_sha256": definition.sha256,
        "development_split_id": split.split_id,
        "development_split_sha256": split.sha256,
        "development_world_sha256s": list(split.world_sha256s),
        "development_seeds": list(split.seeds),
        "development_scientific_payload_sha256": summary["scientific_payload_sha256"],
        "selected_metrics": [metric.to_record() for metric in selected_metrics],
        "selection_policy": "frozen_after_development_before_held_out",
    }
    selection = {**unsigned, "selection_sha256": _json_hash(unsigned)}
    SelectionFreeze.from_record(selection)
    _write_json_exclusive(output, selection, "model-selection freeze")
    return selection


def _load_json_or_array(path: Path, context: str) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ValueError(f"{context} is not valid JSON: {path}: {error.msg}") from error


def _write_json_exclusive(path: Path, value: Any, context: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open("x", encoding="utf-8") as handle:
            json.dump(value, handle, indent=2, sort_keys=True)
            handle.write("\n")
    except FileExistsError as error:
        raise FileExistsError(
            f"refusing to overwrite existing {context}: {path}"
        ) from error
