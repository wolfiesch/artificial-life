"""Beacon-derived, tuning-withheld visual robustness qualification."""

from __future__ import annotations

import hashlib
import json
import subprocess
import urllib.request
from dataclasses import asdict, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .artifacts import (
    environment_record,
    prepare_output,
    result_record,
    write_json,
    write_trajectory,
)
from .evaluate import score_all
from .evogrid import (
    CONDITIONS,
    DEVELOPMENT_WORLD_CONFIGS,
    EVOGRID_VERSION,
    EXPECTED_LABELS,
    SAMPLE_STEPS,
    EvoGridWorldConfig,
    run_evogrid_condition,
)
from .hashing import canonical_json_sha256
from .integrity import genealogy_integrity_check
from .metrics.clip import (
    CLIP_MODEL_ID,
    CLIP_MODEL_REVISION,
    CLIP_PREPROCESSING_ID,
    AsalClipHistoricalNovelty,
)
from .metrics.dino import DINO_MODEL_ID, DINO_MODEL_REVISION, DinoV2HistoricalNovelty
from .transforms import APPEARANCE_PANEL_ID, APPEARANCE_TRANSFORMS, build_appearance_panel
from .visual_evaluate import (
    CROSS_RENDER_RANK_CORRELATION_MIN,
    MILD_RANK_CORRELATION_MIN,
    MILD_STANDARDIZED_CHANGE_MAX,
    build_transform_analysis,
    visual_checks,
)

QUALIFICATION_SCHEMA_VERSION = "visual-qualification-v0.1"
COHORT_DERIVATION_DOMAIN = "amst-visual-qualification-cohort-v0.1"


def _read_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"expected a JSON object: {path}")
    return value


def _file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _draw(randomness: str, candidate: int, field: str) -> int:
    payload = f"{COHORT_DERIVATION_DOMAIN}|{randomness}|{candidate}|{field}"
    return int.from_bytes(hashlib.sha256(payload.encode("utf-8")).digest()[:8], "big")


def derive_qualification_cohort(
    freeze: dict[str, Any], beacon: dict[str, Any]
) -> dict[str, Any]:
    """Derive every world and seed without performance-based replacement."""

    cohort = freeze["cohort"]
    values = cohort["parameter_values"]
    configuration_count = int(cohort["configuration_count"])
    seeds_per_configuration = int(cohort["seeds_per_configuration"])
    randomness = str(beacon["randomness"])
    configurations: list[dict[str, Any]] = []
    seen_parameters: set[tuple[Any, ...]] = set()
    seen_seeds: set[int] = set()
    candidate = 0
    while len(configurations) < configuration_count:
        selected = {
            field: options[_draw(randomness, candidate, field) % len(options)]
            for field, options in values.items()
        }
        parameter_key = tuple(selected[field] for field in sorted(selected))
        if parameter_key in seen_parameters:
            candidate += 1
            continue
        seen_parameters.add(parameter_key)
        pre_shift_target = int(selected["pre_shift_target"])
        target_delta = int(selected.pop("target_delta"))
        config_digest = hashlib.sha256(
            f"{randomness}|configuration|{candidate}".encode("utf-8")
        ).hexdigest()[:10]
        configuration_id = (
            f"qualification_{len(configurations):02d}_{config_digest}"
        )
        world_config = EvoGridWorldConfig(
            configuration_id=configuration_id,
            shift_step=int(selected["shift_step"]),
            pre_shift_target=pre_shift_target,
            post_shift_target=pre_shift_target + target_delta,
            reward_sigma=float(selected["reward_sigma"]),
            selection_power=float(selected["selection_power"]),
            step_mutation_rate_multiplier=float(
                selected["step_mutation_rate_multiplier"]
            ),
            initial_center=pre_shift_target,
            initial_radius=int(cohort["initial_radius"]),
        )
        seeds = []
        for seed_slot in range(seeds_per_configuration):
            seed = 1 + (
                _draw(randomness, candidate, f"seed_{seed_slot}")
                % int(cohort["maximum_seed"])
            )
            if seed in seen_seeds:
                raise ValueError("derived seed collision; frozen derivation must not retry")
            seen_seeds.add(seed)
            seeds.append(seed)
        configurations.append(
            {
                "configuration_index": len(configurations),
                "candidate_index": candidate,
                "world_config": asdict(world_config),
                "seeds": seeds,
            }
        )
        candidate += 1

    manifest = {
        "schema_version": "visual-qualification-cohort-v0.1",
        "derivation_domain": COHORT_DERIVATION_DOMAIN,
        "lane": freeze["lane"],
        "freeze_manifest_sha256": canonical_json_sha256(freeze),
        "beacon_chain_hash": beacon["chain_hash"],
        "beacon_round": beacon["round"],
        "beacon_randomness": randomness,
        "configuration_count": configuration_count,
        "seeds_per_configuration": seeds_per_configuration,
        "configurations": configurations,
        "performance_based_filtering": False,
    }
    manifest["cohort_manifest_sha256"] = canonical_json_sha256(manifest)
    return manifest


