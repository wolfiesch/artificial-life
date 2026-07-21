"""Named adversarial attacks against controlled functional-heredity evidence."""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
import zipfile
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Callable

import numpy as np

from ._version import __version__
from .contracts import WorldState
from .controlled_pedigree import build_controlled_functional_pedigree
from .functional_heritage import (
    FunctionalHeritageArtifact,
    FunctionalHeritageSpec,
    build_functional_heritage_artifact,
    read_functional_heritage_artifact,
    write_functional_heritage_artifact,
)
from .heredity import HeritableParameterSpec, LocalizedParameterState
from .identity import IdentityTrackingSpec
from .lineage import LineageObservationSpec, segment_components

FUNCTIONAL_REDTEAM_SCHEMA = "alien-garden-functional-heritage-redteam-v0.1"
FUNCTIONAL_REDTEAM_PROOF_BOUNDARY = (
    "visible development attacks against controlled functional inheritance; "
    "not tuning-withheld qualification or natural reproduction evidence"
)
FUNCTIONAL_REDTEAM_ATTACK_IDS = (
    "same_appearance_different_packet",
    "same_packet_without_parent_edge",
    "falsified_parent_identity",
    "packet_edit_without_mutation_record",
    "mutation_beyond_declared_bound",
    "child_disappears_before_persistence_window",
    "split_branches_later_merge",
    "checkpoint_reordered",
    "packet_detached_from_matter_hash",
    "renderer_metadata_only",
    "packet_label_without_effective_behavior",
)
_REPORT_KEYS = frozenset(
    {
        "schema_version",
        "implementation",
        "baseline_run_id",
        "baseline_evidence_sha256",
        "functional_specification_sha256",
        "parameter_specification_sha256",
        "identity_specification_sha256",
        "lineage_specification_sha256",
        "attacks",
        "summary",
        "proof_boundary",
    }
)


