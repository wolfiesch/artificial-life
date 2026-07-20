"""Alien Garden producer for the public cross-system qualification contract."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
from pathlib import Path
from typing import Any

from .batch import run_matched_cohort
from .integration import export_run_artifact
from .trajectory import artifact_sha256

COHORT_SCHEMA = "cross-system-causal-qualification-cohort-v0.1"
SUMMARY_SCHEMA = "cross-system-alien-generation-v0.1"


def run_cross_system_qualification_cohort(
    cohort_path: str | Path, output: str | Path
) -> dict[str, Any]:
    """Generate Alien Garden evidence without importing the root metric project."""

    source = Path(cohort_path)
    cohort = json.loads(source.read_text(encoding="utf-8"))
    if not isinstance(cohort, dict) or cohort.get("schema_version") != COHORT_SCHEMA:
        raise ValueError("unsupported cross-system qualification cohort schema")
    alien = cohort.get("alien_garden")
    if not isinstance(alien, dict):
        raise ValueError("cohort manifest is missing alien_garden")
    destination = Path(output)
    if destination.exists():
        raise FileExistsError(f"refusing to overwrite output directory: {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(
        tempfile.mkdtemp(prefix=f".{destination.name}.", dir=destination.parent)
    )
    project = Path(__file__).resolve().parents[2]
    artifacts: list[dict[str, Any]] = []
    cohort_records: list[dict[str, Any]] = []
    try:
        for item in alien["configurations"]:
            config = _cohort_config(alien, item, project)
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                suffix=".json",
                prefix=".cross-qualification-",
                dir=staging,
                delete=False,
            ) as temporary:
                temporary.write(json.dumps(config, indent=2, sort_keys=True) + "\n")
                config_path = Path(temporary.name)
            try:
                cohort_output = staging / "cohorts" / item["configuration_id"]
                result = run_matched_cohort(
                    config_path, cohort_output, project_root=project
                )
            finally:
                config_path.unlink(missing_ok=True)
            summary = json.loads(result.summary_path.read_text(encoding="utf-8"))
            cohort_records.append(
                {
                    "configuration_id": item["configuration_id"],
                    "cohort_id": result.cohort_id,
                    "summary_sha256": _file_sha256(result.summary_path),
                }
            )
            for run in summary["runs"]:
                if run["condition"] not in {
                    "uncoupled_control",
                    "static_consumable_resource",
                    "dynamic_consumable_resource",
                }:
                    continue
                source_run = cohort_output / run["artifact"]
                filename = _filename(
                    item["configuration_id"], run["condition"], int(run["seed"])
                )
                exchange = staging / "exchange" / filename
                export_run_artifact(source_run, exchange)
                artifacts.append(
                    {
                        "configuration_id": item["configuration_id"],
                        "condition_id": run["condition"],
                        "seed": run["seed"],
                        "source_run_sha256": run["artifact_sha256"],
                        "artifact": f"exchange/{filename}",
                        "artifact_sha256": artifact_sha256(exchange),
                    }
                )
        summary_document: dict[str, Any] = {
            "schema_version": SUMMARY_SCHEMA,
            "cohort_manifest_sha256": cohort["cohort_manifest_sha256"],
            "configuration_count": len(alien["configurations"]),
            "artifact_count": len(artifacts),
            "cohorts": cohort_records,
            "artifacts": artifacts,
        }
        summary_document["scientific_payload_sha256"] = _canonical_hash(
            summary_document
        )
        (staging / "summary.json").write_text(
            json.dumps(summary_document, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        os.rename(staging, destination)
        return summary_document
    except Exception:
        shutil.rmtree(staging, ignore_errors=True)
        raise


def _cohort_config(
    alien: dict[str, Any], item: dict[str, Any], project: Path
) -> dict[str, Any]:
    parameters = item["ecology_parameters"]
    fixed = alien["fixed_parameters"]
    activation = int(parameters["coupling_activation_step"])
    common = {
        "schema_version": "alien-garden-resource-ecology-v0.1",
        "resource": fixed["resource"],
        "input_schedule": [
            {
                "step": int(fixed["input_step"]),
                "amount_per_cell": float(parameters["input_amount_per_cell"]),
            }
        ],
        "capacity": float(fixed["capacity"]),
        "coupling_activation_step": activation,
    }

    def ecology(
        condition: str,
        *,
        consumable: bool,
        regeneration: float = 0.0,
        loss: float = 0.0,
        consumption: float = 0.0,
        growth: float = 0.0,
        growth_cap: float = 0.0,
    ) -> dict[str, Any]:
        return {
            **common,
            "condition": condition,
            "consumable": consumable,
            "regeneration_rate": regeneration,
            "loss_rate": loss,
            "consumption_rate": consumption,
            "matter_growth_rate": growth,
            "matter_growth_cap": growth_cap,
        }

    consumption = float(parameters["consumption_rate"])
    growth = float(parameters["matter_growth_rate"])
    growth_cap = float(parameters["matter_growth_cap"])
    conditions = [
        {
            "name": "uncoupled_control",
            "ecology": ecology("uncoupled_control", consumable=False),
        },
        {
            "name": "inert_resource",
            "ecology": ecology("inert_resource", consumable=False),
        },
        {
            "name": "static_consumable_resource",
            "ecology": ecology(
                "static_consumable_resource",
                consumable=True,
                consumption=consumption,
                growth=growth,
                growth_cap=growth_cap,
            ),
        },
        {
            "name": "dynamic_consumable_resource",
            "ecology": ecology(
                "dynamic_consumable_resource",
                consumable=True,
                regeneration=float(parameters["regeneration_rate"]),
                loss=float(parameters["loss_rate"]),
                consumption=consumption,
                growth=growth,
                growth_cap=growth_cap,
            ),
        },
    ]
    return {
        "schema_version": "alien-garden-matched-cohort-config-v0.2",
        "name": item["configuration_id"],
        "case": str((project / "configs/reference_world.json").resolve()),
        "metric_declaration": str(
            (project / "configs/pattern_persistence_metrics_v0.1.json").resolve()
        ),
        "steps": int(alien["steps"]),
        "checkpoints": list(alien["expected_steps"]),
        "seeds": list(item["seeds"]),
        "conditions": conditions,
    }


def _filename(configuration_id: str, condition: str, seed: int) -> str:
    return f"alien-{configuration_id}-{condition}-seed-{seed}.alifetraj"


def _canonical_hash(value: Any) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def _file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()