def verify_beacon_record(
    freeze: dict[str, Any], beacon: dict[str, Any]
) -> list[dict[str, Any]]:
    declaration = freeze["beacon"]
    signature = str(beacon.get("signature", ""))
    randomness = str(beacon.get("randomness", ""))
    try:
        derived_randomness = hashlib.sha256(bytes.fromhex(signature)).hexdigest()
    except ValueError:
        derived_randomness = "invalid_hex"
    relay_responses = beacon.get("relay_responses", [])
    return [
        {
            "check_id": "beacon_chain_and_round_match_freeze",
            "passed": (
                beacon.get("chain_hash") == declaration["chain_hash"]
                and beacon.get("round") == declaration["target_round"]
            ),
            "detail": (
                f"chain={beacon.get('chain_hash')} round={beacon.get('round')}"
            ),
        },
        {
            "check_id": "beacon_signature_binds_randomness",
            "passed": derived_randomness == randomness,
            "detail": f"derived_randomness={derived_randomness}",
        },
        {
            "check_id": "beacon_relays_agree",
            "passed": (
                len(relay_responses) == len(declaration["relays"])
                and all(
                    response.get("round") == beacon.get("round")
                    and response.get("randomness") == randomness
                    and response.get("signature") == signature
                    for response in relay_responses
                )
            ),
            "detail": f"agreeing_relays={len(relay_responses)}",
        },
    ]


def fetch_beacon_record(freeze: dict[str, Any]) -> dict[str, Any]:
    """Fetch one already-published frozen drand round from every declared relay."""

    declaration = freeze["beacon"]
    chain_hash = str(declaration["chain_hash"])
    target_round = int(declaration["target_round"])
    responses = []
    for relay in declaration["relays"]:
        url = f"{str(relay).rstrip('/')}/{chain_hash}/public/{target_round}"
        request = urllib.request.Request(url, headers={"User-Agent": "amst/0.1"})
        with urllib.request.urlopen(request, timeout=20) as response:
            payload = json.loads(response.read())
        responses.append(
            {
                "relay": relay,
                "round": int(payload["round"]),
                "randomness": str(payload["randomness"]),
                "signature": str(payload["signature"]),
            }
        )
    first = responses[0]
    record = {
        "schema_version": "drand-beacon-record-v0.1",
        "chain_hash": chain_hash,
        "round": first["round"],
        "randomness": first["randomness"],
        "signature": first["signature"],
        "relay_responses": responses,
        "retrieved_at_utc": datetime.now(UTC).isoformat(),
        "verification_scope": (
            "three_https_relays_agree_and_randomness_equals_sha256_signature; "
            "BLS signature not independently verified"
        ),
    }
    checks = verify_beacon_record(freeze, record)
    if not all(check["passed"] for check in checks):
        raise ValueError(f"beacon verification failed: {checks}")
    record["beacon_record_sha256"] = canonical_json_sha256(record)
    return record


