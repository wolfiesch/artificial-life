"""Deterministic Flow-Lenia scientific reference implementation."""

from .backend import FlowLeniaBackend
from .config import FlowLeniaConfig
from .kernels import KernelSpec, gaussian_growth, radial_kernel
from .optimized import OptimizedNumpyFlowLenia
from .reference import FlowLeniaRule, ReferenceFlowLenia, seeded_patch_state

__all__ = [
    "FlowLeniaBackend",
    "FlowLeniaConfig",
    "FlowLeniaRule",
    "KernelSpec",
    "OptimizedNumpyFlowLenia",
    "ReferenceFlowLenia",
    "gaussian_growth",
    "radial_kernel",
    "seeded_patch_state",
]
