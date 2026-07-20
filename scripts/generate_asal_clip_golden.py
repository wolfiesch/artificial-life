"""Generate CLIP encoder golden values with ASAL's pinned Flax stack."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from pathlib import Path

import numpy as np

ASAL_COMMIT = "677ba0ea4d3b3ca78273c9906c6e84d2b1481ce7"
MODEL_ID = "openai/clip-vit-base-patch32"
MODEL_REVISION = "3d74acf9a28c67741b2f4f2ea7635f0aaf6f0268"


def reference_cases() -> dict[str, np.ndarray]:
    """Return deterministic uint8 frame sequences at native and resized shapes."""

    rows, columns = np.indices((64, 64))
    motion_frames = []
    for time in range(8):
        center_y = 12 + 5 * time
        center_x = 8 + 6 * time
        distance = (rows - center_y) ** 2 + (columns - center_x) ** 2
        background = np.stack(
            [
                (3 * rows + time * 11) % 256,
                (4 * columns + time * 7) % 256,
                (rows + columns + time * 13) % 256,
            ],
            axis=-1,
        ).astype(np.uint8)
        foreground = np.array([230, 45 + time * 8, 120], dtype=np.uint8)
        motion_frames.append(
            np.where((distance < 70)[..., None], foreground, background)
        )

    blocks = []
    for time in range(4):
        frame = np.zeros((224, 224, 3), dtype=np.uint8)
        frame[..., :] = np.array([18, 24, 30], dtype=np.uint8)
        frame[20:104, 18 + time * 12 : 102 + time * 12] = np.array(
            [220, 55, 45], dtype=np.uint8
        )
        frame[116:206, 118 - time * 10 : 208 - time * 10] = np.array(
            [35, 190, 220], dtype=np.uint8
        )
        blocks.append(frame)
    return {
        "smooth_motion_64": np.stack(motion_frames),
        "color_blocks_224": np.stack(blocks),
    }


def array_sha256(value: np.ndarray) -> str:
    array = np.ascontiguousarray(value)
    digest = hashlib.sha256()
    digest.update(array.dtype.str.encode("utf-8"))
    digest.update(json.dumps(array.shape, separators=(",", ":")).encode("utf-8"))
    digest.update(array.tobytes(order="C"))
    return digest.hexdigest()


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    digest.update(path.read_bytes())
    return digest.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--upstream", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()

    actual_commit = subprocess.run(
        ["git", "-C", str(args.upstream), "rev-parse", "HEAD"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    if actual_commit != ASAL_COMMIT:
        raise ValueError(f"expected ASAL {ASAL_COMMIT}, found {actual_commit}")

    import jax
    import jax.numpy as jnp
    import transformers
    from einops import rearrange
    from transformers import AutoProcessor, FlaxCLIPModel

    processor = AutoProcessor.from_pretrained(MODEL_ID, revision=MODEL_REVISION)
    model = FlaxCLIPModel.from_pretrained(MODEL_ID, revision=MODEL_REVISION)
    image_mean = jnp.asarray(processor.image_processor.image_mean)
    image_std = jnp.asarray(processor.image_processor.image_std)

    def embed(frame: np.ndarray) -> np.ndarray:
        image = jnp.asarray(frame, dtype=jnp.float32) / 255.0
        height, width, channels = image.shape
        if height != 224 or width != 224:
            image = jax.image.resize(image, (224, 224, channels), method="bilinear")
        pixels = rearrange((image - image_mean) / image_std, "H W C -> 1 C H W")
        features = model.get_image_features(pixels)[0]
        normalized = features / jnp.linalg.norm(features, axis=-1, keepdims=True)
        return np.asarray(normalized, dtype=np.float32)

    case_records = []
    for case_id, frames in reference_cases().items():
        embeddings = np.stack([embed(frame) for frame in frames])
        kernel = embeddings @ embeddings.T
        raw = float(np.max(np.tril(kernel, k=-1), axis=-1).mean())
        case_records.append(
            {
                "case_id": case_id,
                "frame_shape": list(frames.shape),
                "frame_sha256": array_sha256(frames),
                "embedding_shape": list(embeddings.shape),
                "embeddings": embeddings.tolist(),
                "upstream_raw_similarity": raw,
                "canonical_historical_novelty": 1.0 - raw,
            }
        )

    payload = {
        "schema_version": "asal-clip-golden-v0.1",
        "upstream_commit": ASAL_COMMIT,
        "upstream_clip_source_sha256": file_sha256(
            args.upstream / "foundation_models" / "clip.py"
        ),
        "model_id": MODEL_ID,
        "model_revision": MODEL_REVISION,
        "reference_backend": "FlaxCLIPModel",
        "jax_version": jax.__version__,
        "transformers_version": transformers.__version__,
        "image_mean": list(processor.image_processor.image_mean),
        "image_std": list(processor.image_processor.image_std),
        "cases": case_records,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
