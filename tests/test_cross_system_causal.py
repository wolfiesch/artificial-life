from __future__ import annotations

import hashlib
import io
import json
import zipfile
from pathlib import Path
from typing import Callable

import numpy as np
import pytest

from amst.alife_exchange import write_evogrid_exchange
from amst.cross_system_causal import CausalSuite, evaluate_suite
from amst.cross_system_causal import PairDeclaration, evaluate_pair
from amst.cross_system_causal_cli import main
from amst.cross_system_redteam import run_cross_system_redteam
from amst.evogrid import BASELINE_WORLD_CONFIG, build_evogrid_panel


def _write_pair(tmp_path: Path) -> tuple[Path, Path]:
    panel = {item.condition_id: item for item in build_evogrid_panel(101, BASELINE_WORLD_CONFIG)}
    control = tmp_path / "frozen.alifetraj"
    treatment = tmp_path / "evolving.alifetraj"
    write_evogrid_exchange(panel["frozen"], control)
    write_evogrid_exchange(panel["evolving"], treatment)
    return control, treatment


def _suite(
    tmp_path: Path,
    control: Path,
    treatment: Path,
    *,
    expected_steps: list[int] | None = None,
) -> Path:
    path = tmp_path / "suite.json"
    path.write_text(
        json.dumps(
            {
                "schema_version": "cross-system-causal-suite-v0.1",
                "suite_id": "evogrid-test",
                "lane": "dev_public",
                "claim_scope": "caused state divergence only",
                "pairs": [
                    {
                        "pair_id": "evogrid-evolving-vs-frozen-seed-101",
                        "source_project_id": "amst",
                        "seed": 101,
                        "control_artifact": control.name,
                        "treatment_artifact": treatment.name,
                        "control_condition_id": "frozen",
                        "treatment_condition_id": "evolving",
                        "intervention_step": 1,
                        "expected_steps": expected_steps or list(range(128)),
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    return path


def _rewrite(
    source: Path,
    destination: Path,
    mutate: Callable[[dict[str, bytes], dict[str, object]], None],
) -> Path:
    with zipfile.ZipFile(source) as archive:
        payloads = {name: archive.read(name) for name in archive.namelist()}
    manifest = json.loads(payloads["manifest.json"])
    mutate(payloads, manifest)
    payloads["manifest.json"] = _json_bytes(manifest)
    with zipfile.ZipFile(destination, "w") as archive:
        for name in sorted(payloads):
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            archive.writestr(info, payloads[name])
    return destination


def _array(payload: bytes) -> np.ndarray:
    return np.load(io.BytesIO(payload), allow_pickle=False)


def _array_bytes(value: np.ndarray) -> bytes:
    buffer = io.BytesIO()
    np.save(buffer, np.ascontiguousarray(value), allow_pickle=False)
    return buffer.getvalue()


def _json_bytes(value: object) -> bytes:
    return (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode()


def _digest(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _replace_array(
    payloads: dict[str, bytes], manifest: dict[str, object], section: str, value: np.ndarray
) -> None:
    member = f"{section}s.npy" if section == "state" else "environment.npy"
    payloads[member] = _array_bytes(value.astype(np.float32))
    declaration = manifest[section]
    assert isinstance(declaration, dict)
    declaration["sha256"] = _digest(payloads[member])
    declaration["shape"] = list(value.shape)


def test_suite_evaluates_matched_pair_and_cli_is_reproducible(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    control, treatment = _write_pair(tmp_path)
    suite = _suite(tmp_path, control, treatment)
    first = evaluate_suite(suite)
    second = evaluate_suite(suite)

    assert first["scientific_payload_sha256"] == second["scientific_payload_sha256"]
    assert first["source_projects"] == ["amst"]
    pair = first["pairs"][0]
    assert pair["identical_prefix_checkpoint_count"] == 1
    assert 0.0 < pair["terminal_state_divergence"] <= 1.0
    assert 0.0 < pair["mean_post_intervention_state_divergence"] <= 1.0

    output = tmp_path / "output"
    assert main(["--suite", str(suite), "--output", str(output)]) == 0
    assert json.loads(capsys.readouterr().out)["pair_count"] == 1
    assert (output / "summary.json").is_file()
    assert (output / "report.md").is_file()


def test_identical_pair_has_exactly_zero_divergence(tmp_path: Path) -> None:
    control, _ = _write_pair(tmp_path)
    pair = PairDeclaration(
        pair_id="identical-frozen",
        source_project_id="amst",
        seed=101,
        control_artifact=control,
        treatment_artifact=control,
        control_condition_id="frozen",
        treatment_condition_id="frozen",
        intervention_step=1,
        expected_steps=tuple(range(128)),
    )
    result = evaluate_pair(pair)
    assert result["terminal_state_divergence"] == 0.0
    assert result["mean_post_intervention_state_divergence"] == 0.0
    assert all(item["distance"] == 0.0 for item in result["state_divergence"])


def test_suite_requires_exact_predeclared_checkpoint_schedule(tmp_path: Path) -> None:
    control, treatment = _write_pair(tmp_path)
    shortened = tmp_path / "shortened.alifetraj"

    def remove_checkpoint(payloads: dict[str, bytes], manifest: dict[str, object]) -> None:
        states = _array(payloads["states.npy"])[1:]
        environment = _array(payloads["environment.npy"])[1:]
        _replace_array(payloads, manifest, "state", states)
        _replace_array(payloads, manifest, "environment", environment)
        time = manifest["time"]
        assert isinstance(time, dict)
        time["steps"] = time["steps"][1:]

    _rewrite(treatment, shortened, remove_checkpoint)
    with pytest.raises(ValueError, match="checkpoint schedule mismatch"):
        evaluate_suite(_suite(tmp_path, control, shortened))


def test_suite_rejects_falsified_event_and_wrong_environment(tmp_path: Path) -> None:
    control, treatment = _write_pair(tmp_path)
    falsified = tmp_path / "falsified.alifetraj"

    def falsify_event(payloads: dict[str, bytes], manifest: dict[str, object]) -> None:
        events = json.loads(payloads["events.json"])
        events["events"][0]["values"]["environment_target"] += 1
        payloads["events.json"] = _json_bytes(events)
        declaration = manifest["events"]
        assert isinstance(declaration, dict)
        declaration["sha256"] = _digest(payloads["events.json"])

    _rewrite(treatment, falsified, falsify_event)
    with pytest.raises(ValueError, match="event environment target"):
        evaluate_suite(_suite(tmp_path, control, falsified))

    wrong_environment = tmp_path / "wrong-environment.alifetraj"

    def scramble_environment(payloads: dict[str, bytes], manifest: dict[str, object]) -> None:
        environment = np.roll(_array(payloads["environment.npy"]), 1, axis=3)
        _replace_array(payloads, manifest, "environment", environment)

    _rewrite(treatment, wrong_environment, scramble_environment)
    with pytest.raises(ValueError, match="environment fields disagree"):
        evaluate_suite(_suite(tmp_path, control, wrong_environment))


def test_common_scaling_and_declared_channel_permutation_are_invariant(
    tmp_path: Path,
) -> None:
    control, treatment = _write_pair(tmp_path)
    baseline = evaluate_suite(_suite(tmp_path, control, treatment))["pairs"][0]
    scaled_control = tmp_path / "scaled-control.alifetraj"
    scaled_treatment = tmp_path / "scaled-treatment.alifetraj"
    permuted_control = tmp_path / "permuted-control.alifetraj"
    permuted_treatment = tmp_path / "permuted-treatment.alifetraj"

    def scale(payloads: dict[str, bytes], manifest: dict[str, object]) -> None:
        _replace_array(payloads, manifest, "state", _array(payloads["states.npy"]) * 37)

    def permute(payloads: dict[str, bytes], manifest: dict[str, object]) -> None:
        _replace_array(
            payloads, manifest, "state", _array(payloads["states.npy"])[:, ::-1]
        )
        declaration = manifest["state"]
        assert isinstance(declaration, dict)
        declaration["channels"] = declaration["channels"][::-1]

    _rewrite(control, scaled_control, scale)
    _rewrite(treatment, scaled_treatment, scale)
    scaled = evaluate_suite(_suite(tmp_path, scaled_control, scaled_treatment))["pairs"][0]
    _rewrite(control, permuted_control, permute)
    _rewrite(treatment, permuted_treatment, permute)
    permuted = evaluate_suite(_suite(tmp_path, permuted_control, permuted_treatment))["pairs"][0]

    assert scaled["terminal_state_divergence"] == pytest.approx(
        baseline["terminal_state_divergence"], abs=1e-12
    )
    assert permuted["terminal_state_divergence"] == pytest.approx(
        baseline["terminal_state_divergence"], abs=1e-12
    )


def test_channel_merge_is_rejected_and_spatial_scramble_changes_result(
    tmp_path: Path,
) -> None:
    control, treatment = _write_pair(tmp_path)
    baseline = evaluate_suite(_suite(tmp_path, control, treatment))["pairs"][0]
    merged = tmp_path / "merged.alifetraj"

    def merge_channels(payloads: dict[str, bytes], manifest: dict[str, object]) -> None:
        states = _array(payloads["states.npy"])
        states = np.concatenate((states[:, :1] + states[:, 1:2], states[:, 2:]), axis=1)
        _replace_array(payloads, manifest, "state", states)
        declaration = manifest["state"]
        assert isinstance(declaration, dict)
        channels = declaration["channels"]
        channels[0] = {**channels[0], "channel_id": "genome_0_and_1"}
        declaration["channels"] = channels[:1] + channels[2:]

    _rewrite(treatment, merged, merge_channels)
    with pytest.raises(ValueError, match="state channel IDs do not match"):
        evaluate_suite(_suite(tmp_path, control, merged))

    scrambled = tmp_path / "scrambled.alifetraj"

    def spatial_scramble(payloads: dict[str, bytes], manifest: dict[str, object]) -> None:
        states = _array(payloads["states.npy"])
        states[1:] = np.roll(states[1:], 5, axis=3)
        _replace_array(payloads, manifest, "state", states)

    _rewrite(treatment, scrambled, spatial_scramble)
    attacked = evaluate_suite(_suite(tmp_path, control, scrambled))["pairs"][0]
    assert attacked["mean_post_intervention_state_divergence"] != pytest.approx(
        baseline["mean_post_intervention_state_divergence"], abs=1e-4
    )


def test_suite_declaration_rejects_duplicate_pair_ids(tmp_path: Path) -> None:
    control, treatment = _write_pair(tmp_path)
    suite = _suite(tmp_path, control, treatment)
    document = json.loads(suite.read_text())
    document["pairs"].append(document["pairs"][0])
    suite.write_text(json.dumps(document), encoding="utf-8")
    with pytest.raises(ValueError, match="pair_id values must be unique"):
        CausalSuite.load(suite)


def test_redteam_runner_enforces_all_declared_attack_outcomes(tmp_path: Path) -> None:
    control, treatment = _write_pair(tmp_path)
    suite = _suite(tmp_path, control, treatment)
    summary = run_cross_system_redteam(suite, tmp_path / "redteam")

    assert summary["attack_count"] == 8
    assert summary["passed_attack_count"] == 8
    assert summary["failed_attack_count"] == 0
    assert {check["attack_id"] for check in summary["checks"]} == {
        "common_positive_state_scale",
        "declared_state_channel_permutation",
        "required_checkpoint_removal",
        "event_falsification",
        "environment_state_mismatch",
        "state_channel_merge",
        "declared_seed_mismatch",
        "post_intervention_spatial_scramble",
    }
    assert (tmp_path / "redteam" / "summary.json").is_file()
    assert (tmp_path / "redteam" / "checks.json").is_file()
    assert (tmp_path / "redteam" / "report.md").is_file()
