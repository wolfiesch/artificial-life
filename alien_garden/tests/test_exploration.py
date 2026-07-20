from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

import alien_garden.exploration as exploration
from alien_garden.experiment_runner import execute_experiment
from alien_garden.exploration import (
    Archive,
    BranchRequest,
    CandidateGenotype,
    CheckpointRecord,
    DESCRIPTOR_COMPONENTS,
    DESCRIPTOR_SCHEMA,
    ExpeditionSpec,
    NumericRange,
    RemixRequest,
    SteeringWeights,
    branch_genotype,
    benchmark_expedition,
    candidate_identity,
    descriptor_from_artifact,
    generate_candidate_case,
    load_expedition_spec,
    random_genotype,
    remix_genotype,
    run_branch_expedition,
    run_expedition,
    run_remix_expedition,
)
from alien_garden.run_artifact import read_run_artifact, write_run_artifact

ROOT = Path(__file__).parents[1]
REFERENCE = ROOT / "configs" / "reference_world.json"


def _reference_fixture(tmp_path: Path) -> Path:
    values = json.loads(REFERENCE.read_text(encoding="utf-8"))
    values["run"] = {
        "steps": 1,
        "checkpoints": [0, 1],
        "expected_sha256": {"0": "0" * 64, "1": "1" * 64},
    }
    path = tmp_path / "reference.json"
    path.write_bytes(_canonical(values))
    return path


def _spec(reference: Path, *, budget: int = 5, capacity: int = 3) -> ExpeditionSpec:
    return ExpeditionSpec(
        name="test_expedition",
        reference_case_id="two_channel_teardrop_v0.1",
        reference_case_sha256=_hash(reference.read_bytes()),
        seed=11,
        budget=budget,
        archive_capacity=capacity,
        parameter_ranges={
            "initial_state.amplitude": NumericRange(0.25, 0.55),
            "rule.temperature": NumericRange(0.45, 0.85),
        },
        steering=SteeringWeights(
            novelty=3.0, diversity=2.0, stability=1.0, surprise=0.0, visual_interest=0.0
        ),
    )


