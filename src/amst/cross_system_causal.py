"""Paired causal-divergence evaluation for neutral ALife exchange artifacts."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

import numpy as np

from .alife_exchange import ExchangeArtifact, read_exchange_artifact
from .evogrid import evogrid_resource_field
from .hashing import canonical_json_sha256

SUITE_SCHEMA = "cross-system-causal-suite-v0.1"
RESULT_SCHEMA = "cross-system-causal-result-v0.1"
LANES = frozenset({"dev_public", "qualification_hidden", "sealed_confirmation"})


@dataclass(frozen=True, slots=True)
class PairDeclaration:
    """One predeclared treatment/control comparison."""

    pair_id: str
    source_project_id: str
    seed: int
    control_artifact: Path
    treatment_artifact: Path
    control_condition_id: str
    treatment_condition_id: str
    intervention_step: int
    expected_steps: tuple[int, ...]


@dataclass(frozen=True, slots=True)
class CausalSuite:
    """A validated set of pair declarations resolved relative to its file."""

    suite_id: str
    lane: str
    claim_scope: str
    pairs: tuple[PairDeclaration, ...]
    declaration_sha256: str

    @classmethod
    def load(cls, path: str | Path) -> CausalSuite:
        source = Path(path)
        try:
            document = json.loads(source.read_text(encoding="utf-8"))
        except json.JSONDecodeError as error:
            raise ValueError(f"causal suite is not valid JSON: {error.msg}") from error
        if not isinstance(document, dict):
            raise ValueError("causal suite must be a JSON object")
        _strict_keys(
            document,
            {"schema_version", "suite_id", "lane", "claim_scope", "pairs"},
            "causal suite",
        )
        if document["schema_version"] != SUITE_SCHEMA:
            raise ValueError(f"causal suite schema_version must equal {SUITE_SCHEMA}")
        suite_id = _string(document["suite_id"], "causal suite suite_id")
        lane = _string(document["lane"], "causal suite lane")
        if lane not in LANES:
            raise ValueError(f"causal suite lane must be one of {sorted(LANES)}")
        claim_scope = _string(document["claim_scope"], "causal suite claim_scope")
        raw_pairs = document["pairs"]
        if not isinstance(raw_pairs, list) or not raw_pairs:
            raise ValueError("causal suite pairs must be a non-empty array")
        pairs = tuple(
            _load_pair(item, source.parent, index)
            for index, item in enumerate(raw_pairs)
        )
        pair_ids = [pair.pair_id for pair in pairs]
        if len(pair_ids) != len(set(pair_ids)):
            raise ValueError("causal suite pair_id values must be unique")
        return cls(
            suite_id=suite_id,
            lane=lane,
            claim_scope=claim_scope,
            pairs=pairs,
            declaration_sha256=canonical_json_sha256(document),
        )


def evaluate_pair(pair: PairDeclaration) -> dict[str, Any]:
    """Validate and measure one declared pair, raising on integrity failures."""

    control = read_exchange_artifact(pair.control_artifact)
    treatment = read_exchange_artifact(pair.treatment_artifact)
    _validate_declared_identity(pair, control, treatment)
    control_order, treatment_order, channel_ids = _aligned_channel_orders(
        control, treatment, "state"
    )
    environment_control_order, environment_treatment_order, environment_ids = (
        _aligned_channel_orders(control, treatment, "environment")
    )
    _validate_source_evidence(control)
    _validate_source_evidence(treatment)

    control_states = control.trajectory.states[:, control_order]
    treatment_states = treatment.trajectory.states[:, treatment_order]
    prefix_indices = tuple(
        index
        for index, step in enumerate(pair.expected_steps)
        if step < pair.intervention_step
    )
    if not prefix_indices:
        raise ValueError(f"pair {pair.pair_id} has no pre-intervention checkpoint")
    for index in prefix_indices:
        if not np.array_equal(control_states[index], treatment_states[index]):
            raise ValueError(
                f"pair {pair.pair_id} state prefix differs at step "
                f"{pair.expected_steps[index]}"
            )

    post_indices = tuple(
        index
        for index, step in enumerate(pair.expected_steps)
        if step >= pair.intervention_step
    )
    if not post_indices:
        raise ValueError(f"pair {pair.pair_id} has no post-intervention checkpoint")
    state_series = [
        {
            "step": pair.expected_steps[index],
            "distance": _multiscale_divergence(
                control_states[index], treatment_states[index]
            ),
        }
        for index in post_indices
    ]
    control_environment = control.environment[:, environment_control_order]
    treatment_environment = treatment.environment[:, environment_treatment_order]
    environment_series = [
        {
            "step": step,
            "distance": _multiscale_divergence(
                control_environment[index], treatment_environment[index]
            ),
        }
        for index, step in enumerate(pair.expected_steps)
    ]
    state_distances = [record["distance"] for record in state_series]
    environment_distances = [record["distance"] for record in environment_series]
    return {
        "schema_version": RESULT_SCHEMA,
        "pair_id": pair.pair_id,
        "source_project_id": pair.source_project_id,
        "seed": pair.seed,
        "control": {
            "run_id": control.trajectory.run_id,
            "condition_id": control.trajectory.condition_id,
            "artifact_sha256": control.artifact_sha256,
            "configuration_sha256": control.manifest["configuration_sha256"],
            "event_sha256": control.manifest["events"]["sha256"],
            "source_revision": control.manifest["source"]["source_revision"],
            "source_dirty": control.manifest["source"]["source_dirty"],
            "engine": control.manifest["source"]["engine"],
            "backend": control.manifest["source"]["backend"],
        },
        "treatment": {
            "run_id": treatment.trajectory.run_id,
            "condition_id": treatment.trajectory.condition_id,
            "artifact_sha256": treatment.artifact_sha256,
            "configuration_sha256": treatment.manifest["configuration_sha256"],
            "event_sha256": treatment.manifest["events"]["sha256"],
            "source_revision": treatment.manifest["source"]["source_revision"],
            "source_dirty": treatment.manifest["source"]["source_dirty"],
            "engine": treatment.manifest["source"]["engine"],
            "backend": treatment.manifest["source"]["backend"],
        },
        "intervention_step": pair.intervention_step,
        "checkpoint_steps": list(pair.expected_steps),
        "state_channel_ids": list(channel_ids),
        "environment_channel_ids": list(environment_ids),
        "identical_prefix_checkpoint_count": len(prefix_indices),
        "state_divergence": state_series,
        "terminal_state_divergence": state_distances[-1],
        "mean_post_intervention_state_divergence": float(np.mean(state_distances)),
        "environment_divergence": environment_series,
        "terminal_environment_divergence": environment_distances[-1],
        "claim_scope": "caused scientific-state divergence relative to a matched control",
    }


def evaluate_suite(path: str | Path) -> dict[str, Any]:
    """Evaluate every pair and bind results to the predeclared suite."""

    suite = CausalSuite.load(path)
    results = [evaluate_pair(pair) for pair in suite.pairs]
    payload: dict[str, Any] = {
        "schema_version": "cross-system-causal-suite-result-v0.1",
        "suite_id": suite.suite_id,
        "lane": suite.lane,
        "selection_policy": (
            "model_selection_allowed"
            if suite.lane == "dev_public"
            else "evaluation_only"
        ),
        "claim_scope": suite.claim_scope,
        "declaration_sha256": suite.declaration_sha256,
        "pair_count": len(results),
        "source_projects": sorted({record["source_project_id"] for record in results}),
        "pairs": results,
    }
    payload["scientific_payload_sha256"] = canonical_json_sha256(payload)
    return payload


def _load_pair(value: Any, directory: Path, index: int) -> PairDeclaration:
    context = f"causal suite pairs[{index}]"
    if not isinstance(value, dict):
        raise ValueError(f"{context} must be an object")
    _strict_keys(
        value,
        {
            "pair_id",
            "source_project_id",
            "seed",
            "control_artifact",
            "treatment_artifact",
            "control_condition_id",
            "treatment_condition_id",
            "intervention_step",
            "expected_steps",
        },
        context,
    )
    seed = _integer(value["seed"], f"{context}.seed", minimum=0)
    intervention_step = _integer(
        value["intervention_step"], f"{context}.intervention_step", minimum=0
    )
    raw_steps = value["expected_steps"]
    if not isinstance(raw_steps, list):
        raise ValueError(f"{context}.expected_steps must be an array")
    steps = tuple(
        _integer(step, f"{context}.expected_steps item", minimum=0)
        for step in raw_steps
    )
    if not steps or tuple(sorted(set(steps))) != steps:
        raise ValueError(f"{context}.expected_steps must be unique and ordered")
    return PairDeclaration(
        pair_id=_string(value["pair_id"], f"{context}.pair_id"),
        source_project_id=_string(
            value["source_project_id"], f"{context}.source_project_id"
        ),
        seed=seed,
        control_artifact=directory
        / _string(value["control_artifact"], f"{context}.control_artifact"),
        treatment_artifact=directory
        / _string(value["treatment_artifact"], f"{context}.treatment_artifact"),
        control_condition_id=_string(
            value["control_condition_id"], f"{context}.control_condition_id"
        ),
        treatment_condition_id=_string(
            value["treatment_condition_id"], f"{context}.treatment_condition_id"
        ),
        intervention_step=intervention_step,
        expected_steps=steps,
    )


def _validate_declared_identity(
    pair: PairDeclaration,
    control: ExchangeArtifact,
    treatment: ExchangeArtifact,
) -> None:
    expected = (
        (control, pair.control_condition_id, "control"),
        (treatment, pair.treatment_condition_id, "treatment"),
    )
    for artifact, condition_id, role in expected:
        manifest = artifact.manifest
        if manifest["source"]["project_id"] != pair.source_project_id:
            raise ValueError(f"pair {pair.pair_id} {role} source project mismatch")
        if manifest["seed"] != pair.seed:
            raise ValueError(f"pair {pair.pair_id} {role} seed mismatch")
        if manifest["condition_id"] != condition_id:
            raise ValueError(f"pair {pair.pair_id} {role} condition mismatch")
        if tuple(manifest["time"]["steps"]) != pair.expected_steps:
            raise ValueError(f"pair {pair.pair_id} {role} checkpoint schedule mismatch")
    if control.manifest["time"]["unit"] != treatment.manifest["time"]["unit"]:
        raise ValueError(f"pair {pair.pair_id} time unit mismatch")
    if not math.isclose(
        float(control.manifest["time"]["time_step"]),
        float(treatment.manifest["time"]["time_step"]),
        rel_tol=0.0,
        abs_tol=0.0,
    ):
        raise ValueError(f"pair {pair.pair_id} time step mismatch")
    for section in ("state", "environment"):
        control_shape = tuple(control.manifest[section]["shape"])
        treatment_shape = tuple(treatment.manifest[section]["shape"])
        if control_shape[0] != treatment_shape[0] or control_shape[2:] != treatment_shape[2:]:
            raise ValueError(f"pair {pair.pair_id} {section} geometry mismatch")
    source_identity_keys = (
        "project_id",
        "source_schema",
        "source_revision",
        "source_dirty",
        "engine",
        "backend",
    )
    if any(
        control.manifest["source"][key] != treatment.manifest["source"][key]
        for key in source_identity_keys
    ):
        raise ValueError(f"pair {pair.pair_id} source build identity mismatch")


def _aligned_channel_orders(
    control: ExchangeArtifact, treatment: ExchangeArtifact, section: str
) -> tuple[list[int], list[int], tuple[str, ...]]:
    control_channels = control.manifest[section]["channels"]
    treatment_channels = treatment.manifest[section]["channels"]
    control_map = {
        channel["channel_id"]: (index, channel)
        for index, channel in enumerate(control_channels)
    }
    treatment_map = {
        channel["channel_id"]: (index, channel)
        for index, channel in enumerate(treatment_channels)
    }
    if set(control_map) != set(treatment_map):
        raise ValueError(f"pair {section} channel IDs do not match")
    ids = tuple(sorted(control_map))
    for channel_id in ids:
        if control_map[channel_id][1] != treatment_map[channel_id][1]:
            raise ValueError(f"pair {section} channel meaning does not match")
    return (
        [control_map[channel_id][0] for channel_id in ids],
        [treatment_map[channel_id][0] for channel_id in ids],
        ids,
    )


def _normalized_total_variation(left: np.ndarray, right: np.ndarray) -> float:
    left_mass = float(np.sum(left, dtype=np.float64))
    right_mass = float(np.sum(right, dtype=np.float64))
    if left_mass == 0.0 and right_mass == 0.0:
        return 0.0
    if left_mass == 0.0 or right_mass == 0.0:
        return 1.0
    left_probability = left.astype(np.float64, copy=False) / left_mass
    right_probability = right.astype(np.float64, copy=False) / right_mass
    return float(0.5 * np.sum(np.abs(left_probability - right_probability)))


def _multiscale_divergence(left: np.ndarray, right: np.ndarray) -> float:
    """Average exact and summarized views to avoid an all-or-nothing score."""

    views = [
        (left, right),
        (left.sum(axis=(-2, -1)), right.sum(axis=(-2, -1))),
        (left.sum(axis=0), right.sum(axis=0)),
    ]
    for factor in (2, 4):
        if min(left.shape[-2:]) >= factor:
            views.append((_block_sum(left, factor), _block_sum(right, factor)))
    return float(
        np.mean(
            [
                _normalized_total_variation(left_view, right_view)
                for left_view, right_view in views
            ]
        )
    )


def _block_sum(value: np.ndarray, factor: int) -> np.ndarray:
    rows = np.add.reduceat(value, np.arange(0, value.shape[-2], factor), axis=-2)
    return np.add.reduceat(rows, np.arange(0, value.shape[-1], factor), axis=-1)


def _validate_source_evidence(artifact: ExchangeArtifact) -> None:
    project_id = artifact.manifest["source"]["project_id"]
    if project_id == "amst":
        _validate_evogrid_evidence(artifact)
    elif project_id == "alien_garden":
        _validate_alien_garden_evidence(artifact)
    else:
        raise ValueError(f"no event/environment coherence validator for {project_id}")


def _validate_evogrid_evidence(artifact: ExchangeArtifact) -> None:
    configuration = artifact.configuration
    if configuration.get("schema_version") != "amst-evogrid-exchange-configuration-v0.1":
        raise ValueError("EvoGrid exchange configuration schema is unsupported")
    world = configuration.get("world_config")
    if not isinstance(world, dict):
        raise ValueError("EvoGrid exchange is missing world_config")
    shift_step = _integer(world.get("shift_step"), "EvoGrid shift_step", minimum=0)
    pre_target = _integer(world.get("pre_shift_target"), "EvoGrid pre target")
    post_target = _integer(world.get("post_shift_target"), "EvoGrid post target")
    events = artifact.event_document.get("events")
    steps = tuple(artifact.manifest["time"]["steps"])
    if not isinstance(events, list) or len(events) != len(steps):
        raise ValueError("EvoGrid requires exactly one observation event per checkpoint")
    for event, step in zip(events, steps, strict=True):
        expected_target = pre_target if step < shift_step else post_target
        if (
            event["step"] != step
            or event["event_type"] != "evogrid_step_observation"
            or event["values"].get("environment_target") != expected_target
        ):
            raise ValueError("EvoGrid event environment target disagrees with configuration")
    targets = [pre_target if step < shift_step else post_target for step in steps]
    for index, target in enumerate(targets):
        expected_field = evogrid_resource_field(target).astype(np.float32)
        if not np.array_equal(artifact.environment[index, 0], expected_field):
            raise ValueError("EvoGrid environment fields disagree with target schedule")


def _validate_alien_garden_evidence(artifact: ExchangeArtifact) -> None:
    configuration = artifact.configuration
    if configuration.get("schema_version") != "alien-garden-exchange-configuration-v0.1":
        raise ValueError("Alien Garden exchange configuration schema is unsupported")
    spec = configuration.get("experiment_spec")
    ecology = spec.get("ecology") if isinstance(spec, dict) else None
    if not isinstance(ecology, dict):
        raise ValueError("Alien Garden exchange is missing its ecology declaration")
    resource = ecology.get("resource")
    if not isinstance(resource, str) or not resource:
        raise ValueError("Alien Garden ecology resource is invalid")
    events = artifact.event_document.get("events")
    if not isinstance(events, list):
        raise ValueError("Alien Garden event document is invalid")
    last_balance = 0.0
    step_balances: dict[int, float] = {}
    previous_step = -1
    for event in events:
        if event["step"] < previous_step:
            raise ValueError("Alien Garden resource event steps are not ordered")
        previous_step = event["step"]
        values = event["values"]
        if values.get("resource") != resource:
            raise ValueError("Alien Garden event resource disagrees with configuration")
        before = _finite_number(values.get("balance_before"), "event balance_before")
        after = _finite_number(values.get("balance_after"), "event balance_after")
        amount = _finite_number(values.get("amount"), "event amount")
        if amount < 0.0 or before < 0.0 or after < 0.0:
            raise ValueError("Alien Garden resource events must be non-negative")
        if not math.isclose(before, last_balance, rel_tol=1e-6, abs_tol=1e-5):
            raise ValueError("Alien Garden resource event balance chain is broken")
        event_type = event["event_type"]
        expected_after = before - amount if event_type in {
            "resource_consume",
            "resource_loss",
        } else before + amount
        if event_type not in {
            "resource_input",
            "resource_regeneration",
            "resource_consume",
            "resource_loss",
        } or not math.isclose(after, expected_after, rel_tol=1e-6, abs_tol=1e-5):
            raise ValueError("Alien Garden resource event arithmetic is inconsistent")
        last_balance = after
        step_balances[event["step"]] = after
    checkpoint_balance = 0.0
    for index, step in enumerate(artifact.manifest["time"]["steps"]):
        checkpoint_balance = step_balances.get(step, checkpoint_balance)
        recorded_mass = float(np.sum(artifact.environment[index], dtype=np.float64))
        if not math.isclose(
            recorded_mass, checkpoint_balance, rel_tol=2e-6, abs_tol=2e-4
        ):
            raise ValueError(
                "Alien Garden environment state disagrees with resource event balance"
            )


def _strict_keys(value: Mapping[str, Any], expected: set[str], context: str) -> None:
    if set(value) != expected:
        raise ValueError(f"{context} has unexpected or missing keys")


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


def _finite_number(value: Any, context: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{context} must be numeric")
    result = float(value)
    if not math.isfinite(result):
        raise ValueError(f"{context} must be finite")
    return result
