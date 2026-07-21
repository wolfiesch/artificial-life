"""Deterministic offline cinematic rendering from validated Alien Garden runs."""

from __future__ import annotations

import hashlib
import json
import math
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

import numpy as np

from .raw_preview import write_rgb_png
from .run_artifact import RunArtifact, read_run_artifact
from .trajectory import artifact_sha256

TOUR_SCHEMA = "alien-garden-cinematic-tour-v0.1"
CAPTURE_SCHEMA = "alien-garden-offline-capture-v0.2"
OFFLINE_RENDERER_VERSION = "living-microscope-numpy-v0.2"
MAX_CAPTURE_FRAMES = 10_000
MAX_CAPTURE_PIXELS = 250_000_000
MAX_CAPTURE_WORKING_BYTES = 1_500_000_000
PALETTES: Mapping[str, tuple[tuple[float, float, float], ...]] = {
    "aurora": (
        (1.0, 0.22, 0.42),
        (0.12, 0.92, 1.0),
        (0.62, 0.36, 1.0),
        (0.2, 1.0, 0.58),
    ),
    "ember": (
        (1.0, 0.18, 0.04),
        (1.0, 0.72, 0.12),
        (0.72, 0.1, 1.0),
        (0.16, 0.74, 1.0),
    ),
    "abyss": ((0.08, 0.62, 1.0), (0.55, 0.12, 1.0), (0.0, 1.0, 0.72), (1.0, 0.2, 0.62)),
    "mono": (
        (0.92, 0.97, 1.0),
        (0.58, 0.72, 0.82),
        (0.78, 0.82, 0.88),
        (0.44, 0.52, 0.6),
    ),
}


@dataclass(frozen=True, slots=True)
class CameraShot:
    """One replay checkpoint and deterministic camera pose."""

    step: int
    hold_frames: int = 24
    center_x: float = 0.5
    center_y: float = 0.5
    zoom: float = 1.0
    exposure: float = 2.4
    palette: str = "aurora"

    def __post_init__(self) -> None:
        if self.step < 0 or not 1 <= self.hold_frames <= 3_600:
            raise ValueError(
                "shot step must be non-negative and hold_frames must be in [1, 3600]"
            )
        if not 0.0 <= self.center_x <= 1.0 or not 0.0 <= self.center_y <= 1.0:
            raise ValueError("shot centers must be normalized to [0, 1]")
        if not math.isfinite(self.zoom) or not 1.0 <= self.zoom <= 64.0:
            raise ValueError("shot zoom must be finite and in [1, 64]")
        if not math.isfinite(self.exposure) or not 0.05 <= self.exposure <= 64.0:
            raise ValueError("shot exposure must be finite and in [0.05, 64]")
        if self.palette not in PALETTES:
            raise ValueError(f"unsupported palette: {self.palette}")

    def to_dict(self) -> dict[str, Any]:
        return {
            "step": self.step,
            "hold_frames": self.hold_frames,
            "center_x": self.center_x,
            "center_y": self.center_y,
            "zoom": self.zoom,
            "exposure": self.exposure,
            "palette": self.palette,
        }

    @classmethod
    def from_dict(cls, values: Mapping[str, Any]) -> CameraShot:
        expected = {
            "step",
            "hold_frames",
            "center_x",
            "center_y",
            "zoom",
            "exposure",
            "palette",
        }
        if set(values) != expected:
            raise ValueError(f"camera shot keys must be exactly {sorted(expected)}")
        return cls(
            step=int(values["step"]),
            hold_frames=int(values["hold_frames"]),
            center_x=float(values["center_x"]),
            center_y=float(values["center_y"]),
            zoom=float(values["zoom"]),
            exposure=float(values["exposure"]),
            palette=str(values["palette"]),
        )