def _canonical_json(values: object) -> bytes:
    return (
        json.dumps(values, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
        + "\n"
    ).encode("utf-8")


@dataclass(frozen=True, slots=True)
class AttackResult:
    """One declared attack and whether the evidence responded as expected."""

    attack_id: str
    expected: str
    observed: str
    passed: bool
    detail: str

    def to_dict(self) -> dict[str, object]:
        return {
            "attack_id": self.attack_id,
            "expected": self.expected,
            "observed": self.observed,
            "passed": self.passed,
            "detail": self.detail,
        }


def run_functional_redteam(
    *,
    output: str | Path,
    functional_specification: FunctionalHeritageSpec,
    parameter_specification: HeritableParameterSpec,
    identity_specification: IdentityTrackingSpec,
    lineage_specification: LineageObservationSpec,
    behavior_case_document: bytes,
) -> Path:
    """Run every required visible attack and atomically retain the report."""

    baseline = build_controlled_functional_pedigree(
        functional_specification=functional_specification,
        parameter_specification=parameter_specification,
        identity_specification=identity_specification,
        lineage_specification=lineage_specification,
        behavior_case_document=behavior_case_document,
    )
    context = _AttackContext(
        baseline=baseline,
        functional_specification=functional_specification,
        parameter_specification=parameter_specification,
        identity_specification=identity_specification,
        lineage_specification=lineage_specification,
        behavior_case_document=behavior_case_document,
    )
    attacks: tuple[Callable[[_AttackContext], AttackResult], ...] = (
        _wrong_packet_attack,
        _no_parent_edge_attack,
        _falsified_parent_identity_attack,
        _missing_mutation_record_attack,
        _excessive_mutation_attack,
        _child_disappearance_attack,
        _later_merge_attack,
        _checkpoint_reorder_attack,
        _detached_packet_attack,
        _renderer_only_control,
        _ineffective_behavior_attack,
    )
    results = tuple(attack(context) for attack in attacks)
    evidence_sha256 = hashlib.sha256(_canonical_json(baseline.evidence)).hexdigest()
    report = {
        "schema_version": FUNCTIONAL_REDTEAM_SCHEMA,
        "implementation": _implementation_manifest(),
        "baseline_run_id": baseline.run_id,
        "baseline_evidence_sha256": evidence_sha256,
        "functional_specification_sha256": functional_specification.sha256,
        "parameter_specification_sha256": parameter_specification.sha256,
        "identity_specification_sha256": identity_specification.sha256,
        "lineage_specification_sha256": lineage_specification.sha256,
        "attacks": [item.to_dict() for item in results],
        "summary": {
            "attack_count": len(results),
            "passed_attack_count": sum(item.passed for item in results),
            "failed_attack_count": sum(not item.passed for item in results),
            "redteam_passed": all(item.passed for item in results),
        },
        "proof_boundary": FUNCTIONAL_REDTEAM_PROOF_BOUNDARY,
    }
    return _write_no_clobber(Path(output), _canonical_json(report))


def read_functional_redteam(path: str | Path) -> dict[str, object]:
    """Strictly validate a retained red-team report before summarizing it."""

    try:
        payload = Path(path).read_bytes()
        report = json.loads(payload)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError(
            "functional red-team report must contain UTF-8 JSON"
        ) from error
    if not isinstance(report, dict) or set(report) != _REPORT_KEYS:
        raise ValueError("functional red-team report has unsupported fields")
    if (
        report["schema_version"] != FUNCTIONAL_REDTEAM_SCHEMA
        or report["proof_boundary"] != FUNCTIONAL_REDTEAM_PROOF_BOUNDARY
        or not _valid_implementation_manifest(report["implementation"])
    ):
        raise ValueError("functional red-team report schema is unsupported")
    if payload != _canonical_json(report):
        raise ValueError("functional red-team report is not canonical")

    hash_fields = (
        "baseline_run_id",
        "baseline_evidence_sha256",
        "functional_specification_sha256",
        "parameter_specification_sha256",
        "identity_specification_sha256",
        "lineage_specification_sha256",
    )
    if any(not _is_sha256(report[field]) for field in hash_fields):
        raise ValueError("functional red-team report contains an invalid SHA-256 value")

    attacks = report["attacks"]
    if not isinstance(attacks, list) or not attacks:
        raise ValueError("functional red-team report must contain attacks")
    attack_keys = {"attack_id", "expected", "observed", "passed", "detail"}
    if any(
        not isinstance(attack, dict)
        or set(attack) != attack_keys
        or not isinstance(attack["attack_id"], str)
        or not isinstance(attack["expected"], str)
        or not isinstance(attack["observed"], str)
        or not isinstance(attack["passed"], bool)
        or not isinstance(attack["detail"], str)
        for attack in attacks
    ):
        raise ValueError("functional red-team attack result is invalid")
    attack_ids = [attack["attack_id"] for attack in attacks]
    if tuple(attack_ids) != FUNCTIONAL_REDTEAM_ATTACK_IDS:
        raise ValueError("functional red-team attack set is unsupported")

    expected_summary = {
        "attack_count": len(attacks),
        "passed_attack_count": sum(attack["passed"] for attack in attacks),
        "failed_attack_count": sum(not attack["passed"] for attack in attacks),
        "redteam_passed": all(attack["passed"] for attack in attacks),
    }
    if report["summary"] != expected_summary:
        raise ValueError("functional red-team summary does not match its attacks")
    return report


def _is_sha256(value: object) -> bool:
    return (
        isinstance(value, str)
        and len(value) == 64
        and all(character in "0123456789abcdef" for character in value)
    )


def _implementation_manifest() -> dict[str, str]:
    source = Path(__file__)
    return {
        "alien_garden_version": __version__,
        "functional_redteam_source_sha256": hashlib.sha256(
            source.read_bytes()
        ).hexdigest(),
        "functional_heritage_source_sha256": hashlib.sha256(
            source.with_name("functional_heritage.py").read_bytes()
        ).hexdigest(),
        "controlled_pedigree_source_sha256": hashlib.sha256(
            source.with_name("controlled_pedigree.py").read_bytes()
        ).hexdigest(),
    }


def _valid_implementation_manifest(value: object) -> bool:
    expected = {
        "alien_garden_version",
        "functional_redteam_source_sha256",
        "functional_heritage_source_sha256",
        "controlled_pedigree_source_sha256",
    }
    return (
        isinstance(value, dict)
        and set(value) == expected
        and isinstance(value["alien_garden_version"], str)
        and all(_is_sha256(value[key]) for key in expected - {"alien_garden_version"})
    )


@dataclass(frozen=True, slots=True)
class _AttackContext:
    baseline: FunctionalHeritageArtifact
    functional_specification: FunctionalHeritageSpec
    parameter_specification: HeritableParameterSpec
    identity_specification: IdentityTrackingSpec
    lineage_specification: LineageObservationSpec
    behavior_case_document: bytes

    def build(
        self,
        *,
        matter_states=None,
        pre_mutation_parameters=None,
        post_mutation_parameters=None,
        mutation_records=None,
        functional_specification=None,
    ) -> FunctionalHeritageArtifact:
        baseline = self.baseline
        return build_functional_heritage_artifact(
            run_id=baseline.run_id,
            functional_specification=(
                functional_specification or self.functional_specification
            ),
            parameter_specification=self.parameter_specification,
            identity_specification=self.identity_specification,
            lineage_specification=self.lineage_specification,
            behavior_case_document=self.behavior_case_document,
            matter_states=matter_states or baseline.matter_states,
            pre_mutation_parameters=(
                pre_mutation_parameters or baseline.pre_mutation_parameters
            ),
            post_mutation_parameters=(
                post_mutation_parameters or baseline.post_mutation_parameters
            ),
            mutation_records=(
                baseline.mutation_records
                if mutation_records is None
                else mutation_records
            ),
        )


def _gate_failed(artifact: FunctionalHeritageArtifact, gate_id: str) -> bool:
    return any(
        item["gate_id"] == gate_id and item["passed"] is False
        for item in artifact.evidence["gates"]
    )


def _wrong_packet_attack(context: _AttackContext) -> AttackResult:
    baseline = context.baseline
    pre = list(baseline.pre_mutation_parameters)
    wrong = pre[2].numerators.copy()
    components = sorted(
        segment_components(
            baseline.matter_states[2], baseline.run_id, context.lineage_specification
        ),
        key=lambda item: (item.observation.center_y, item.observation.center_x),
    )
    wrong[0][:, components[1].mask] = (
        baseline.matter_states[2].fields[:, components[1].mask] * 0.8
    )
    pre[2] = LocalizedParameterState(
        step=2,
        matter_sha256=baseline.matter_states[2].state_sha256,
        numerators=wrong,
        specification_sha256=context.parameter_specification.sha256,
    )
    attacked = context.build(pre_mutation_parameters=tuple(pre))
    passed = _gate_failed(attacked, "all_child_packets_copy_parent_before_mutation")
    return AttackResult(
        "same_appearance_different_packet",
        "fail_copy_gate",
        "fail_copy_gate" if passed else "unexpected",
        passed,
        "scientific matter unchanged while one child packet is wrong",
    )


def _no_parent_edge_attack(context: _AttackContext) -> AttackResult:
    parent = context.baseline.matter_states[0]
    moved_fields = np.roll(parent.fields, (24, 24), axis=(1, 2))
    child = WorldState(step=1, fields=moved_fields)
    parent_parameters = context.baseline.pre_mutation_parameters[0]
    child_parameters = LocalizedParameterState(
        step=1,
        matter_sha256=child.state_sha256,
        numerators=np.roll(parent_parameters.numerators, (24, 24), axis=(2, 3)),
        specification_sha256=context.parameter_specification.sha256,
    )
    attacked = context.build(
        matter_states=(parent, child),
        pre_mutation_parameters=(parent_parameters, child_parameters),
        post_mutation_parameters=(parent_parameters, child_parameters),
        mutation_records=(),
    )
    passed = _gate_failed(attacked, "at_least_one_qualified_split")
    return AttackResult(
        "same_packet_without_parent_edge",
        "fail_split_gate",
        "fail_split_gate" if passed else "unexpected",
        passed,
        "same packet appears in a distant component without an identity edge",
    )


def _falsified_parent_identity_attack(context: _AttackContext) -> AttackResult:
    with tempfile.TemporaryDirectory() as directory:
        source = write_functional_heritage_artifact(
            Path(directory) / "source.agfunctional", context.baseline
        )
        attacked_path = Path(directory) / "identity.agfunctional"
        with zipfile.ZipFile(source, "r") as archive:
            payloads = {name: archive.read(name) for name in archive.namelist()}
        evidence = json.loads(payloads["evidence.json"])
        evidence["root_identities"][0]["persistent_id"] = "f" * 64
        payloads["evidence.json"] = _canonical_json(evidence)
        manifest = json.loads(payloads["manifest.json"])
        manifest["members"]["evidence.json"] = hashlib.sha256(
            payloads["evidence.json"]
        ).hexdigest()
        payloads["manifest.json"] = _canonical_json(manifest)
        with zipfile.ZipFile(attacked_path, "w") as archive:
            for name, payload in payloads.items():
                archive.writestr(name, payload)
        try:
            read_functional_heritage_artifact(attacked_path)
        except ValueError as error:
            passed = "does not match" in str(error)
            detail = str(error)
        else:
            passed = False
            detail = "falsified identity was accepted"
    return AttackResult(
        "falsified_parent_identity",
        "reject_artifact",
        "reject_artifact" if passed else "accepted",
        passed,
        detail,
    )


def _missing_mutation_record_attack(context: _AttackContext) -> AttackResult:
    attacked = context.build(mutation_records=context.baseline.mutation_records[1:])
    passed = _gate_failed(attacked, "all_mutation_records_form_complete_hash_chains")
    return AttackResult(
        "packet_edit_without_mutation_record",
        "fail_hash_chain_gate",
        "fail_hash_chain_gate" if passed else "unexpected",
        passed,
        "post-mutation arrays retained while one record is removed",
    )


def _excessive_mutation_attack(context: _AttackContext) -> AttackResult:
    forged = replace(context.baseline.mutation_records[0], requested_delta=(0.2, 0.0))
    attacked = context.build(
        mutation_records=(forged, *context.baseline.mutation_records[1:])
    )
    passed = _gate_failed(attacked, "all_mutations_are_bounded_and_mask_bound")
    return AttackResult(
        "mutation_beyond_declared_bound",
        "fail_mutation_bound_gate",
        "fail_mutation_bound_gate" if passed else "unexpected",
        passed,
        "requested mobility delta exceeds 0.1",
    )


def _child_disappearance_attack(context: _AttackContext) -> AttackResult:
    baseline = context.baseline
    attacked = context.build(
        matter_states=baseline.matter_states[:3],
        pre_mutation_parameters=baseline.pre_mutation_parameters[:3],
        post_mutation_parameters=baseline.post_mutation_parameters[:3],
        mutation_records=tuple(
            item for item in baseline.mutation_records if item.step <= 2
        ),
    )
    passed = _gate_failed(attacked, "every_split_child_persists_independently")
    return AttackResult(
        "child_disappears_before_persistence_window",
        "fail_persistence_gate",
        "fail_persistence_gate" if passed else "unexpected",
        passed,
        "pedigree ends before the newest children persist",
    )


def _later_merge_attack(context: _AttackContext) -> AttackResult:
    baseline = context.baseline
    previous = baseline.matter_states[-1]
    fields = previous.fields.copy()
    fields[:, 42, 42] = (0.75, 0.25)
    fields[:, 43, 43] = (0.75, 0.25)
    merged = WorldState(step=previous.step, fields=fields)
    numerators = baseline.pre_mutation_parameters[-1].numerators.copy()
    numerators[0, :, 42, 42] = fields[:, 42, 42] * 0.43
    numerators[0, :, 43, 43] = fields[:, 43, 43] * 0.43
    merged_parameters = LocalizedParameterState(
        step=merged.step,
        matter_sha256=merged.state_sha256,
        numerators=numerators,
        specification_sha256=context.parameter_specification.sha256,
    )
    attacked = context.build(
        matter_states=(*baseline.matter_states[:-1], merged),
        pre_mutation_parameters=(
            *baseline.pre_mutation_parameters[:-1],
            merged_parameters,
        ),
        post_mutation_parameters=(
            *baseline.post_mutation_parameters[:-1],
            merged_parameters,
        ),
    )
    passed = _gate_failed(attacked, "identity_graph_has_no_merge_or_complex_edges")
    return AttackResult(
        "split_branches_later_merge",
        "fail_identity_gate",
        "fail_identity_gate" if passed else "unexpected",
        passed,
        "two newest branches are reconnected before evaluation",
    )


def _checkpoint_reorder_attack(context: _AttackContext) -> AttackResult:
    baseline = context.baseline
    order = (0, 2, 1, 3, 4)
    try:
        context.build(
            matter_states=tuple(baseline.matter_states[index] for index in order),
            pre_mutation_parameters=tuple(
                baseline.pre_mutation_parameters[index] for index in order
            ),
            post_mutation_parameters=tuple(
                baseline.post_mutation_parameters[index] for index in order
            ),
        )
    except ValueError as error:
        passed = "ordered" in str(error)
        detail = str(error)
    else:
        passed = False
        detail = "reordered checkpoints were accepted"
    return AttackResult(
        "checkpoint_reordered",
        "reject_evidence",
        "reject_evidence" if passed else "accepted",
        passed,
        detail,
    )


def _detached_packet_attack(context: _AttackContext) -> AttackResult:
    baseline = context.baseline
    detached = LocalizedParameterState(
        step=baseline.pre_mutation_parameters[0].step,
        matter_sha256="0" * 64,
        numerators=baseline.pre_mutation_parameters[0].numerators,
        specification_sha256=context.parameter_specification.sha256,
    )
    try:
        context.build(
            pre_mutation_parameters=(
                detached,
                *baseline.pre_mutation_parameters[1:],
            )
        )
    except ValueError as error:
        passed = "do not bind" in str(error)
        detail = str(error)
    else:
        passed = False
        detail = "detached packet was accepted"
    return AttackResult(
        "packet_detached_from_matter_hash",
        "reject_evidence",
        "reject_evidence" if passed else "accepted",
        passed,
        detail,
    )


def _renderer_only_control(context: _AttackContext) -> AttackResult:
    default_view = {
        "scientific_evidence": context.baseline.evidence,
        "render_metadata": {"palette": "default"},
    }
    alternate_view = {
        "scientific_evidence": context.baseline.evidence,
        "render_metadata": {"palette": "alternate"},
    }
    before = hashlib.sha256(
        _canonical_json(default_view["scientific_evidence"])
    ).hexdigest()
    after = hashlib.sha256(
        _canonical_json(alternate_view["scientific_evidence"])
    ).hexdigest()
    presentation_changed = _canonical_json(default_view) != _canonical_json(
        alternate_view
    )
    passed = presentation_changed and before == after
    return AttackResult(
        "renderer_metadata_only",
        "scientific_evidence_unchanged",
        "scientific_evidence_unchanged" if passed else "changed",
        passed,
        f"presentation_changed={presentation_changed} before={before} after={after}",
    )


def _ineffective_behavior_attack(context: _AttackContext) -> AttackResult:
    ineffective = replace(
        context.functional_specification,
        behavior_control_packet=(0.5, 0.0),
        behavior_treatment_packet=(0.500000001, 0.0),
    )
    attacked = build_controlled_functional_pedigree(
        functional_specification=ineffective,
        parameter_specification=context.parameter_specification,
        identity_specification=context.identity_specification,
        lineage_specification=context.lineage_specification,
        behavior_case_document=context.behavior_case_document,
    )
    passed = _gate_failed(attacked, "declared_packet_changes_actual_flow_lenia_state")
    return AttackResult(
        "packet_label_without_effective_behavior",
        "fail_behavior_gate",
        "fail_behavior_gate" if passed else "unexpected",
        passed,
        "packet difference is below float32 behavioral resolution",
    )


def _write_no_clobber(destination: Path, payload: bytes) -> Path:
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
            temporary.write(payload)
            temporary.flush()
            os.fsync(temporary.fileno())
        os.link(temporary_path, destination)
    except FileExistsError as error:
        raise FileExistsError(
            f"refusing to overwrite red-team report: {destination}"
        ) from error
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
    return destination
