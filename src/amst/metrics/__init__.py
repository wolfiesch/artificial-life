"""Metric adapters included in the smoke gate."""

from .base import MetricAdapter, UnsupportedMetricInput
from .behavioral import (
    EvoGridAdaptiveResponse,
    EvoGridStateDynamicsNovelty,
    evogrid_behavioral_metrics,
)
from .asal import ASAL_UPSTREAM_COMMIT, asal_canonical_novelty, asal_open_endedness_raw
from .clip import CLIP_MODEL_ID, CLIP_MODEL_REVISION, AsalClipHistoricalNovelty
from .compression import CompressionResistance
from .dino import DINO_MODEL_ID, DINO_MODEL_REVISION, DinoV2HistoricalNovelty
from .entropy import RawStateEntropy
from .lineage_probe import LineageEventCountProbe
from .modes import (
    MODES_REFERENCE_COMMIT,
    ModesExactChange,
    ModesExactComplexity,
    ModesExactEcology,
    ModesExactNovelty,
    evogrid_modes_metrics,
    exact_modes_profile,
    validate_lineage_integrity,
)
from .visual_novelty import HandcraftedVisualNovelty

__all__ = [
    "CompressionResistance",
    "CLIP_MODEL_ID",
    "CLIP_MODEL_REVISION",
    "DINO_MODEL_ID",
    "DINO_MODEL_REVISION",
    "DinoV2HistoricalNovelty",
    "EvoGridAdaptiveResponse",
    "EvoGridStateDynamicsNovelty",
    "AsalClipHistoricalNovelty",
    "ASAL_UPSTREAM_COMMIT",
    "HandcraftedVisualNovelty",
    "LineageEventCountProbe",
    "MetricAdapter",
    "MODES_REFERENCE_COMMIT",
    "ModesExactChange",
    "ModesExactComplexity",
    "ModesExactEcology",
    "ModesExactNovelty",
    "RawStateEntropy",
    "UnsupportedMetricInput",
    "asal_canonical_novelty",
    "asal_open_endedness_raw",
    "evogrid_modes_metrics",
    "evogrid_behavioral_metrics",
    "exact_modes_profile",
    "validate_lineage_integrity",
]