@dataclass(frozen=True, slots=True)
class CinematicTour:
    """Versioned offline camera tour independent of simulation execution."""

    title: str
    fps: int
    width: int
    height: int
    transition_frames: int
    shots: tuple[CameraShot, ...]

    def __post_init__(self) -> None:
        object.__setattr__(self, "shots", tuple(self.shots))
        if not self.title:
            raise ValueError("tour title must be non-empty")
        if not 1 <= self.fps <= 120:
            raise ValueError("tour fps must be in [1, 120]")
        if not 64 <= self.width <= 7680 or not 64 <= self.height <= 4320:
            raise ValueError(
                "tour dimensions must fit supported offline capture bounds"
            )
        if not 0 <= self.transition_frames <= 600:
            raise ValueError("transition_frames must be in [0, 600]")
        if not self.shots:
            raise ValueError("tour requires at least one shot")
        frame_count = sum(shot.hold_frames for shot in self.shots)
        frame_count += self.transition_frames * (len(self.shots) - 1)
        if frame_count > MAX_CAPTURE_FRAMES:
            raise ValueError(
                f"tour exceeds the {MAX_CAPTURE_FRAMES}-frame safety bound"
            )
        if frame_count * self.width * self.height > MAX_CAPTURE_PIXELS:
            raise ValueError(
                f"tour exceeds the {MAX_CAPTURE_PIXELS}-pixel safety bound"
            )

    @property
    def canonical_document(self) -> bytes:
        return _canonical_json(self.to_dict())

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.canonical_document).hexdigest()

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": TOUR_SCHEMA,
            "title": self.title,
            "fps": self.fps,
            "width": self.width,
            "height": self.height,
            "transition_frames": self.transition_frames,
            "shots": [shot.to_dict() for shot in self.shots],
        }

    @classmethod
    def from_document(cls, document: bytes) -> CinematicTour:
        try:
            values = json.loads(document)
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise ValueError("tour must contain UTF-8 JSON") from error
        if not isinstance(values, dict):
            raise ValueError("tour must be a JSON object")
        expected = {
            "schema_version",
            "title",
            "fps",
            "width",
            "height",
            "transition_frames",
            "shots",
        }
        if set(values) != expected or values["schema_version"] != TOUR_SCHEMA:
            raise ValueError("unsupported or malformed cinematic tour")
        tour = cls(
            title=str(values["title"]),
            fps=int(values["fps"]),
            width=int(values["width"]),
            height=int(values["height"]),
            transition_frames=int(values["transition_frames"]),
            shots=tuple(CameraShot.from_dict(item) for item in values["shots"]),
        )
        return tour


def load_tour(path: str | Path) -> CinematicTour:
    """Load one canonical versioned cinematic tour."""

    return CinematicTour.from_document(Path(path).read_bytes())


