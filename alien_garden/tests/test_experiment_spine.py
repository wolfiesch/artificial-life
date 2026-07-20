from __future__ import annotations

import hashlib
import zipfile
from pathlib import Path

import numpy as np
import pytest

from alien_garden import (
    EvidenceLevel,
    ExperimentSpec,
    InterventionKind,
    InterventionSpec,
    NamedRngStreams,
    execute_experiment,
    promote_run_artifact,
    read_run_artifact,
    run_matched_cohort,
    write_run_artifact,
)
from alien_garden.provenance import RunProvenance
from alien_garden.viewer import build_static_viewer

PROJECT = Path(__file__).parents[1]
CASE_PATH = PROJECT / "configs/reference_world.json"
COHORT_PATH = PROJECT / "configs/smoke_resource_cohort.json"


def _spec(
    condition: str,
    interventions: tuple[InterventionSpec, ...] = (),
    *,
    seed: int = 101,
) -> ExperimentSpec:
    case_document = CASE_PATH.read_bytes()
    return ExperimentSpec(
        case_id="two_channel_teardrop_v0.1",
        case_sha256=hashlib.sha256(case_document).hexdigest(),
        condition=condition,
        seed=seed,
        steps=4,
        checkpoints=(0, 2, 4),
        interventions=interventions,
    )


def _provenance(spec: ExperimentSpec) -> RunProvenance:
    return RunProvenance(
        run_id=spec.run_id,
        source_revision="test-revision",
        source_dirty=False,
    )


def test_specification_identity_and_named_rng_streams_are_deterministic() -> None:
    first = _spec("control")
    second = _spec("control")
    changed = _spec("control", seed=102)

    assert first.canonical_document == second.canonical_document
    assert first.run_id == second.run_id
    assert first.run_id != changed.run_id
    assert ExperimentSpec.from_document(first.canonical_document) == first

    streams = NamedRngStreams(101)
    assert streams.seed_for("initialization") == NamedRngStreams(101).seed_for(
        "initialization"
    )
    assert streams.seed_for("initialization") != streams.seed_for("interventions")
    assert (
        streams.generator("initialization").random()
        == NamedRngStreams(101).generator("initialization").random()
    )


def test_noop_intervention_is_scientifically_invariant() -> None:
    baseline_spec = _spec("baseline")
    noop_spec = _spec(
        "noop-control",
        (
            InterventionSpec(
                step=2,
                kind=InterventionKind.NOOP,
                resource="energy",
                amount=0.0,
            ),
        ),
    )

    baseline = execute_experiment(
        baseline_spec, CASE_PATH, provenance=_provenance(baseline_spec)
    )
    noop = execute_experiment(noop_spec, CASE_PATH, provenance=_provenance(noop_spec))

    assert [state.state_sha256 for state in noop.states] == [
        state.state_sha256 for state in baseline.states
    ]
    assert len(noop.events) == 1
    assert noop.accounting.accounts["energy"].final == 0.0


def test_experiment_executor_records_selected_parity_backend() -> None:
    spec = _spec("backend-parity")
    reference = execute_experiment(
        spec,
        CASE_PATH,
        project_root=PROJECT,
        backend="numpy_reference",
    )
    optimized = execute_experiment(
        spec,
        CASE_PATH,
        project_root=PROJECT,
        backend="numpy_optimized",
    )

    assert reference.provenance.backend == "numpy_reference"
    assert optimized.provenance.backend == "numpy_optimized"
    for expected, actual in zip(reference.states, optimized.states, strict=True):
        np.testing.assert_allclose(
            actual.fields,
            expected.fields,
            rtol=2e-5,
            atol=2e-6,
        )


def test_resource_events_reconcile_and_run_artifact_is_strict(tmp_path) -> None:
    interventions = (
        InterventionSpec(1, InterventionKind.RESOURCE_INPUT, "energy", 5.0),
        InterventionSpec(2, InterventionKind.RESOURCE_CONSUME, "energy", 1.0),
        InterventionSpec(3, InterventionKind.RESOURCE_LOSS, "energy", 0.5),
    )
    spec = _spec("resource-treatment", interventions)
    run = execute_experiment(spec, CASE_PATH, provenance=_provenance(spec))
    path = tmp_path / "treatment.agrun"
    write_run_artifact(path, run)
    loaded = read_run_artifact(path)

    account = loaded.accounting.accounts["energy"]
    assert (account.inputs, account.consumed, account.lost, account.final) == (
        5.0,
        1.0,
        0.5,
        3.5,
    )
    assert [event.step for event in loaded.events] == [1, 2, 3]
    assert [state.state_sha256 for state in loaded.states] == [
        state.state_sha256 for state in run.states
    ]

    invalid = tmp_path / "unexpected-member.agrun"
    with zipfile.ZipFile(path, "r") as source, zipfile.ZipFile(invalid, "w") as target:
        for name in source.namelist():
            target.writestr(name, source.read(name))
        target.writestr("undeclared.txt", b"not allowed")
    with pytest.raises(ValueError, match="unexpected or missing members"):
        read_run_artifact(invalid)


def test_evidence_promotion_is_manual_incremental_and_immutable(tmp_path) -> None:
    spec = _spec("control")
    run = execute_experiment(spec, CASE_PATH, provenance=_provenance(spec))
    source = tmp_path / "recorded.agrun"
    promoted_path = tmp_path / "visual-candidate.agrun"
    write_run_artifact(source, run)

    promote_run_artifact(
        source,
        promoted_path,
        target=EvidenceLevel.VISUAL_CANDIDATE,
        evidence_refs=("inspection:frame-set",),
    )

    assert read_run_artifact(source).evidence.level is EvidenceLevel.RECORDED
    assert (
        read_run_artifact(promoted_path).evidence.level
        is EvidenceLevel.VISUAL_CANDIDATE
    )
    with pytest.raises(ValueError, match="exactly one level"):
        run.evidence.promote(
            EvidenceLevel.FUNCTION_MEASURED,
            evidence_refs=("metric:unsupported-skip",),
        )


def test_matched_cohort_resumes_and_artifact_drives_viewer(tmp_path) -> None:
    output = tmp_path / "cohort"
    first = run_matched_cohort(COHORT_PATH, output, project_root=PROJECT)
    second = run_matched_cohort(COHORT_PATH, output, project_root=PROJECT)

    assert (first.created, first.resumed) == (8, 0)
    assert (second.created, second.resumed) == (0, 8)
    assert first.cohort_id == second.cohort_id
    runs = [read_run_artifact(path) for path in first.run_paths]
    for seed in (101, 202):
        seed_runs = [run for run in runs if run.spec.seed == seed]
        assert len(seed_runs) == 4
        for checkpoint_index in range(3):
            assert (
                len({run.states[checkpoint_index].state_sha256 for run in seed_runs})
                == 1
            )

    treatment = next(
        run for run in runs if run.spec.condition == "dynamic_consumable_resource"
    )
    treatment_path = next(
        path for path in first.run_paths if path.stem == treatment.spec.run_id
    )
    viewer = build_static_viewer(treatment_path, tmp_path / "viewer", pixel_scale=1)
    assert (viewer / "data/run.json").is_file()
    assert len(tuple((viewer / "data/frames").glob("*.png"))) == 15
