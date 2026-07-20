"""Declared appearance-only trajectory transforms."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Final, Literal

import numpy as np

from .schema import Trajectory

TransformFamily = Literal[
    "identity",
    "brightness",
    "gamma",
    "contrast",
    "translation",
    "box_blur",
    "alternate_renderer",
    "grayscale",
    "invert",
]
TransformPolicyClass = Literal[
    "identity",
    "mild_nuisance",
    "alternate_renderer",
]

APPEARANCE_PANEL_ID: Final = "appearance-v0.2"


@dataclass(frozen=True, slots=True)
class AppearanceTransform:
    transform_id: str
    family: TransformFamily
    policy_class: TransformPolicyClass
    factor: float | None = None
    shift_y: int = 0
    shift_x: int = 0
    channel_order: tuple[int, int, int] = (0, 1, 2)
    blur_radius: int = 0


APPEARANCE_TRANSFORMS = (
    AppearanceTransform("canonical", "identity", "identity"),
    AppearanceTransform(
        "brightness_85", "brightness", "mild_nuisance", factor=0.85
    ),
    AppearanceTransform(
        "brightness_115", "brightness", "mild_nuisance", factor=1.15
    ),
    AppearanceTransform("gamma_85", "gamma", "mild_nuisance", factor=0.85),
    AppearanceTransform("gamma_115", "gamma", "mild_nuisance", factor=1.15),
    AppearanceTransform(
        "contrast_85", "contrast", "mild_nuisance", factor=0.85
    ),
    AppearanceTransform(
        "translate_y2_xminus3",
        "translation",
        "mild_nuisance",
        shift_y=2,
        shift_x=-3,
    ),
    AppearanceTransform(
        "soft_rasterizer_box_blur_1",
        "box_blur",
        "alternate_renderer",
        blur_radius=1,
    ),
    AppearanceTransform(
        "alternate_palette_bgr",
        "alternate_renderer",
        "alternate_renderer",
        channel_order=(2, 1, 0),
    ),
    AppearanceTransform(
        "alternate_palette_gbr",
        "alternate_renderer",
        "alternate_renderer",
        channel_order=(1, 2, 0),
    ),
    AppearanceTransform(
        "grayscale_luma",
        "grayscale",
        "alternate_renderer",
    ),
    AppearanceTransform(
        "inverted_palette",
        "invert",
        "alternate_renderer",
    ),
)


def transform_frames(frames: np.ndarray, transform: AppearanceTransform) -> np.ndarray:
    """Apply one deterministic transform to uint8 RGB frames."""

    if frames.ndim != 4 or frames.shape[-1] != 3 or frames.dtype != np.uint8:
        raise ValueError("appearance transforms require uint8 RGB frame sequences")
    if transform.family == "identity":
        output = frames.copy()
    elif transform.family == "brightness":
        if transform.factor is None or transform.factor <= 0:
            raise ValueError("brightness transforms require a positive factor")
        output = np.rint(frames.astype(np.float32) * transform.factor)
        output = np.clip(output, 0, 255).astype(np.uint8)
    elif transform.family == "gamma":
        if transform.factor is None or transform.factor <= 0:
            raise ValueError("gamma transforms require a positive factor")
        normalized = frames.astype(np.float32) / 255.0
        output = np.rint(255.0 * normalized**transform.factor)
        output = np.clip(output, 0, 255).astype(np.uint8)
    elif transform.family == "contrast":
        if transform.factor is None or transform.factor <= 0:
            raise ValueError("contrast transforms require a positive factor")
        centered = frames.astype(np.float32) - 127.5
        output = np.rint(centered * transform.factor + 127.5)
        output = np.clip(output, 0, 255).astype(np.uint8)
    elif transform.family == "translation":
        output = np.roll(
            frames,
            shift=(transform.shift_y, transform.shift_x),
            axis=(1, 2),
        )
    elif transform.family == "box_blur":
        if transform.blur_radius < 1:
            raise ValueError("box blur transforms require a positive radius")
        accumulator = np.zeros(frames.shape, dtype=np.uint32)
        width = 2 * transform.blur_radius + 1
        for shift_y in range(-transform.blur_radius, transform.blur_radius + 1):
            for shift_x in range(
                -transform.blur_radius, transform.blur_radius + 1
            ):
                accumulator += np.roll(
                    frames,
                    shift=(shift_y, shift_x),
                    axis=(1, 2),
                )
        divisor = width * width
        output = ((accumulator + divisor // 2) // divisor).astype(np.uint8)
    elif transform.family == "alternate_renderer":
        if sorted(transform.channel_order) != [0, 1, 2]:
            raise ValueError("channel_order must be a permutation of RGB channels")
        output = frames[..., list(transform.channel_order)]
    elif transform.family == "grayscale":
        values = frames.astype(np.uint16)
        luma = (
            77 * values[..., 0]
            + 150 * values[..., 1]
            + 29 * values[..., 2]
            + 128
        ) >> 8
        output = np.repeat(luma[..., None], 3, axis=-1).astype(np.uint8)
    elif transform.family == "invert":
        output = 255 - frames
    else:
        raise ValueError(f"unsupported transform family: {transform.family}")
    return np.ascontiguousarray(output)


def apply_appearance_transform(
    trajectory: Trajectory,
    transform: AppearanceTransform,
) -> Trajectory:
    """Create a rendered variant without changing causal source data."""

    if trajectory.frames is None:
        raise ValueError("trajectory has no frames to transform")
    metadata = dict(trajectory.metadata)
    metadata.update(
        {
            "source_run_id": trajectory.run_id,
            "source_state_sha256": trajectory.state_sha256,
            "source_frame_sha256": trajectory.frame_sha256,
            "source_event_sha256": trajectory.event_sha256,
            "source_lineage_sha256": trajectory.lineage_sha256,
            "source_renderer_id": trajectory.metadata.get("renderer_id", "unspecified"),
            "appearance_panel_id": APPEARANCE_PANEL_ID,
            "renderer_id": (
                f"{trajectory.metadata.get('renderer_id', 'unspecified')}"
                f"+{transform.transform_id}"
            ),
            "appearance_only": True,
            "appearance_transform": asdict(transform),
        }
    )
    return Trajectory(
        run_id=f"{trajectory.run_id}--render-{transform.transform_id}",
        fixture_id=trajectory.fixture_id,
        condition_id=f"{trajectory.condition_id}__{transform.transform_id}",
        seed=trajectory.seed,
        states=trajectory.states,
        frames=transform_frames(trajectory.frames, transform),
        sample_steps=trajectory.sample_steps,
        labels=trajectory.labels,
        metadata=metadata,
        events=trajectory.events,
        lineage=trajectory.lineage,
    )


def build_appearance_panel(
    trajectories: tuple[Trajectory, ...],
) -> tuple[Trajectory, ...]:
    return tuple(
        apply_appearance_transform(trajectory, transform)
        for trajectory in trajectories
        for transform in APPEARANCE_TRANSFORMS
    )