def _hash(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _canonical(values: object) -> bytes:
    return (json.dumps(values, sort_keys=True, separators=(",", ":")) + "\n").encode(
        "utf-8"
    )


def _mean_parameter_distance(archive: Archive) -> float:
    records = archive.records
    if len(records) < 2:
        return 0.0
    distances = []
    for left_index, left in enumerate(records):
        for right in records[left_index + 1 :]:
            distances.append(
                sum(
                    abs(left.parameters[name] - right.parameters[name])
                    for name in left.parameters
                )
            )
    return sum(distances) / len(distances)


def test_default_config_is_strictly_canonical() -> None:
    spec = load_expedition_spec(ROOT / "configs" / "default_expedition.json")
    assert spec.document == (ROOT / "configs" / "default_expedition.json").read_bytes()


def test_candidate_identity_and_generated_case_are_deterministic(
    tmp_path: Path,
) -> None:
    reference = _reference_fixture(tmp_path)
    spec = _spec(reference)
    genotype = CandidateGenotype(
        {"rule.temperature": 0.7, "initial_state.amplitude": 0.4}, 88
    )
    candidate_id, case = generate_candidate_case(reference.read_bytes(), spec, genotype)
    repeated_id, repeated_case = generate_candidate_case(
        reference.read_bytes(), spec, genotype
    )
    assert candidate_id == repeated_id == candidate_identity(spec, genotype)
    assert case == repeated_case
    generated = json.loads(case)
    assert generated["generated"]["candidate_id"] == candidate_id
    assert (
        generated["generated"]["schema_version"]
        == "alien-garden-generated-flow-lenia-case-v0.1"
    )
    assert generated["initial_state"]["seed"] == 88


def test_sequence_resume_and_archive_are_equivalent(tmp_path: Path) -> None:
    reference = _reference_fixture(tmp_path)
    spec = _spec(reference, budget=5, capacity=3)
    interrupted = tmp_path / "interrupted"
    uninterrupted = tmp_path / "uninterrupted"
    partial = run_expedition(interrupted, spec, reference, max_candidates=2)
    resumed = run_expedition(interrupted, spec, reference)
    complete = run_expedition(uninterrupted, spec, reference)
    assert partial.evaluated_count == 2
    assert resumed.to_dict() == complete.to_dict()
    assert (interrupted / "checkpoint.json").read_bytes() == _canonical(
        CheckpointRecord(
            spec.expedition_id,
            spec.budget,
            tuple(record.candidate_id for record in resumed.records),
        ).to_dict()
    )


def test_mismatched_checkpoint_is_rejected(tmp_path: Path) -> None:
    reference = _reference_fixture(tmp_path)
    spec = _spec(reference)
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    (workspace / "expedition.json").write_bytes(spec.document)
    (workspace / "checkpoint.json").write_bytes(
        _canonical(CheckpointRecord("f" * 64, 0, ()).to_dict())
    )
    with pytest.raises(ValueError, match="checkpoint or archive does not match"):
        run_expedition(workspace, spec, reference)


def test_failure_after_completed_candidate_resumes_without_repeating_it(
    tmp_path: Path,
) -> None:
    reference = _reference_fixture(tmp_path)
    spec = _spec(reference, budget=4, capacity=4)
    workspace = tmp_path / "faulted"
    calls = 0

    def flaky_evaluator(experiment, case_path, run_path):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise RuntimeError("injected evaluator failure")
        return write_run_artifact(
            run_path,
            execute_experiment(
                experiment,
                case_path,
                project_root=ROOT,
                backend="numpy_optimized",
            ),
        )

    with pytest.raises(RuntimeError, match="injected evaluator failure"):
        run_expedition(workspace, spec, reference, evaluator=flaky_evaluator)
    checkpoint = CheckpointRecord.from_document(
        (workspace / "checkpoint.json").read_bytes()
    )
    assert checkpoint.completed == 1

    resumed = run_expedition(workspace, spec, reference)
    clean = run_expedition(tmp_path / "clean", spec, reference)
    assert resumed.to_dict() == clean.to_dict()


def test_archive_ahead_of_checkpoint_recovers_after_interrupted_commit(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    reference = _reference_fixture(tmp_path)
    spec = _spec(reference, budget=3, capacity=3)
    workspace = tmp_path / "interrupted-commit"
    original_atomic_write = exploration._atomic_write

    def interrupt_checkpoint(path: Path, payload: bytes) -> None:
        if path.name == "checkpoint.json" and (workspace / "archive.json").exists():
            raise RuntimeError("injected state commit interruption")
        original_atomic_write(path, payload)

    monkeypatch.setattr(exploration, "_atomic_write", interrupt_checkpoint)
    with pytest.raises(RuntimeError, match="state commit interruption"):
        run_expedition(workspace, spec, reference)

    monkeypatch.setattr(exploration, "_atomic_write", original_atomic_write)
    resumed = run_expedition(workspace, spec, reference)
    clean = run_expedition(tmp_path / "clean-commit", spec, reference)
    assert resumed.to_dict() == clean.to_dict()


def test_external_candidate_ids_are_lowercase_sha256() -> None:
    with pytest.raises(ValueError, match="lowercase SHA-256"):
        BranchRequest("../outside")
    with pytest.raises(ValueError, match="lowercase SHA-256"):
        RemixRequest(("a" * 64, "../outside"))
    assert NumericRange(1, 2, integral=True).to_dict() == {
        "minimum": 1.0,
        "maximum": 2.0,
        "integral": True,
    }


def test_bounded_archive_has_deterministic_retention_and_objective_summary(
    tmp_path: Path,
) -> None:
    reference = _reference_fixture(tmp_path)
    spec = _spec(reference, budget=6, capacity=2)
    left = run_expedition(tmp_path / "left", spec, reference)
    right = run_expedition(tmp_path / "right", spec, reference)
    assert left.to_dict() == right.to_dict()
    assert left.evaluated_count == 6
    assert len(left.records) == left.capacity == 2
    document = left.to_dict()
    assert document["retained_count"] == 2
    assert set(document["score_ranges"]) == {
        "novelty",
        "diversity",
        "stability",
        "surprise",
        "visual_interest",
        "composite",
    }
    assert document["clusters"]


def test_descriptor_is_named_versioned_and_normalized(tmp_path: Path) -> None:
    reference = _reference_fixture(tmp_path)
    workspace = tmp_path / "descriptor"
    archive = run_expedition(
        workspace,
        _spec(reference, budget=1, capacity=1),
        reference,
    )
    record = archive.records[0]
    artifact = read_run_artifact(workspace / record.run_path)

    descriptor = descriptor_from_artifact(artifact)

    assert (
        tuple(descriptor.components)
        == DESCRIPTOR_COMPONENTS
        == (
            "pattern_stability",
            "occupied_fraction",
            "spatial_compactness",
            "temporal_activity",
            "center_displacement",
            "density_contrast",
            "channel_balance",
        )
    )
    assert all(0.0 <= value <= 1.0 for value in descriptor.components.values())
    assert descriptor.to_dict()["schema_version"] == DESCRIPTOR_SCHEMA
    assert descriptor.vector == tuple(
        descriptor.components[name] for name in DESCRIPTOR_COMPONENTS
    )


def test_branch_and_remix_requests_are_reproducible(tmp_path: Path) -> None:
    reference = _reference_fixture(tmp_path)
    spec = _spec(reference, budget=4, capacity=4)
    archive = run_expedition(tmp_path / "workspace", spec, reference)
    first, second = archive.records[:2]
    branch = BranchRequest(first.candidate_id, {"rule.temperature": 0.6})
    remix = RemixRequest((first.candidate_id, second.candidate_id))
    assert branch_genotype(spec, archive, branch) == branch_genotype(
        spec, archive, branch
    )
    assert remix_genotype(spec, archive, remix) == remix_genotype(spec, archive, remix)
    assert candidate_identity(
        spec, branch_genotype(spec, archive, branch)
    ) == candidate_identity(spec, branch_genotype(spec, archive, branch))


def test_steered_expeditions_preserve_parent_provenance(tmp_path: Path) -> None:
    reference = _reference_fixture(tmp_path)
    spec = _spec(reference, budget=4, capacity=4)
    source = run_expedition(tmp_path / "source", spec, reference)
    first, second = source.records[:2]

    branch_request = BranchRequest(first.candidate_id, {"rule.temperature": 0.6})
    branch = run_branch_expedition(
        tmp_path / "branch",
        spec,
        reference,
        source,
        branch_request,
    )
    assert branch.evaluated_count == 1
    assert branch.records[0].parent_ids == (first.candidate_id,)
    assert branch.records[0].provenance["origin"] == "branch"
    assert (
        run_branch_expedition(
            tmp_path / "branch",
            spec,
            reference,
            source,
            branch_request,
        ).to_dict()
        == branch.to_dict()
    )

    remix_request = RemixRequest((first.candidate_id, second.candidate_id))
    remix = run_remix_expedition(
        tmp_path / "remix",
        spec,
        reference,
        source,
        remix_request,
    )
    assert remix.evaluated_count == 1
    assert remix.records[0].parent_ids == remix_request.candidate_ids
    assert remix.records[0].provenance["origin"] == "remix"


def test_guided_sequence_is_at_least_as_diverse_as_paired_random_fixture(
    tmp_path: Path,
) -> None:
    reference = _reference_fixture(tmp_path)
    spec = _spec(reference, budget=8, capacity=8)
    benchmark = benchmark_expedition(
        tmp_path / "guided", tmp_path / "random", spec, reference
    )
    guided, random = benchmark.guided, benchmark.random
    assert guided.strategy == "archive_guided"
    assert random.strategy == "random"
    assert guided.evaluated_count == random.evaluated_count == spec.budget
    assert benchmark.to_dict()["evaluated_count"] == spec.budget
    # The paired fixture fixes the seed/ranges and exercises archive-guided parent
    # mutation against independently seeded equal-budget random draws.
    assert _mean_parameter_distance(guided) >= _mean_parameter_distance(random)


def test_random_genotype_sequence_is_deterministic(tmp_path: Path) -> None:
    spec = _spec(_reference_fixture(tmp_path))
    assert [random_genotype(spec, index) for index in range(4)] == [
        random_genotype(spec, index) for index in range(4)
    ]