def runtime_freeze_checks(
    freeze: dict[str, Any], repository: Path
) -> list[dict[str, Any]]:
    expected_files = freeze["frozen_files"]
    mismatches = {
        relative: {
            "expected": expected,
            "actual": _file_sha256(repository / relative),
        }
        for relative, expected in expected_files.items()
        if _file_sha256(repository / relative) != expected
    }
    expected_metrics = freeze["metrics"]
    observed_metrics = [
        {
            "metric_id": "dinov2_asal_historical_novelty",
            "metric_version": f"0.1.0-{DINO_MODEL_REVISION[:8]}",
            "model_id": DINO_MODEL_ID,
            "model_revision": DINO_MODEL_REVISION,
            "preprocessing_id": "transformers_auto_image_processor_torchvision",
            "score_direction": "higher",
        },
        {
            "metric_id": "asal_clip_historical_novelty",
            "metric_version": f"0.1.0-{CLIP_MODEL_REVISION[:8]}",
            "model_id": CLIP_MODEL_ID,
            "model_revision": CLIP_MODEL_REVISION,
            "preprocessing_id": CLIP_PREPROCESSING_ID,
            "score_direction": "higher",
        },
    ]
    policy = freeze["policy_thresholds"]
    policy_matches = policy == {
        "mild_standardized_change_absolute_max_exclusive": (
            MILD_STANDARDIZED_CHANGE_MAX
        ),
        "mild_rank_correlation_min_exclusive": MILD_RANK_CORRELATION_MIN,
        "cross_render_rank_correlation_min_exclusive": (
            CROSS_RENDER_RANK_CORRELATION_MIN
        ),
    }
    return [
        {
            "check_id": "frozen_file_hashes_match",
            "passed": not mismatches,
            "detail": f"mismatches={mismatches}",
        },
        {
            "check_id": "frozen_metric_contracts_match",
            "passed": observed_metrics == expected_metrics,
            "detail": f"metrics={len(observed_metrics)}",
        },
        {
            "check_id": "frozen_transform_and_simulator_versions_match",
            "passed": (
                freeze["appearance_panel_id"] == APPEARANCE_PANEL_ID
                and freeze["evogrid_version"] == EVOGRID_VERSION
                and freeze["sample_steps"] == list(SAMPLE_STEPS)
                and freeze["transform_count"] == len(APPEARANCE_TRANSFORMS)
            ),
            "detail": (
                f"panel={APPEARANCE_PANEL_ID} simulator={EVOGRID_VERSION}"
            ),
        },
        {
            "check_id": "frozen_policy_thresholds_match",
            "passed": policy_matches,
            "detail": f"policy={policy}",
        },
    ]


