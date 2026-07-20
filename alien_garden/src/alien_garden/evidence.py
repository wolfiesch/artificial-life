"""Explicit, manual evidence promotion without automated scientific claims."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Mapping

EVIDENCE_SCHEMA = "alien-garden-evidence-v0.1"


class EvidenceLevel(StrEnum):
    """Ordered evidence states; labels describe support, not truth."""

    RECORDED = "recorded"
    VISUAL_CANDIDATE = "visual_candidate"
    REPLAYED = "replayed"
    FUNCTION_MEASURED = "function_measured"
    MECHANISM_ABLATED = "mechanism_ablated"
    HELD_OUT_GENERALIZATION = "held_out_generalization"
    INHERITANCE_SUPPORTED = "inheritance_supported"
    ECOSYSTEM_EFFECT_SUPPORTED = "ecosystem_effect_supported"


_LEVELS = tuple(EvidenceLevel)


@dataclass(frozen=True, slots=True)
class EvidenceTransition:
    """One human-requested, evidence-referenced promotion."""

    source: EvidenceLevel
    target: EvidenceLevel
    evidence_refs: tuple[str, ...]

    def __post_init__(self) -> None:
        if _LEVELS.index(self.target) != _LEVELS.index(self.source) + 1:
            raise ValueError("evidence promotion must advance exactly one level")
        if not self.evidence_refs or any(
            not item.strip() for item in self.evidence_refs
        ):
            raise ValueError(
                "evidence promotion requires non-empty evidence references"
            )

    def to_dict(self) -> dict[str, Any]:
        return {
            "source": self.source.value,
            "target": self.target.value,
            "evidence_refs": list(self.evidence_refs),
        }


@dataclass(frozen=True, slots=True)
class EvidenceRecord:
    """Immutable promotion history for a run or candidate."""

    transitions: tuple[EvidenceTransition, ...] = ()

    def __post_init__(self) -> None:
        current = EvidenceLevel.RECORDED
        for transition in self.transitions:
            if transition.source is not current:
                raise ValueError(
                    "evidence promotion history must form one contiguous chain"
                )
            current = transition.target

    @property
    def level(self) -> EvidenceLevel:
        if not self.transitions:
            return EvidenceLevel.RECORDED
        return self.transitions[-1].target

    def promote(
        self, target: EvidenceLevel, *, evidence_refs: tuple[str, ...]
    ) -> EvidenceRecord:
        """Return a promoted record; callers must supply the supporting artifact refs."""

        transition = EvidenceTransition(
            source=self.level,
            target=target,
            evidence_refs=evidence_refs,
        )
        return EvidenceRecord(transitions=(*self.transitions, transition))

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": EVIDENCE_SCHEMA,
            "level": self.level.value,
            "transitions": [transition.to_dict() for transition in self.transitions],
            "automatic_claims": False,
        }

    @classmethod
    def from_dict(cls, values: Mapping[str, Any]) -> EvidenceRecord:
        if set(values) != {
            "schema_version",
            "level",
            "transitions",
            "automatic_claims",
        }:
            raise ValueError("evidence record has unexpected or missing keys")
        if values["schema_version"] != EVIDENCE_SCHEMA:
            raise ValueError("unsupported evidence schema_version")
        if values["automatic_claims"] is not False:
            raise ValueError("automated scientific claims are not supported")
        transitions = tuple(
            EvidenceTransition(
                source=EvidenceLevel(item["source"]),
                target=EvidenceLevel(item["target"]),
                evidence_refs=tuple(str(ref) for ref in item["evidence_refs"]),
            )
            for item in values["transitions"]
        )
        result = cls(transitions=transitions)
        if EvidenceLevel(values["level"]) is not result.level:
            raise ValueError("evidence level does not match its promotion history")
        return result
