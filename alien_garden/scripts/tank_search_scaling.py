"""Measure how far a candidate search can be parallelized on this machine.

Candidate evaluations are independent, so the search is embarrassingly
parallel. This measures the real speedup rather than assuming core count,
because NumPy already threads parts of the step and oversubscription can lose
more than it gains.
"""

from __future__ import annotations

import argparse
import os
import time

# Keep each worker single-threaded; the parallelism is across candidates.
for _variable in (
    "OMP_NUM_THREADS",
    "OPENBLAS_NUM_THREADS",
    "MKL_NUM_THREADS",
    "VECLIB_MAXIMUM_THREADS",
    "NUMEXPR_NUM_THREADS",
):
    os.environ.setdefault(_variable, "1")

import multiprocessing as mp  # noqa: E402
from pathlib import Path  # noqa: E402

from alien_garden.flow_lenia import (  # noqa: E402
    OptimizedNumpyFlowLenia,
    seeded_patch_state,
)
from alien_garden.reference_case import load_reference_case  # noqa: E402

CONFIG = Path(__file__).resolve().parent.parent / "configs" / "reference_world.json"
STEPS = 128


def evaluate(seed: int) -> float:
    case = load_reference_case(CONFIG)
    engine = OptimizedNumpyFlowLenia(config=case.config, rule=case.rule)
    state = seeded_patch_state(case.config, patch_size=40)
    for _ in range(STEPS):
        state = engine.step(state)
    return float(state.fields.sum(dtype="float64"))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidates", type=int, default=16)
    arguments = parser.parse_args()

    cores = os.cpu_count() or 1
    print(f"cpu_count {cores}, {arguments.candidates} candidates x {STEPS} steps")

    started = time.perf_counter()
    for seed in range(arguments.candidates):
        evaluate(seed)
    serial = time.perf_counter() - started
    print(f"{'serial':>12}: {serial:6.2f}s  ({arguments.candidates / serial:5.2f} cand/s)")

    for workers in (4, 8, min(12, cores)):
        with mp.Pool(processes=workers) as pool:
            started = time.perf_counter()
            pool.map(evaluate, range(arguments.candidates))
            elapsed = time.perf_counter() - started
        print(
            f"{'pool ' + str(workers):>12}: {elapsed:6.2f}s  "
            f"({arguments.candidates / elapsed:5.2f} cand/s)  "
            f"speedup {serial / elapsed:.2f}x"
        )


if __name__ == "__main__":
    mp.set_start_method("spawn", force=True)
    main()
