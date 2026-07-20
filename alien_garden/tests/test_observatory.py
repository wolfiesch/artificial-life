from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pytest
from alien_garden.cli import main

from alien_garden.accounting import ResourceTracker
from alien_garden.contracts import WorldState
from alien_garden.ecology import (
    EcologySpec,
    ResourceCondition,
    ResourceDynamics,
    ResourceInput,
    compute_metrics,
    default_metric_declaration,
)
from alien_garden.experiments import ExperimentSpec, InterventionKind, InterventionSpec
from alien_garden.flow_lenia import FlowLeniaConfig
from alien_garden.observatory import (
    DEFAULT_DESCRIPTOR_DISTANCE_TOLERANCE,
    build_candidate_archive,
    describe_run,
)
from alien_garden.provenance import RunProvenance
from alien_garden.run_artifact import (
    create_run_artifact,
    read_run_artifact,
    write_run_artifact,
)


def _state(value: float, *, step: int = 0, row: int = 4, column: int = 5) -> WorldState:
    fields = np.zeros((1, 32, 32), dtype=np.float32)
    fields[0, row, column] = value
    return WorldState(step=step, fields=fields)


def _run_artifact(
    directory: Path,
    *,
    condition: str,
    seed: int,
    terminal_value: float = 0.5,
    terminal_row: int = 4,
    terminal_column: int = 5,
) -> Path:
    case_document = b"observatory-test-case\n"
    ecology = EcologySpec(
        condition=ResourceCondition.INERT,
        resource="energy",
        input_schedule=(ResourceInput(step=1, amount_per_cell=2.0 / 1024),),
        consumable=False,
        regeneration_rate=0.0,
        loss_rate=0.0,
        consumption_rate=0.0,
        capacity=1.0,
        coupling_activation_step=2,
        matter_growth_rate=0.0,
        matter_growth_cap=0.0,
    )
    spec = ExperimentSpec(
        case_id="observatory_test_case",
        case_sha256=hashlib.sha256(case_document).hexdigest(),
        condition=condition,
        seed=seed,
        steps=2,
        checkpoints=(0, 1, 2),
        ecology=ecology,
    )
    initial = _state(0.5)
    middle = _state(0.5, step=1)
    terminal_fields = np.zeros((1, 32, 32), dtype=np.float32)
    terminal_fields[0, terminal_row, terminal_column] = terminal_value
    terminal = WorldState(step=2, fields=terminal_fields)
    dynamics = ResourceDynamics(ecology, (32, 32))
    resource_states = [dynamics.initial_state()]
    equations = []
    tracker = ResourceTracker(spec.run_id)
    for matter in (initial, middle):
        resource, equation, _ = dynamics.advance(resource_states[-1], matter)
        resource_states.append(resource)
        equations.append(equation)
        if equation.input_total:
            tracker.apply(
                InterventionSpec(
                    step=equation.step,
                    kind=InterventionKind.RESOURCE_INPUT,
                    resource=ecology.resource,
                    amount=equation.input_total,
                )
            )
    declaration = default_metric_declaration()
    artifact = create_run_artifact(
        spec=spec,
        provenance=RunProvenance(
            run_id=spec.run_id,
            source_revision="observatory-test",
            source_dirty=False,
        ),
        case_document=case_document,
        config=FlowLeniaConfig(
            height=32,
            width=32,
            channels=1,
            time_step=0.2,
            kernel_radius=2,
            seed=spec.named_rng.seed_for("initialization"),
        ),
        states=(initial, middle, terminal),
        resource_states=tuple(resource_states),
        equations=tuple(equations),
        metric_declaration=declaration,
        metrics=compute_metrics(declaration, (initial, middle, terminal)),
        events=tracker.events,
        accounting=tracker.accounting,
    )
    destination = directory / "runs" / f"{spec.run_id}.agrun"
    write_run_artifact(destination, artifact)
    return destination


def _cohort_summary(directory: Path, artifacts: list[Path]) -> Path:
    loaded = [read_run_artifact(path) for path in artifacts]
    runs = [
        {
            "run_id": artifact.spec.run_id,
            "condition": artifact.spec.condition,
            "seed": artifact.spec.seed,
            "artifact": f"runs/{path.name}",
            "artifact_sha256": _sha256(path),
            "final_state_sha256": artifact.states[-1].state_sha256,
            "evidence_level": artifact.evidence.level.value,
            "pattern_persistence_ratio": artifact.metrics.mass_persistence_ratio,
            "pattern_persistence": artifact.metrics.pattern_persistence,
            "pattern_collapse": artifact.metrics.pattern_collapse,
        }
        for path, artifact in reversed(list(zip(artifacts, loaded, strict=True)))
    ]
    summary = {
        "schema_version": "alien-garden-matched-cohort-summary-v0.2",
        "cohort_id": hashlib.sha256(b"observatory-cohort").hexdigest(),
        "matched_seeds": sorted({artifact.spec.seed for artifact in loaded}),
        "conditions": sorted({artifact.spec.condition for artifact in loaded}),
        "metric_declaration_sha256": loaded[0].metric_declaration.sha256,
        "pre_coupling_matter_identity": True,
        "runs": runs,
    }
    path = directory / "summary.json"
    path.write_text(json.dumps(summary, sort_keys=True), encoding="utf-8")
    return path


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _archive(
    directory: Path,
    artifacts: list[Path],
    *,
    tolerance: float = DEFAULT_DESCRIPTOR_DISTANCE_TOLERANCE,
) -> dict[str, object]:
    summary = _cohort_summary(directory, artifacts)
    archive_path = directory / "candidate-archive.json"
    build_candidate_archive(
        [summary],
        archive_path,
        project_root=directory,
        descriptor_distance_tolerance=tolerance,
    )
    return json.loads(archive_path.read_text(encoding="utf-8"))


