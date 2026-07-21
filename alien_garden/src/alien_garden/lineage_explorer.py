"""Build a static, replay-only explorer for functional lineage evidence."""

from __future__ import annotations

import hashlib
import json
import shutil
import tempfile
from importlib.resources import files
from pathlib import Path
from typing import Any, Mapping

from .functional_heritage import read_functional_heritage_artifact
from .raw_preview import two_channel_rgb, write_rgb_png
from .trajectory import artifact_sha256

LINEAGE_EXPLORER_SCHEMA = "alien-garden-lineage-explorer-v0.1"


def build_lineage_explorer(
    artifact_path: str | Path,
    output_directory: str | Path,
    *,
    pixel_scale: int = 3,
) -> Path:
    """Publish a no-clobber static explorer backed by recomputed evidence."""

    source = Path(artifact_path)
    destination = Path(output_directory)
    if destination.exists():
        raise FileExistsError(
            f"refusing to overwrite lineage explorer directory: {destination}"
        )
    if pixel_scale < 1:
        raise ValueError("lineage explorer pixel scale must be positive")
    artifact = read_functional_heritage_artifact(source)

    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = Path(
        tempfile.mkdtemp(prefix=f".{destination.name}.", dir=destination.parent)
    )
    try:
        _copy_assets(temporary)
        data_directory = temporary / "data"
        checkpoint_directory = data_directory / "checkpoints"
        checkpoint_directory.mkdir(parents=True)

        checkpoints = []
        maximum_density = max(
            float(state.fields.max()) for state in artifact.matter_states
        )
        for state in artifact.matter_states:
            filename = f"step-{state.step:04d}.png"
            path = checkpoint_directory / filename
            write_rgb_png(
                path,
                two_channel_rgb(
                    state.fields,
                    maximum_density=max(maximum_density, 1e-12),
                    pixel_scale=pixel_scale,
                ),
            )
            checkpoints.append(
                {
                    "step": state.step,
                    "matter_sha256": state.state_sha256,
                    "image_url": f"data/checkpoints/{filename}",
                    "image_sha256": _sha256_file(path),
                    "channel_mass": list(state.channel_mass),
                }
            )

        explorer_data = {
            "schema_version": LINEAGE_EXPLORER_SCHEMA,
            "source_artifact": {
                "path_name": source.name,
                "sha256": artifact_sha256(source),
                "run_id": artifact.run_id,
            },
            "summary": dict(artifact.evidence["summary"]),
            "presentation_context": _presentation_context(artifact),
            "proof_boundary": artifact.evidence["proof_boundary"],
            "behavior_probe": dict(artifact.evidence["behavior_probe"]),
            "gates": list(artifact.evidence["gates"]),
            "nodes": _lineage_nodes(artifact.evidence),
            "checkpoints": checkpoints,
            "parameter_names": [
                bound.name for bound in artifact.parameter_specification.parameters
            ],
            "presentation_is_scientific_state": False,
        }
        data_path = data_directory / "lineage.json"
        data_path.write_bytes(_canonical_json(explorer_data))
        build = {
            "schema_version": "alien-garden-lineage-explorer-build-v0.1",
            "source_artifact_sha256": artifact_sha256(source),
            "lineage_data_sha256": _sha256_file(data_path),
            "files": {
                str(path.relative_to(temporary)): _sha256_file(path)
                for path in sorted(temporary.rglob("*"))
                if path.is_file()
            },
        }
        (temporary / "build.json").write_bytes(_canonical_json(build))
        temporary.rename(destination)
    except Exception:
        shutil.rmtree(temporary, ignore_errors=True)
        raise
    return destination


def _presentation_context(artifact: Any) -> dict[str, object]:
    try:
        case = json.loads(artifact.behavior_case_document)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError("lineage explorer behavior case must contain JSON") from error
    generated = case.get("generated", {}) if isinstance(case, dict) else {}
    unseen = (
        isinstance(generated, dict)
        and generated.get("schema_version")
        == "alien-garden-heredity-qualification-case-v0.1"
    )
    depth = int(artifact.evidence["summary"]["maximum_generation_depth"])
    return {
        "evidence_label": "Unseen garden run" if unseen else "Controlled pedigree",
        "lineage_title": f"Observed depth-{depth} packet lineage",
        "qualification_case": unseen,
    }


