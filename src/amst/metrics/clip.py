"""Pinned ASAL CLIP frame encoder with upstream-compatible preprocessing."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

import numpy as np

from amst.schema import Trajectory

from .asal import asal_canonical_novelty, asal_open_endedness_raw
from .base import MetricAdapter

CLIP_MODEL_ID = "openai/clip-vit-base-patch32"
CLIP_MODEL_REVISION = "3d74acf9a28c67741b2f4f2ea7635f0aaf6f0268"
CLIP_IMAGE_MEAN = (0.48145466, 0.4578275, 0.40821073)
CLIP_IMAGE_STD = (0.26862954, 0.26130258, 0.27577711)
CLIP_PREPROCESSING_ID = "asal-manual-bilinear-224-normalize-v1"


def _projected_image_features(output: Any) -> Any:
    """Return projected CLIP features across Transformers 4 and 5 APIs."""

    projected = getattr(output, "pooler_output", None)
    return output if projected is None else projected


class AsalClipHistoricalNovelty(MetricAdapter):
    """ASAL's visual historical novelty using its declared CLIP model."""

    metric_id = "asal_clip_historical_novelty"
    version = f"0.1.0-{CLIP_MODEL_REVISION[:8]}"
    required_fields = frozenset({"frames"})
    score_direction = "higher"

    def __init__(self, *, cache_dir: Path, device: str = "auto") -> None:
        self.cache_dir = cache_dir
        self.requested_device = device
        self._model: Any | None = None
        self._torch: Any | None = None
        self._resolved_device: str | None = None
        self._torch_version: str | None = None
        self._transformers_version: str | None = None

    def implementation_metadata(self) -> dict[str, str]:
        return {
            "adapter": type(self).__name__,
            "model_id": CLIP_MODEL_ID,
            "model_revision": CLIP_MODEL_REVISION,
            "preprocessing_id": CLIP_PREPROCESSING_ID,
            "resize_backend": "torch_bilinear_align_corners_false",
            "upstream_encoder_backend": "FlaxCLIPModel",
            "benchmark_encoder_backend": "CLIPModel",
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
            from transformers import CLIPModel
        except ImportError as error:
            raise RuntimeError(
                "install the 'vision' optional dependency group"
            ) from error

        if self.requested_device == "auto":
            device = "mps" if torch.backends.mps.is_available() else "cpu"
        else:
            device = self.requested_device
        self._model = (
            CLIPModel.from_pretrained(
                CLIP_MODEL_ID,
                revision=CLIP_MODEL_REVISION,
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
        value = ":".join(
            (
                CLIP_MODEL_ID,
                CLIP_MODEL_REVISION,
                CLIP_PREPROCESSING_ID,
                trajectory.frame_sha256,
            )
        )
        key = hashlib.sha256(value.encode("utf-8")).hexdigest()
        return self.cache_dir / f"{key}.npz"

    def _preprocess_frames(self, frames: np.ndarray) -> Any:
        assert self._torch is not None
        torch = self._torch
        pixels = (
            torch.from_numpy(np.ascontiguousarray(frames.copy()))
            .permute(0, 3, 1, 2)
            .to(dtype=torch.float32)
            / 255.0
        )
        if pixels.shape[-2:] != (224, 224):
            pixels = torch.nn.functional.interpolate(
                pixels,
                size=(224, 224),
                mode="bilinear",
                align_corners=False,
            )
        mean = torch.tensor(CLIP_IMAGE_MEAN, dtype=torch.float32).view(1, 3, 1, 1)
        std = torch.tensor(CLIP_IMAGE_STD, dtype=torch.float32).view(1, 3, 1, 1)
        return (pixels - mean) / std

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
        assert self._model is not None
        assert self._torch is not None
        assert self._resolved_device is not None
        pixels = self._preprocess_frames(trajectory.frames).to(self._resolved_device)
        with self._torch.inference_mode():
            embeddings = _projected_image_features(
                self._model.get_image_features(pixel_values=pixels)
            )
            embeddings = self._torch.nn.functional.normalize(embeddings, dim=-1)
        values = embeddings.detach().to("cpu", dtype=self._torch.float32).numpy()
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(
            path,
            embeddings=values,
            device=np.asarray(self._resolved_device),
            torch_version=np.asarray(self._torch_version),
            transformers_version=np.asarray(self._transformers_version),
            preprocessing_id=np.asarray(CLIP_PREPROCESSING_ID),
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
