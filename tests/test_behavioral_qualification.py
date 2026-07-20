from __future__ import annotations

import hashlib
import json
from dataclasses import asdict
from pathlib import Path

from amst.behavioral_qualification import (
    behavioral_runtime_freeze_checks,
    derive_behavioral_qualification_cohort,
)
from amst.evogrid import DEVELOPMENT_WORLD_CONFIGS


def _freeze() -> dict:
    return {
        "lane": "behavioral_qualification_beacon_public_v0.2",
        "cohort": {
            "configuration_count": 16,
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


def _beacon(signature_byte: int = 9) -> dict:
    signature = bytes([signature_byte]) * 48
    return {
        "chain_hash": "test-chain",
        "round": 123,
        "randomness": hashlib.sha256(signature).hexdigest(),
    }


def test_behavioral_cohort_is_new_unique_and_reproducible() -> None:
    first = derive_behavioral_qualification_cohort(_freeze(), _beacon())
    second = derive_behavioral_qualification_cohort(_freeze(), _beacon())
    assert first == second
    assert first["configuration_count"] == 16
    assert first["seeds_per_configuration"] == 2
    assert first["development_parameter_vectors_excluded"]
    assert not first["performance_based_filtering"]
    assert len({item["world_config_sha256"] for item in first["configurations"]}) == 16
    assert (
        len({seed for item in first["configurations"] for seed in item["seeds"]}) == 32
    )

    development = {
        tuple(
            value
            for key, value in sorted(asdict(configuration).items())
            if key != "configuration_id"
        )
        for configuration in DEVELOPMENT_WORLD_CONFIGS
    }
    derived = {
        tuple(
            value
            for key, value in sorted(item["world_config"].items())
            if key != "configuration_id"
        )
        for item in first["configurations"]
    }
    assert not (development & derived)


def test_different_beacon_changes_behavioral_cohort_commitment() -> None:
    first = derive_behavioral_qualification_cohort(_freeze(), _beacon(9))
    second = derive_behavioral_qualification_cohort(_freeze(), _beacon(10))
    assert first["cohort_manifest_sha256"] != second["cohort_manifest_sha256"]
    assert first["configurations"] != second["configurations"]


def test_committed_behavioral_freeze_matches_runtime_contracts() -> None:
    repository = Path(__file__).resolve().parents[1]
    freeze = json.loads(
        (repository / "configs/qualification/behavioral_v0.2_freeze.json").read_text()
    )
    assert all(
        check["passed"]
        for check in behavioral_runtime_freeze_checks(freeze, repository)
    )
    declaration = freeze["beacon"]
    expected_publish_time = (
        declaration["genesis_time"]
        + (declaration["target_round"] - 1) * declaration["period_seconds"]
    )
    assert declaration["target_round"] > declaration["selection_observation_round"]
    assert expected_publish_time == 1_784_530_644
