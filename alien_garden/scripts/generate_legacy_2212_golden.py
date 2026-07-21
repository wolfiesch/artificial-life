"""Generate golden trajectories from the authors' published Flow-Lenia Colab.

This executes the downloaded upstream notebook's implementation cells at
runtime. No upstream code is vendored into this repository. The output is the
legacy arXiv:2212.07906 reference profile declared in
``alien_garden/configs/parity_legacy_2212_profile_v0.1.json``; it is not parity
evidence for arXiv:2506.08569.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import sys
from pathlib import Path

import numpy as np

# Cells that install packages, render videos, or run the notebook's own
# rollout are skipped; this script drives its own checkpointed rollout.
SKIP_PATTERNS = (
    "pip install",
    "moviepy",
    "VideoWriter",
    "roll_fn(",
    "vid.show",
)

CHECKPOINTS = (0, 64, 128, 256, 500)
STEPS = 500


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
        code = compile(source, f"<notebook cell {index}>", "exec")
        exec(code, namespace)  # noqa: S102 - audited upstream demo code
        executed += 1
    if executed == 0:
        raise RuntimeError(f"no executable implementation cells found in {notebook}")
    return namespace


def require(namespace: dict, *names: str) -> None:
    missing = [name for name in names if name not in namespace]
    if missing:
        raise RuntimeError(
            "notebook did not define expected names: " + ", ".join(missing)
        )


def sha256_array(array: np.ndarray) -> str:
    contiguous = np.ascontiguousarray(array, dtype=np.float32)
    return hashlib.sha256(contiguous.tobytes()).hexdigest()


def run_case(namespace: dict, case_id: str, state, step_fn, c_params) -> dict:
    """Advance a jitted step function, capturing declared checkpoints."""
    jax = namespace["jax"]
    jnp = namespace["jnp"]
    step = jax.jit(step_fn)
    captures: dict[int, np.ndarray] = {0: np.asarray(state.A, dtype=np.float32)}
    p_hashes: dict[int, str] = {}
    if hasattr(state, "P"):
        p_hashes[0] = sha256_array(np.asarray(state.P, dtype=np.float32))
    for step_index in range(1, STEPS + 1):
        state = step(state, c_params)
        if step_index in CHECKPOINTS:
            captures[step_index] = np.asarray(state.A, dtype=np.float32)
            if hasattr(state, "P"):
                p_hashes[step_index] = sha256_array(
                    np.asarray(state.P, dtype=np.float32)
                )
    arrays = {
        f"{case_id}/step_{step_index:04d}": captures[step_index]
        for step_index in CHECKPOINTS
    }
    record = {
        "checkpoint_sha256": {
            str(step_index): sha256_array(captures[step_index])
            for step_index in CHECKPOINTS
        },
        "checkpoint_mass": {
            str(step_index): float(jnp.sum(captures[step_index]))
            for step_index in CHECKPOINTS
        },
    }
    if p_hashes:
        record["parameter_map_sha256"] = {str(k): v for k, v in p_hashes.items()}
    return {"arrays": arrays, "record": record}


def build_cases(namespace: dict) -> list[tuple[str, object, object, object]]:
    """Rebuild the notebook's three published setups with their exact seeds."""
    jax = namespace["jax"]
    jnp = namespace["jnp"]
    np_mod = namespace["np"]
    Config = namespace["Config"]
    State = namespace["State"]
    conn_from_matrix = namespace["conn_from_matrix"]
    # The notebook instantiates each demo with a specific class:
    # cell 18 uses Lenia for the 1-channel case; cell 23 uses FlowLenia for
    # the 2-channel case. Match each named upstream setup exactly.
    cases: list[tuple[str, object, object, object]] = []

    for case_id, channels, seed, class_name in (
        ("single_channel_seed9", 1, 9, "Lenia"),
        ("two_channel_seed1", 2, 1, "FlowLenia"),
    ):
        plain_class = namespace.get(class_name)
        if plain_class is None:
            raise RuntimeError(f"notebook did not define {class_name}")
        size = 128
        connection = np_mod.ones((channels, channels), dtype=int) * 10
        nb_k = int(connection.sum())
        c0, c1 = conn_from_matrix(connection)
        config = Config(
            SX=size,
            SY=size,
            nb_k=nb_k,
            C=channels,
            c0=c0,
            c1=c1,
            dt=0.2,
            theta_A=2.0,
            dd=5,
            sigma=0.65,
        )
        model = plain_class(config)
        key = jax.random.PRNGKey(seed)
        params_seed, state_seed = jax.random.split(key)
        params = model.rule_space.sample(params_seed)
        c_params = model.kernel_computer(params)
        center = size // 2
        state = State(
            A=jnp.zeros((size, size, channels)).at[
                center - 20 : center + 20, center - 20 : center + 20, :
            ].set(jax.random.uniform(state_seed, (40, 40, channels)))
        )
        cases.append((case_id, state, model.step_fn, c_params))

    # Parameter-embedded multispecies case (256x256, five seed centers).
    # Upstream quirk: the notebook assigns M and nb_k twice, starting from
    # 10 kernels per connection, so the demo actually runs 160 kernels.
    # Mirror the double-scaling literally rather than "correcting" it.
    Config_P = namespace["Config_P"]
    State_P = namespace["State_P"]
    FlowLeniaParams = namespace["FlowLeniaParams"]
    size = 256
    connection = np_mod.ones((2, 2), dtype=int) * 10
    nb_k = int(connection.sum())
    connection = np_mod.ones((2, 2), dtype=int) * nb_k
    nb_k = int(connection.sum())
    c0, c1 = conn_from_matrix(connection)
    config = Config_P(
        SX=size, SY=size, nb_k=nb_k, C=2, c0=c0, c1=c1, dt=0.2, theta_A=2.0,
        mix="stoch",
    )
    model = FlowLeniaParams(config)
    key = jax.random.PRNGKey(99)
    params_seed, _, _ = jax.random.split(key, 3)
    params = model.rule_space.sample(params_seed)
    c_params = model.kernel_computer(params)
    A = jnp.zeros((size, size, 2))
    P = jnp.zeros((size, size, nb_k))
    centers = [(69, 69), (69, 197), (197, 69), (197, 197), (128, 128)]
    for x, y in centers:
        key, Akey, Pkey = jax.random.split(key, 3)
        A = A.at[x - 20 : x + 20, y - 20 : y + 20, :].set(
            jax.random.uniform(Akey, (40, 40, 1))
        )
        P = P.at[x - 20 : x + 20, y - 20 : y + 20, :].set(
            jnp.ones((40, 40, nb_k)) * jax.random.uniform(Pkey, (1, 1, nb_k))
        )
    cases.append(("params_embedded_seed99", State_P(A=A, P=P), model.step_fn,
                   c_params))
    return cases


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--notebook", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()

    if args.output.exists():
        raise SystemExit(f"refusing to overwrite existing output: {args.output}")
    notebook_bytes = args.notebook.read_bytes()

    import jax
    import chex

    namespace = load_namespace(args.notebook)
    require(namespace, "Config", "State", "conn_from_matrix", "Config_P",
            "State_P", "FlowLeniaParams", "Lenia", "FlowLenia")

    all_arrays: dict[str, np.ndarray] = {}
    case_records: dict[str, dict] = {}
    for case_id, state, step_fn, c_params in build_cases(namespace):
        result = run_case(namespace, case_id, state, step_fn, c_params)
        all_arrays.update(result["arrays"])
        case_records[case_id] = result["record"]
        masses = result["record"]["checkpoint_mass"]
        drift = abs(masses[str(STEPS)] - masses["0"])
        print(f"{case_id}: {STEPS} steps, mass drift {drift:.6e}")

    args.output.mkdir(parents=True)
    np.savez(args.output / "golden.npz", **all_arrays)
    manifest = {
        "schema_version": "alien-garden-legacy-2212-golden-v0.1",
        "profile_config": "alien_garden/configs/parity_legacy_2212_profile_v0.1.json",
        "upstream": {
            "colab_document_id": "1l-Og8xRlc5ew0489swuud0Me7Sc5bCss",
            "notebook_sha256": hashlib.sha256(notebook_bytes).hexdigest(),
            "paper": "arXiv:2212.07906",
        },
        "environment": {
            "python": platform.python_version(),
            "jax": jax.__version__,
            "jax_backend": jax.default_backend(),
            "chex": chex.__version__,
            "numpy": np.__version__,
        },
        "steps": STEPS,
        "checkpoints": list(CHECKPOINTS),
        "stored_dtype": "float32",
        "cases": case_records,
    }
    manifest_text = json.dumps(manifest, indent=2, sort_keys=True) + "\n"
    (args.output / "manifest.json").write_text(manifest_text, encoding="utf-8")
    print(f"wrote {args.output / 'golden.npz'}")
    print(f"wrote {args.output / 'manifest.json'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