def freeze_commit_record(freeze_path: Path, repository: Path) -> dict[str, Any]:
    relative = freeze_path.resolve().relative_to(repository.resolve())
    output = subprocess.run(
        [
            "git",
            "-C",
            str(repository),
            "log",
            "-1",
            "--format=%H%n%ct",
            "--",
            str(relative),
        ],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.splitlines()
    if len(output) != 2:
        raise ValueError("freeze manifest must be committed before beacon retrieval")
    return {"commit": output[0], "commit_unix_time": int(output[1])}


def _build_sources(cohort_manifest: dict[str, Any]) -> tuple[Any, ...]:
    condition = next(item for item in CONDITIONS if item.condition_id == "evolving")
    sources = []
    for item in cohort_manifest["configurations"]:
        world_config = EvoGridWorldConfig(**item["world_config"])
        for seed in item["seeds"]:
            source = run_evogrid_condition(condition, int(seed), world_config)
            sources.append(
                replace(
                    source,
                    metadata={
                        **source.metadata,
                        "qualification_configuration_id": (
                            world_config.configuration_id
                        ),
                        "qualification_lane": cohort_manifest["lane"],
                        "qualification_beacon_round": cohort_manifest[
                            "beacon_round"
                        ],
                        "qualification_cohort_manifest_sha256": cohort_manifest[
                            "cohort_manifest_sha256"
                        ],
                    },
                )
            )
    return tuple(sources)


def _qualification_report(
    freeze: dict[str, Any],
    beacon: dict[str, Any],
    cohort: dict[str, Any],
    analysis: dict[str, Any],
    checks: list[dict[str, Any]],
) -> str:
    lines = [
        "# Beacon-derived visual qualification report",
        "",
        "This is a public-beacon-derived, tuning-withheld qualification run. It is not collaborator-hidden and it is not sealed confirmation.",
        "",
        "## Control boundary",
        "",
        f"- Lane: `{freeze['lane']}`",
        f"- drand chain: `{beacon['chain_hash']}`",
        f"- drand round: `{beacon['round']}`",
        f"- Cohort manifest: `{cohort['cohort_manifest_sha256']}`",
        f"- Independent units: {analysis['independent_unit_count']} world configurations",
        f"- Seeded sources per unit: {analysis['source_trajectories_per_unit']}",
        "- No configuration was removed or replaced based on its outcome.",
        "",
        "## Frozen policy results",
        "",
        "| Metric | Transform | Units | Standardized change | Rank correlation | Maximum rank shift | Result |",
        "|---|---|---:|---:|---:|---:|---|",
    ]
    for record in analysis["records"]:
        standardized = record["paired_standardized_mean_change"]
        correlation = record["cross_fixture_spearman"]
        lines.append(
            f"| `{record['metric_id']}` | `{record['transform_id']}` | "
            f"{record['pair_count']} | "
            f"{'—' if standardized is None else f'{standardized:.3f}'} | "
            f"{'—' if correlation is None else f'{correlation:.3f}'} | "
            f"{record['maximum_absolute_rank_shift']:.1f} | "
            f"{record['preliminary_development_policy_result']} |"
        )
    failed = [check for check in checks if not check["passed"]]
    lines.extend(
        [
            "",
            "## Experiment gates",
            "",
            f"Passed: {len(checks) - len(failed)} / {len(checks)}",
            "",
        ]
    )
    if failed:
        lines.extend(
            f"- FAIL `{check['check_id']}`: {check['detail']}" for check in failed
        )
    else:
        lines.append("No experiment-integrity gate failed.")
    lines.extend(
        [
            "",
            "## Interpretation boundary",
            "",
            "The future beacon prevented choosing these configurations after seeing their outcomes. The manifest became public after derivation, so this is stronger than an ordinary development rerun but weaker than a hidden collaborator-controlled evaluation or one-shot sealed confirmation.",
            "",
        ]
    )
    return "\n".join(lines)


def run_visual_qualification(
    output: Path,
    *,
    freeze_path: Path,
    beacon_path: Path,
    dino_cache_dir: Path,
    clip_cache_dir: Path,
    device: str = "auto",
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    repository = Path(__file__).resolve().parents[2]
    freeze = _read_json(freeze_path)
    beacon = _read_json(beacon_path)
    freeze_checks = runtime_freeze_checks(freeze, repository)
    beacon_checks = verify_beacon_record(freeze, beacon)
    if not all(check["passed"] for check in freeze_checks + beacon_checks):
        raise ValueError("frozen runtime or beacon record does not match declaration")
    commit_record = freeze_commit_record(freeze_path, repository)
    expected_publish_time = int(freeze["beacon"]["genesis_time"]) + (
        int(freeze["beacon"]["target_round"]) - 1
    ) * int(freeze["beacon"]["period_seconds"])
    timing_check = {
        "check_id": "freeze_commit_precedes_beacon_round",
        "passed": commit_record["commit_unix_time"] < expected_publish_time,
        "detail": (
            f"freeze_commit_time={commit_record['commit_unix_time']} "
            f"beacon_publish_time={expected_publish_time}"
        ),
    }
    if not timing_check["passed"]:
        raise ValueError("freeze manifest was not committed before beacon publication")

    prepare_output(output)
    cohort = derive_qualification_cohort(freeze, beacon)
    sources = _build_sources(cohort)
    trajectories = build_appearance_panel(sources)
    manifests = [write_trajectory(output, trajectory) for trajectory in trajectories]
    metrics = (
        DinoV2HistoricalNovelty(cache_dir=dino_cache_dir, device=device),
        AsalClipHistoricalNovelty(cache_dir=clip_cache_dir, device=device),
    )
    results = score_all(trajectories, metrics)
    analysis = build_transform_analysis(
        trajectories,
        results,
        unit_metadata_key="qualification_configuration_id",
    )
    checks = freeze_checks + beacon_checks + [timing_check]
    checks.extend(
        [
            {
                "check_id": "qualification_cohort_complete",
                "passed": (
                    len(cohort["configurations"])
                    == freeze["cohort"]["configuration_count"]
                    and len(sources)
                    == freeze["cohort"]["configuration_count"]
                    * freeze["cohort"]["seeds_per_configuration"]
                ),
                "detail": (
                    f"configurations={len(cohort['configurations'])} "
                    f"sources={len(sources)}"
                ),
            },
            {
                "check_id": "qualification_worlds_are_distinct_from_development",
                "passed": not (
                    {
                        item["world_config"]["configuration_id"]
                        for item in cohort["configurations"]
                    }
                    & {item.configuration_id for item in DEVELOPMENT_WORLD_CONFIGS}
                ),
                "detail": "configuration_ids_compared",
            },
            {
                "check_id": "qualification_positive_labels_hold",
                "passed": all(
                    all(
                        source.labels[key] == value
                        for key, value in EXPECTED_LABELS["evolving"].items()
                    )
                    for source in sources
                ),
                "detail": f"sources={len(sources)}",
            },
            genealogy_integrity_check(
                sources, conditions_without_genealogy=frozenset()
            ),
        ]
    )
    checks.extend(
        visual_checks(
            trajectories,
            results,
            len(metrics),
            {metric.metric_id: metric.score_direction for metric in metrics},
            len(sources),
            analysis,
        )
    )
    summary = {
        "schema_version": QUALIFICATION_SCHEMA_VERSION,
        "lane": freeze["lane"],
        "control_level": freeze["control_level"],
        "environment": environment_record(),
        "freeze_manifest_commit": commit_record,
        "freeze_manifest_sha256": canonical_json_sha256(freeze),
        "beacon_record_sha256": beacon["beacon_record_sha256"],
        "cohort_manifest_sha256": cohort["cohort_manifest_sha256"],
        "configuration_count": len(cohort["configurations"]),
        "seeds_per_configuration": freeze["cohort"]["seeds_per_configuration"],
        "source_trajectory_count": len(sources),
        "transform_count": len(APPEARANCE_TRANSFORMS),
        "visual_trajectory_count": len(trajectories),
        "metric_result_count": len(results),
        "ok_metric_result_count": sum(result.status == "ok" for result in results),
        "error_metric_result_count": sum(
            result.status == "error" for result in results
        ),
        "development_policy_pass_count": sum(
            record["preliminary_development_policy_result"] == "pass"
            for record in analysis["records"]
        ),
        "development_policy_fail_count": sum(
            record["preliminary_development_policy_result"] == "fail"
            for record in analysis["records"]
        ),
        "passed_check_count": sum(bool(check["passed"]) for check in checks),
        "failed_check_count": sum(not bool(check["passed"]) for check in checks),
        "fixture_manifest_hashes": {
            manifest["run_id"]: manifest["manifest_sha256"]
            for manifest in manifests
        },
    }
    summary["summary_sha256"] = canonical_json_sha256(summary)
    write_json(output / "freeze_manifest.json", freeze)
    write_json(output / "beacon.json", beacon)
    write_json(output / "cohort_manifest.json", cohort)
    write_json(output / "scores.json", [result_record(result) for result in results])
    write_json(output / "transform_analysis.json", analysis)
    write_json(output / "checks.json", checks)
    write_json(output / "summary.json", summary)
    (output / "report.md").write_text(
        _qualification_report(freeze, beacon, cohort, analysis, checks),
        encoding="utf-8",
    )
    return checks, summary
