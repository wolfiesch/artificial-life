"""Immutable replay artifacts for step-resolved heredity v0.2 development runs."""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
import zipfile
from pathlib import Path
from typing import Any

from ._version import __version__
from .functional_heritage import FunctionalHeritageSpec
from .heredity import HeritableParameterSpec
from .identity_v2 import DominantIdentityTrackingSpec
from .lineage import LineageObservationSpec
from .natural_functional import NaturalFunctionalRunSpec
from .natural_functional_v2 import (
    NaturalFunctionalV2Result,
    simulate_natural_functional_case_v2,
)

NATURAL_FUNCTIONAL_V2_ARTIFACT_SCHEMA = "alien-garden-natural-functional-artifact-v0.2"
NATURAL_FUNCTIONAL_V2_SUFFIX = ".agheredity2"
_MEMBERS = frozenset(
    {
        "manifest.json",
        "result.json",
        "case.json",
        "run_spec.json",
        "functional_spec.json",
        "parameter_spec.json",
        "identity_spec.json",
        "lineage_spec.json",
    }
)


def _canonical_json(values: object) -> bytes:
    return (
        json.dumps(values, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
        + "\n"
    ).encode("utf-8")


def write_natural_functional_v2_artifact(
    path: str | Path,
    *,
    result: NaturalFunctionalV2Result,
    case_document: bytes,
    run_specification: NaturalFunctionalRunSpec,
    functional_specification: FunctionalHeritageSpec,
    parameter_specification: HeritableParameterSpec,
    identity_specification: DominantIdentityTrackingSpec,
    lineage_specification: LineageObservationSpec,
) -> Path:
    """Write one deterministic archive without replacing an existing artifact."""

    destination = Path(path)
    if not destination.name.endswith(NATURAL_FUNCTIONAL_V2_SUFFIX):
        raise ValueError(
            f"v0.2 heredity artifacts must use {NATURAL_FUNCTIONAL_V2_SUFFIX}"
        )
    payloads = {
        "result.json": _canonical_json(result.to_dict()),
        "case.json": bytes(case_document),
        "run_spec.json": run_specification.document,
        "functional_spec.json": functional_specification.document,
        "parameter_spec.json": parameter_specification.document,
        "identity_spec.json": identity_specification.document,
        "lineage_spec.json": lineage_specification.document,
    }
    member_hashes = {
        name: hashlib.sha256(payload).hexdigest() for name, payload in payloads.items()
    }
    payloads["manifest.json"] = _canonical_json(
        {
            "schema_version": NATURAL_FUNCTIONAL_V2_ARTIFACT_SCHEMA,
            "run_id": result.run_id,
            "members": member_hashes,
            "implementation": _implementation_manifest(),
        }
    )
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            prefix=f".{destination.name}.",
            suffix=".tmp",
            dir=destination.parent,
            delete=False,
        ) as temporary:
            temporary_path = Path(temporary.name)
        with zipfile.ZipFile(temporary_path, "w") as archive:
            for name in sorted(payloads):
                info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
                info.compress_type = zipfile.ZIP_DEFLATED
                info.external_attr = 0o644 << 16
                archive.writestr(info, payloads[name])
        with temporary_path.open("rb") as handle:
            os.fsync(handle.fileno())
        os.link(temporary_path, destination)
    except FileExistsError as error:
        raise FileExistsError(
            f"refusing to overwrite v0.2 heredity artifact: {destination}"
        ) from error
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
    return destination


