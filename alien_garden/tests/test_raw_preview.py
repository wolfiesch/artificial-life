from __future__ import annotations

import struct

import numpy as np

from alien_garden.raw_preview import two_channel_rgb, write_rgb_png


def test_two_channel_preview_is_linear_and_nearest_neighbor_scaled() -> None:
    fields = np.array([[[0.5]], [[1.0]]], dtype=np.float32)

    image = two_channel_rgb(fields, maximum_density=1.0, pixel_scale=2)

    assert image.shape == (2, 2, 3)
    np.testing.assert_array_equal(image[0, 0], np.array([128, 217, 255]))
    np.testing.assert_array_equal(image[0, 0], image[1, 1])


def test_png_writer_emits_expected_dimensions(tmp_path) -> None:
    image = np.zeros((3, 5, 3), dtype=np.uint8)
    path = tmp_path / "frame.png"

    write_rgb_png(path, image)

    contents = path.read_bytes()
    assert contents.startswith(b"\x89PNG\r\n\x1a\n")
    assert struct.unpack(">II", contents[16:24]) == (5, 3)
