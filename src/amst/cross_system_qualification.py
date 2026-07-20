"""Frozen, beacon-derived qualification for cross-system causal divergence."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
from dataclasses import asdict
from pathlib import Path
from typing import Any

from .alife_exchange import write_evogrid_exchange
from .artifacts import environment_record, prepare_output, write_json
from .cross_system_causal import PairDeclaration, evaluate_pair
from .evogrid import DEVELOPMENT_WORLD_CONFIGS, EvoGridWorldConfig, build_evogrid_panel
from .hashing import canonical_json_sha256
from .visual_qualification import freeze_commit_record, verify_beacon_record

FREEZE_SCHEMA = "cross-system-causal-qualification-freeze-v0.1"
COHORT_SCHEMA = "cross-system-causal-qualification-cohort-v0.1"
EVOGRID_GENERATION_SCHEMA = "cross-system-evogrid-generation-v0.1"
ALIEN_GENERATION_SCHEMA = "cross-system-alien-generation-v0.1"
QUALIFICATION_SCHEMA = "cross-system-causal-qualification-result-v0.1"
DERIVATION_DOMAIN = "amst-cross-system-causal-qualification-v0.1"


def read_json_object(path: Path, label: str) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ValueError(f"{label} is not valid JSON: {error.msg}") from error
    if not isinstance(value, dict):
        raise ValueError(f"{label} must be a JSON object")
    return value


def derive_cross_system_cohort(
    freeze: dict[str, Any], beacon: dict[str, Any]
) -> dict[str, Any]:
    """Derive both simulator cohorts without observing simulation outcomes."""

    _validate_freeze_shape(freeze)
    randomness = str(beacon["randomness"])
    excluded_seeds = {int(seed) for seed in freeze["cohort"]["excluded_seeds"]}
    seen_seeds = set(excluded_seeds)
    evogrid = _derive_evogrid(freeze, randomness, seen_seeds)
    alien = _derive_alien(freeze, randomness, seen_seeds)
    manifest: dict[str, Any] = {
        "schema_version": COHORT_SCHEMA,
        "derivation_domain": DERIVATION_DOMAIN,
        "lane": freeze["lane"],
        "freeze_manifest_sha256": canonical_json_sha256(freeze),
        "beacon_chain_hash": beacon["chain_hash"],
        "beacon_round": beacon["round"],
        "beacon_randomness": randomness,
        "excluded_development_seeds": sorted(excluded_seeds),
        "performance_based_filtering": False,
        "evogrid": evogrid,
        "alien_garden": alien,
    }
    manifest["cohort_manifest_sha256"] = canonical_json_sha256(manifest)
    return manifest


def runtime_freeze_checks(
    freeze: dict[str, Any], repository: Path
) -> list[dict[str, Any]]:
    """Compare the active implementation and policies with the freeze."""

    _validate_freeze_shape(freeze)
    mismatches: dict[str, dict[str, str]] = {}
    for relative, expected in freeze["frozen_files"].items():
        path = repository / relative
        actual = _file_sha256(path) if path.is_file() else "missing"
        if actual != expected:
            mismatches[relative] = {"expected": expected, "actual": actual}
    expected_gate_policy = {
        "require_all_declared_pairs_present": True,
        "require_both_source_projects": True,
        "require_all_pair_integrity_checks": True,
        "require_positive_terminal_state_divergence_every_pair": True,
        "require_no_development_seed_overlap": True,
        "require_no_development_parameter_overlap": True,
        "require_evaluation_only_lane": True,
        "require_clean_frozen_source_provenance": True,
        "require_all_reported_distances_bounded": True,
    }
    expected_attack_policy = {
        "invariance_absolute_tolerance": 2e-8,
        "required_attack_ids": [
            "common_positive_state_scale",
            "declared_state_channel_permutation",
            "required_checkpoint_removal",
            "event_falsification",
            "environment_state_mismatch",
            "state_channel_merge",
            "declared_seed_mismatch",
            "post_intervention_spatial_scramble",
        ],
    }
    expected_metric_policy = {
        "metric_id": "cross_system_causal_divergence",
        "metric_version": "0.1.0",
        "normalization": "divide_each_nonnegative_state_view_by_its_total_mass",
        "distance": "total_variation",
        "views": [
            "exact_channel_y_x",
            "channel_totals",
            "spatial_total_density",
            "two_by_two_block_sums",
            "four_by_four_block_sums",
        ],
        "view_aggregation": "arithmetic_mean",
        "time_outputs": [
            "per_post_intervention_checkpoint",
            "terminal",
            "mean_post_intervention",
        ],
        "range": [0.0, 1.0],
    }
    expected_reporting_policy = {
        "retain_and_report_every_failed_gate": True,
        "rank_absolute_scores_across_systems": False,
        "allow_adaptation_evolution_or_open_endedness_claim": False,
        "allow_retuning_on_this_qualification_cohort": False,
    }
    return [
        {
            "check_id": "frozen_file_hashes_match",
            "passed": not mismatches,
            "detail": f"mismatches={mismatches}",
        },
        {
            "check_id": "frozen_gate_policy_matches",
            "passed": freeze["gate_policy"] == expected_gate_policy,
            "detail": f"policy={freeze['gate_policy']}",
        },
        {
            "check_id": "frozen_metric_policy_matches",
            "passed": freeze["metric_policy"] == expected_metric_policy,
            "detail": f"policy={freeze['metric_policy']}",
        },
        {
            "check_id": "frozen_attack_policy_matches",
            "passed": freeze["attack_policy"] == expected_attack_policy,
            "detail": f"policy={freeze['attack_policy']}",
        },
        {
            "check_id": "frozen_reporting_policy_matches",
            "passed": freeze["reporting_policy"] == expected_reporting_policy,
            "detail": f"policy={freeze['reporting_policy']}",
        },
        {
            "check_id": "frozen_control_boundary_matches",
            "passed": (
                freeze["control_level"]
                == "future_public_randomness_beacon_after_cross_system_metric_gate_and_generator_freeze"
                and freeze["control_boundary"]
                == (
                    "tuning-withheld and externally timed; public after derivation; "
                    "not collaborator-hidden or sealed confirmation"
                )
                and freeze["no_retuning_after_beacon"] is True
            ),
            "detail": (
                f"control_level={freeze['control_level']} "
                f"no_retuning={freeze['no_retuning_after_beacon']}"
            ),
        },
        {
            "check_id": "qualification_lane_is_evaluation_only",
            "passed": freeze["lane"] == "qualification_hidden",
            "detail": f"lane={freeze['lane']}",
        },
        {
            "check_id": "claim_boundary_is_frozen",
            "passed": freeze["claim_scope"]
            == (
                "robust cross-system causal-divergence measurement on the declared "
                "cohorts; not adaptation, evolution, reproduction, heredity, or "
                "open-endedness"
            ),
            "detail": f"claim_scope={freeze['claim_scope']}",
        },
    ]


def qualification_beacon_checks(
    freeze: dict[str, Any], beacon: dict[str, Any]
) -> list[dict[str, Any]]:
    """Strengthen the shared drand checks with record and relay identity binding."""

    checks = verify_beacon_record(freeze, beacon)
    stored_hash = beacon.get("beacon_record_sha256")
    unhashed = {
        key: value for key, value in beacon.items() if key != "beacon_record_sha256"
    }
    declared_relays = list(freeze["beacon"]["relays"])
    responses = beacon.get("relay_responses", [])
    observed_relays = (
        [response.get("relay") for response in responses]
        if isinstance(responses, list)
        else []
    )
    checks.extend(
        [
            {
                "check_id": "beacon_record_self_hash_matches",
                "passed": stored_hash == canonical_json_sha256(unhashed),
                "detail": f"stored={stored_hash}",
            },
            {
                "check_id": "beacon_relay_identities_match_freeze",
                "passed": observed_relays == declared_relays,
                "detail": f"relays={observed_relays}",
            },
        ]
    )
    return checks


def write_derived_cohort(
    freeze_path: Path, beacon_path: Path, output: Path
) -> dict[str, Any]:
    """Verify frozen inputs and publish a no-clobber outcome-free cohort."""

    repository = Path(__file__).resolve().parents[2]
    freeze = read_json_object(freeze_path, "freeze")
    beacon = read_json_object(beacon_path, "beacon")
    freeze_checks = runtime_freeze_checks(freeze, repository)
    beacon_checks = qualification_beacon_checks(freeze, beacon)
    timing_check = _freeze_timing_check(freeze, freeze_path, repository)
    checks = freeze_checks + beacon_checks + [timing_check]
    if not all(check["passed"] for check in checks):
        raise ValueError(f"freeze or beacon preflight failed: {checks}")
    cohort = derive_cross_system_cohort(freeze, beacon)
    prepare_output(output)
    write_json(output / "freeze_manifest.json", freeze)
    write_json(output / "beacon.json", beacon)
    write_json(output / "cohort_manifest.json", cohort)
    write_json(output / "checks.json", checks)
    write_json(
        output / "summary.json",
        {
            "schema_version": "cross-system-causal-derivation-result-v0.1",
            "control_boundary": "outcome-free cohort derivation only",
            "environment": environment_record(),
            "freeze_manifest_sha256": canonical_json_sha256(freeze),
            "beacon_record_sha256": beacon["beacon_record_sha256"],
            "cohort_manifest_sha256": cohort["cohort_manifest_sha256"],
            "evogrid_configuration_count": len(evogrid := cohort["evogrid"]["configurations"]),
            "evogrid_pair_count": sum(len(item["seeds"]) for item in evogrid),
            "alien_configuration_count": len(alien := cohort["alien_garden"]["configurations"]),
            "alien_pair_count": 2 * sum(len(item["seeds"]) for item in alien),
        },
    )
    return cohort


def generate_evogrid_exchange(cohort_path: Path, output: Path) -> dict[str, Any]:
    """Generate only EvoGrid exchange inputs from a derived cohort manifest."""

    cohort = read_json_object(cohort_path, "cohort manifest")
    if cohort.get("schema_version") != COHORT_SCHEMA:
        raise ValueError("unsupported cross-system cohort schema")
    staging = _staging_directory(output)
    artifacts: list[dict[str, Any]] = []
    try:
        for item in cohort["evogrid"]["configurations"]:
            world = EvoGridWorldConfig(**item["world_config"])
            for seed in item["seeds"]:
                panel = {
                    trajectory.condition_id: trajectory
                    for trajectory in build_evogrid_panel(int(seed), world)
                }
                for condition in ("frozen", "evolving"):
                    filename = _evogrid_filename(
                        item["configuration_id"], condition, int(seed)
                    )
                    destination = staging / "exchange" / filename
                    write_evogrid_exchange(panel[condition], destination)
                    artifacts.append(
                        {
                            "configuration_id": item["configuration_id"],
                            "condition_id": condition,
                            "seed": seed,
                            "artifact": f"exchange/{filename}",
                            "artifact_sha256": _file_sha256(destination),
                        }
                    )
        summary: dict[str, Any] = {
            "schema_version": EVOGRID_GENERATION_SCHEMA,
            "cohort_manifest_sha256": cohort["cohort_manifest_sha256"],
            "artifact_count": len(artifacts),
            "artifacts": artifacts,
        }
        summary["scientific_payload_sha256"] = canonical_json_sha256(summary)
        write_json(staging / "summary.json", summary)
        _publish_staging(staging, output)
        return summary
    except Exception:
        shutil.rmtree(staging, ignore_errors=True)
        raise


def evaluate_cross_system_qualification(
    *,
    freeze_path: Path,
    beacon_path: Path,
    cohort_path: Path,
    evogrid_directory: Path,
    alien_directory: Path,
    output: Path,
) -> dict[str, Any]:
    """Evaluate frozen artifacts while preserving every failed qualification gate."""

    repository = Path(__file__).resolve().parents[2]
    freeze = read_json_object(freeze_path, "freeze")
    beacon = read_json_object(beacon_path, "beacon")
    cohort = read_json_object(cohort_path, "cohort manifest")
    evogrid_summary = read_json_object(
        evogrid_directory / "summary.json", "EvoGrid generation summary"
    )
    alien_summary = read_json_object(
        alien_directory / "summary.json", "Alien Garden generation summary"
    )
    checks = runtime_freeze_checks(freeze, repository)
    checks.extend(qualification_beacon_checks(freeze, beacon))
    checks.append(_freeze_timing_check(freeze, freeze_path, repository))
    expected_cohort = derive_cross_system_cohort(freeze, beacon)
    cohort_matches = cohort == expected_cohort
    checks.append(
        {
            "check_id": "cohort_manifest_matches_frozen_derivation",
            "passed": cohort_matches,
            "detail": f"cohort_sha256={cohort.get('cohort_manifest_sha256')}",
        }
    )
    summaries_bound = (
        evogrid_summary.get("schema_version") == EVOGRID_GENERATION_SCHEMA
        and alien_summary.get("schema_version") == ALIEN_GENERATION_SCHEMA
        and evogrid_summary.get("cohort_manifest_sha256")
        == cohort.get("cohort_manifest_sha256")
        and alien_summary.get("cohort_manifest_sha256")
        == cohort.get("cohort_manifest_sha256")
    )
    checks.append(
        {
            "check_id": "generator_summaries_bind_frozen_cohort",
            "passed": summaries_bound,
            "detail": (
                f"evogrid={evogrid_summary.get('cohort_manifest_sha256')} "
                f"alien={alien_summary.get('cohort_manifest_sha256')}"
            ),
        }
    )
    checks.append(
        _generation_artifact_binding_check(
            cohort,
            evogrid_summary,
            alien_summary,
            evogrid_directory,
            alien_directory,
        )
    )
    declarations = _pair_declarations(cohort, evogrid_directory, alien_directory)
    results: list[dict[str, Any]] = []
    evaluation_failures: list[dict[str, str]] = []
    for declaration in declarations:
        try:
            results.append(evaluate_pair(declaration))
        except (FileNotFoundError, KeyError, TypeError, ValueError) as error:
            evaluation_failures.append(
                {"pair_id": declaration.pair_id, "reason": str(error)}
            )
    expected_pairs = _expected_pair_count(cohort)
    freeze_commit = freeze_commit_record(freeze_path, repository)["commit"]
    checks.extend(
        [
            {
                "check_id": "all_declared_pairs_are_present_and_valid",
                "passed": len(results) == expected_pairs and not evaluation_failures,
                "detail": (
                    f"valid={len(results)} expected={expected_pairs} "
                    f"failures={evaluation_failures}"
                ),
            },
            {
                "check_id": "both_source_projects_are_present",
                "passed": {result["source_project_id"] for result in results}
                == {"amst", "alien_garden"},
                "detail": (
                    f"projects={sorted({result['source_project_id'] for result in results})}"
                ),
            },
            {
                "check_id": "every_pair_has_positive_terminal_state_divergence",
                "passed": len(results) == expected_pairs
                and all(result["terminal_state_divergence"] > 0 for result in results),
                "detail": (
                    f"positive={sum(result['terminal_state_divergence'] > 0 for result in results)} "
                    f"expected={expected_pairs}"
                ),
            },
            {
                "check_id": "all_artifacts_have_clean_frozen_source_provenance",
                "passed": len(results) == expected_pairs
                and all(
                    not result[role]["source_dirty"]
                    and result[role]["source_revision"] == freeze_commit
                    for result in results
                    for role in ("control", "treatment")
                ),
                "detail": f"required_revision={freeze_commit}",
            },
            {
                "check_id": "all_reported_distances_are_bounded",
                "passed": len(results) == expected_pairs
                and all(_result_distances_are_bounded(result) for result in results),
                "detail": f"bounded={sum(_result_distances_are_bounded(result) for result in results)} expected={expected_pairs}",
            },
            _seed_isolation_check(cohort, freeze),
            _parameter_isolation_check(cohort, freeze),
        ]
    )
    scientific: dict[str, Any] = {
        "schema_version": QUALIFICATION_SCHEMA,
        "lane": freeze["lane"],
        "selection_policy": "evaluation_only",
        "claim_scope": freeze["claim_scope"],
        "freeze_manifest_sha256": canonical_json_sha256(freeze),
        "beacon_record_sha256": beacon["beacon_record_sha256"],
        "cohort_manifest_sha256": cohort.get("cohort_manifest_sha256"),
        "evogrid_generation_sha256": evogrid_summary.get(
            "scientific_payload_sha256"
        ),
        "alien_generation_sha256": alien_summary.get("scientific_payload_sha256"),
        "expected_pair_count": expected_pairs,
        "evaluated_pair_count": len(results),
        "evaluation_failures": evaluation_failures,
        "pairs": results,
        "checks": checks,
        "passed_check_count": sum(bool(check["passed"]) for check in checks),
        "failed_check_count": sum(not bool(check["passed"]) for check in checks),
    }
    scientific["scientific_payload_sha256"] = canonical_json_sha256(scientific)
    summary = {**scientific, "environment": environment_record()}
    prepare_output(output)
    write_json(output / "freeze_manifest.json", freeze)
    write_json(output / "beacon.json", beacon)
    write_json(output / "cohort_manifest.json", cohort)
    write_json(output / "pairs.json", results)
    write_json(output / "checks.json", checks)
    write_json(output / "summary.json", summary)
    (output / "report.md").write_text(_qualification_report(summary), encoding="utf-8")
    return summary


def _derive_evogrid(
    freeze: dict[str, Any], randomness: str, seen_seeds: set[int]
) -> dict[str, Any]:
    policy = freeze["cohort"]["evogrid"]
    values = policy["parameter_values"]
    development = {
        _world_parameter_key(asdict(configuration))
        for configuration in DEVELOPMENT_WORLD_CONFIGS
    }
    configurations: list[dict[str, Any]] = []
    seen_parameters: set[tuple[Any, ...]] = set()
    candidate = 0
    while len(configurations) < int(policy["configuration_count"]):
        selected = {
            field: options[_draw(randomness, "evogrid", candidate, field) % len(options)]
            for field, options in values.items()
        }
        pre = int(selected["pre_shift_target"])
        target_delta = int(selected.pop("target_delta"))
        identifier = (
            f"cross_qualification_evogrid_{len(configurations):02d}_"
            f"{_short_id(randomness, 'evogrid', candidate)}"
        )
        world = EvoGridWorldConfig(
            configuration_id=identifier,
            shift_step=int(selected["shift_step"]),
            pre_shift_target=pre,
            post_shift_target=pre + target_delta,
            reward_sigma=float(selected["reward_sigma"]),
            selection_power=float(selected["selection_power"]),
            step_mutation_rate_multiplier=float(
                selected["step_mutation_rate_multiplier"]
            ),
            initial_center=pre,
            initial_radius=int(policy["initial_radius"]),
        )
        record = asdict(world)
        key = _world_parameter_key(record)
        if key in development or key in seen_parameters:
            candidate += 1
            continue
        seen_parameters.add(key)
        seeds = _derive_seeds(
            randomness,
            "evogrid",
            candidate,
            int(policy["seeds_per_configuration"]),
            int(freeze["cohort"]["maximum_seed"]),
            seen_seeds,
        )
        configurations.append(
            {
                "configuration_id": identifier,
                "candidate_index": candidate,
                "world_config": record,
                "world_config_sha256": canonical_json_sha256(record),
                "seeds": seeds,
            }
        )
        candidate += 1
    return {
        "pair_type": "evolving_vs_frozen",
        "condition_ids": ["frozen", "evolving"],
        "intervention_step": 1,
        "expected_steps": list(range(128)),
        "development_parameter_vectors_excluded": True,
        "configurations": configurations,
    }


def _derive_alien(
    freeze: dict[str, Any], randomness: str, seen_seeds: set[int]
) -> dict[str, Any]:
    policy = freeze["cohort"]["alien_garden"]
    values = policy["parameter_values"]
    excluded = {
        tuple(record[field] for field in sorted(record))
        for record in policy["excluded_development_parameter_vectors"]
    }
    configurations: list[dict[str, Any]] = []
    seen_parameters: set[tuple[Any, ...]] = set()
    candidate = 0
    while len(configurations) < int(policy["configuration_count"]):
        selected = {
            field: options[
                _draw(randomness, "alien_garden", candidate, field) % len(options)
            ]
            for field, options in values.items()
        }
        key = tuple(selected[field] for field in sorted(selected))
        if key in excluded or key in seen_parameters:
            candidate += 1
            continue
        seen_parameters.add(key)
        identifier = (
            f"cross_qualification_alien_{len(configurations):02d}_"
            f"{_short_id(randomness, 'alien_garden', candidate)}"
        )
        seeds = _derive_seeds(
            randomness,
            "alien_garden",
            candidate,
            int(policy["seeds_per_configuration"]),
            int(freeze["cohort"]["maximum_seed"]),
            seen_seeds,
        )
        configurations.append(
            {
                "configuration_id": identifier,
                "candidate_index": candidate,
                "ecology_parameters": selected,
                "ecology_parameter_sha256": canonical_json_sha256(selected),
                "seeds": seeds,
            }
        )
        candidate += 1
    return {
        "pair_types": [
            "static_consumable_resource_vs_uncoupled_control",
            "dynamic_consumable_resource_vs_uncoupled_control",
        ],
        "condition_ids": [
            "uncoupled_control",
            "inert_resource",
            "static_consumable_resource",
            "dynamic_consumable_resource",
        ],
        "steps": int(policy["steps"]),
        "expected_steps": list(policy["checkpoints"]),
        "fixed_parameters": dict(policy["fixed_parameters"]),
        "development_parameter_vectors_excluded": True,
        "configurations": configurations,
    }


def _derive_seeds(
    randomness: str,
    system: str,
    candidate: int,
    count: int,
    maximum: int,
    seen: set[int],
) -> list[int]:
    seeds: list[int] = []
    draw_index = 0
    while len(seeds) < count:
        seed = 1 + (
            _draw(randomness, system, candidate, f"seed_{draw_index}") % maximum
        )
        draw_index += 1
        if seed in seen:
            continue
        seen.add(seed)
        seeds.append(seed)
    return sorted(seeds)


def _pair_declarations(
    cohort: dict[str, Any], evogrid_directory: Path, alien_directory: Path
) -> list[PairDeclaration]:
    pairs: list[PairDeclaration] = []
    for item in cohort["evogrid"]["configurations"]:
        for seed in item["seeds"]:
            pairs.append(
                PairDeclaration(
                    pair_id=f"{item['configuration_id']}-evolving-vs-frozen-seed-{seed}",
                    source_project_id="amst",
                    seed=int(seed),
                    control_artifact=evogrid_directory
                    / "exchange"
                    / _evogrid_filename(item["configuration_id"], "frozen", int(seed)),
                    treatment_artifact=evogrid_directory
                    / "exchange"
                    / _evogrid_filename(item["configuration_id"], "evolving", int(seed)),
                    control_condition_id="frozen",
                    treatment_condition_id="evolving",
                    intervention_step=1,
                    expected_steps=tuple(cohort["evogrid"]["expected_steps"]),
                )
            )
    for item in cohort["alien_garden"]["configurations"]:
        activation = int(item["ecology_parameters"]["coupling_activation_step"])
        for seed in item["seeds"]:
            control = alien_directory / "exchange" / _alien_filename(
                item["configuration_id"], "uncoupled_control", int(seed)
            )
            for condition, label in (
                ("static_consumable_resource", "static"),
                ("dynamic_consumable_resource", "dynamic"),
            ):
                pairs.append(
                    PairDeclaration(
                        pair_id=(
                            f"{item['configuration_id']}-{label}-vs-uncoupled-seed-{seed}"
                        ),
                        source_project_id="alien_garden",
                        seed=int(seed),
                        control_artifact=control,
                        treatment_artifact=alien_directory
                        / "exchange"
                        / _alien_filename(item["configuration_id"], condition, int(seed)),
                        control_condition_id="uncoupled_control",
                        treatment_condition_id=condition,
                        intervention_step=activation,
                        expected_steps=tuple(cohort["alien_garden"]["expected_steps"]),
                    )
                )
    return pairs


def _seed_isolation_check(
    cohort: dict[str, Any], freeze: dict[str, Any]
) -> dict[str, Any]:
    excluded = set(freeze["cohort"]["excluded_seeds"])
    derived = {
        seed
        for system in ("evogrid", "alien_garden")
        for item in cohort[system]["configurations"]
        for seed in item["seeds"]
    }
    return {
        "check_id": "qualification_seeds_are_disjoint_from_development",
        "passed": not (derived & excluded) and len(derived) == sum(
            len(item["seeds"])
            for system in ("evogrid", "alien_garden")
            for item in cohort[system]["configurations"]
        ),
        "detail": f"overlap={sorted(derived & excluded)} derived={len(derived)}",
    }


def _result_distances_are_bounded(result: dict[str, Any]) -> bool:
    values = [
        float(result["terminal_state_divergence"]),
        float(result["mean_post_intervention_state_divergence"]),
        float(result["terminal_environment_divergence"]),
    ]
    values.extend(float(item["distance"]) for item in result["state_divergence"])
    values.extend(
        float(item["distance"]) for item in result["environment_divergence"]
    )
    return all(0.0 <= value <= 1.0 for value in values)


def _generation_artifact_binding_check(
    cohort: dict[str, Any],
    evogrid_summary: dict[str, Any],
    alien_summary: dict[str, Any],
    evogrid_directory: Path,
    alien_directory: Path,
) -> dict[str, Any]:
    expected: dict[tuple[str, str, int], tuple[Path, str]] = {}
    for item in cohort["evogrid"]["configurations"]:
        for seed in item["seeds"]:
            for condition in ("frozen", "evolving"):
                relative = f"exchange/{_evogrid_filename(item['configuration_id'], condition, int(seed))}"
                expected[(item["configuration_id"], condition, int(seed))] = (
                    evogrid_directory / relative,
                    relative,
                )
    for item in cohort["alien_garden"]["configurations"]:
        for seed in item["seeds"]:
            for condition in (
                "uncoupled_control",
                "static_consumable_resource",
                "dynamic_consumable_resource",
            ):
                relative = f"exchange/{_alien_filename(item['configuration_id'], condition, int(seed))}"
                expected[(item["configuration_id"], condition, int(seed))] = (
                    alien_directory / relative,
                    relative,
                )
    observed: dict[tuple[str, str, int], tuple[Path, str, str]] = {}
    mismatches: list[str] = []
    record_count = 0
    for directory, summary in (
        (evogrid_directory, evogrid_summary),
        (alien_directory, alien_summary),
    ):
        records = summary.get("artifacts", [])
        if not isinstance(records, list):
            records = []
        record_count += len(records)
        for record in records:
            key = (
                str(record.get("configuration_id")),
                str(record.get("condition_id")),
                int(record.get("seed", -1)),
            )
            relative = str(record.get("artifact", ""))
            observed[key] = (
                directory / relative,
                relative,
                str(record.get("artifact_sha256", "")),
            )
        unhashed_summary = {
            key: value
            for key, value in summary.items()
            if key != "scientific_payload_sha256"
        }
        if summary.get("scientific_payload_sha256") != canonical_json_sha256(
            unhashed_summary
        ):
            mismatches.append(
                f"generator scientific hash mismatch: {summary.get('schema_version')}"
            )
    if set(observed) != set(expected) or record_count != len(expected):
        mismatches.append("summary artifact identities differ from cohort")
    for key, (expected_path, expected_relative) in expected.items():
        record = observed.get(key)
        if record is None:
            continue
        path, relative, declared_hash = record
        if (
            path != expected_path
            or relative != expected_relative
            or not path.is_file()
            or _file_sha256(path) != declared_hash
        ):
            mismatches.append(f"artifact binding mismatch: {key}")
    actual_files = {
        path.resolve()
        for directory in (evogrid_directory, alien_directory)
        for path in (directory / "exchange").glob("*.alifetraj")
    }
    expected_files = {value[0].resolve() for value in expected.values()}
    if actual_files != expected_files:
        mismatches.append("exchange directories contain missing or extra artifacts")
    return {
        "check_id": "generation_summaries_bind_every_exchange_artifact",
        "passed": not mismatches,
        "detail": f"expected={len(expected)} observed={len(observed)} mismatches={mismatches}",
    }
def _parameter_isolation_check(
    cohort: dict[str, Any], freeze: dict[str, Any]
) -> dict[str, Any]:
    development_worlds = {
        _world_parameter_key(asdict(configuration))
        for configuration in DEVELOPMENT_WORLD_CONFIGS
    }
    derived_worlds = {
        _world_parameter_key(item["world_config"])
        for item in cohort["evogrid"]["configurations"]
    }
    alien_fields = sorted(
        freeze["cohort"]["alien_garden"]["parameter_values"]
    )
    development_alien = {
        tuple(record[field] for field in alien_fields)
        for record in freeze["cohort"]["alien_garden"][
            "excluded_development_parameter_vectors"
        ]
    }
    derived_alien = {
        tuple(item["ecology_parameters"][field] for field in alien_fields)
        for item in cohort["alien_garden"]["configurations"]
    }
    return {
        "check_id": "qualification_parameters_are_disjoint_from_development",
        "passed": not (derived_worlds & development_worlds)
        and not (derived_alien & development_alien),
        "detail": (
            f"evogrid_overlap={len(derived_worlds & development_worlds)} "
            f"alien_overlap={len(derived_alien & development_alien)}"
        ),
    }


def _freeze_timing_check(
    freeze: dict[str, Any], freeze_path: Path, repository: Path
) -> dict[str, Any]:
    commit = freeze_commit_record(freeze_path, repository)
    beacon = freeze["beacon"]
    publish_time = int(beacon["genesis_time"]) + (
        int(beacon["target_round"]) - 1
    ) * int(beacon["period_seconds"])
    return {
        "check_id": "freeze_commit_precedes_beacon_round",
        "passed": commit["commit_unix_time"] < publish_time,
        "detail": (
            f"freeze_commit={commit['commit']} "
            f"freeze_time={commit['commit_unix_time']} beacon_time={publish_time}"
        ),
    }


def _validate_freeze_shape(freeze: dict[str, Any]) -> None:
    required = {
        "schema_version",
        "lane",
        "control_level",
        "control_boundary",
        "no_retuning_after_beacon",
        "claim_scope",
        "frozen_files",
        "metric_policy",
        "attack_policy",
        "gate_policy",
        "reporting_policy",
        "cohort",
        "beacon",
    }
    if set(freeze) != required or freeze.get("schema_version") != FREEZE_SCHEMA:
        raise ValueError("cross-system freeze has unexpected keys or schema")


def _expected_pair_count(cohort: dict[str, Any]) -> int:
    return sum(
        len(item["seeds"]) for item in cohort["evogrid"]["configurations"]
    ) + 2 * sum(
        len(item["seeds"])
        for item in cohort["alien_garden"]["configurations"]
    )


def _draw(randomness: str, system: str, candidate: int, field: str) -> int:
    payload = f"{DERIVATION_DOMAIN}|{randomness}|{system}|{candidate}|{field}"
    return int.from_bytes(hashlib.sha256(payload.encode()).digest()[:8], "big")


def _short_id(randomness: str, system: str, candidate: int) -> str:
    return hashlib.sha256(
        f"{DERIVATION_DOMAIN}|{randomness}|{system}|id|{candidate}".encode()
    ).hexdigest()[:10]


def _world_parameter_key(record: dict[str, Any]) -> tuple[Any, ...]:
    return tuple(record[key] for key in sorted(record) if key != "configuration_id")


def _file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _evogrid_filename(configuration_id: str, condition: str, seed: int) -> str:
    return f"evogrid-{configuration_id}-{condition}-seed-{seed}.alifetraj"


def _alien_filename(configuration_id: str, condition: str, seed: int) -> str:
    return f"alien-{configuration_id}-{condition}-seed-{seed}.alifetraj"


def _staging_directory(destination: Path) -> Path:
    if destination.exists():
        raise FileExistsError(f"refusing to overwrite output directory: {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    return Path(
        tempfile.mkdtemp(prefix=f".{destination.name}.", dir=destination.parent)
    )


def _publish_staging(staging: Path, destination: Path) -> None:
    try:
        os.rename(staging, destination)
    except FileExistsError as error:
        raise FileExistsError(
            f"refusing to overwrite output directory: {destination}"
        ) from error


def _qualification_report(summary: dict[str, Any]) -> str:
    failed = [check for check in summary["checks"] if not check["passed"]]
    lines = [
        "# Frozen cross-system causal qualification",
        "",
        "This tuning-withheld cohort was derived from a future public randomness beacon after the implementation and gates were frozen.",
        "",
        f"- Evaluated pairs: {summary['evaluated_pair_count']} / {summary['expected_pair_count']}",
        f"- Frozen gates passed: {summary['passed_check_count']} / {len(summary['checks'])}",
        f"- Scientific payload SHA-256: `{summary['scientific_payload_sha256']}`",
        "",
        "## Gates",
        "",
    ]
    if failed:
        lines.extend(
            f"- FAIL `{check['check_id']}`: {check['detail']}" for check in failed
        )
    else:
        lines.append("No frozen gate failed.")
    lines.extend(
        [
            "",
            "## Claim boundary",
            "",
            summary["claim_scope"].capitalize() + ".",
            "Absolute values are never used to rank EvoGrid against Alien Garden.",
            "",
        ]
    )
    return "\n".join(lines)
