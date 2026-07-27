"""Run upstream's parameter-embedded Flow-Lenia far past its 500-step demo.

`COMPLEXITY_BUDGET.md` names localized parameters as the only route to genuine
multi-species coexistence on one torus, and `LIVING_TANK_PIVOT.md` wants a world
that keeps changing between daily visits. Both hinge on one empirical question
the published demo is too short to answer:

    do the localized parameter fields stay distinct, or do they mix into a
    single average rule and leave a uniform world?

This drives the authors' own `FlowLeniaParams` model, from the same notebook the
golden trajectories came from, for as long as asked. It measures the parameter
field rather than only the matter, because homogenization is invisible in matter
until long after it has happened.

Three quantities per checkpoint, all mass weighted so empty water cannot vote:

* `param_spread` - RMS deviation of each occupied cell's parameter vector from
  the world's mean parameter vector, relative to the value at step 0. This is
  the headline. Decay toward zero is homogenization.
* `param_incoherence` - mean parameter difference between neighbouring occupied
  cells, divided by the spread. The paper's claim is "locally coherent update
  rules": low incoherence means each body carries one rule, high means the
  parameter field is noise that happens to be spread out.
* `mass` and `occupancy` - conservation and whether the world stayed a world.

Matter checkpoints are written for form analysis in the main environment, which
has the segmentation and shape code. The parameter field is 256x256x160 floats,
too large to store often, so only its summaries travel.

Runs in the isolated reference environment:

    uv run --project alien_garden/environments/legacy-2212-reference \
      python alien_garden/scripts/legacy_2212_multispecies_longrun.py \
      --notebook alien_garden/environments/legacy-2212-reference/upstream/flow_lenia_colab.ipynb \
      --steps 50000 --output alien_garden/artifacts/multispecies-longrun-v0.1
"""

from __future__ import annotations

import argparse
import json
import platform
import sys
import time
from pathlib import Path

import numpy as np

SKIP_PATTERNS = (
    "pip install",
    "moviepy",
    "VideoWriter",
    "roll_fn(",
    "vid.show",
)

# Occupied means carrying enough matter for its parameters to mean anything.
# Below this a cell's parameter vector is numerically arbitrary.
OCCUPANCY_FLOOR = 0.01


def load_namespace(notebook: Path) -> dict:
    """Execute the notebook's implementation cells in one shared namespace."""

    payload = json.loads(notebook.read_text(encoding="utf-8"))
    namespace: dict = {}
    executed = 0
    for index, cell in enumerate(payload.get("cells", [])):
        if cell.get("cell_type") != "code":
            continue
        source = "".join(cell.get("source", []))
        if not source.strip():
            continue
        if any(pattern in source for pattern in SKIP_PATTERNS):
            continue
        exec(compile(source, f"<notebook cell {index}>", "exec"), namespace)  # noqa: S102
        executed += 1
    if executed == 0:
        raise RuntimeError(f"no executable implementation cells found in {notebook}")
    return namespace


