"""Throughput probe: can the NumPy engine drive a live tank?

Not evidence-bearing. Measures wall-clock steps/sec for the optimized backend
across grid sizes and channel counts so the live-tank architecture decision is
grounded in measurement rather than extrapolation.
"""

from __future__ import annotations

import time

from alien_garden.flow_lenia import (
    FlowLeniaConfig,
    FlowLeniaRule,
    KernelSpec,
    OptimizedNumpyFlowLenia,
    seeded_patch_state,
)


def build_rule(channels: int) -> FlowLeniaRule:
    kernels = []
    for source in range(channels):
        for target in range(channels):
            kernels.append(
                KernelSpec(
                    source_channel=source,
                    target_channel=target,
                    radius_scale=1.0,
                    ring_centers=(0.5,),
                    ring_weights=(1.0,),
                    ring_widths=(0.15,),
                    growth_center=0.15,
                    growth_width=0.05,
                )
            )
    return FlowLeniaRule(kernels=tuple(kernels))


def probe(size: int, channels: int, steps: int = 20) -> tuple[float, float]:
    config = FlowLeniaConfig(
        height=size, width=size, channels=channels, kernel_radius=13
    )
    engine = OptimizedNumpyFlowLenia(config=config, rule=build_rule(channels))
    state = seeded_patch_state(config, patch_size=max(16, size // 4))
    state = engine.step(state)  # warm caches
    start = time.perf_counter()
    for _ in range(steps):
        state = engine.step(state)
    elapsed = time.perf_counter() - start
    return elapsed / steps * 1000.0, steps / elapsed


def main() -> None:
    print(f"{'grid':>10} {'ch':>3} {'kernels':>8} {'ms/step':>9} {'steps/s':>9}")
    for size in (96, 128, 192, 256, 384, 512):
        for channels in (2, 3):
            ms, sps = probe(size, channels, steps=10 if size >= 384 else 20)
            print(
                f"{size:>5}x{size:<4} {channels:>3} {channels * channels:>8} "
                f"{ms:>9.2f} {sps:>9.1f}"
            )


if __name__ == "__main__":
    main()
