from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np

from alien_garden import (
    ExperimentSpec,
    execute_experiment,
    load_expedition_spec,
    load_reference_case,
    parse_reference_case,
    read_run_artifact,
    write_run_artifact,
)
from alien_garden.exploration import generate_candidate_case, random_genotype
from alien_garden.flow_lenia import OptimizedNumpyFlowLenia, ReferenceFlowLenia
from alien_garden.provenance import RunProvenance


PROJECT = Path(__file__).parents[1]
GIANT_CASE_PATH = PROJECT / "configs" / "giant_modular_world_v0.1.json"
GIANT_EXPEDITION_PATH = PROJECT / "configs" / "giant_modular_expedition_v0.1.json"
LEGACY_CASE_PATH = PROJECT / "configs" / "reference_world.json"
GIANT_CASE_SHA256 = "3bd5438d3e23b84ae40e1c0b9974fbbdf60ee68bcde238a22635d16b3a7b9564"
LEGACY_CASE_SHA256 = "5d547796bfaa3e7d2a668359ac88169177e74658252cb5758344fc6c77916d39"


def _sha256(document: bytes) -> str:
    return hashlib.sha256(document).hexdigest()


def _channel_mass_float64(fields: np.ndarray) -> np.ndarray:
    return fields.astype(np.float64, copy=False).sum(axis=(1, 2))


def test_giant_world_is_additive_multichannel_capacity() -> None:
    case_document = GIANT_CASE_PATH.read_bytes()
    legacy_document = LEGACY_CASE_PATH.read_bytes()
    case = load_reference_case(GIANT_CASE_PATH)
    legacy = load_reference_case(LEGACY_CASE_PATH)
    expedition = load_expedition_spec(GIANT_EXPEDITION_PATH)

    assert _sha256(case_document) == GIANT_CASE_SHA256
    assert _sha256(legacy_document) == LEGACY_CASE_SHA256
    assert (case.config.height, case.config.width, case.config.channels) == (
        256,
        256,
        3,
    )
    assert (legacy.config.height, legacy.config.width, legacy.config.channels) == (
        128,
        128,
        2,
    )

    effective_radii = {
        case.config.kernel_radius * kernel.radius_scale for kernel in case.rule.kernels
    }
    assert effective_radii == {8.0, 16.0, 24.0, 32.0}
    assert {kernel.source_channel for kernel in case.rule.kernels} == {0, 1, 2}
    assert {kernel.target_channel for kernel in case.rule.kernels} == {0, 1, 2}

    assert expedition.reference_case_id == case.identifier
    assert expedition.reference_case_sha256 == GIANT_CASE_SHA256
    assert expedition.document == GIANT_EXPEDITION_PATH.read_bytes()
    assert {
        "initial_state.amplitude",
        "rule.concentration_power",
        "rule.concentration_threshold",
        "rule.temperature",
        "rule.kernels.0.radius_scale",
        "rule.kernels.0.growth_center",
        "rule.kernels.0.growth_width",
        "rule.kernels.1.radius_scale",
        "rule.kernels.1.growth_center",
        "rule.kernels.3.radius_scale",
        "rule.kernels.3.growth_width",
        "rule.kernels.4.growth_weight",
    } == set(expedition.parameter_ranges)

    _, generated_document = generate_candidate_case(
        case_document,
        expedition,
        random_genotype(expedition, 0),
    )
    generated = json.loads(generated_document)
    assert parse_reference_case(generated_document).config.channels == 3
    assert generated["generated"]["reference_case_sha256"] == GIANT_CASE_SHA256


def test_giant_world_declared_hashes_and_backend_parity_are_deterministic() -> None:
    case = load_reference_case(GIANT_CASE_PATH)
    initial = case.seeded_state()
    reference = ReferenceFlowLenia(case.config, case.rule)
    optimized = OptimizedNumpyFlowLenia(case.config, case.rule)
    affinity = reference.affinity(initial.fields)
    flow = reference.flow(initial.fields, affinity)

    assert initial.fields.shape == (3, 256, 256)
    assert affinity.shape == (3, 256, 256)
    assert flow.shape == (3, 2, 256, 256)

    initial_mass = _channel_mass_float64(initial.fields)
    reference_states = reference.run(initial, case.steps)
    for checkpoint in case.checkpoints:
        state = reference_states[checkpoint]
        assert state.state_sha256 == case.expected_sha256[checkpoint]
        np.testing.assert_allclose(
            _channel_mass_float64(state.fields),
            initial_mass,
            rtol=0.0,
            atol=1e-5,
        )

    optimized_states = optimized.run(initial, 8)
    for expected, actual in zip(reference_states[:9], optimized_states, strict=True):
        assert actual.state_sha256 == expected.state_sha256
        np.testing.assert_array_equal(actual.fields, expected.fields)


def test_giant_world_round_trips_through_run_artifact(tmp_path: Path) -> None:
    case_document = GIANT_CASE_PATH.read_bytes()
    case = load_reference_case(GIANT_CASE_PATH)
    spec = ExperimentSpec(
        case_id=case.identifier,
        case_sha256=_sha256(case_document),
        condition="giant-modular-three-channel-smoke",
        seed=case.config.seed,
        steps=2,
        checkpoints=(0, 2),
    )
    provenance = RunProvenance(
        run_id=spec.run_id,
        source_revision="test-revision",
        source_dirty=False,
        backend="numpy_optimized",
    )
    artifact = execute_experiment(
        spec,
        GIANT_CASE_PATH,
        project_root=PROJECT,
        provenance=provenance,
        backend="numpy_optimized",
    )
    path = tmp_path / "giant-modular.agrun"
    write_run_artifact(path, artifact)
    loaded = read_run_artifact(path)

    assert loaded.manifest["world"]["channels"] == 3
    assert (loaded.config.height, loaded.config.width) == (256, 256)
    assert [state.fields.shape for state in loaded.states] == [
        (3, 256, 256),
        (3, 256, 256),
    ]
    assert all(state.fields.nbytes == 3 * 256 * 256 * 4 for state in loaded.states)