def _lineage_nodes(evidence: Mapping[str, Any]) -> list[dict[str, object]]:
    roots = list(evidence["root_identities"])
    if len(roots) != 1:
        raise ValueError("v0.1 lineage explorer requires exactly one root identity")

    inheritance_by_child: dict[str, dict[str, object]] = {}
    for event in evidence["inheritance_events"]:
        for index, persistent_id in enumerate(event["child_persistent_ids"]):
            inheritance_by_child[persistent_id] = {
                "parent_packet": list(event["parent_packet"]),
                "packet_before_mutation": list(
                    event["child_packets_before_mutation"][index]
                ),
                "packet_after_mutation": list(
                    event["child_packets_after_mutation"][index]
                ),
                "copy_error": event["maximum_copy_error"],
                "persists": event["all_children_persist"],
            }
    mutation_by_component = {
        record["component_id"]: record for record in evidence["mutation_records"]
    }

    root = roots[0]
    first_event = evidence["inheritance_events"][0]
    nodes: list[dict[str, object]] = [
        {
            "label": "G0-01",
            "persistent_id": root["persistent_id"],
            "component_id": root["component_id"],
            "parent_persistent_id": None,
            "step": root["step"],
            "generation": 0,
            "relation": "root",
            "packet_before_mutation": list(first_event["parent_packet"]),
            "packet_after_mutation": list(first_event["parent_packet"]),
            "requested_delta": [0.0 for _ in first_event["parent_packet"]],
            "realized_delta": [0.0 for _ in first_event["parent_packet"]],
            "copy_error": 0.0,
            "persists": True,
        }
    ]
    generations = {root["persistent_id"]: 0}
    generation_counts = {0: 1}

    for transition in evidence["identity_transitions"]:
        for identity in transition["child_identities"]:
            if identity["relation"] != "split_child":
                continue
            parent_ids = identity["parent_persistent_ids"]
            if len(parent_ids) != 1 or parent_ids[0] not in generations:
                raise ValueError("split child does not have one known lineage parent")
            parent_id = parent_ids[0]
            persistent_id = identity["persistent_id"]
            generation = generations[parent_id] + 1
            generations[persistent_id] = generation
            generation_counts[generation] = generation_counts.get(generation, 0) + 1
            inherited = inheritance_by_child.get(persistent_id)
            mutation = mutation_by_component.get(identity["component_id"])
            if inherited is None or mutation is None:
                raise ValueError("split child lacks inheritance or mutation evidence")
            nodes.append(
                {
                    "label": f"G{generation}-{generation_counts[generation]:02d}",
                    "persistent_id": persistent_id,
                    "component_id": identity["component_id"],
                    "parent_persistent_id": parent_id,
                    "step": identity["step"],
                    "generation": generation,
                    "relation": identity["relation"],
                    **inherited,
                    "requested_delta": list(mutation["requested_delta"]),
                    "realized_delta": list(mutation["realized_delta"]),
                    "mutation_before_sha256": mutation["before_state_sha256"],
                    "mutation_after_sha256": mutation["after_state_sha256"],
                }
            )
    return nodes


def _copy_assets(destination: Path) -> None:
    assets = files("alien_garden.lineage_explorer_assets")
    for filename in ("index.html", "styles.css", "app.js"):
        source = assets.joinpath(filename)
        if not source.is_file():
            raise RuntimeError(f"lineage explorer asset is missing: {filename}")
        (destination / filename).write_text(
            source.read_text(encoding="utf-8"), encoding="utf-8"
        )


def _canonical_json(values: object) -> bytes:
    return (
        json.dumps(values, sort_keys=True, separators=(",", ":"), allow_nan=False)
        + "\n"
    ).encode("utf-8")


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()
