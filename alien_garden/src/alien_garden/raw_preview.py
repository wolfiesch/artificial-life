"""Minimal raw channel previews kept separate from scientific simulation state."""

from __future__ import annotations

import math
import struct
import zlib
from pathlib import Path

import numpy as np


def two_channel_rgb(
    fields: np.ndarray, *, maximum_density: float, pixel_scale: int = 1
) -> np.ndarray:
    """Map channel 0 to red and channel 1 to cyan with a declared linear scale."""

    values = np.asarray(fields, dtype=np.float64)
    if values.ndim != 3 or values.shape[0] != 2:
        raise ValueError("raw two-channel previews require exactly two channels")
    if not np.isfinite(values).all() or np.any(values < 0):
        raise ValueError("preview fields must contain finite non-negative values")
    if not math.isfinite(maximum_density) or maximum_density <= 0:
        raise ValueError("maximum_density must be positive")
    if pixel_scale < 1:
        raise ValueError("pixel_scale must be at least 1")
    normalized = np.clip(values / maximum_density, 0.0, 1.0)
    image = np.stack((normalized[0], normalized[1] * 0.85, normalized[1]), axis=-1)
    image = np.rint(image * 255.0).astype(np.uint8)
    if pixel_scale > 1:
        image = np.repeat(np.repeat(image, pixel_scale, axis=0), pixel_scale, axis=1)
    return image


def write_rgb_png(path: str | Path, image: np.ndarray) -> None:
    """Write an RGB uint8 array as PNG using only the Python standard library."""

    pixels = np.asarray(image)
    if pixels.ndim != 3 or pixels.shape[2] != 3 or pixels.dtype != np.uint8:
        raise ValueError("image must be an RGB uint8 array")
    height, width, _ = pixels.shape
    raw_rows = b"".join(b"\x00" + pixels[row].tobytes() for row in range(height))

    def chunk(kind: bytes, payload: bytes) -> bytes:
        body = kind + payload
        return (
            struct.pack(">I", len(payload)) + body + struct.pack(">I", zlib.crc32(body))
        )

    contents = b"\x89PNG\r\n\x1a\n"
    contents += chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
    contents += chunk(b"IDAT", zlib.compress(raw_rows, level=9))
    contents += chunk(b"IEND", b"")
    Path(path).write_bytes(contents)
