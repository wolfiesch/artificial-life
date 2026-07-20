"""Compare the main PyTorch CLIP adapter with the committed Flax golden values."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

from amst.artifacts import environment_record
from amst.metrics.asal import asal_canonical_novelty, asal_open_endedness_raw
from amst.metrics.clip import AsalClipHistoricalNovelty
from amst.schema import Trajectory
from generate_asal_clip_golden import reference_cases


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--golden", required=True, type=Path)
    parser.add_argument("--cache-dir", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--device", choices=("cpu", "mps"), default="cpu")
    args = parser.parse_args()

    golden = json.loads(args.golden.read_text())
    golden_cases = {case["case_id"]: case for case in golden["cases"]}
    metric = AsalClipHistoricalNovelty(
        cache_dir=args.cache_dir,
        device=args.device,
    )
    records = []
    for case_id, frames in reference_cases().items():
        trajectory = Trajectory(
            run_id=f"clip-parity-{case_id}",
            fixture_id="clip_parity",
            condition_id=case_id,
            seed=0,
            states=np.arange(len(frames), dtype=np.uint8)[:, None],
            frames=frames,
            sample_steps=tuple(range(len(frames))),
            labels={},
            metadata={"known_by": "construction"},
        )
        actual, cache_hit = metric._embeddings(trajectory)
        expected = np.asarray(golden_cases[case_id]["embeddings"], dtype=np.float32)
        cosine = np.sum(actual * expected, axis=-1)
        raw = asal_open_endedness_raw(actual)
        canonical = asal_canonical_novelty(actual)
        records.append(
            {
                "case_id": case_id,
                "cache_hit": cache_hit,
                "maximum_embedding_absolute_error": float(
                    np.max(np.abs(actual - expected))
                ),
                "minimum_embedding_cosine_similarity": float(np.min(cosine)),
                "raw_score_absolute_error": abs(
                    raw - golden_cases[case_id]["upstream_raw_similarity"]
                ),
                "canonical_score_absolute_error": abs(
                    canonical - golden_cases[case_id]["canonical_historical_novelty"]
                ),
            }
        )

    passed = all(
        record["minimum_embedding_cosine_similarity"] >= 0.99999
        and record["raw_score_absolute_error"] <= 1e-5
        for record in records
    )
    payload = {
        "schema_version": "asal-clip-parity-v0.1",
        "passed": passed,
        "device": args.device,
        "environment": environment_record(),
        "golden_sha256": hashlib.sha256(args.golden.read_bytes()).hexdigest(),
        "implementation": metric.implementation_metadata(),
        "cases": records,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    if args.output.exists():
        raise FileExistsError(f"refusing to overwrite parity report: {args.output}")
    args.output.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(payload, indent=2))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
