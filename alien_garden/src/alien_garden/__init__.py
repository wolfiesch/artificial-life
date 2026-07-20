"""Alien Garden simulation and discovery contracts."""

from .contracts import WorldState
from .flow_lenia import (
    FlowLeniaConfig,
    FlowLeniaRule,
    KernelSpec,
    ReferenceFlowLenia,
    seeded_patch_state,
)
from .reference_case import ReferenceCase, load_reference_case

__all__ = [
    "FlowLeniaConfig",
    "FlowLeniaRule",
    "KernelSpec",
    "ReferenceFlowLenia",
    "ReferenceCase",
    "WorldState",
    "load_reference_case",
    "seeded_patch_state",
]
__version__ = "0.2.0"
