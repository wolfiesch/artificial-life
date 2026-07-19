"""Exact NumPy form of ASAL's historical embedding-similarity score."""

from __future__ import annotations

import numpy as np

ASAL_UPSTREAM_COMMIT = "677ba0ea4d3b3ca78273c9906c6e84d2b1481ce7"


def asal_open_endedness_raw(embeddings: np.ndarray) -> float:
    """Reproduce ASAL ``calc_open_endedness_score``; lower means more novel.

    The reference uses a strict lower triangle filled with zeros rather than
    negative infinity. We intentionally preserve the resulting first-frame zero
    and clipping of negative prior similarities.
    """

    values = np.asarray(embeddings)
    if values.ndim != 2:
        raise ValueError("ASAL embeddings must have shape [time, dimensions]")
    if values.shape[0] == 0 or values.shape[1] == 0:
        raise ValueError("ASAL embeddings cannot be empty")
    if not np.isfinite(values).all():
        raise ValueError("ASAL embeddings must be finite")
    kernel = values @ values.T
    prior_only = np.tril(kernel, k=-1)
    return float(prior_only.max(axis=-1).mean())


def asal_canonical_novelty(embeddings: np.ndarray) -> float:
    """Return a clearly labeled higher-is-more-novel view of the raw score."""

    return 1.0 - asal_open_endedness_raw(embeddings)
