from __future__ import annotations

import hashlib
import json
from pathlib import Path
import pytest


from alien_garden.exploration import ExpeditionSpec, NumericRange
from alien_garden.exploration_benchmark import BENCHMARK_SCHEMA, run_benchmark

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT / "configs/reference_world.json"


def _canonical(values: object) -> bytes:
    return (json.dumps(values, sort_keys=True, separators=(",", ":")) + "\n").encode(
        "utf-8"
    )


def test_benchmark_records_equal_budget_quality_and_provenance(tmp_path: Path) -> None:
    reference_values = json.loads(REFERENCE.read_text(encoding="utf-8"))
    reference_values["run"] = {
        "steps": 1,
        "checkpoints": [0, 1],
        "expected_sha256": {"0": "0" * 64, "1": "1" * 64},
    }
    reference = tmp_path / "reference.json"
    reference.write_bytes(_canonical(reference_values))
    spec = ExpeditionSpec(
        name="benchmark-test",
        reference_case_id=reference_values["case_id"],
        reference_case_sha256=hashlib.sha256(reference.read_bytes()).hexdigest(),
        seed=99,
        budget=4,
        archive_capacity=4,
        parameter_ranges={
            "initial_state.amplitude": NumericRange(0.25, 0.55),
            "rule.temperature": NumericRange(0.45, 0.85),
        },
    )
    config = tmp_path / "benchmark-config.json"
    config.write_bytes(spec.document)
    output = tmp_path / "benchmark"

    partial_path = run_benchmark(config, reference, output, max_candidates=1)
    assert (
        json.loads(partial_path.read_text(encoding="utf-8"))["evaluation_budget"] == 1
    )

    report_path = run_benchmark(config, reference, output)
    original = report_path.read_bytes()
    assert run_benchmark(config, reference, output).read_bytes() == original

    report = json.loads(original)
    assert report["schema_version"] == BENCHMARK_SCHEMA
    assert report["evaluation_budget"] == 4
    assert report["timing"]["throughput_comparable"] is False
    assert report["timing"]["guided"]["new_evaluations"] == 3
    assert report["timing"]["random"]["new_evaluations"] == 3
    assert "--max-candidates" not in report["command"]
    assert report["source"]["source_revision"]
    assert len(report["source"]["run_artifact_sha256"]) == 64
    assert len(report["source"]["source_tree_sha256"]) == 64
    assert report["built_artifact_hash"] == report["source"]["source_tree_sha256"]
    assert report["build_reuse"] is False
    assert report["warmup_count"] == 0
    assert "does not support a performance difference claim" in report["claim_wording"]
    assert report["replay_fidelity"]["rerun"]["exact_scientific_replay"] is True
    assert report["backend_parity"]["available"] is True
    assert report["backend_parity"]["within_declared_tolerance"] is True
    assert report["backend_parity"]["optimized_backend"] == "numpy_optimized"
    assert report["backend_parity"]["reference_backend"] == "numpy_reference"
    assert report["rendering"]["deterministic_output"] is True
    assert report["rendering"]["repeat_iterations"] == 3
    replay_evidence = output / report["replay_fidelity"]["rerun"]["evidence_artifact"]
    frame_evidence = output / report["rendering"]["frame_artifact"]
    assert (
        hashlib.sha256(replay_evidence.read_bytes()).hexdigest()
        == report["replay_fidelity"]["rerun"]["evidence_sha256"]
    )
    assert (
        hashlib.sha256(frame_evidence.read_bytes()).hexdigest()
        == report["rendering"]["frame_artifact_sha256"]
    )
    guided_archive = json.loads(
        (output / report["artifacts"]["guided_archive"]).read_text(encoding="utf-8")
    )
    leader = max(
        guided_archive["records"],
        key=lambda record: (
            record["scores"]["composite"],
            record["candidate_id"],
        ),
    )
    assert report["rendering"]["candidate_id"] == leader["candidate_id"]
    assert report["resource_use"]["process_peak_rss_bytes"] > 0
    assert report["resource_use"]["retained_artifact_bytes"] > 0
    assert set(report["quality"]) == {
        "guided",
        "random",
        "guided_minus_random",
        "descriptor_diversity_improved",
        "parameter_diversity_improved",
        "visual_interest_improved",
        "composite_score_improved",
        "interpretation",
    }
    assert (output / report["artifacts"]["guided_archive"]).is_file()
    assert (output / report["artifacts"]["random_archive"]).is_file()
    original_frame = frame_evidence.read_bytes()
    frame_evidence.write_bytes(b"tampered")
    with pytest.raises(ValueError, match="runtime evidence hashes"):
        run_benchmark(config, reference, output)
    frame_evidence.write_bytes(original_frame)
    replay_evidence.write_bytes(b"tampered")
    with pytest.raises(ValueError, match="runtime evidence hashes"):
        run_benchmark(config, reference, output)
