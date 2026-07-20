"""Alien Garden simulation and discovery contracts."""

from ._version import __version__
from .contracts import WorldState
from .flow_lenia import (
    FlowLeniaConfig,
    FlowLeniaRule,
    KernelSpec,
    ReferenceFlowLenia,
    seeded_patch_state,
)
from .reference_case import ReferenceCase, load_reference_case
from .recording import record_reference_trajectory
from .trajectory import TrajectoryArtifact, read_trajectory, write_trajectory
from .viewer import build_static_viewer

__all__ = [
    "__version__",
    "FlowLeniaConfig",
    "FlowLeniaRule",
    "KernelSpec",
    "ReferenceFlowLenia",
    "ReferenceCase",
    "TrajectoryArtifact",
    "WorldState",
    "build_static_viewer",
    "load_reference_case",
    "read_trajectory",
    "record_reference_trajectory",
    "seeded_patch_state",
    "write_trajectory",
]
