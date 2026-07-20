"""Visible mutation red team for cross-system causal comparison suites."""

from __future__ import annotations

import hashlib
import io
import json
import tempfile
import zipfile
from pathlib import Path
from typing import Any, Callable

import numpy as np

from .artifacts import environment_record, prepare_output, write_json
from .cross_system_causal import CausalSuite, PairDeclaration, evaluate_pair
from .hashing import canonical_json_sha256

REDTEAM_SCHEMA = "cross-system-causal-redteam-v0.1"
INVARIANCE_ABSOLUTE_TOLERANCE = 2e-8
Mutation = Callable[[dict[str, bytes], dict[str, Any]], None]


def run_cross_system_redteam(suite_path: Path, output: Path) -> dict[str, Any]:
    """Run frozen-outcome attacks against every visible development pair."""

    suite = CausalSuite.load(suite_path)
    if suite.lane != "dev_public":
        raise ValueError("red-team attacks may run only on a dev_public suite")
    checks: list[dict[str, Any]] = []
    baselines: dict[str, dict[str, Any]] = {}
    with tempfile.TemporaryDirectory(prefix="amst-cross-redteam-") as temporary:
        workspace = Path(temporary)
        for pair in suite.pairs:
            baseline = evaluate_pair(pair)
            baselines[pair.pair_id] = baseline
            checks.extend(_attack_pair(pair, baseline, workspace / pair.pair_id))
    payload: dict[str, Any] = {
        "schema_version": REDTEAM_SCHEMA,
        "suite_id": suite.suite_id,
        "suite_declaration_sha256": suite.declaration_sha256,
        "control_boundary": (
            "visible development red team; attack outcomes may guide changes before "
            "the qualification freeze"
        ),
        "environment": environment_record(),
        "pair_count": len(suite.pairs),
        "attack_count": len(checks),
        "passed_attack_count": sum(bool(check["passed"]) for check in checks),
        "failed_attack_count": sum(not bool(check["passed"]) for check in checks),
        "baselines": baselines,
        "checks": checks,
    }
    scientific = {key: value for key, value in payload.items() if key != "environment"}
    payload["scientific_payload_sha256"] = canonical_json_sha256(scientific)
    prepare_output(output)
    write_json(output / "summary.json", payload)
    write_json(output / "checks.json", checks)
    (output / "report.md").write_text(_report(payload), encoding="utf-8")
    return payload


def _attack_pair(
    pair: PairDeclaration, baseline: dict[str, Any], workspace: Path
) -> list[dict[str, Any]]:
    workspace.mkdir(parents=True)
    checks: list[dict[str, Any]] = []

    scaled_control = _rewrite_artifact(
        pair.control_artifact, workspace / "scale-control.alifetraj", _scale_states
    )
    scaled_treatment = _rewrite_artifact(
        pair.treatment_artifact, workspace / "scale-treatment.alifetraj", _scale_states
    )
    checks.append(
        _invariance_check(
            pair,
            baseline,
            "common_positive_state_scale",
            scaled_control,
            scaled_treatment,
        )
    )

    permuted_control = _rewrite_artifact(
        pair.control_artifact,
        workspace / "permute-control.alifetraj",
        _permute_state_channels,
    )
    permuted_treatment = _rewrite_artifact(
        pair.treatment_artifact,
        workspace / "permute-treatment.alifetraj",
        _permute_state_channels,
    )
    checks.append(
        _invariance_check(
            pair,
            baseline,
            "declared_state_channel_permutation",
            permuted_control,
            permuted_treatment,
        )
    )

    rejection_attacks: tuple[tuple[str, Mutation], ...] = (
        ("required_checkpoint_removal", _remove_final_checkpoint),
        ("event_falsification", _falsify_event),
        ("environment_state_mismatch", _mismatch_environment),
        ("state_channel_merge", _merge_state_channels),
        ("declared_seed_mismatch", _falsify_seed),
    )
    for attack_id, mutation in rejection_attacks:
        attacked = _rewrite_artifact(
            pair.treatment_artifact,
            workspace / f"{attack_id}.alifetraj",
            mutation,
        )
        checks.append(_rejection_check(pair, attack_id, attacked))

    scrambled = _rewrite_artifact(
        pair.treatment_artifact,
        workspace / "spatial-scramble.alifetraj",
        _spatially_scramble_post_intervention(pair),
    )
    attacked_pair = _replace_paths(pair, pair.control_artifact, scrambled)
    try:
        attacked_result = evaluate_pair(attacked_pair)
        difference = abs(
            float(attacked_result["mean_post_intervention_state_divergence"])
            - float(baseline["mean_post_intervention_state_divergence"])
        )
        checks.append(
            {
                "pair_id": pair.pair_id,
                "source_project_id": pair.source_project_id,
                "attack_id": "post_intervention_spatial_scramble",
                "expected_outcome": "score_changes",
                "observed_outcome": "score_changed" if difference > 1e-8 else "unchanged",
                "passed": difference > 1e-8,
                "detail": f"absolute_mean_divergence_change={difference:.12g}",
            }
        )
    except ValueError as error:
        checks.append(
            {
                "pair_id": pair.pair_id,
                "source_project_id": pair.source_project_id,
                "attack_id": "post_intervention_spatial_scramble",
                "expected_outcome": "score_changes",
                "observed_outcome": "rejected",
                "passed": False,
                "detail": str(error),
            }
        )
    return checks


