"""Source-bound descriptive analysis for matched Alien Garden ecology cohorts."""

from __future__ import annotations

import hashlib
import json
import math
import os
import shutil
import tempfile
from pathlib import Path
from typing import Any, Mapping

from ._version import __version__
from .batch import COHORT_SUMMARY_SCHEMA
from .lineage import (
    LINEAGE_SUFFIX,
    LineageObservationSpec,
    observe_run_lineage,
    write_lineage_observation,
)
from .run_artifact import read_run_artifact
from .trajectory import artifact_sha256

ECOLOGY_ANALYSIS_SCHEMA = "alien-garden-ecology-analysis-v0.1"
PROOF_BOUNDARY = (
    "descriptive matched-seed resource, matter, and checkpoint-component evidence; "
    "not organism identity, fitness, reproduction, heredity, adaptation, evolution, "
    "or open-endedness evidence"
)


def analyze_ecology_cohort(
    summary_path: str | Path,
    lineage_specification: LineageObservationSpec,
    output_directory: str | Path,
) -> Path:
    """Validate one cohort and publish an immutable descriptive analysis bundle."""

    source = Path(summary_path)
    summary = _load_summary(source)
    destination = Path(output_directory)
    if destination.exists():
        raise FileExistsError(f"refusing to overwrite ecology analysis: {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = Path(
        tempfile.mkdtemp(prefix=f".{destination.name}.", dir=destination.parent)
    )
    try:
        lineage_directory = temporary / "lineage"
        lineage_directory.mkdir()
        records = []
        for declared in summary["runs"]:
            artifact_path = (source.parent / declared["artifact"]).resolve()
            actual_sha256 = artifact_sha256(artifact_path)
            if actual_sha256 != declared["artifact_sha256"]:
                raise ValueError("cohort run artifact hash does not match its summary")
            run = read_run_artifact(artifact_path)
            if (
                run.spec.run_id != declared["run_id"]
                or run.spec.condition != declared["condition"]
                or run.spec.seed != declared["seed"]
            ):
                raise ValueError("cohort run identity does not match its summary")
            observation = observe_run_lineage(artifact_path, lineage_specification)
            lineage_name = f"{run.spec.run_id}{LINEAGE_SUFFIX}"
            lineage_path = write_lineage_observation(
                lineage_directory / lineage_name, observation
            )
            records.append(
                _run_record(
                    run,
                    declared_artifact=str(declared["artifact"]),
                    artifact_sha256_value=actual_sha256,
                    lineage_artifact=f"lineage/{lineage_name}",
                    lineage_sha256=artifact_sha256(lineage_path),
                    split_candidate_count=len(observation.split_candidates),
                    phenotypic_resemblance_count=sum(
                        item.phenotypic_resemblance_observed
                        for item in observation.heredity_assessments
                    ),
                )
            )
        _validate_complete_matrix(summary, records)
        analysis = {
            "schema_version": ECOLOGY_ANALYSIS_SCHEMA,
            "analysis_implementation": {
                "alien_garden_version": __version__,
                "ecology_analysis_source_sha256": _file_sha256(Path(__file__)),
                "lineage_source_sha256": _file_sha256(
                    Path(__file__).with_name("lineage.py")
                ),
            },
            "cohort_id": summary["cohort_id"],
            "source_summary": source.name,
            "source_summary_sha256": artifact_sha256(source),
            "lineage_specification_sha256": lineage_specification.sha256,
            "matched_seeds": summary["matched_seeds"],
            "conditions": summary["conditions"],
            "pre_coupling_matter_identity": summary["pre_coupling_matter_identity"],
            "run_count": len(records),
            "runs": sorted(records, key=lambda item: (item["seed"], item["condition"])),
            "condition_summary": _condition_summary(summary, records),
            "paired_differences_vs_uncoupled": _paired_differences(summary, records),
            "validation": {
                "all_artifact_hashes_match": True,
                "all_resource_capacities_respected": all(
                    item["resource_capacity_respected"] for item in records
                ),
                "all_matter_equations_present": all(
                    item["matter_accounting_complete"] for item in records
                ),
                "maximum_absolute_resource_residual": max(
                    item["maximum_absolute_resource_residual"] for item in records
                ),
                "maximum_absolute_matter_residual": max(
                    item["maximum_absolute_matter_residual"] for item in records
                ),
                "maximum_absolute_transport_residual": max(
                    item["maximum_absolute_transport_residual"] for item in records
                ),
            },
            "claim_wording": (
                "descriptive paired evidence from the declared seeds; no tuned "
                "significance threshold or biological claim"
            ),
            "reproduction_supported": False,
            "heredity_supported": False,
            "proof_boundary": PROOF_BOUNDARY,
        }
        report = temporary / "analysis.json"
        report.write_bytes(_canonical_json(analysis))
        os.rename(temporary, destination)
        return destination / report.name
    except Exception:
        shutil.rmtree(temporary, ignore_errors=True)
        raise


def _load_summary(path: Path) -> dict[str, Any]:
    try:
        values = json.loads(path.read_bytes())
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError("cohort summary must contain UTF-8 JSON") from error
    expected = {
        "schema_version",
        "cohort_id",
        "matched_seeds",
        "conditions",
        "metric_declaration_sha256",
        "pre_coupling_matter_identity",
        "runs",
    }
    if not isinstance(values, dict) or set(values) != expected:
        raise ValueError("cohort summary has unexpected or missing keys")
    if values["schema_version"] != COHORT_SUMMARY_SCHEMA:
        raise ValueError("unsupported cohort summary schema_version")
    if values["pre_coupling_matter_identity"] is not True:
        raise ValueError("ecology analysis requires pre-coupling matter identity")
    if not isinstance(values["runs"], list) or not values["runs"]:
        raise ValueError("cohort summary requires run records")
    return values