def build_multispecies(
    namespace: dict,
    size: int,
    seed: int,
    species: int,
    *,
    upstream_quirk: bool,
):
    """Rebuild the notebook's parameter-embedded setup, seeds under our control."""

    jax = namespace["jax"]
    jnp = namespace["jnp"]
    np_mod = namespace["np"]
    Config_P = namespace["Config_P"]
    State_P = namespace["State_P"]
    FlowLeniaParams = namespace["FlowLeniaParams"]
    conn_from_matrix = namespace["conn_from_matrix"]

    # The notebook assigns M and nb_k twice, so its demo runs 160 kernels where
    # the setup reads as 40. `generate_legacy_2212_golden.py` mirrors that
    # literally, correctly, because it is producing parity evidence. This script
    # is asking a dynamics question rather than a parity one, and 160 kernels
    # costs 4x for an accident, so the quirk is switchable and off by default.
    connection = np_mod.ones((2, 2), dtype=int) * 10
    nb_k = int(connection.sum())
    if upstream_quirk:
        connection = np_mod.ones((2, 2), dtype=int) * nb_k
        nb_k = int(connection.sum())
    c0, c1 = conn_from_matrix(connection)
    config = Config_P(
        SX=size, SY=size, nb_k=nb_k, C=2, c0=c0, c1=c1, dt=0.2, theta_A=2.0,
        mix="stoch",
    )
    model = FlowLeniaParams(config)
    key = jax.random.PRNGKey(seed)
    params_seed, _, _ = jax.random.split(key, 3)
    params = model.rule_space.sample(params_seed)
    c_params = model.kernel_computer(params)

    # Upstream seeds 40x40 patches into 256x256, which is 12 percent occupancy
    # across five species. Holding that ratio keeps a smaller world from being
    # crowded into a single mass before any question can be asked.
    patch = max(8, (size // 6) // 2 * 2)
    half = patch // 2
    matter = jnp.zeros((size, size, 2))
    parameters = jnp.zeros((size, size, nb_k))
    radius = size // 4
    centre = size // 2
    places = [
        (
            int(centre + radius * np.cos(2.0 * np.pi * index / max(1, species - 1))),
            int(centre + radius * np.sin(2.0 * np.pi * index / max(1, species - 1))),
        )
        for index in range(species - 1)
    ] + [(centre, centre)]
    for x, y in places:
        key, matter_key, parameter_key = jax.random.split(key, 3)
        matter = matter.at[x - half : x + half, y - half : y + half, :].set(
            jax.random.uniform(matter_key, (patch, patch, 1))
        )
        # One uniform parameter vector per seeded patch: that is what makes each
        # patch a species rather than a cloud of unrelated rules.
        parameters = parameters.at[x - half : x + half, y - half : y + half, :].set(
            jnp.ones((patch, patch, nb_k))
            * jax.random.uniform(parameter_key, (1, 1, nb_k))
        )
    return model, c_params, State_P(A=matter, P=parameters), nb_k, len(places)


def measure(matter: np.ndarray, parameters: np.ndarray) -> dict[str, float]:
    """Summarize how much rule diversity survives, weighted by matter."""

    density = matter.sum(axis=2)
    weight = np.where(density > OCCUPANCY_FLOOR, density, 0.0)
    total = float(weight.sum())
    if total <= 0.0:
        return {
            "mass": float(matter.sum()),
            "occupancy": 0.0,
            "param_spread": 0.0,
            "param_incoherence": 0.0,
        }

    flat_weight = weight.reshape(-1, 1)
    flat_parameters = parameters.reshape(-1, parameters.shape[2])
    mean = (flat_parameters * flat_weight).sum(axis=0) / total
    deviation = flat_parameters - mean
    spread = float(
        np.sqrt((weight.reshape(-1) * (deviation**2).sum(axis=1)).sum() / total)
    )

    # Neighbour difference over occupied cells only. Compared against spread it
    # separates "several coherent blobs, each with its own rule" from "one
    # blurred rule field with noise on top".
    pair_weight = np.minimum(weight, np.roll(weight, 1, axis=0))
    difference = np.linalg.norm(parameters - np.roll(parameters, 1, axis=0), axis=2)
    pair_total = float(pair_weight.sum())
    incoherence = (
        float((pair_weight * difference).sum() / pair_total) if pair_total > 0 else 0.0
    )

    return {
        "mass": float(matter.sum()),
        "occupancy": float(np.mean(density > OCCUPANCY_FLOOR)),
        "param_spread": spread,
        "param_incoherence": incoherence,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--notebook", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--steps", type=int, default=50_000)
    parser.add_argument("--checkpoint-every", type=int, default=2_000)
    parser.add_argument("--size", type=int, default=256)
    parser.add_argument("--seed", type=int, default=99)
    parser.add_argument("--species", type=int, default=5)
    parser.add_argument(
        "--upstream-quirk",
        action="store_true",
        help="reproduce the notebook's double kernel assignment (160 kernels, 4x cost)",
    )
    arguments = parser.parse_args()

    namespace = load_namespace(arguments.notebook)
    jax = namespace["jax"]
    model, c_params, state, nb_k, species = build_multispecies(
        namespace,
        arguments.size,
        arguments.seed,
        arguments.species,
        upstream_quirk=arguments.upstream_quirk,
    )
    step = jax.jit(model.step_fn)

    arguments.output.mkdir(parents=True, exist_ok=True)
    frames: dict[str, np.ndarray] = {}
    records = []

    def checkpoint(index: int) -> dict[str, float]:
        matter = np.asarray(state.A, dtype=np.float32)
        parameters = np.asarray(state.P, dtype=np.float32)
        row = {"step": index, **measure(matter, parameters)}
        frames[f"step_{index:06d}"] = matter
        records.append(row)
        return row

    first = checkpoint(0)
    reference_spread = first["param_spread"] or 1.0
    print(
        f"{species} species  {arguments.size}x{arguments.size}  {nb_k} kernels  "
        f"{arguments.steps} steps"
    )
    header = (
        f"{'step':>8}{'mass':>12}{'occupancy':>11}"
        f"{'spread':>10}{'vs step 0':>11}{'incoherence':>13}{'sec':>8}"
    )
    print(header)
    print("-" * len(header))
    print(
        f"{0:>8}{first['mass']:>12.1f}{first['occupancy']:>11.4f}"
        f"{first['param_spread']:>10.4f}{1.0:>11.3f}"
        f"{first['param_incoherence']:>13.4f}{0.0:>8.1f}"
    )

    started = time.perf_counter()
    marker = started
    for index in range(1, arguments.steps + 1):
        state = step(state, c_params)
        if index % arguments.checkpoint_every == 0:
            row = checkpoint(index)
            now = time.perf_counter()
            print(
                f"{index:>8}{row['mass']:>12.1f}{row['occupancy']:>11.4f}"
                f"{row['param_spread']:>10.4f}"
                f"{row['param_spread'] / reference_spread:>11.3f}"
                f"{row['param_incoherence']:>13.4f}{now - marker:>8.1f}",
                flush=True,
            )
            marker = now
            np.savez_compressed(arguments.output / "matter.npz", **frames)
            (arguments.output / "summary.json").write_text(
                json.dumps(
                    {
                        "schema": "alien-garden-multispecies-longrun-v0",
                        "notebook_sha256": _sha256(arguments.notebook),
                        "size": arguments.size,
                        "kernels": nb_k,
                        "upstream_quirk": arguments.upstream_quirk,
                        "species": species,
                        "seed": arguments.seed,
                        "steps_requested": arguments.steps,
                        "steps_completed": index,
                        "occupancy_floor": OCCUPANCY_FLOOR,
                        "python": sys.version.split()[0],
                        "platform": platform.platform(),
                        "checkpoints": records,
                    },
                    indent=2,
                    sort_keys=True,
                )
            )

    elapsed = time.perf_counter() - started
    final = records[-1]
    print(
        f"\n{arguments.steps} steps in {elapsed:.0f}s "
        f"({arguments.steps / elapsed:.1f} steps/s)"
    )
    print(
        f"parameter spread {first['param_spread']:.4f} -> "
        f"{final['param_spread']:.4f} "
        f"({final['param_spread'] / reference_spread:.3f}x of step 0)"
    )
    print(f"wrote {arguments.output}")
    return 0


def _sha256(path: Path) -> str:
    import hashlib

    return hashlib.sha256(path.read_bytes()).hexdigest()


if __name__ == "__main__":
    raise SystemExit(main())
