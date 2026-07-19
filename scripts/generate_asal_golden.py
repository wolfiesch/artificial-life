"""Generate deterministic scores by executing the audited upstream ASAL function."""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import subprocess
from pathlib import Path

import jax
import numpy as np


def cases() -> dict[str, np.ndarray]:
    generator = np.random.default_rng(1847)
    random_values = generator.normal(size=(8, 6)).astype(np.float32)
    random_values /= np.linalg.norm(random_values, axis=1, keepdims=True)
    return {
        "identical": np.repeat(np.array([[1.0, 0.0]], dtype=np.float32), 4, axis=0),
        "orthogonal": np.eye(4, dtype=np.float32),
        "alternating_orthogonal": np.array(
            [[1.0, 0.0], [0.0, 1.0], [1.0, 0.0], [0.0, 1.0]], dtype=np.float32
        ),
        "alternating_antipodal": np.array(
            [[1.0, 0.0], [-1.0, 0.0], [1.0, 0.0], [-1.0, 0.0]], dtype=np.float32
        ),
        "seeded_normalized_random": random_values,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--upstream", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    source = args.upstream / "asal_metrics.py"
    if not source.exists():
        raise FileNotFoundError(source)
    commit = subprocess.run(
        ["git", "-C", str(args.upstream), "rev-parse", "HEAD"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    spec = importlib.util.spec_from_file_location("audited_asal_metrics", source)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"could not load {source}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    records = []
    for case_id, embeddings in cases().items():
        value = float(np.asarray(module.calc_open_endedness_score(embeddings)))
        records.append(
            {
                "case_id": case_id,
                "dtype": str(embeddings.dtype),
                "embeddings": embeddings.tolist(),
                "upstream_raw_score": value,
            }
        )
    payload = {
        "schema_version": "asal-formula-golden-v0.1",
        "upstream_repository": "https://github.com/SakanaAI/asal",
        "upstream_commit": commit,
        "upstream_file_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
        "jax_version": jax.__version__,
        "numpy_version": np.__version__,
        "cases": records,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(f"wrote {len(records)} upstream ASAL cases to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
