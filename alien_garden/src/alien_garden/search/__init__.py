"""Candidate search for stocking the Living Tank.

Two questions live here. `motion` asks which creature travels, and scores one
world at a time. `forms` and `attractors` ask which *rule* holds more than one
creature, and score a rule against a fixed set of initial conditions.

This subpackage is additive. It never edits the freeze-pinned engine modules
under `flow_lenia/`; the fast engine is a subclass in the same style
`OptimizedNumpyFlowLenia` already uses when it overrides transport.

`attractors` is deliberately not imported here. It pulls in `runner`, which
sets single-thread environment variables before NumPy loads, and `tank/world.py`
reaches into this package for `stock` on its hot path.
"""

from __future__ import annotations

from .fast_engine import FastFlowLenia, live_transport_offsets
from .forms import FormDescriptor, cluster_forms, describe_form, form_distance
from .motion import MotionDescriptor, describe_motion, periodic_centroid

__all__ = [
    "FastFlowLenia",
    "FormDescriptor",
    "MotionDescriptor",
    "cluster_forms",
    "describe_form",
    "describe_motion",
    "form_distance",
    "live_transport_offsets",
    "periodic_centroid",
]
