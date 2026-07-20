"""Measured, dependency-free NumPy acceleration for Flow-Lenia."""

from __future__ import annotations

import numpy as np

from .config import FlowLeniaConfig
from .reference import FlowLeniaRule, ReferenceFlowLenia
from .transport import reintegrate_bincount


class OptimizedNumpyFlowLenia(ReferenceFlowLenia):
    """Reference equations with faster mass accumulation and cached coordinates."""

    backend_name = "numpy_optimized"

    def __init__(self, config: FlowLeniaConfig, rule: FlowLeniaRule) -> None:
        super().__init__(config, rule)
        self._source_coordinates = np.indices(
            (config.height, config.width), dtype=np.float64
        )

    def transport(self, fields: np.ndarray, velocity: np.ndarray) -> np.ndarray:
        """Move a matter-shaped extensive field using grouped accumulation."""

        values = self._validated_fields(fields)
        return reintegrate_bincount(
            values,
            velocity,
            time_step=self.config.time_step,
            temperature=self.rule.temperature,
            source_coordinates=(
                self._source_coordinates[0],
                self._source_coordinates[1],
            ),
        )