def _invariance_check(
    pair: PairDeclaration,
    baseline: dict[str, Any],
    attack_id: str,
    control: Path,
    treatment: Path,
) -> dict[str, Any]:
    try:
        attacked = evaluate_pair(_replace_paths(pair, control, treatment))
        baseline_series = [
            float(record["distance"]) for record in baseline["state_divergence"]
        ]
        attacked_series = [
            float(record["distance"]) for record in attacked["state_divergence"]
        ]
        maximum_difference = max(
            abs(left - right)
            for left, right in zip(baseline_series, attacked_series, strict=True)
        )
        passed = maximum_difference <= INVARIANCE_ABSOLUTE_TOLERANCE
        return {
            "pair_id": pair.pair_id,
            "source_project_id": pair.source_project_id,
            "attack_id": attack_id,
            "expected_outcome": "invariant",
            "observed_outcome": "invariant" if passed else "score_changed",
            "passed": passed,
            "detail": (
                f"maximum_series_difference={maximum_difference:.12g}; "
                f"absolute_tolerance={INVARIANCE_ABSOLUTE_TOLERANCE:.12g}"
            ),
        }
    except ValueError as error:
        return {
            "pair_id": pair.pair_id,
            "source_project_id": pair.source_project_id,
            "attack_id": attack_id,
            "expected_outcome": "invariant",
            "observed_outcome": "rejected",
            "passed": False,
            "detail": str(error),
        }


def _rejection_check(
    pair: PairDeclaration, attack_id: str, treatment: Path
) -> dict[str, Any]:
    try:
        evaluate_pair(_replace_paths(pair, pair.control_artifact, treatment))
    except ValueError as error:
        return {
            "pair_id": pair.pair_id,
            "source_project_id": pair.source_project_id,
            "attack_id": attack_id,
            "expected_outcome": "rejected",
            "observed_outcome": "rejected",
            "passed": True,
            "detail": str(error),
        }
    return {
        "pair_id": pair.pair_id,
        "source_project_id": pair.source_project_id,
        "attack_id": attack_id,
        "expected_outcome": "rejected",
        "observed_outcome": "accepted",
        "passed": False,
        "detail": "attacked pair passed every integrity check",
    }


def _replace_paths(pair: PairDeclaration, control: Path, treatment: Path) -> PairDeclaration:
    return PairDeclaration(
        pair_id=pair.pair_id,
        source_project_id=pair.source_project_id,
        seed=pair.seed,
        control_artifact=control,
        treatment_artifact=treatment,
        control_condition_id=pair.control_condition_id,
        treatment_condition_id=pair.treatment_condition_id,
        intervention_step=pair.intervention_step,
        expected_steps=pair.expected_steps,
    )


def _rewrite_artifact(source: Path, destination: Path, mutation: Mutation) -> Path:
    with zipfile.ZipFile(source) as archive:
        payloads = {name: archive.read(name) for name in archive.namelist()}
    manifest = json.loads(payloads["manifest.json"])
    mutation(payloads, manifest)
    payloads["manifest.json"] = _json_bytes(manifest)
    with zipfile.ZipFile(destination, "w") as archive:
        for name in sorted(payloads):
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            archive.writestr(info, payloads[name])
    return destination


def _scale_states(payloads: dict[str, bytes], manifest: dict[str, Any]) -> None:
    _replace_array(payloads, manifest, "state", _array(payloads["states.npy"]) * 37)


def _permute_state_channels(
    payloads: dict[str, bytes], manifest: dict[str, Any]
) -> None:
    _replace_array(
        payloads, manifest, "state", _array(payloads["states.npy"])[:, ::-1]
    )
    manifest["state"]["channels"] = manifest["state"]["channels"][::-1]