def default_tour(
    artifact: RunArtifact, *, title: str = "Alien Garden discovery"
) -> CinematicTour:
    """Create a useful camera tour over the first, middle, and final checkpoints."""

    states = artifact.states
    indices = tuple(dict.fromkeys((0, len(states) // 2, len(states) - 1)))
    return CinematicTour(
        title=title,
        fps=30,
        width=1280,
        height=720,
        transition_frames=24,
        shots=tuple(
            CameraShot(
                step=states[index].step,
                hold_frames=36,
                zoom=1.0 if index == 0 else 1.35,
                exposure=2.4,
                palette="aurora",
            )
            for index in indices
        ),
    )


def write_tour(path: str | Path, tour: CinematicTour) -> Path:
    """Create a canonical tour document without replacing an existing composition."""

    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("xb") as handle:
        handle.write(tour.canonical_document)
    return destination


def render_offline_tour(
    artifact_path: str | Path,
    tour: CinematicTour,
    output_directory: str | Path,
) -> Path:
    """Render an exact PNG sequence whose quality is independent of real-time speed."""

    source = Path(artifact_path)
    artifact = read_run_artifact(source)
    _validate_render_resources(tour.width, tour.height, artifact.config.channels)
    states_by_step = {state.step: state for state in artifact.states}
    ordered_states = tuple(sorted(artifact.states, key=lambda item: item.step))
    previous_states_by_step = {
        state.step: ordered_states[index - 1] if index else None
        for index, state in enumerate(ordered_states)
    }
    resources_by_step = {
        resource.step: resource for resource in artifact.resource_states
    }
    unknown_steps = sorted({shot.step for shot in tour.shots} - set(states_by_step))
    if unknown_steps:
        raise ValueError(
            f"tour references unavailable replay checkpoints: {unknown_steps}"
        )

    destination = Path(output_directory)
    if destination.exists():
        raise FileExistsError(f"refusing to overwrite capture directory: {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = Path(
        tempfile.mkdtemp(prefix=f".{destination.name}.", dir=destination.parent)
    )
    try:
        frames_directory = temporary / "frames"
        frames_directory.mkdir()
        frame_records: list[dict[str, Any]] = []
        rendered_poses: dict[CameraShot, Path] = {}
        poses = _tour_poses(tour)
        for index, pose in enumerate(poses):
            state = states_by_step[pose.step]
            previous_state = previous_states_by_step[state.step]
            filename = f"frame-{index:06d}.png"
            frame_path = frames_directory / filename
            rendered_path = rendered_poses.get(pose)
            if rendered_path is None:
                image = _render_fields(
                    state.fields,
                    resource_field=resources_by_step[state.step].field,
                    previous_fields=(
                        previous_state.fields if previous_state is not None else None
                    ),
                    width=tour.width,
                    height=tour.height,
                    center_x=pose.center_x,
                    center_y=pose.center_y,
                    zoom=pose.zoom,
                    exposure=pose.exposure,
                    palette=pose.palette,
                )
                write_rgb_png(frame_path, image)
                rendered_poses[pose] = frame_path
            else:
                shutil.copyfile(rendered_path, frame_path)
            frame_records.append(
                {
                    "index": index,
                    "source_step": state.step,
                    "previous_source_step": (
                        previous_state.step if previous_state is not None else None
                    ),
                    "state_sha256": state.state_sha256,
                    "previous_state_sha256": (
                        previous_state.state_sha256
                        if previous_state is not None
                        else None
                    ),
                    "resource_state_sha256": resources_by_step[state.step].state_sha256,
                    "camera": pose.to_dict(),
                    "file": f"frames/{filename}",
                    "sha256": _sha256_file(frame_path),
                }
            )
        manifest = {
            "schema_version": CAPTURE_SCHEMA,
            "artifact": source.name,
            "artifact_sha256": artifact_sha256(source),
            "run_id": artifact.spec.run_id,
            "tour_sha256": tour.sha256,
            "fps": tour.fps,
            "width": tour.width,
            "height": tour.height,
            "frame_count": len(frame_records),
            "deterministic_png_sequence": True,
            "renderer_version": OFFLINE_RENDERER_VERSION,
            "simulation_interpolation": "none; each image identifies its recorded source checkpoint",
            "video_encoding_nondeterminism": "container bytes may vary with ffmpeg version and codec settings",
            "ffmpeg_command": f"ffmpeg -framerate {tour.fps} -i frames/frame-%06d.png -c:v libx264 -pix_fmt yuv420p tour.mp4",
            "frames": frame_records,
        }
        (temporary / "tour.json").write_bytes(tour.canonical_document)
        (temporary / "manifest.json").write_bytes(_canonical_json(manifest))
        temporary.rename(destination)
    except Exception:
        shutil.rmtree(temporary, ignore_errors=True)
        raise
    return destination


def _tour_poses(tour: CinematicTour) -> tuple[CameraShot, ...]:
    poses: list[CameraShot] = []
    for index, shot in enumerate(tour.shots):
        if index:
            previous = tour.shots[index - 1]
            for offset in range(1, tour.transition_frames + 1):
                fraction = offset / (tour.transition_frames + 1)
                eased = fraction * fraction * (3.0 - 2.0 * fraction)
                poses.append(
                    CameraShot(
                        step=previous.step if fraction < 0.5 else shot.step,
                        hold_frames=1,
                        center_x=_lerp(previous.center_x, shot.center_x, eased),
                        center_y=_lerp(previous.center_y, shot.center_y, eased),
                        zoom=_lerp(previous.zoom, shot.zoom, eased),
                        exposure=_lerp(previous.exposure, shot.exposure, eased),
                        palette=previous.palette if fraction < 0.5 else shot.palette,
                    )
                )
        poses.extend(
            CameraShot(**{**shot.to_dict(), "hold_frames": 1})
            for _ in range(shot.hold_frames)
        )
    return tuple(poses)


def render_cinematic_frame(
    fields: np.ndarray,
    *,
    resource_field: np.ndarray | None = None,
    previous_fields: np.ndarray | None = None,
    width: int = 1280,
    height: int = 720,
    center_x: float = 0.5,
    center_y: float = 0.5,
    zoom: float = 1.0,
    exposure: float = 2.4,
    palette: str = "aurora",
) -> np.ndarray:
    """Render one presentation-only frame with the offline tour visual language."""

    source = np.asarray(fields, dtype=np.float32)
    if source.ndim != 3 or not np.isfinite(source).all() or np.any(source < 0):
        raise ValueError("cinematic fields must be finite non-negative [channel,y,x]")
    resources = (
        np.zeros(source.shape[1:], dtype=np.float32)
        if resource_field is None
        else np.asarray(resource_field, dtype=np.float32)
    )
    if (
        resources.shape != source.shape[1:]
        or not np.isfinite(resources).all()
        or np.any(resources < 0)
    ):
        raise ValueError(
            "resource field must be finite, non-negative, and world-shaped"
        )
    previous = None
    if previous_fields is not None:
        previous = np.asarray(previous_fields, dtype=np.float32)
        if (
            previous.shape != source.shape
            or not np.isfinite(previous).all()
            or np.any(previous < 0)
        ):
            raise ValueError(
                "previous fields must be finite, non-negative, and match the current fields"
            )
    CameraShot(
        step=0,
        hold_frames=1,
        center_x=center_x,
        center_y=center_y,
        zoom=zoom,
        exposure=exposure,
        palette=palette,
    )
    if not 64 <= width <= 7680 or not 64 <= height <= 4320:
        raise ValueError("cinematic frame dimensions are outside supported bounds")
    _validate_render_resources(width, height, source.shape[0])
    return _render_fields(
        source,
        resources,
        previous_fields=previous,
        width=width,
        height=height,
        center_x=center_x,
        center_y=center_y,
        zoom=zoom,
        exposure=exposure,
        palette=palette,
    )


def _validate_render_resources(width: int, height: int, channels: int) -> None:
    estimated_bytes = width * height * (channels + 24) * 8
    if estimated_bytes > MAX_CAPTURE_WORKING_BYTES:
        raise ValueError(
            "cinematic render exceeds the bounded working-memory estimate: "
            f"{estimated_bytes} > {MAX_CAPTURE_WORKING_BYTES} bytes"
        )


def _render_fields(
    fields: np.ndarray,
    resource_field: np.ndarray,
    *,
    previous_fields: np.ndarray | None = None,
    width: int,
    height: int,
    center_x: float,
    center_y: float,
    zoom: float,
    exposure: float,
    palette: str,
) -> np.ndarray:
    sampled = _sample_periodic(fields, width, height, center_x, center_y, zoom)
    sampled = np.maximum(sampled, 0.0) * exposure
    colors = np.asarray(PALETTES[palette], dtype=np.float64)
    if sampled.shape[0] > len(colors):
        repeats = math.ceil(sampled.shape[0] / len(colors))
        colors = np.tile(colors, (repeats, 1))

    center = np.sum(sampled, axis=0)
    source_density = np.sum(np.maximum(fields, 0.0), axis=0)
    spatial_sources = np.stack(
        (
            np.roll(source_density, -1, axis=1),
            np.roll(source_density, 1, axis=1),
            np.roll(source_density, 1, axis=0),
            np.roll(source_density, -1, axis=0),
            _periodic_blur(source_density, passes=2),
            _periodic_blur(source_density, passes=5),
        )
    )
    east, west, south, north, near_blur, far_blur = (
        _sample_periodic(spatial_sources, width, height, center_x, center_y, zoom)
        * exposure
    )
    gradient_x = east - west
    gradient_y = south - north
    gradient_length = np.sqrt(gradient_x * gradient_x + gradient_y * gradient_y)
    edge = _smoothstep(0.030, 0.28, gradient_length)
    body = _smoothstep(0.018, 0.42, center)
    inner = _smoothstep(0.10, 0.72, center)
    curvature = np.abs(east + west + south + north - 4.0 * center)

    chroma = sampled * sampled
    chroma_total = np.maximum(np.sum(chroma, axis=0), 1e-6)
    tissue_hue = (
        np.einsum("chw,ck->hwk", chroma, colors[: sampled.shape[0]], optimize=True)
        / chroma_total[..., None]
    )
    tissue = tissue_hue * (1.0 - np.exp(-center * 1.65))[..., None]

    normal_x = -gradient_x * 4.2
    normal_y = -gradient_y * 4.2
    normal_z = np.full_like(center, 0.48)
    normal_length = np.sqrt(
        normal_x * normal_x + normal_y * normal_y + normal_z * normal_z
    )
    light = np.asarray((-0.45, -0.72, 0.82), dtype=np.float64)
    light /= np.linalg.norm(light)
    diffuse = 0.38 + 0.72 * np.maximum(
        0.0,
        (normal_x * light[0] + normal_y * light[1] + normal_z * light[2])
        / normal_length,
    )
    normalized_z = normal_z / normal_length
    rim = np.power(1.0 - np.maximum(0.0, normalized_z), 1.5)

    cyan_membrane = np.asarray((0.06, 0.84, 0.94), dtype=np.float64)
    magenta_tissue = np.asarray((1.00, 0.12, 0.43), dtype=np.float64)
    teal_haze = np.asarray((0.01, 0.22, 0.25), dtype=np.float64)
    rgb = np.empty((height, width, 3), dtype=np.float64)
    rgb[:] = (0.002, 0.006, 0.008)
    rgb += tissue * (diffuse * (0.24 + 0.48 * body))[..., None]
    outer_edge = edge * (1.0 - _smoothstep(0.28, 0.74, center))
    rgb += cyan_membrane * (outer_edge * (0.28 + 0.32 * rim))[..., None]
    rgb += (
        magenta_tissue * (_smoothstep(0.035, 0.26, curvature) * inner * 0.28)[..., None]
    )
    rgb += (
        cyan_membrane
        * (_smoothstep(0.035, 0.30, near_blur) * (1.0 - body) * 0.09)[..., None]
    )
    rgb += (
        teal_haze
        * (_smoothstep(0.055, 0.24, far_blur) * (1.0 - body) * 0.008)[..., None]
    )

    if previous_fields is not None:
        previous_sampled = _sample_periodic(
            previous_fields, width, height, center_x, center_y, zoom
        )
        previous_center = np.sum(np.maximum(previous_sampled, 0.0), axis=0) * exposure
        temporal_delta = center - previous_center
        arriving = _smoothstep(0.004, 0.10, np.maximum(temporal_delta, 0.0))
        receding = _smoothstep(0.004, 0.10, np.maximum(-temporal_delta, 0.0))
        wake = _smoothstep(
            0.006,
            0.14,
            _periodic_blur(np.maximum(previous_center - center, 0.0), passes=2),
        )
        motion_strength = 0.55
        rgb += (
            cyan_membrane
            * (arriving * motion_strength * (0.08 + 0.10 * edge))[..., None]
        )
        rgb += magenta_tissue * (receding * motion_strength * 0.055)[..., None]
        rgb += (
            teal_haze * (wake * motion_strength * (1.0 - 0.55 * body) * 0.14)[..., None]
        )

    resource_sample = _sample_periodic(
        resource_field[None, ...],
        width,
        height,
        center_x,
        center_y,
        zoom,
    )[0]
    resource_peak = max(float(np.max(resource_field)), np.finfo(np.float64).eps)
    resource_density = resource_sample / resource_peak
    rgb += resource_density[..., None] * np.asarray((0.02, 0.32, 0.30)) * 0.64

    screen_x = (np.arange(width, dtype=np.float64) + 0.5) / width
    screen_y = (np.arange(height, dtype=np.float64) + 0.5) / height
    vignette_distance = np.sqrt(
        (screen_x[None, :] - 0.5) ** 2 + (screen_y[:, None] - 0.5) ** 2
    )
    vignette = 1.0 - _smoothstep(0.30, 0.78, vignette_distance)
    rgb *= (0.52 + 0.48 * vignette)[..., None]
    rgb = 1.0 - np.exp(-np.maximum(rgb, 0.0) * 1.04)
    rgb = np.power(np.maximum(rgb, 0.0), 1.0 / 2.2)
    return np.rint(np.clip(rgb, 0.0, 1.0) * 255.0).astype(np.uint8)


def _smoothstep(lower: float, upper: float, values: np.ndarray) -> np.ndarray:
    scaled = np.clip((values - lower) / (upper - lower), 0.0, 1.0)
    return scaled * scaled * (3.0 - 2.0 * scaled)


def _sample_periodic(
    fields: np.ndarray,
    width: int,
    height: int,
    center_x: float,
    center_y: float,
    zoom: float,
) -> np.ndarray:
    source = np.asarray(fields, dtype=np.float64)
    channels, source_height, source_width = source.shape
    x = ((np.arange(width, dtype=np.float64) + 0.5) / width - 0.5) / zoom + center_x
    y = ((np.arange(height, dtype=np.float64) + 0.5) / height - 0.5) / zoom + center_y
    source_x = np.mod(x * source_width - 0.5, source_width)
    source_y = np.mod(y * source_height - 0.5, source_height)
    x0 = np.floor(source_x).astype(np.int64)
    y0 = np.floor(source_y).astype(np.int64)
    x1 = (x0 + 1) % source_width
    y1 = (y0 + 1) % source_height
    wx = source_x - x0
    wy = source_y - y0
    result = np.empty((channels, height, width), dtype=np.float64)
    for channel in range(channels):
        plane = source[channel]
        top = plane[np.ix_(y0, x0)] * (1.0 - wx) + plane[np.ix_(y0, x1)] * wx
        bottom = plane[np.ix_(y1, x0)] * (1.0 - wx) + plane[np.ix_(y1, x1)] * wx
        result[channel] = top * (1.0 - wy[:, None]) + bottom * wy[:, None]
    return result


def _periodic_blur(values: np.ndarray, *, passes: int) -> np.ndarray:
    result = np.asarray(values, dtype=np.float64)
    for _ in range(passes):
        result = (
            result
            + np.roll(result, 1, axis=0)
            + np.roll(result, -1, axis=0)
            + np.roll(result, 1, axis=1)
            + np.roll(result, -1, axis=1)
        ) / 5.0
    return result


def _lerp(start: float, end: float, fraction: float) -> float:
    return start + (end - start) * fraction


def _canonical_json(values: Mapping[str, Any]) -> bytes:
    return (json.dumps(values, sort_keys=True, separators=(",", ":")) + "\n").encode(
        "utf-8"
    )


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()
