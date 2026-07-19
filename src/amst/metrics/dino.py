"""Pinned DINOv2 frame encoder with ASAL-compatible historical scoring."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

import numpy as np

from amst.schema import Trajectory

from .asal import asal_canonical_novelty, asal_open_endedness_raw
from .base import MetricAdapter

DINO_MODEL_ID = "facebook/dinov2-base"
DINO_MODEL_REVISION = "f9e44c814b77203eaa57a6bdbbd535f21ede1415"


class DinoV2HistoricalNovelty(MetricAdapter):
    metric_id = "dinov2_asal_historical_novelty"
    version = f"0.1.0-{DINO_MODEL_REVISION[:8]}"
    required_fields = frozenset({"frames"})
    score_direction = "higher"

    def __init__(self, *, cache_dir: Path, device: str = "auto") -> None:
        self.cache_dir = cache_dir
        self.requested_device = device
        self._processor: Any | None = None
        self._model: Any | None = None
        self._torch: Any | None = None
        self._resolved_device: str | None = None
        self._torch_version: str | None = None
        self._transformers_version: str | None = None

    def implementation_metadata(self) -> dict[str, str]:
        return {
            "adapter": type(self).__name__,
            "model_id": DINO_MODEL_ID,
            "model_revision": DINO_MODEL_REVISION,
            "device": self._resolved_device or self.requested_device,
            "torch_version": self._torch_version or "not_loaded",
            "transformers_version": self._transformers_version or "not_loaded",
        }

    def _load(self) -> None:
        if self._model is not None:
            return
        try:
            import torch
            import transformers
            from transformers import AutoImageProcessor, AutoModel
        except ImportError as error:
            raise RuntimeError(
                "install the 'vision' optional dependency group"
            ) from error

        if self.requested_device == "auto":
            device = "mps" if torch.backends.mps.is_available() else "cpu"
        else:
            device = self.requested_device
        self._processor = AutoImageProcessor.from_pretrained(
            DINO_MODEL_ID,
            revision=DINO_MODEL_REVISION,
            backend="torchvision",
        )
        self._model = (
            AutoModel.from_pretrained(
                DINO_MODEL_ID,
                revision=DINO_MODEL_REVISION,
            )
            .eval()
            .to(device)
        )
        self._torch = torch
        self._resolved_device = device
        self._torch_version = torch.__version__
        self._transformers_version = transformers.__version__

    def _cache_path(self, trajectory: Trajectory) -> Path:
        assert trajectory.frame_sha256 is not None
        value = f"{DINO_MODEL_ID}:{DINO_MODEL_REVISION}:{trajectory.frame_sha256}:torchvision-processor-v2-provenance"
        key = hashlib.sha256(value.encode("utf-8")).hexdigest()
        return self.cache_dir / f"{key}.npz"

    def _embeddings(self, trajectory: Trajectory) -> tuple[np.ndarray, bool]:
        assert trajectory.frames is not None
        path = self._cache_path(trajectory)
        if path.exists():
            with np.load(path, allow_pickle=False) as cached:
                self._resolved_device = str(cached["device"].item())
                self._torch_version = str(cached["torch_version"].item())
                self._transformers_version = str(cached["transformers_version"].item())
                return cached["embeddings"], True

        self._load()
        assert self._processor is not None
        assert self._model is not None
        assert self._torch is not None
        assert self._resolved_device is not None
        writable_frames = [frame.copy() for frame in trajectory.frames]
        inputs = self._processor(images=writable_frames, return_tensors="pt")
        inputs = {key: value.to(self._resolved_device) for key, value in inputs.items()}
        with self._torch.inference_mode():
            output = self._model(**inputs)
            embeddings = output.last_hidden_state[:, 0, :]
            embeddings = self._torch.nn.functional.normalize(embeddings, dim=-1)
        values = embeddings.detach().to("cpu", dtype=self._torch.float32).numpy()
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(
            path,
            embeddings=values,
            device=np.asarray(self._resolved_device),
            torch_version=np.asarray(self._torch_version),
            transformers_version=np.asarray(self._transformers_version),
        )
        return values, False

    def _score(self, trajectory: Trajectory) -> tuple[float, dict[str, float]]:
        embeddings, cache_hit = self._embeddings(trajectory)
        raw = asal_open_endedness_raw(embeddings)
        canonical = asal_canonical_novelty(embeddings)
        return canonical, {
            "asal_upstream_raw_similarity": raw,
            "canonical_historical_novelty": canonical,
            "identical_sequence_canonical_baseline": 1.0 / embeddings.shape[0],
            "sampled_frame_count": float(embeddings.shape[0]),
            "embedding_dimensions": float(embeddings.shape[1]),
            "embedding_cache_hit": float(cache_hit),
        }
