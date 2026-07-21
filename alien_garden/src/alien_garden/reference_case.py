"""Load a declared Flow-Lenia reference case from a versioned JSON file."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Mapping

from .contracts import WorldState
from .flow_lenia import FlowLeniaConfig, FlowLeniaRule, KernelSpec, seeded_patch_state


@dataclass(frozen=True, slots=True)
class ReferenceCase:
    """Parameters, initialization, and expected milestones for one fixed run."""

    identifier: str
    config: FlowLeniaConfig
    rule: FlowLeniaRule
    patch_size: int
    initial_amplitude: float
    patch_centers: tuple[tuple[float, float], ...]
    patch_cell_scale: int
    steps: int
    checkpoints: tuple[int, ...]
    expected_sha256: Mapping[int, str]

    def seeded_state(self, config: FlowLeniaConfig | None = None) -> WorldState:
        """Create this case's declared deterministic initial matter state."""

        return seeded_patch_state(
            config or self.config,
            patch_size=self.patch_size,
            amplitude=self.initial_amplitude,
            centers=self.patch_centers,
            cell_scale=self.patch_cell_scale,
        )


def load_reference_case(path: str | Path) -> ReferenceCase:
    """Parse and validate a reference-case JSON document."""

    return parse_reference_case(Path(path).read_bytes())


def parse_reference_case(document: bytes) -> ReferenceCase:
    """Parse and validate an in-memory reference-case document."""

    try:
        data = json.loads(document)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError("reference case must contain UTF-8 JSON") from error
    if not isinstance(data, dict):
        raise ValueError("reference case must be a JSON object")
    if data.get("schema_version") != "alien-garden-flow-lenia-case-v0.1":
        raise ValueError("unsupported reference-case schema_version")

    world = data["world"]
    config = FlowLeniaConfig(
        height=world["height"],
        width=world["width"],
        channels=world["channels"],
        time_step=world["time_step"],
        kernel_radius=world["kernel_radius"],
        seed=data["initial_state"]["seed"],
    )
    kernels = tuple(
        KernelSpec(
            source_channel=values["source_channel"],
            target_channel=values["target_channel"],
            radius_scale=values["radius_scale"],
            ring_centers=tuple(values["ring_centers"]),
            ring_weights=tuple(values["ring_weights"]),
            ring_widths=tuple(values["ring_widths"]),
            growth_center=values["growth_center"],
            growth_width=values["growth_width"],
            growth_weight=values["growth_weight"],
        )
        for values in data["rule"]["kernels"]
    )
    rule = FlowLeniaRule(
        kernels=kernels,
        concentration_threshold=data["rule"]["concentration_threshold"],
        concentration_power=data["rule"]["concentration_power"],
        temperature=data["rule"]["temperature"],
    )
    run = data["run"]
    if not isinstance(run["steps"], int) or run["steps"] < 0:
        raise ValueError("run steps must be a non-negative integer")
    checkpoints = tuple(run["checkpoints"])
    if (
        not checkpoints
        or checkpoints[0] != 0
        or checkpoints != tuple(sorted(set(checkpoints)))
        or checkpoints[-1] > run["steps"]
    ):
        raise ValueError(
            "checkpoints must be unique, ordered, start at 0, and fit the run"
        )
    expected_sha256 = {
        int(step): digest for step, digest in run["expected_sha256"].items()
    }
    if set(expected_sha256) != set(checkpoints):
        raise ValueError("every checkpoint must have one expected hash")
    if any(
        len(digest) != 64
        or any(character not in "0123456789abcdef" for character in digest)
        for digest in expected_sha256.values()
    ):
        raise ValueError("expected hashes must be lowercase SHA-256 values")

    initial = data["initial_state"]
    kind = initial.get("kind")
    if kind not in {"centered_uniform_random_patch", "uniform_random_patches"}:
        raise ValueError("unsupported initial_state kind")
    if not 1 <= initial["patch_size"] <= min(config.height, config.width):
        raise ValueError("initial patch_size must fit inside the world")
    if not math.isfinite(initial["amplitude"]) or initial["amplitude"] <= 0:
        raise ValueError("initial amplitude must be positive")
    if kind == "centered_uniform_random_patch":
        if set(initial) != {"kind", "seed", "patch_size", "amplitude"}:
            raise ValueError("centered initial_state has unexpected or missing keys")
        patch_centers = ((0.5, 0.5),)
    else:
        required = {
            "kind",
            "seed",
            "patch_size",
            "amplitude",
            "centers",
        }
        if set(initial) not in {
            frozenset(required),
            frozenset(required | {"cell_scale"}),
        }:
            raise ValueError("multi-patch initial_state has unexpected or missing keys")
        centers = initial["centers"]
        if (
            not isinstance(centers, list)
            or not 2 <= len(centers) <= 64
            or any(
                not isinstance(center, list) or len(center) != 2 for center in centers
            )
        ):
            raise ValueError("multi-patch centers must contain 2 to 64 [y, x] pairs")
        patch_centers = tuple(
            (float(center[0]), float(center[1])) for center in centers
        )
        if any(
            not math.isfinite(coordinate) or not 0.0 <= coordinate < 1.0
            for center in patch_centers
            for coordinate in center
        ):
            raise ValueError("multi-patch center coordinates must be in [0, 1)")
    patch_cell_scale = int(initial.get("cell_scale", 1))
    if not 1 <= patch_cell_scale <= 16 or initial["patch_size"] % patch_cell_scale != 0:
        raise ValueError(
            "initial patch cell_scale must divide patch_size and be in [1, 16]"
        )
    return ReferenceCase(
        identifier=data["case_id"],
        config=config,
        rule=rule,
        patch_size=initial["patch_size"],
        initial_amplitude=initial["amplitude"],
        patch_centers=patch_centers,
        patch_cell_scale=patch_cell_scale,
        steps=run["steps"],
        checkpoints=checkpoints,
        expected_sha256=MappingProxyType(expected_sha256),
    )