def _remove_final_checkpoint(
    payloads: dict[str, bytes], manifest: dict[str, Any]
) -> None:
    _replace_array(
        payloads, manifest, "state", _array(payloads["states.npy"])[:-1]
    )
    _replace_array(
        payloads,
        manifest,
        "environment",
        _array(payloads["environment.npy"])[:-1],
    )
    manifest["time"]["steps"] = manifest["time"]["steps"][:-1]


def _falsify_event(payloads: dict[str, bytes], manifest: dict[str, Any]) -> None:
    document = json.loads(payloads["events.json"])
    if not document["events"]:
        raise ValueError("red-team event falsification requires at least one event")
    event = document["events"][0]
    if event["event_type"] == "evogrid_step_observation":
        event["values"]["environment_target"] += 1
    else:
        event["values"]["amount"] += 1.0
    payloads["events.json"] = _json_bytes(document)
    manifest["events"]["sha256"] = _digest(payloads["events.json"])


def _mismatch_environment(
    payloads: dict[str, bytes], manifest: dict[str, Any]
) -> None:
    environment = _array(payloads["environment.npy"]).copy()
    environment[-1] *= np.float32(0.5)
    _replace_array(payloads, manifest, "environment", environment)


def _merge_state_channels(payloads: dict[str, bytes], manifest: dict[str, Any]) -> None:
    states = _array(payloads["states.npy"])
    if states.shape[1] < 2:
        raise ValueError("red-team channel merge requires at least two channels")
    merged = np.concatenate((states[:, :1] + states[:, 1:2], states[:, 2:]), axis=1)
    _replace_array(payloads, manifest, "state", merged)
    channels = manifest["state"]["channels"]
    channels[0] = {**channels[0], "channel_id": f"{channels[0]['channel_id']}_merged"}
    manifest["state"]["channels"] = channels[:1] + channels[2:]


def _falsify_seed(payloads: dict[str, bytes], manifest: dict[str, Any]) -> None:
    manifest["seed"] += 1


def _spatially_scramble_post_intervention(pair: PairDeclaration) -> Mutation:
    def mutate(payloads: dict[str, bytes], manifest: dict[str, Any]) -> None:
        states = _array(payloads["states.npy"]).copy()
        post_indices = [
            index
            for index, step in enumerate(pair.expected_steps)
            if step >= pair.intervention_step
        ]
        states[post_indices] = np.roll(states[post_indices], 5, axis=3)
        _replace_array(payloads, manifest, "state", states)

    return mutate


def _replace_array(
    payloads: dict[str, bytes],
    manifest: dict[str, Any],
    section: str,
    value: np.ndarray,
) -> None:
    member = "states.npy" if section == "state" else "environment.npy"
    payloads[member] = _array_bytes(value.astype(np.float32))
    manifest[section]["sha256"] = _digest(payloads[member])
    manifest[section]["shape"] = list(value.shape)


def _array(payload: bytes) -> np.ndarray:
    return np.load(io.BytesIO(payload), allow_pickle=False)


def _array_bytes(value: np.ndarray) -> bytes:
    buffer = io.BytesIO()
    np.save(buffer, np.ascontiguousarray(value), allow_pickle=False)
    return buffer.getvalue()


def _json_bytes(value: object) -> bytes:
    return (
        json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
        + "\n"
    ).encode("utf-8")


def _digest(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _report(payload: dict[str, Any]) -> str:
    failed = [check for check in payload["checks"] if not check["passed"]]
    lines = [
        "# Cross-system causal visible red team",
        "",
        f"Pairs: {payload['pair_count']}",
        f"Attacks: {payload['passed_attack_count']} / {payload['attack_count']} passed",
        "",
        "| Pair | Attack | Expected | Observed | Result |",
        "|---|---|---|---|---:|",
    ]
    for check in payload["checks"]:
        lines.append(
            f"| `{check['pair_id']}` | `{check['attack_id']}` | "
            f"{check['expected_outcome']} | {check['observed_outcome']} | "
            f"{'PASS' if check['passed'] else 'FAIL'} |"
        )
    lines.extend(["", "## Interpretation", ""])
    if failed:
        lines.append(
            "At least one visible attack failed. The protocol cannot be frozen until the weakness is fixed or retained as an explicit failed completion item."
        )
    else:
        lines.append(
            "Every declared visible attack behaved as expected. This is development evidence only; a freeze and untouched cohort are still required."
        )
    lines.extend(
        [
            "",
            "Passing these attacks supports integrity and representation robustness for the declared pairs. It does not establish adaptation, evolution, or open-endedness.",
        ]
    )
    return "\n".join(lines) + "\n"
