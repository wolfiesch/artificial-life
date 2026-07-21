"""Explicit, hash-bound packet copying at one-step split events."""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from typing import Any, Mapping

import numpy as np

from .contracts import WorldState
from .heredity import (
    HeritableParameterSpec,
    LocalizedParameterState,
    component_packet,
)

SPLIT_COPY_RECORD_SCHEMA = "alien-garden-split-copy-record-v0.2"


def _canonical_json(values: object) -> bytes:
    return (
        json.dumps(values, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
        + "\n"
    ).encode("utf-8")


def _mask_sha256(mask: np.ndarray) -> str:
    return hashlib.sha256(
        np.ascontiguousarray(mask, dtype=np.bool_).tobytes(order="C")
    ).hexdigest()


@dataclass(frozen=True, slots=True)
class SplitChild:
    """One accepted child and the exact component mask receiving the copy."""

    component_id: str
    persistent_id: str
    mask: np.ndarray

    def __post_init__(self) -> None:
        if len(self.component_id) != 64 or len(self.persistent_id) != 64:
            raise ValueError("split child identities must be SHA-256 values")
        mask = np.array(self.mask, dtype=np.bool_, order="C", copy=True)
        if mask.ndim != 2 or not mask.any():
            raise ValueError("split child mask must be non-empty and two-dimensional")
        mask.setflags(write=False)
        object.__setattr__(self, "mask", mask)

    @property
    def mask_sha256(self) -> str:
        return _mask_sha256(self.mask)


@dataclass(frozen=True, slots=True)
class SplitCopyRecord:
    """Complete before/after evidence for copying one parent into its children."""

    parent_step: int
    child_step: int
    parent_component_id: str
    parent_persistent_id: str
    child_component_ids: tuple[str, ...]
    child_persistent_ids: tuple[str, ...]
    child_mask_sha256s: tuple[str, ...]
    parent_packet: tuple[float, ...]
    child_packets_before_copy: tuple[tuple[float, ...], ...]
    child_packets_after_copy: tuple[tuple[float, ...], ...]
    parent_state_sha256: str
    before_state_sha256: str
    after_state_sha256: str

    def __post_init__(self) -> None:
        for name in (
            "child_component_ids",
            "child_persistent_ids",
            "child_mask_sha256s",
            "parent_packet",
            "child_packets_before_copy",
            "child_packets_after_copy",
        ):
            object.__setattr__(self, name, tuple(getattr(self, name)))
        object.__setattr__(
            self,
            "child_packets_before_copy",
            tuple(tuple(item) for item in self.child_packets_before_copy),
        )
        object.__setattr__(
            self,
            "child_packets_after_copy",
            tuple(tuple(item) for item in self.child_packets_after_copy),
        )
        if self.parent_step < 0 or self.child_step != self.parent_step + 1:
            raise ValueError("split copy must bind consecutive simulation steps")
        identities = (
            self.parent_component_id,
            self.parent_persistent_id,
            self.parent_state_sha256,
            self.before_state_sha256,
            self.after_state_sha256,
            *self.child_component_ids,
            *self.child_persistent_ids,
            *self.child_mask_sha256s,
        )
        if any(len(value) != 64 for value in identities):
            raise ValueError("split copy identities and hashes must be SHA-256 values")
        child_count = len(self.child_component_ids)
        if child_count < 2 or not (
            len(self.child_persistent_ids)
            == len(self.child_mask_sha256s)
            == len(self.child_packets_before_copy)
            == len(self.child_packets_after_copy)
            == child_count
        ):
            raise ValueError("split copy child evidence must align")
        packet_size = len(self.parent_packet)
        if packet_size < 1 or any(
            len(packet) != packet_size
            for packet in (
                self.child_packets_before_copy + self.child_packets_after_copy
            )
        ):
            raise ValueError("split copy packet evidence must align")
        numeric = self.parent_packet + tuple(
            value
            for packet in (
                self.child_packets_before_copy + self.child_packets_after_copy
            )
            for value in packet
        )
        if any(not math.isfinite(value) for value in numeric):
            raise ValueError("split copy packets must be finite")

    @property
    def maximum_pre_copy_error(self) -> float:
        return max(
            abs(child_value - parent_value)
            for packet in self.child_packets_before_copy
            for child_value, parent_value in zip(
                packet, self.parent_packet, strict=True
            )
        )

    @property
    def maximum_post_copy_error(self) -> float:
        return max(
            abs(child_value - parent_value)
            for packet in self.child_packets_after_copy
            for child_value, parent_value in zip(
                packet, self.parent_packet, strict=True
            )
        )

    def _payload(self) -> dict[str, Any]:
        return {
            "schema_version": SPLIT_COPY_RECORD_SCHEMA,
            "parent_step": self.parent_step,
            "child_step": self.child_step,
            "parent_component_id": self.parent_component_id,
            "parent_persistent_id": self.parent_persistent_id,
            "child_component_ids": list(self.child_component_ids),
            "child_persistent_ids": list(self.child_persistent_ids),
            "child_mask_sha256s": list(self.child_mask_sha256s),
            "parent_packet": list(self.parent_packet),
            "child_packets_before_copy": [
                list(item) for item in self.child_packets_before_copy
            ],
            "child_packets_after_copy": [
                list(item) for item in self.child_packets_after_copy
            ],
            "maximum_pre_copy_error": self.maximum_pre_copy_error,
            "maximum_post_copy_error": self.maximum_post_copy_error,
            "parent_state_sha256": self.parent_state_sha256,
            "before_state_sha256": self.before_state_sha256,
            "after_state_sha256": self.after_state_sha256,
        }

    @property
    def record_sha256(self) -> str:
        return hashlib.sha256(_canonical_json(self._payload())).hexdigest()

    def to_dict(self) -> dict[str, Any]:
        return {**self._payload(), "record_sha256": self.record_sha256}

    @classmethod
    def from_dict(cls, values: Mapping[str, Any]) -> SplitCopyRecord:
        expected = {
            "schema_version",
            "parent_step",
            "child_step",
            "parent_component_id",
            "parent_persistent_id",
            "child_component_ids",
            "child_persistent_ids",
            "child_mask_sha256s",
            "parent_packet",
            "child_packets_before_copy",
            "child_packets_after_copy",
            "maximum_pre_copy_error",
            "maximum_post_copy_error",
            "parent_state_sha256",
            "before_state_sha256",
            "after_state_sha256",
            "record_sha256",
        }
        if (
            set(values) != expected
            or values["schema_version"] != SPLIT_COPY_RECORD_SCHEMA
        ):
            raise ValueError("split copy record is unsupported")
        result = cls(
            parent_step=int(values["parent_step"]),
            child_step=int(values["child_step"]),
            parent_component_id=str(values["parent_component_id"]),
            parent_persistent_id=str(values["parent_persistent_id"]),
            child_component_ids=tuple(
                str(item) for item in values["child_component_ids"]
            ),
            child_persistent_ids=tuple(
                str(item) for item in values["child_persistent_ids"]
            ),
            child_mask_sha256s=tuple(
                str(item) for item in values["child_mask_sha256s"]
            ),
            parent_packet=tuple(float(item) for item in values["parent_packet"]),
            child_packets_before_copy=tuple(
                tuple(float(value) for value in item)
                for item in values["child_packets_before_copy"]
            ),
            child_packets_after_copy=tuple(
                tuple(float(value) for value in item)
                for item in values["child_packets_after_copy"]
            ),
            parent_state_sha256=str(values["parent_state_sha256"]),
            before_state_sha256=str(values["before_state_sha256"]),
            after_state_sha256=str(values["after_state_sha256"]),
        )
        if (
            float(values["maximum_pre_copy_error"]) != result.maximum_pre_copy_error
            or float(values["maximum_post_copy_error"])
            != result.maximum_post_copy_error
            or values["record_sha256"] != result.record_sha256
        ):
            raise ValueError("split copy record does not match its derived values")
        return result


def copy_parent_packet_to_split_children(
    *,
    parent_parameters: LocalizedParameterState,
    parent_matter: WorldState,
    parent_mask: np.ndarray,
    parent_component_id: str,
    parent_persistent_id: str,
    child_parameters: LocalizedParameterState,
    child_matter: WorldState,
    children: tuple[SplitChild, ...],
    specification: HeritableParameterSpec,
) -> tuple[LocalizedParameterState, SplitCopyRecord]:
    """Copy one parent's aggregate packet into every accepted split child."""

    if child_matter.step != parent_matter.step + 1:
        raise ValueError("split copying requires consecutive matter states")
    if len(children) < 2:
        raise ValueError("split copying requires at least two children")
    parent_parameters.values(parent_matter, specification)
    child_values = child_parameters.values(child_matter, specification).copy()
    parent_component_mask = np.asarray(parent_mask, dtype=np.bool_)
    if (
        parent_component_mask.shape != parent_matter.fields.shape[1:]
        or not parent_component_mask.any()
    ):
        raise ValueError("parent mask must be non-empty and matter-shaped")
    if len({item.component_id for item in children}) != len(children) or len(
        {item.persistent_id for item in children}
    ) != len(children):
        raise ValueError("split child identities must be unique")
    coverage = np.zeros(child_matter.fields.shape[1:], dtype=np.uint8)
    for child in children:
        if child.mask.shape != coverage.shape:
            raise ValueError("child masks must match child matter")
        coverage += child.mask
    if np.any(coverage > 1):
        raise ValueError("split child masks must not overlap")

    parent_packet = component_packet(
        parent_parameters, parent_matter, parent_component_mask, specification
    )
    before_packets = tuple(
        component_packet(child_parameters, child_matter, child.mask, specification)
        for child in children
    )
    for child in children:
        for index, value in enumerate(parent_packet):
            child_values[index, :, child.mask] = value
    copied = LocalizedParameterState(
        step=child_parameters.step,
        matter_sha256=child_parameters.matter_sha256,
        numerators=child_values * child_matter.fields[None, :, :, :],
        specification_sha256=child_parameters.specification_sha256,
    )
    copied.values(child_matter, specification)
    after_packets = tuple(
        component_packet(copied, child_matter, child.mask, specification)
        for child in children
    )
    record = SplitCopyRecord(
        parent_step=parent_matter.step,
        child_step=child_matter.step,
        parent_component_id=parent_component_id,
        parent_persistent_id=parent_persistent_id,
        child_component_ids=tuple(child.component_id for child in children),
        child_persistent_ids=tuple(child.persistent_id for child in children),
        child_mask_sha256s=tuple(child.mask_sha256 for child in children),
        parent_packet=parent_packet,
        child_packets_before_copy=before_packets,
        child_packets_after_copy=after_packets,
        parent_state_sha256=parent_parameters.state_sha256,
        before_state_sha256=child_parameters.state_sha256,
        after_state_sha256=copied.state_sha256,
    )
    return copied, record