def read_natural_functional_v2_artifact(
    path: str | Path,
) -> NaturalFunctionalV2Result:
    """Check every member and independently replay the complete scientific result."""

    source = Path(path)
    if not source.name.endswith(NATURAL_FUNCTIONAL_V2_SUFFIX):
        raise ValueError(
            f"v0.2 heredity artifacts must use {NATURAL_FUNCTIONAL_V2_SUFFIX}"
        )
    with zipfile.ZipFile(source, "r") as archive:
        names = archive.namelist()
        if len(names) != len(_MEMBERS) or frozenset(names) != _MEMBERS:
            raise ValueError("v0.2 heredity artifact members are invalid")
        payloads = {name: archive.read(name) for name in _MEMBERS}
    manifest = _object(payloads["manifest.json"], "v0.2 heredity manifest")
    if (
        set(manifest) != {"schema_version", "run_id", "members", "implementation"}
        or manifest["schema_version"] != NATURAL_FUNCTIONAL_V2_ARTIFACT_SCHEMA
        or set(manifest["members"]) != _MEMBERS - {"manifest.json"}
        or not _valid_implementation_manifest(manifest["implementation"])
    ):
        raise ValueError("v0.2 heredity manifest is malformed")
    for name in _MEMBERS - {"manifest.json"}:
        if hashlib.sha256(payloads[name]).hexdigest() != manifest["members"].get(name):
            raise ValueError(f"v0.2 heredity {name} hash does not match")
    stored_result_document = _object(payloads["result.json"], "v0.2 heredity result")
    stored_result = NaturalFunctionalV2Result.from_dict(stored_result_document)
    run_specification = NaturalFunctionalRunSpec.from_dict(
        _object(payloads["run_spec.json"], "v0.2 run specification")
    )
    functional_specification = FunctionalHeritageSpec.from_dict(
        _object(payloads["functional_spec.json"], "v0.2 functional specification")
    )
    parameter_specification = HeritableParameterSpec.from_dict(
        _object(payloads["parameter_spec.json"], "v0.2 parameter specification")
    )
    identity_specification = DominantIdentityTrackingSpec.from_dict(
        _object(payloads["identity_spec.json"], "v0.2 identity specification")
    )
    lineage_specification = LineageObservationSpec.from_dict(
        _object(payloads["lineage_spec.json"], "v0.2 lineage specification")
    )
    replayed = simulate_natural_functional_case_v2(
        case_document=payloads["case.json"],
        run_specification=run_specification,
        functional_specification=functional_specification,
        parameter_specification=parameter_specification,
        identity_specification=identity_specification,
        lineage_specification=lineage_specification,
    )
    if (
        manifest["run_id"] != replayed.run_id
        or stored_result.to_dict() != replayed.to_dict()
    ):
        raise ValueError("v0.2 heredity result does not match independent replay")
    return replayed


def artifact_sha256(path: str | Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _object(payload: bytes, label: str) -> dict[str, Any]:
    try:
        values = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError(f"{label} must contain UTF-8 JSON") from error
    if not isinstance(values, dict):
        raise ValueError(f"{label} must be a JSON object")
    return values


def _implementation_manifest() -> dict[str, str]:
    source = Path(__file__)
    files = {
        "artifact_source_sha256": source,
        "runner_source_sha256": source.with_name("natural_functional_v2.py"),
        "identity_source_sha256": source.with_name("identity_v2.py"),
        "copy_source_sha256": source.with_name("heredity_v2.py"),
        "transport_source_sha256": source.with_name("heredity.py"),
        "lineage_source_sha256": source.with_name("lineage.py"),
        "reference_engine_source_sha256": source.with_name("flow_lenia")
        / "reference.py",
        "optimized_engine_source_sha256": source.with_name("flow_lenia")
        / "optimized.py",
    }
    return {
        "alien_garden_version": __version__,
        **{
            name: hashlib.sha256(path.read_bytes()).hexdigest()
            for name, path in files.items()
        },
    }


def _valid_implementation_manifest(values: object) -> bool:
    expected = {
        "alien_garden_version",
        "artifact_source_sha256",
        "runner_source_sha256",
        "identity_source_sha256",
        "copy_source_sha256",
        "transport_source_sha256",
        "lineage_source_sha256",
        "reference_engine_source_sha256",
        "optimized_engine_source_sha256",
    }
    return (
        isinstance(values, dict)
        and set(values) == expected
        and isinstance(values["alien_garden_version"], str)
        and all(
            isinstance(values[name], str) and len(values[name]) == 64
            for name in expected - {"alien_garden_version"}
        )
    )
