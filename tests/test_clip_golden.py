from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from amst.metrics.asal import asal_canonical_novelty, asal_open_endedness_raw
from amst.metrics.clip import (
    CLIP_IMAGE_MEAN,
    CLIP_IMAGE_STD,
    CLIP_MODEL_ID,
    CLIP_MODEL_REVISION,
)


def test_flax_clip_golden_is_normalized_and_formula_consistent() -> None:
    path = Path(__file__).parent / "fixtures" / "asal_clip_reference_golden.json"
    golden = json.loads(path.read_text())
    assert golden["model_id"] == CLIP_MODEL_ID
    assert golden["model_revision"] == CLIP_MODEL_REVISION
    assert golden["image_mean"] == list(CLIP_IMAGE_MEAN)
    assert golden["image_std"] == list(CLIP_IMAGE_STD)
    assert {case["case_id"] for case in golden["cases"]} == {
        "smooth_motion_64",
        "color_blocks_224",
    }
    for case in golden["cases"]:
        embeddings = np.asarray(case["embeddings"], dtype=np.float32)
        assert embeddings.shape == tuple(case["embedding_shape"])
        assert np.linalg.norm(embeddings, axis=-1) == pytest.approx(
            np.ones(len(embeddings)), abs=1e-6
        )
        assert asal_open_endedness_raw(embeddings) == pytest.approx(
            case["upstream_raw_similarity"], abs=1e-7
        )
        assert asal_canonical_novelty(embeddings) == pytest.approx(
            case["canonical_historical_novelty"], abs=1e-7
        )
