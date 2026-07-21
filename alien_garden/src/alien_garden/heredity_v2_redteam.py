"""Visible corruption attacks for v0.2 step-resolved heredity artifacts."""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
import zipfile
from pathlib import Path
from typing import Any, Callable

from .natural_functional_v2 import NaturalFunctionalV2Result
from .natural_functional_v2_artifact import (
    NATURAL_FUNCTIONAL_V2_SUFFIX,
    artifact_sha256,
    read_natural_functional_v2_artifact,
)

HEREDITY_V2_REDTEAM_SCHEMA = "alien-garden-heredity-redteam-v0.2"
ATTACK_IDS = (
    "changed_result_member_bytes",
    "forged_split_parent_with_rehashed_member",
    "forged_step_digest_with_rehashed_member",
    "removed_rejected_identity_candidate_with_rehashed_member",
    "changed_case_with_rehashed_member",
)


def _canonical_json(values: object) -> bytes:
    return (
        json.dumps(values, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
        + "\n"
    ).encode("utf-8")


def run_heredity_v2_redteam(
    artifact_path: str | Path, output: str | Path
) -> dict[str, Any]:
    """Attack one valid split-bearing artifact and retain every rejection."""

    source = Path(artifact_path)
    destination = Path(output)
    if destination.exists():
        raise FileExistsError(
            f"refusing to overwrite v0.2 red-team report: {destination}"
        )
    with zipfile.ZipFile(source, "r") as archive:
        original = {name: archive.read(name) for name in archive.namelist()}
    stored = NaturalFunctionalV2Result.from_dict(json.loads(original["result.json"]))
    if not stored.split_copy_records or not any(
        audit.rejected_edges for audit in stored.identity_audits
    ):
        raise ValueError(
            "v0.2 red-team source needs a split copy and a rejected identity candidate"
        )

    attacks: list[dict[str, Any]] = []
    with tempfile.TemporaryDirectory(prefix="alien-garden-v2-redteam-") as directory:
        root = Path(directory)
        attacks.append(
            _attack(
                source,
                root / f"changed-result{NATURAL_FUNCTIONAL_V2_SUFFIX}",
                lambda members: members.__setitem__(
                    "result.json", members["result.json"] + b" "
                ),
                ATTACK_IDS[0],
            )
        )
        attacks.append(
            _attack(
                source,
                root / f"forged-parent{NATURAL_FUNCTIONAL_V2_SUFFIX}",
                _forge_split_parent,
                ATTACK_IDS[1],
                rehash_member="result.json",
            )
        )
        attacks.append(
            _attack(
                source,
                root / f"forged-step{NATURAL_FUNCTIONAL_V2_SUFFIX}",
                _forge_step_digest,
                ATTACK_IDS[2],
                rehash_member="result.json",
            )
        )
        attacks.append(
            _attack(
                source,
                root / f"removed-candidate{NATURAL_FUNCTIONAL_V2_SUFFIX}",
                _remove_rejected_candidate,
                ATTACK_IDS[3],
                rehash_member="result.json",
            )
        )
        attacks.append(
            _attack(
                source,
                root / f"changed-case{NATURAL_FUNCTIONAL_V2_SUFFIX}",
                lambda members: members.__setitem__(
                    "case.json", members["case.json"] + b" "
                ),
                ATTACK_IDS[4],
                rehash_member="case.json",
            )
        )

    report = {
        "schema_version": HEREDITY_V2_REDTEAM_SCHEMA,
        "source_artifact": str(source),
        "source_artifact_sha256": artifact_sha256(source),
        "attack_count": len(attacks),
        "passed_attack_count": sum(item["passed"] for item in attacks),
        "all_attacks_passed": all(item["passed"] for item in attacks),
        "attacks": attacks,
        "claim_scope": (
            "artifact corruption rejection only; not an unseen heredity qualification"
        ),
    }
    _write_no_clobber(destination, _canonical_json(report))
    return report


def _attack(
    source: Path,
    destination: Path,
    mutate: Callable[[dict[str, bytes]], None],
    attack_id: str,
    *,
    rehash_member: str | None = None,
) -> dict[str, Any]:
    with zipfile.ZipFile(source, "r") as archive:
        members = {name: archive.read(name) for name in archive.namelist()}
    mutate(members)
    if rehash_member is not None:
        manifest = json.loads(members["manifest.json"])
        manifest["members"][rehash_member] = hashlib.sha256(
            members[rehash_member]
        ).hexdigest()
        members["manifest.json"] = _canonical_json(manifest)
    _write_archive(destination, members)
    try:
        read_natural_functional_v2_artifact(destination)
    except ValueError as error:
        return {"attack_id": attack_id, "passed": True, "detail": str(error)}
    return {
        "attack_id": attack_id,
        "passed": False,
        "detail": "corrupted artifact was accepted",
    }


def _forge_split_parent(members: dict[str, bytes]) -> None:
    result = json.loads(members["result.json"])
    record = result["split_copy_records"][0]
    record["parent_component_id"] = "0" * 64
    payload = {key: value for key, value in record.items() if key != "record_sha256"}
    record["record_sha256"] = hashlib.sha256(_canonical_json(payload)).hexdigest()
    members["result.json"] = _canonical_json(result)


def _forge_step_digest(members: dict[str, bytes]) -> None:
    result = json.loads(members["result.json"])
    result["step_digests"][0]["matter_sha256"] = "0" * 64
    members["result.json"] = _canonical_json(result)


def _remove_rejected_candidate(members: dict[str, bytes]) -> None:
    result = json.loads(members["result.json"])
    audit = next(item for item in result["identity_audits"] if item["rejected_edges"])
    removed = audit["rejected_edges"].pop(0)
    parent_id = removed["parent_component_id"]
    child_id = removed["child_component_id"]
    audit["candidate_edges"] = [
        item
        for item in audit["candidate_edges"]
        if not (
            item["parent_component_id"] == parent_id
            and item["child_component_id"] == child_id
        )
    ]
    decision = next(
        item for item in audit["decisions"] if item["child_component_id"] == child_id
    )
    decision["candidate_parent_component_ids"].remove(parent_id)
    decision["rejected_parent_component_ids"].remove(parent_id)
    if len(decision["candidate_parent_component_ids"]) == 1:
        decision["resolution"] = "single_parent"
        decision["runner_up_overlap"] = None
        decision["observed_overlap_margin"] = None
    result["summary"]["rejected_weaker_candidate_edge_count"] -= 1
    members["result.json"] = _canonical_json(result)


def _write_archive(path: Path, members: dict[str, bytes]) -> None:
    with zipfile.ZipFile(path, "w") as archive:
        for name in sorted(members):
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            archive.writestr(info, members[name])


def _write_no_clobber(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            prefix=f".{path.name}.", dir=path.parent, delete=False
        ) as temporary:
            temporary.write(payload)
            temporary.flush()
            os.fsync(temporary.fileno())
            temporary_path = Path(temporary.name)
        os.link(temporary_path, path)
    except FileExistsError as error:
        raise FileExistsError(
            f"refusing to overwrite v0.2 red-team report: {path}"
        ) from error
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
