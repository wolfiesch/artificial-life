"""Foundational scientific state contracts independent of rendering."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True, slots=True)
class WorldState:
    """One immutable multi-channel world state at a declared simulation step."""

    step: int
    fields: np.ndarray

    def __post_init__(self) -> None:
        if self.step < 0:
            raise ValueError("step must be non-negative")
        fields = np.ascontiguousarray(self.fields, dtype=np.float32)
        if fields.ndim != 3:
            raise ValueError("fields must have shape [channels, height, width]")
        if min(fields.shape) < 1:
            raise ValueError("field dimensions must be positive")
        if not np.isfinite(fields).all():
            raise ValueError("fields must contain only finite values")
        if np.any(fields < 0):
            raise ValueError("matter fields must be non-negative")
        fields.setflags(write=False)
        object.__setattr__(self, "fields", fields)

    @property
    def channel_mass(self) -> tuple[float, ...]:
        """Return total mass independently for each scientific channel."""

        return tuple(float(value) for value in self.fields.sum(axis=(1, 2)))

    @property
    def state_sha256(self) -> str:
        """Hash the numeric representation, shape, and C-order state bytes."""

        digest = hashlib.sha256()
        digest.update(self.fields.dtype.str.encode("utf-8"))
        digest.update(
            json.dumps(self.fields.shape, separators=(",", ":")).encode("utf-8")
        )
        digest.update(self.fields.tobytes(order="C"))
        return digest.hexdigest()
