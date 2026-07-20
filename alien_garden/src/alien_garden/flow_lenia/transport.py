"""Exact mass accounting for Flow-Lenia reintegration tracking."""

from __future__ import annotations

import math

import numpy as np


def periodic_sobel(field: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Return vertical and horizontal Sobel gradients with wraparound edges."""

    values = np.asarray(field, dtype=np.float64)
    if values.ndim != 2:
        raise ValueError("field must be two-dimensional")

    north = np.roll(values, 1, axis=0)
    south = np.roll(values, -1, axis=0)
    west = np.roll(values, 1, axis=1)
    east = np.roll(values, -1, axis=1)
    north_west = np.roll(north, 1, axis=1)
    north_east = np.roll(north, -1, axis=1)
    south_west = np.roll(south, 1, axis=1)
    south_east = np.roll(south, -1, axis=1)

    gradient_y = (
        south_west + 2.0 * south + south_east - north_west - 2.0 * north - north_east
    ) / 8.0
    gradient_x = (
        north_east + 2.0 * east + south_east - north_west - 2.0 * west - south_west
    ) / 8.0
    return gradient_y, gradient_x


def reintegrate(
    fields: np.ndarray,
    flow: np.ndarray,
    *,
    time_step: float,
    temperature: float,
) -> np.ndarray:
    """Move all matter through a periodic world without creating or deleting it.

    Every source cell becomes a uniform square centered on its flow-shifted
    destination. The overlap between that square and each destination cell
    determines how much mass arrives there.
    """

    matter = np.asarray(fields, dtype=np.float64)
    velocity = np.asarray(flow, dtype=np.float64)
    if matter.ndim != 3:
        raise ValueError("fields must have shape [channels, height, width]")
    if velocity.shape != (matter.shape[0], 2, matter.shape[1], matter.shape[2]):
        raise ValueError("flow must have shape [channels, 2, height, width]")
    if not np.isfinite(matter).all() or not np.isfinite(velocity).all():
        raise ValueError("fields and flow must contain only finite values")
    if np.any(matter < 0):
        raise ValueError("fields must be non-negative")
    if not math.isfinite(time_step) or time_step <= 0:
        raise ValueError("time_step must be positive")
    if not math.isfinite(temperature) or temperature <= 0:
        raise ValueError("temperature must be positive")

    channels, height, width = matter.shape
    source_y, source_x = np.indices((height, width), dtype=np.float64)
    result = np.zeros_like(matter, dtype=np.float64)
    candidate_radius = int(np.ceil(temperature + 0.5))
    square_area = (2.0 * temperature) ** 2

    for channel in range(channels):
        target_y = source_y + time_step * velocity[channel, 0]
        target_x = source_x + time_step * velocity[channel, 1]
        base_y = np.floor(target_y).astype(np.int64)
        base_x = np.floor(target_x).astype(np.int64)

        for offset_y in range(-candidate_radius, candidate_radius + 1):
            destination_y = base_y + offset_y
            overlap_y = np.maximum(
                0.0,
                np.minimum(target_y + temperature, destination_y + 0.5)
                - np.maximum(target_y - temperature, destination_y - 0.5),
            )
            if not np.any(overlap_y):
                continue
            for offset_x in range(-candidate_radius, candidate_radius + 1):
                destination_x = base_x + offset_x
                overlap_x = np.maximum(
                    0.0,
                    np.minimum(target_x + temperature, destination_x + 0.5)
                    - np.maximum(target_x - temperature, destination_x - 0.5),
                )
                fraction = overlap_y * overlap_x / square_area
                if not np.any(fraction):
                    continue
                np.add.at(
                    result[channel],
                    (destination_y % height, destination_x % width),
                    matter[channel] * fraction,
                )

    return result


def reintegrate_bincount(
    fields: np.ndarray,
    flow: np.ndarray,
    *,
    time_step: float,
    temperature: float,
    source_coordinates: tuple[np.ndarray, np.ndarray] | None = None,
) -> np.ndarray:
    """Move matter with the reference formula but faster grouped accumulation.

    The reference implementation adds arrivals one source cell at a time with
    ``numpy.add.at``. This version first turns each destination into a flat
    integer address and lets ``numpy.bincount`` total all arrivals sharing that
    address. The geometric formula is unchanged; only the order of additions
    differs, so tiny floating-point differences are expected.
    """

    matter = np.asarray(fields, dtype=np.float64)
    velocity = np.asarray(flow, dtype=np.float64)
    if matter.ndim != 3:
        raise ValueError("fields must have shape [channels, height, width]")
    if velocity.shape != (matter.shape[0], 2, matter.shape[1], matter.shape[2]):
        raise ValueError("flow must have shape [channels, 2, height, width]")
    if not np.isfinite(matter).all() or not np.isfinite(velocity).all():
        raise ValueError("fields and flow must contain only finite values")
    if np.any(matter < 0):
        raise ValueError("fields must be non-negative")
    if not math.isfinite(time_step) or time_step <= 0:
        raise ValueError("time_step must be positive")
    if not math.isfinite(temperature) or temperature <= 0:
        raise ValueError("temperature must be positive")

    channels, height, width = matter.shape
    if source_coordinates is None:
        source_y, source_x = np.indices((height, width), dtype=np.float64)
    else:
        source_y, source_x = source_coordinates
        if source_y.shape != (height, width) or source_x.shape != (height, width):
            raise ValueError("source coordinates must match the field dimensions")

    cell_count = height * width
    result = np.zeros_like(matter, dtype=np.float64)
    candidate_radius = int(np.ceil(temperature + 0.5))
    square_area = (2.0 * temperature) ** 2

    for channel in range(channels):
        target_y = source_y + time_step * velocity[channel, 0]
        target_x = source_x + time_step * velocity[channel, 1]
        base_y = np.floor(target_y).astype(np.int64)
        base_x = np.floor(target_x).astype(np.int64)
        source_matter = matter[channel]

        for offset_y in range(-candidate_radius, candidate_radius + 1):
            destination_y = base_y + offset_y
            overlap_y = np.maximum(
                0.0,
                np.minimum(target_y + temperature, destination_y + 0.5)
                - np.maximum(target_y - temperature, destination_y - 0.5),
            )
            if not np.any(overlap_y):
                continue
            wrapped_y = destination_y % height
            for offset_x in range(-candidate_radius, candidate_radius + 1):
                destination_x = base_x + offset_x
                overlap_x = np.maximum(
                    0.0,
                    np.minimum(target_x + temperature, destination_x + 0.5)
                    - np.maximum(target_x - temperature, destination_x - 0.5),
                )
                fraction = overlap_y * overlap_x / square_area
                if not np.any(fraction):
                    continue
                flat_destination = (wrapped_y * width + destination_x % width).ravel()
                result[channel] += np.bincount(
                    flat_destination,
                    weights=(source_matter * fraction).ravel(),
                    minlength=cell_count,
                ).reshape(height, width)

    return result
