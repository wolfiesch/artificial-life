from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from amst.cross_system_qualification import (
    derive_cross_system_cohort,
    generate_evogrid_exchange,
    qualification_beacon_checks,
    runtime_freeze_checks,
)
from amst.hashing import canonical_json_sha256


def _freeze() -> dict:
    return {
        "schema_version": "cross-system-causal-qualification-freeze-v0.1",
        "lane": "qualification_hidden",
        "control_level": "test",
        "control_boundary": "test",
        "no_retuning_after_beacon": True,
        "claim_scope": "test",
        "frozen_files": {},
        "metric_policy": {},
        "attack_policy": {},
        "gate_policy": {},
        "reporting_policy": {},
        "cohort": {
            "maximum_seed": 2_000_000_000,
            "excluded_seeds": [101, 202, 303],
            "evogrid": {
                "configuration_count": 2,
                "seeds_per_configuration": 2,
                "initial_radius": 2,
                "parameter_values": {
                    "shift_step": [39, 47],
                    "pre_shift_target": [2, 4],
                    "target_delta": [7, 11],
                    "reward_sigma": [1.25, 1.55],
                    "selection_power": [3.625, 4.375],
                    "step_mutation_rate_multiplier": [0.9, 1.1],
                },
            },
            "alien_garden": {
                "configuration_count": 2,
                "seeds_per_configuration": 2,
                "steps": 32,
                "checkpoints": [0, 1, 2, 3, 4, 5, 6, 8, 12, 16, 24, 32],
                "fixed_parameters": {
                    "resource": "nutrient",
                    "input_step": 1,
                    "capacity": 0.05,
                },
                "parameter_values": {
                    "input_amount_per_cell": [0.008, 0.012],
                    "consumption_rate": [0.008, 0.012],
                    "regeneration_rate": [0.08, 0.12],
                    "loss_rate": [0.015, 0.025],
                    "matter_growth_rate": [0.015, 0.025],
                    "matter_growth_cap": [0.0008, 0.0012],
                    "coupling_activation_step": [4, 5, 6],
                },
                "excluded_development_parameter_vectors": [
                    {
                        "input_amount_per_cell": 0.01,
                        "consumption_rate": 0.01,
                        "regeneration_rate": 0.1,
                        "loss_rate": 0.02,
                        "matter_growth_rate": 0.02,
                        "matter_growth_cap": 0.001,
                        "coupling_activation_step": 3,
                    }
                ],
            },
        },
        "beacon": {},
    }


def _beacon(byte: int = 7) -> dict:
    signature = bytes([byte]) * 48
    return {
        "chain_hash": "test-chain",
        "round": 123,
        "randomness": hashlib.sha256(signature).hexdigest(),
    }


def test_cross_system_cohort_is_reproducible_unique_and_disjoint() -> None:
    first = derive_cross_system_cohort(_freeze(), _beacon())
    second = derive_cross_system_cohort(_freeze(), _beacon())
    assert first == second
    assert first["lane"] == "qualification_hidden"
    assert not first["performance_based_filtering"]
    assert len(first["evogrid"]["configurations"]) == 2
    assert len(first["alien_garden"]["configurations"]) == 2
    seeds = [
        seed
        for system in ("evogrid", "alien_garden")
        for item in first[system]["configurations"]
        for seed in item["seeds"]
    ]
    assert len(seeds) == len(set(seeds)) == 8
    assert not (set(seeds) & {101, 202, 303})
    assert all(
        item["ecology_parameters"]["input_amount_per_cell"] != 0.01
        for item in first["alien_garden"]["configurations"]
    )


def test_different_beacon_changes_both_system_cohorts() -> None:
    first = derive_cross_system_cohort(_freeze(), _beacon(7))
    second = derive_cross_system_cohort(_freeze(), _beacon(8))
    assert first["cohort_manifest_sha256"] != second["cohort_manifest_sha256"]
    assert first["evogrid"] != second["evogrid"]
    assert first["alien_garden"] != second["alien_garden"]


def test_qualification_beacon_binds_record_hash_and_relay_identities() -> None:
    freeze = _freeze()
    freeze["beacon"] = {
        "chain_hash": "test-chain",
        "target_round": 123,
        "relays": ["one", "two", "three"],
    }
    signature = bytes([9]) * 48
    response = {
        "round": 123,
        "randomness": hashlib.sha256(signature).hexdigest(),
        "signature": signature.hex(),
    }
    beacon = {
        "chain_hash": "test-chain",
        **response,
        "relay_responses": [
            {"relay": relay, **response} for relay in ("one", "two", "three")
        ],
    }
    beacon["beacon_record_sha256"] = canonical_json_sha256(beacon)
    assert all(check["passed"] for check in qualification_beacon_checks(freeze, beacon))
    tampered = {**beacon, "beacon_record_sha256": "0" * 64}
    checks = qualification_beacon_checks(freeze, tampered)
    assert not next(
        check
        for check in checks
        if check["check_id"] == "beacon_record_self_hash_matches"
    )["passed"]


def test_evogrid_generator_is_bound_and_no_clobber(tmp_path: Path) -> None:
    freeze = _freeze()
    freeze["cohort"]["evogrid"]["configuration_count"] = 1
    freeze["cohort"]["evogrid"]["seeds_per_configuration"] = 1
    freeze["cohort"]["alien_garden"]["configuration_count"] = 1
    freeze["cohort"]["alien_garden"]["seeds_per_configuration"] = 1
    cohort = derive_cross_system_cohort(freeze, _beacon())
    cohort_path = tmp_path / "cohort.json"
    cohort_path.write_text(json.dumps(cohort), encoding="utf-8")
    output = tmp_path / "evogrid"
    summary = generate_evogrid_exchange(cohort_path, output)
    assert summary["cohort_manifest_sha256"] == cohort["cohort_manifest_sha256"]
    assert summary["artifact_count"] == 2
    assert len(list((output / "exchange").glob("*.alifetraj"))) == 2
    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        generate_evogrid_exchange(cohort_path, output)


def test_committed_cross_system_freeze_matches_runtime_and_future_round() -> None:
    repository = Path(__file__).resolve().parents[1]
    freeze = json.loads(
        (
            repository
            / "configs/qualification/cross_system_causal_v0.1_freeze.json"
        ).read_text()
    )
    assert all(check["passed"] for check in runtime_freeze_checks(freeze, repository))
    declaration = freeze["beacon"]
    publish_time = declaration["genesis_time"] + (
        declaration["target_round"] - 1
    ) * declaration["period_seconds"]
    assert declaration["target_round"] > declaration["selection_observation_round"]
    assert publish_time == 1_784_556_612
    assert declaration["expected_publish_time_utc"] == "2026-07-20T14:10:12Z"
    assert freeze["no_retuning_after_beacon"]
