from __future__ import annotations

import hashlib
import json
from pathlib import Path

from alien_garden.heredity_qualification import canonical_sha256
from alien_garden.heredity_qualification_v2 import (
    RUN_GATE_IDS,
    assess_heredity_v2_run,
    derive_heredity_v2_cohort,
    compare_heredity_v2_qualification_repeats,
    run_heredity_v2_qualification,
)


PROJECT = Path(__file__).parents[1]
CONTROL_SHA256 = "c78b83b7bdc584a352bc36c9b34cbb7926ac9dba5ed51c4eb3427b23965796d3"


def _summary(**changes: object) -> dict[str, object]:
    values = {
        "split_event_count": 3,
        "split_child_count": 6,
        "mutation_record_count": 6,
        "all_split_copies_exact": True,
        "every_split_child_mutated_once": True,
        "every_split_child_persists_one_step": True,
        "accepted_merge_or_complex_edge_count": 0,
        "ambiguous_parent_decision_count": 0,
        "maximum_generation_depth": 3,
    }
    values.update(changes)
    return values


def _policy() -> dict[str, object]:
    return {
        "required_gate_count": len(RUN_GATE_IDS),
        "required_gate_ids": list(RUN_GATE_IDS),
        "minimum_split_depth": 3,
    }


def test_run_gates_accept_only_complete_clean_depth_three_evidence() -> None:
    gates = assess_heredity_v2_run(_summary(), _policy())
    assert [item["gate_id"] for item in gates] == list(RUN_GATE_IDS)
    assert all(item["passed"] for item in gates)


def test_run_gates_retain_tangled_and_incomplete_failures() -> None:
    gates = assess_heredity_v2_run(
        _summary(
            mutation_record_count=5,
            every_split_child_persists_one_step=False,
            accepted_merge_or_complex_edge_count=1,
            ambiguous_parent_decision_count=1,
            maximum_generation_depth=48,
        ),
        _policy(),
    )
    results = {item["gate_id"]: item["passed"] for item in gates}
    assert results["every_split_child_receives_one_bounded_local_mutation"] is False
    assert results["every_split_child_persists_independently"] is False
    assert results["identity_graph_has_no_merge_or_complex_edges"] is False
    assert results["no_ambiguous_parent_decisions"] is False
    assert results["minimum_multigeneration_depth_reached"] is True
    assert not all(results.values())


def test_future_beacon_derivation_is_deterministic_and_excludes_known_inputs() -> None:
    signature = "01" * 96
    randomness = hashlib.sha256(bytes.fromhex(signature)).hexdigest()
    relays = ["https://one", "https://two", "https://three"]
    freeze = {
        "schema_version": "alien-garden-heredity-qualification-freeze-v0.2",
        "lane": "qualification_hidden_v0.2",
        "control_level": "test",
        "control_boundary": "test",
        "no_retuning_after_beacon": True,
        "claim_scope": "test",
        "frozen_files": {},
        "inputs": {},
        "false_claim_controls_sha256": "a" * 64,
        "gate_policy": _policy(),
        "reporting_policy": {"allow_candidate_replacement": False},
        "cohort": {
            "configuration_count": 2,
            "minimum_seed": 100,
            "maximum_seed": 999,
            "excluded_seeds": [101],
            "parameter_values": {
                "initial_state.amplitude": [0.22, 0.38],
                "rule.concentration_threshold": [1.0, 1.3],
                "rule.temperature": [0.48, 0.72],
            },
            "excluded_development_parameter_vectors": [
                {
                    "initial_state.amplitude": 0.22,
                    "rule.concentration_threshold": 1.0,
                    "rule.temperature": 0.48,
                }
            ],
        },
        "beacon": {
            "chain_hash": "c" * 64,
            "target_round": 12,
            "expected_publish_time_utc": "2026-07-20T00:00:00Z",
            "relays": relays,
            "verification_scope": "test",
        },
    }
    beacon = {
        "schema_version": "drand-beacon-record-v0.1",
        "chain_hash": "c" * 64,
        "round": 12,
        "randomness": randomness,
        "signature": signature,
        "relay_responses": [
            {
                "relay": relay,
                "round": 12,
                "randomness": randomness,
                "signature": signature,
            }
            for relay in relays
        ],
        "retrieved_at_utc": "2026-07-20T00:00:01Z",
        "verification_scope": "test",
    }
    beacon["beacon_record_sha256"] = canonical_sha256(beacon)

    first = derive_heredity_v2_cohort(freeze, beacon)
    second = derive_heredity_v2_cohort(freeze, beacon)

    assert first == second
    assert first["configuration_count"] == 2
    assert len({item["initial_seed"] for item in first["configurations"]}) == 2
    assert all(item["initial_seed"] != 101 for item in first["configurations"])
    excluded = (0.22, 1.0, 0.48)
    assert all(
        (
            item["case_parameters"]["initial_state.amplitude"],
            item["case_parameters"]["rule.concentration_threshold"],
            item["case_parameters"]["rule.temperature"],
        )
        != excluded
        for item in first["configurations"]
    )