def test_descriptors_are_deterministic_and_include_recorded_summaries(tmp_path) -> None:
    artifact_path = _run_artifact(tmp_path, condition="control", seed=11)
    artifact = read_run_artifact(artifact_path)

    first = describe_run(artifact)
    second = describe_run(read_run_artifact(artifact_path))

    assert first == second
    assert first.initial_bounded_mass_fraction == pytest.approx(0.5 / 1024)
    assert first.terminal_bounded_mass_fraction == pytest.approx(0.5 / 1024)
    assert first.matter_persistence_fraction == 1.0
    assert first.initial_occupied_fraction == pytest.approx(1 / 1024)
    assert first.centroid_defined is True
    assert first.centroid_displacement == 0.0
    assert first.mean_temporal_change == 0.0
    assert first.events_by_kind == (("resource_input", 1),)
    assert first.resource_accounts == (("energy", 0.0, 2.0, 0.0, 0.0, 0.0, 2.0),)


def test_archive_uses_exact_terminal_hash_before_descriptor_distance(tmp_path) -> None:
    first = _run_artifact(tmp_path, condition="control", seed=11)
    second = _run_artifact(tmp_path, condition="same_terminal", seed=11)

    archive = _archive(tmp_path, [first, second])
    candidates = archive["candidates"]
    assert isinstance(candidates, list)
    duplicates = [candidate["duplicate"] for candidate in candidates]
    assert sum(duplicate is not None for duplicate in duplicates) == 1
    duplicate = next(value for value in duplicates if value is not None)
    assert duplicate["reason"] == "exact_terminal_scientific_state_sha256"


def test_archive_uses_versioned_descriptor_tolerance_after_exact_hash(tmp_path) -> None:
    first = _run_artifact(tmp_path, condition="control", seed=11)
    second = _run_artifact(
        tmp_path,
        condition="near_terminal",
        seed=11,
        terminal_value=0.5001,
    )

    archive = _archive(tmp_path, [first, second], tolerance=0.001)
    candidates = archive["candidates"]
    assert isinstance(candidates, list)
    duplicate = next(
        candidate["duplicate"]
        for candidate in candidates
        if candidate["duplicate"] is not None
    )
    assert duplicate["reason"] == "descriptor_distance"
    assert (
        duplicate["distance_schema_version"] == "alien-garden-observatory-distance-v0.1"
    )
    assert duplicate["distance"] <= duplicate["tolerance"]


def test_archive_keeps_distinct_terminal_patterns(tmp_path) -> None:
    first = _run_artifact(tmp_path, condition="control", seed=11)
    second = _run_artifact(
        tmp_path,
        condition="shifted_terminal",
        seed=11,
        terminal_row=27,
        terminal_column=27,
    )

    archive = _archive(tmp_path, [first, second])
    candidates = archive["candidates"]
    assert isinstance(candidates, list)
    assert all(candidate["duplicate"] is None for candidate in candidates)


def test_archive_is_stable_relative_and_replay_only(tmp_path) -> None:
    first = _run_artifact(tmp_path, condition="control", seed=11)
    second = _run_artifact(
        tmp_path, condition="shifted_terminal", seed=11, terminal_row=9
    )
    before = {path: _sha256(path) for path in (first, second)}

    archive = _archive(tmp_path, [first, second])
    candidates = archive["candidates"]
    assert isinstance(candidates, list)
    assert [candidate["run_id"] for candidate in candidates] == sorted(
        candidate["run_id"] for candidate in candidates
    )
    assert all(
        not Path(candidate["artifact_path"]).is_absolute() for candidate in candidates
    )
    assert all(
        candidate["replay"]["checkpoint_steps"] == [0, 1, 2]
        and len(candidate["replay"]["matter_state_sha256"]) == 3
        and len(candidate["replay"]["resource_state_sha256"]) == 3
        and len(candidate["replay"]["scientific_state_sha256"]) == 3
        for candidate in candidates
    )
    assert {path: _sha256(path) for path in (first, second)} == before


def test_archive_refuses_clobber_and_inconsistent_summary_input(tmp_path) -> None:
    artifact = _run_artifact(tmp_path, condition="control", seed=11)
    summary = _cohort_summary(tmp_path, [artifact])
    archive_path = tmp_path / "candidate-archive.json"
    build_candidate_archive([summary], archive_path, project_root=tmp_path)
    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        build_candidate_archive([summary], archive_path, project_root=tmp_path)

    tampered = json.loads(summary.read_text(encoding="utf-8"))
    tampered["runs"][0]["artifact_sha256"] = "0" * 64
    inconsistent = tmp_path / "inconsistent-summary.json"
    inconsistent.write_text(json.dumps(tampered), encoding="utf-8")
    with pytest.raises(ValueError, match="SHA-256"):
        build_candidate_archive(
            [inconsistent],
            tmp_path / "rejected-archive.json",
            project_root=tmp_path,
        )


def test_index_cohort_cli_builds_replay_archive(tmp_path, capsys) -> None:
    artifact = _run_artifact(tmp_path, condition="control", seed=11)
    summary = _cohort_summary(tmp_path, [artifact])
    archive_path = tmp_path / "cli-candidate-archive.json"

    assert (
        main(
            [
                "index-cohort",
                str(summary),
                "--output",
                str(archive_path),
                "--project-root",
                str(tmp_path),
            ]
        )
        == 0
    )
    payload = json.loads(capsys.readouterr().out)
    assert payload["candidates"] == 1
    assert (
        payload["schema_version"] == "alien-garden-observatory-candidate-archive-v0.1"
    )
