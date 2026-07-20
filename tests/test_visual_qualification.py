from __future__ import annotations

import hashlib
import json
from pathlib import Path

from amst.visual_qualification import (
    derive_qualification_cohort,
    runtime_freeze_checks,
    verify_beacon_record,
)


def _freeze() -> dict:
    return {
        "lane": "qualification_beacon_public_v0.1",
        "beacon": {
            "chain_hash": "chain",
            "target_round": 123,
            "relays": ["one", "two", "three"],
        },
        "cohort": {
            "configuration_count": 24,
            "seeds_per_configuration": 2,
            "maximum_seed": 2_000_000_000,
            "initial_radius": 2,
            "parameter_values": {
                "shift_step": [38, 42, 46, 50, 54, 58],
                "pre_shift_target": [2, 3, 4],
                "target_delta": [8, 9, 10],
                "reward_sigma": [1.2, 1.3, 1.4, 1.5, 1.6],
                "selection_power": [3.5, 3.75, 4.0, 4.25, 4.5],
                "step_mutation_rate_multiplier": [0.85, 0.925, 1.0, 1.075, 1.15],
            },
        },
    }


def _beacon(signature_byte: int = 7) -> dict:
    signature = bytes([signature_byte]) * 48
    randomness = hashlib.sha256(signature).hexdigest()
    response = {
        "round": 123,
        "randomness": randomness,
        "signature": signature.hex(),
    }
    return {
        "chain_hash": "chain",
        **response,
        "relay_responses": [
            {"relay": relay, **response} for relay in ("one", "two", "three")
        ],
    }


def test_beacon_verification_checks_round_binding_and_relay_consensus() -> None:
    freeze = _freeze()
    beacon = _beacon()
    assert all(check["passed"] for check in verify_beacon_record(freeze, beacon))
    corrupted = {**beacon, "randomness": "0" * 64}
    checks = verify_beacon_record(freeze, corrupted)
    assert not next(
        check
        for check in checks
        if check["check_id"] == "beacon_signature_binds_randomness"
    )["passed"]
    assert not next(
        check for check in checks if check["check_id"] == "beacon_relays_agree"
    )["passed"]


def test_beacon_cohort_derivation_is_complete_unique_and_reproducible() -> None:
    freeze = _freeze()
    beacon = _beacon()
    first = derive_qualification_cohort(freeze, beacon)
    second = derive_qualification_cohort(freeze, beacon)
    assert first == second
    assert first["configuration_count"] == 24
    assert first["seeds_per_configuration"] == 2
    assert not first["performance_based_filtering"]
    world_values = [
        tuple(
            sorted(
                (key, value)
                for key, value in item["world_config"].items()
                if key != "configuration_id"
            )
        )
        for item in first["configurations"]
    ]
    seeds = [
        seed for item in first["configurations"] for seed in item["seeds"]
    ]
    assert len(set(world_values)) == 24
    assert len(set(seeds)) == 48
    assert all(
        0 <= item["world_config"]["post_shift_target"] < 16
        for item in first["configurations"]
    )


def test_different_beacon_randomness_changes_the_entire_cohort_commitment() -> None:
    freeze = _freeze()
    first = derive_qualification_cohort(freeze, _beacon(7))
    second = derive_qualification_cohort(freeze, _beacon(8))
    assert first["cohort_manifest_sha256"] != second["cohort_manifest_sha256"]
    assert first["configurations"] != second["configurations"]


def test_committed_freeze_manifest_matches_runtime_contracts() -> None:
    repository = Path(__file__).resolve().parents[1]
    freeze = json.loads(
        (
            repository / "configs/qualification/visual_v0.1_freeze.json"
        ).read_text()
    )
    assert all(
        check["passed"] for check in runtime_freeze_checks(freeze, repository)
    )
    declaration = freeze["beacon"]
    expected_publish_time = declaration["genesis_time"] + (
        declaration["target_round"] - 1
    ) * declaration["period_seconds"]
    assert declaration["target_round"] > declaration["selection_observation_round"]
    assert expected_publish_time == 1_784_518_872