def test_short_qualification_retains_a_negative_result_and_repeats_exactly(
    tmp_path: Path,
) -> None:
    signature = "02" * 96
    randomness = hashlib.sha256(bytes.fromhex(signature)).hexdigest()
    relays = ["https://one", "https://two", "https://three"]
    freeze = {
        "schema_version": "alien-garden-heredity-qualification-freeze-v0.2",
        "lane": "qualification_hidden_v0.2",
        "control_level": "test",
        "control_boundary": "test",
        "no_retuning_after_beacon": True,
        "claim_scope": "test only",
        "frozen_files": {},
        "inputs": {
            "base_case": "configs/reference_world.json",
            "natural_run_spec": "tests/fixtures/natural_functional_run_v0.2_short.json",
            "functional_spec": "configs/natural_functional_heritage_v0.1.json",
            "parameter_spec": "configs/heritable_parameters_v0.1.json",
            "identity_spec": "configs/identity_tracking_v0.2.json",
            "lineage_spec": "configs/lineage_observation_v0.1.json",
            "controlled_functional_spec": "configs/functional_heritage_v0.1.json",
            "controlled_identity_spec": "configs/controlled_pedigree_identity_v0.1.json",
            "controlled_lineage_spec": "configs/controlled_pedigree_lineage_v0.1.json",
        },
        "false_claim_controls_sha256": CONTROL_SHA256,
        "gate_policy": _policy(),
        "reporting_policy": {"allow_candidate_replacement": False},
        "cohort": {
            "configuration_count": 1,
            "minimum_seed": 100,
            "maximum_seed": 999,
            "excluded_seeds": [],
            "parameter_values": {
                "initial_state.amplitude": [0.38],
                "rule.concentration_threshold": [1.0],
                "rule.temperature": [0.48],
            },
            "excluded_development_parameter_vectors": [],
        },
        "beacon": {
            "chain_hash": "d" * 64,
            "target_round": 22,
            "expected_publish_time_utc": "2099-01-01T00:00:00Z",
            "relays": relays,
            "verification_scope": "test",
        },
    }
    beacon = {
        "schema_version": "drand-beacon-record-v0.1",
        "chain_hash": "d" * 64,
        "round": 22,
        "randomness": randomness,
        "signature": signature,
        "relay_responses": [
            {
                "relay": relay,
                "round": 22,
                "randomness": randomness,
                "signature": signature,
            }
            for relay in relays
        ],
        "retrieved_at_utc": "2099-01-01T00:00:01Z",
        "verification_scope": "test",
    }
    beacon["beacon_record_sha256"] = canonical_sha256(beacon)
    cohort = derive_heredity_v2_cohort(freeze, beacon)
    freeze_path = tmp_path / "freeze.json"
    beacon_path = tmp_path / "beacon.json"
    cohort_path = tmp_path / "cohort.json"
    for path, values in (
        (freeze_path, freeze),
        (beacon_path, beacon),
        (cohort_path, cohort),
    ):
        path.write_text(json.dumps(values) + "\n", encoding="utf-8")

    first = tmp_path / "first"
    second = tmp_path / "second"
    first_summary = run_heredity_v2_qualification(
        freeze_path=freeze_path,
        beacon_path=beacon_path,
        cohort_path=cohort_path,
        output=first,
        repository=PROJECT.parent,
    )
    second_summary = run_heredity_v2_qualification(
        freeze_path=freeze_path,
        beacon_path=beacon_path,
        cohort_path=cohort_path,
        output=second,
        repository=PROJECT.parent,
    )

    assert first_summary["qualification_passed"] is False
    assert first_summary["runs"][0]["status"] == "completed"
    assert first_summary["runs"][0]["all_run_gates_passed"] is False
    assert (
        first_summary["scientific_payload_sha256"]
        == second_summary["scientific_payload_sha256"]
    )
    comparison = compare_heredity_v2_qualification_repeats(first, second)
    assert comparison["scientific_payloads_match"] is True
    assert comparison["artifact_hashes_match"] is True
