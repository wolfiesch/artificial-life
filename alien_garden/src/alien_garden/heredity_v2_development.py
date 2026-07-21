"""No-clobber stress cohort for the disclosed heredity v0.2 mechanism."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
from dataclasses import replace
from pathlib import Path
from typing import Any, Mapping

from .functional_heritage import FunctionalHeritageSpec
from .heredity import HeritableParameterSpec
from .identity_v2 import DominantIdentityTrackingSpec
from .lineage import LineageObservationSpec
from .natural_functional import NaturalFunctionalRunSpec
from .natural_functional_v2 import simulate_natural_functional_case_v2
from .natural_functional_v2_artifact import (
    artifact_sha256,
    write_natural_functional_v2_artifact,
)

HEREDITY_V2_DEVELOPMENT_COHORT_SCHEMA = (
    "alien-garden-heredity-v0.2-development-cohort-v0.1"
)
HEREDITY_V2_DEVELOPMENT_COMPARISON_SCHEMA = (
    "alien-garden-heredity-v0.2-development-comparison-v0.1"
)


def _canonical_json(values: object) -> bytes:
    return (
        json.dumps(values, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
        + "\n"
    ).encode("utf-8")


def _sha256(values: object) -> str:
    return hashlib.sha256(_canonical_json(values)).hexdigest()


def run_heredity_v2_development_cohort(
    *,
    cohort: Mapping[str, Any],
    base_case_document: bytes,
    run_specification: NaturalFunctionalRunSpec,
    functional_specification: FunctionalHeritageSpec,
    parameter_specification: HeritableParameterSpec,
    identity_specification: DominantIdentityTrackingSpec,
    lineage_specification: LineageObservationSpec,
    output: str | Path,
    steps: int,
) -> dict[str, Any]:
    """Run every already-known case and preserve outcomes without replacement."""

    configurations = _validate_cohort(cohort)
    if steps <= 0:
        raise ValueError("development cohort steps must be positive")
    destination = Path(output)
    if destination.exists():
        raise FileExistsError(
            f"refusing to overwrite heredity v0.2 development cohort: {destination}"
        )
    run_spec = replace(
        run_specification,
        steps=steps,
        checkpoints=tuple(
            sorted(
                {
                    0,
                    steps,
                    *(step for step in run_specification.checkpoints if step <= steps),
                }
            )
        ),
    )
    destination.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(
        tempfile.mkdtemp(prefix=f".{destination.name}.", dir=destination.parent)
    )
    try:
        cases_directory = staging / "cases"
        artifacts_directory = staging / "artifacts"
        cases_directory.mkdir()
        artifacts_directory.mkdir()
        records = []
        for configuration in configurations:
            case_document = _build_development_case(
                base_case_document, run_spec, configuration
            )
            case_path = cases_directory / f"{configuration['configuration_id']}.json"
            case_path.write_bytes(case_document)
            record: dict[str, Any] = {
                "configuration_id": configuration["configuration_id"],
                "case_sha256": hashlib.sha256(case_document).hexdigest(),
                "initial_seed": configuration["initial_seed"],
                "mutation_seed": configuration["mutation_seed"],
            }
            try:
                case_run_spec = replace(
                    run_spec, mutation_seed=int(configuration["mutation_seed"])
                )
                result = simulate_natural_functional_case_v2(
                    case_document=case_document,
                    run_specification=case_run_spec,
                    functional_specification=functional_specification,
                    parameter_specification=parameter_specification,
                    identity_specification=identity_specification,
                    lineage_specification=lineage_specification,
                )
                artifact_path = artifacts_directory / (
                    f"{configuration['configuration_id']}.agheredity2"
                )
                write_natural_functional_v2_artifact(
                    artifact_path,
                    result=result,
                    case_document=case_document,
                    run_specification=case_run_spec,
                    functional_specification=functional_specification,
                    parameter_specification=parameter_specification,
                    identity_specification=identity_specification,
                    lineage_specification=lineage_specification,
                )
                record.update(
                    {
                        "status": "completed",
                        "artifact": f"artifacts/{artifact_path.name}",
                        "artifact_sha256": artifact_sha256(artifact_path),
                        "run_id": result.run_id,
                        "summary": result.summary,
                    }
                )
            except (RuntimeError, ValueError) as error:
                record.update({"status": "error", "error": str(error)})
            records.append(record)

        completed = [item for item in records if item["status"] == "completed"]
        clean_depth_three = [
            item
            for item in completed
            if item["summary"]["maximum_generation_depth"] >= 3
            and item["summary"]["accepted_merge_or_complex_edge_count"] == 0
            and item["summary"]["ambiguous_parent_decision_count"] == 0
        ]
        payload = {
            "source_cohort_sha256": _sha256(cohort),
            "source_configuration_count": len(configurations),
            "steps": steps,
            "run_specification": run_spec.to_dict(),
            "functional_specification_sha256": functional_specification.sha256,
            "parameter_specification_sha256": parameter_specification.sha256,
            "identity_specification_sha256": identity_specification.sha256,
            "lineage_specification_sha256": lineage_specification.sha256,
            "runs": records,
            "aggregate": {
                "completed_run_count": len(completed),
                "error_run_count": len(records) - len(completed),
                "split_bearing_run_count": sum(
                    item["summary"]["split_event_count"] > 0 for item in completed
                ),
                "depth_three_run_count": sum(
                    item["summary"]["maximum_generation_depth"] >= 3
                    for item in completed
                ),
                "clean_depth_three_run_count": len(clean_depth_three),
                "clean_depth_three_configuration_ids": sorted(
                    item["configuration_id"] for item in clean_depth_three
                ),
                "total_split_event_count": sum(
                    item["summary"]["split_event_count"] for item in completed
                ),
                "total_split_child_count": sum(
                    item["summary"]["split_child_count"] for item in completed
                ),
                "accepted_merge_or_complex_edge_count": sum(
                    item["summary"]["accepted_merge_or_complex_edge_count"]
                    for item in completed
                ),
                "ambiguous_parent_decision_count": sum(
                    item["summary"]["ambiguous_parent_decision_count"]
                    for item in completed
                ),
            },
            "development_only": True,
            "known_outcome_derived_cases": True,
            "candidate_replacement": False,
            "natural_reproduction_or_heredity_supported": False,
            "proof_boundary": (
                "stress test over the already-observed v0.1 cohort; useful for "
                "development but never an unseen v0.2 qualification"
            ),
        }
        summary = {
            "schema_version": HEREDITY_V2_DEVELOPMENT_COHORT_SCHEMA,
            **payload,
            "scientific_payload_sha256": _sha256(payload),
        }
        (staging / "summary.json").write_bytes(_canonical_json(summary))
        (staging / "source_cohort.json").write_bytes(_canonical_json(cohort))
        os.rename(staging, destination)
        return summary
    except Exception:
        shutil.rmtree(staging, ignore_errors=True)
        raise


def compare_heredity_v2_development_cohorts(
    first: str | Path, second: str | Path
) -> dict[str, Any]:
    """Compare complete summaries and artifact hashes from independent runs."""

    left = Path(first)
    right = Path(second)
    first_summary = _read_summary(left / "summary.json")
    second_summary = _read_summary(right / "summary.json")
    first_artifacts = _artifact_hashes(left)
    second_artifacts = _artifact_hashes(right)
    return {
        "schema_version": HEREDITY_V2_DEVELOPMENT_COMPARISON_SCHEMA,
        "scientific_payloads_match": (
            first_summary["scientific_payload_sha256"]
            == second_summary["scientific_payload_sha256"]
        ),
        "artifact_hashes_match": first_artifacts == second_artifacts,
        "first_artifacts": first_artifacts,
        "second_artifacts": second_artifacts,
    }


def write_heredity_v2_development_comparison(
    path: str | Path, report: Mapping[str, Any]
) -> Path:
    """Write one comparison without replacing earlier evidence."""

    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    try:
        with destination.open("xb") as handle:
            handle.write(_canonical_json(report))
    except FileExistsError as error:
        raise FileExistsError(
            f"refusing to overwrite heredity v0.2 comparison: {destination}"
        ) from error
    return destination


def _read_summary(path: Path) -> dict[str, Any]:
    try:
        values = json.loads(path.read_bytes())
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError(
            "development cohort summary must contain UTF-8 JSON"
        ) from error
    if (
        not isinstance(values, dict)
        or values.get("schema_version") != HEREDITY_V2_DEVELOPMENT_COHORT_SCHEMA
        or values.get("scientific_payload_sha256")
        != _sha256(
            {
                key: value
                for key, value in values.items()
                if key not in {"schema_version", "scientific_payload_sha256"}
            }
        )
    ):
        raise ValueError("development cohort summary is unsupported or inconsistent")
    return values


def _artifact_hashes(directory: Path) -> dict[str, str]:
    return {
        path.name: artifact_sha256(path)
        for path in sorted((directory / "artifacts").glob("*.agheredity2"))
    }


def _validate_cohort(cohort: Mapping[str, Any]) -> tuple[dict[str, Any], ...]:
    configurations = cohort.get("configurations")
    if not isinstance(configurations, list) or not configurations:
        raise ValueError("development source cohort must contain configurations")
    required = {
        "configuration_id",
        "initial_seed",
        "mutation_seed",
        "case_parameters",
    }
    if any(
        not isinstance(item, dict) or not required.issubset(item)
        for item in configurations
    ):
        raise ValueError("development source configuration is incomplete")
    identifiers = [str(item["configuration_id"]) for item in configurations]
    if len(set(identifiers)) != len(identifiers):
        raise ValueError("development source configuration ids must be unique")
    return tuple(dict(item) for item in configurations)


def _build_development_case(
    base_document: bytes,
    run_specification: NaturalFunctionalRunSpec,
    configuration: Mapping[str, Any],
) -> bytes:
    try:
        values = json.loads(base_document)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError("development base case must contain UTF-8 JSON") from error
    parameters = configuration["case_parameters"]
    expected_parameters = {
        "initial_state.amplitude",
        "rule.concentration_threshold",
        "rule.temperature",
    }
    if not isinstance(parameters, dict) or set(parameters) != expected_parameters:
        raise ValueError("development case parameters do not match the declared axes")
    values["case_id"] = str(configuration["configuration_id"])
    values["initial_state"]["seed"] = int(configuration["initial_seed"])
    values["initial_state"]["amplitude"] = float(parameters["initial_state.amplitude"])
    values["rule"]["concentration_threshold"] = float(
        parameters["rule.concentration_threshold"]
    )
    values["rule"]["temperature"] = float(parameters["rule.temperature"])
    values["run"] = {
        "steps": run_specification.steps,
        "checkpoints": list(run_specification.checkpoints),
        "expected_sha256": {
            str(step): "0" * 64 for step in run_specification.checkpoints
        },
    }
    values["generated"] = {
        "schema_version": "alien-garden-heredity-v0.2-development-case-v0.1",
        "configuration_id": configuration["configuration_id"],
        "case_parameters": dict(parameters),
        "initial_seed": configuration["initial_seed"],
        "mutation_seed": configuration["mutation_seed"],
        "known_outcome_derived_case": True,
        "expected_sha256_status": "derived_only_after_execution",
    }
    return _canonical_json(values)