def _run_record(
    run,
    *,
    declared_artifact: str,
    artifact_sha256_value: str,
    lineage_artifact: str,
    lineage_sha256: str,
    split_candidate_count: int,
    phenotypic_resemblance_count: int,
) -> dict[str, Any]:
    equations = run.equations
    resource = run.spec.ecology.resource
    account = run.accounting.accounts[resource]
    matter_complete = all(item.matter_accounting_available for item in equations)
    return {
        "run_id": run.spec.run_id,
        "condition": run.spec.condition,
        "seed": run.spec.seed,
        "artifact": declared_artifact,
        "artifact_sha256": artifact_sha256_value,
        "lineage_artifact": lineage_artifact,
        "lineage_sha256": lineage_sha256,
        "initial_matter_total": run.metrics.initial_mass,
        "final_matter_total": run.metrics.final_mass,
        "matter_persistence_ratio": run.metrics.mass_persistence_ratio,
        "resource_input_total": account.inputs,
        "resource_regeneration_total": account.regeneration,
        "resource_consumption_total": account.consumed,
        "resource_loss_total": account.lost,
        "final_resource_total": account.final,
        "matter_growth_total": sum(
            item.matter_growth_total or 0.0 for item in equations
        ),
        "matter_metabolic_cost_total": sum(
            item.matter_metabolic_cost_total or 0.0 for item in equations
        ),
        "resource_capacity": run.spec.ecology.capacity,
        "resource_capacity_respected": all(
            float(state.field.max(initial=0.0)) <= run.spec.ecology.capacity + 1e-7
            for state in run.resource_states
        ),
        "matter_accounting_complete": matter_complete,
        "maximum_absolute_resource_residual": max(
            abs(item.residual) for item in equations
        ),
        "maximum_absolute_matter_residual": max(
            abs(item.matter_residual or 0.0) for item in equations
        ),
        "maximum_absolute_transport_residual": max(
            abs(item.matter_transport_residual or 0.0) for item in equations
        ),
        "split_candidate_count": split_candidate_count,
        "phenotypic_resemblance_count": phenotypic_resemblance_count,
        "reproduction_supported": False,
        "heredity_supported": False,
    }


def _validate_complete_matrix(
    summary: Mapping[str, Any], records: list[dict[str, Any]]
) -> None:
    expected = {
        (int(seed), str(condition))
        for seed in summary["matched_seeds"]
        for condition in summary["conditions"]
    }
    actual = {(item["seed"], item["condition"]) for item in records}
    if actual != expected or len(actual) != len(records):
        raise ValueError("cohort analysis requires one run per seed and condition")


def _condition_summary(
    summary: Mapping[str, Any], records: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    result = []
    for condition in summary["conditions"]:
        selected = [item for item in records if item["condition"] == condition]
        result.append(
            {
                "condition": condition,
                "run_count": len(selected),
                "mean_matter_persistence_ratio": _mean(
                    item["matter_persistence_ratio"] for item in selected
                ),
                "mean_final_resource_total": _mean(
                    item["final_resource_total"] for item in selected
                ),
                "mean_resource_consumption_total": _mean(
                    item["resource_consumption_total"] for item in selected
                ),
                "mean_matter_growth_total": _mean(
                    item["matter_growth_total"] for item in selected
                ),
                "mean_matter_metabolic_cost_total": _mean(
                    item["matter_metabolic_cost_total"] for item in selected
                ),
                "split_candidate_count": sum(
                    item["split_candidate_count"] for item in selected
                ),
                "phenotypic_resemblance_count": sum(
                    item["phenotypic_resemblance_count"] for item in selected
                ),
            }
        )
    return result


def _paired_differences(
    summary: Mapping[str, Any], records: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    indexed = {(item["seed"], item["condition"]): item for item in records}
    baseline_name = "uncoupled_control"
    if baseline_name not in summary["conditions"]:
        raise ValueError("ecology analysis requires an uncoupled control")
    result = []
    for condition in summary["conditions"]:
        persistence = []
        final_matter = []
        for seed in summary["matched_seeds"]:
            baseline = indexed[(seed, baseline_name)]
            treatment = indexed[(seed, condition)]
            persistence.append(
                treatment["matter_persistence_ratio"]
                - baseline["matter_persistence_ratio"]
            )
            final_matter.append(
                treatment["final_matter_total"] - baseline["final_matter_total"]
            )
        result.append(
            {
                "condition": condition,
                "baseline": baseline_name,
                "per_seed_matter_persistence_ratio": persistence,
                "mean_matter_persistence_ratio": _mean(persistence),
                "per_seed_final_matter_total": final_matter,
                "mean_final_matter_total": _mean(final_matter),
            }
        )
    return result


def _mean(values) -> float:
    collected = tuple(float(value) for value in values)
    if not collected or any(not math.isfinite(value) for value in collected):
        raise ValueError("analysis means require finite values")
    return sum(collected) / len(collected)


def _canonical_json(values: Mapping[str, Any]) -> bytes:
    return (
        json.dumps(values, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
        + "\n"
    ).encode("utf-8")


def _file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()
