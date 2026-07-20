"""Equal-budget search-quality and throughput evidence for Alien Garden expeditions."""

from __future__ import annotations

import hashlib
import json
import math
import os
import platform
import resource
import statistics
import tempfile
import time
from pathlib import Path
from typing import Any, Mapping, Sequence

import numpy as np
from .capture import (
    MAX_CAPTURE_FRAMES,
    MAX_CAPTURE_PIXELS,
    MAX_CAPTURE_WORKING_BYTES,
    render_cinematic_frame,
)

from .exploration import (
    Archive,
    ArchiveRecord,
    ExpeditionSpec,
    load_expedition_spec,
    run_expedition,
    run_random_baseline,
)
from .experiment_runner import execute_experiment
from .raw_preview import write_rgb_png
from .run_artifact import read_run_artifact

BENCHMARK_SCHEMA = "alien-garden-exploration-benchmark-v0.7"


def run_benchmark(
    config_path: str | Path,
    reference_case: str | Path,
    output_directory: str | Path,
    *,
    max_candidates: int | None = None,
) -> Path:
    """Run or resume paired searches and publish one source-bound report."""

    config = Path(config_path)
    reference = Path(reference_case)
    root = Path(output_directory)
    report_path = root / "benchmark.json"
    spec = load_expedition_spec(config)
    if max_candidates is not None and max_candidates < 0:
        raise ValueError("max_candidates must be non-negative")
    requested_target = (
        spec.budget if max_candidates is None else min(spec.budget, max_candidates)
    )
    config_sha256 = hashlib.sha256(config.read_bytes()).hexdigest()
    reference_sha256 = hashlib.sha256(reference.read_bytes()).hexdigest()
    source_tree_sha256 = _source_tree_sha256()

    root.mkdir(parents=True, exist_ok=True)
    guided_root = root / "guided"
    random_root = root / "random"
    guided_before = _completed_count(guided_root)
    random_before = _completed_count(random_root)
    if report_path.exists():
        report = json.loads(report_path.read_text(encoding="utf-8"))
        if (
            report.get("schema_version") != BENCHMARK_SCHEMA
            or report.get("expedition_id") != spec.expedition_id
            or report.get("config_sha256") != config_sha256
            or report.get("reference_case_sha256") != reference_sha256
            or report.get("source", {}).get("source_tree_sha256") != source_tree_sha256
        ):
            raise ValueError("refusing to reuse a mismatched benchmark directory")
        reported_budget = int(report["evaluation_budget"])
        if guided_before < reported_budget or random_before < reported_budget:
            raise ValueError("benchmark report is ahead of its expedition workspaces")
        if guided_before == random_before == reported_budget:
            artifacts = report.get("artifacts", {})
            archive_hashes_match = _file_sha256(
                guided_root / "archive.json"
            ) == artifacts.get("guided_archive_sha256") and _file_sha256(
                random_root / "archive.json"
            ) == artifacts.get("random_archive_sha256")
            if not archive_hashes_match:
                raise ValueError(
                    "benchmark archive hashes do not match the published report"
                )
            replay = report.get("replay_fidelity", {}).get("rerun", {})
            parity = report.get("backend_parity", {})
            rendering = report.get("rendering", {})
            evidence_hashes_match = (
                (
                    not replay.get("available")
                    or _evidence_sha256(root, replay.get("evidence_artifact"))
                    == replay.get("evidence_sha256")
                )
                and (
                    not parity.get("available")
                    or _evidence_sha256(root, parity.get("evidence_artifact"))
                    == parity.get("evidence_sha256")
                )
                and (
                    not rendering.get("available")
                    or _evidence_sha256(root, rendering.get("frame_artifact"))
                    == rendering.get("frame_artifact_sha256")
                )
            )
            if not evidence_hashes_match:
                raise ValueError(
                    "benchmark runtime evidence hashes do not match the published report"
                )
            if reported_budget >= requested_target:
                return report_path

    target = max(requested_target, guided_before, random_before)
    if target > spec.budget:
        raise ValueError("benchmark workspace exceeds the expedition budget")
    guided_before = _completed_count(guided_root)
    guided_started = time.perf_counter()
    guided = run_expedition(
        guided_root,
        spec,
        reference,
        max_candidates=target - guided_before,
    )
    guided_seconds = time.perf_counter() - guided_started

    random_before = _completed_count(random_root)
    random_started = time.perf_counter()
    random = run_random_baseline(
        random_root,
        spec,
        reference,
        max_candidates=target - random_before,
    )
    random_seconds = time.perf_counter() - random_started
    if guided.evaluated_count != random.evaluated_count:
        raise ValueError("paired benchmark searches did not reach equal budgets")

    guided_new = guided.evaluated_count - guided_before
    random_new = random.evaluated_count - random_before
    quality = compare_archives(guided, random, spec)
    provenance = _benchmark_provenance(guided_root, guided)
    provenance["source_tree_sha256"] = source_tree_sha256
    provenance["source_tree_scope"] = (
        "src/alien_garden package source and browser assets"
    )
    replay_fidelity, backend_parity, rendering, resource_use = _runtime_evidence(
        guided_root,
        guided,
        random_root,
        random,
    )
    command = (
        "alien-garden benchmark-explorer --config <config> "
        "--reference-case <reference-case> --output <output>"
    )
    if max_candidates is not None:
        command += f" --max-candidates {max_candidates}"
    report = {
        "schema_version": BENCHMARK_SCHEMA,
        "scenario": "paired archive-guided versus independently seeded random Flow-Lenia search",
        "expedition_id": spec.expedition_id,
        "config_sha256": config_sha256,
        "reference_case_sha256": reference_sha256,
        "evaluation_budget": guided.evaluated_count,
        "iteration_count_per_strategy": guided.evaluated_count,
        "requested_max_candidates_per_strategy": max_candidates,
        "warmup_count": 0,
        "failed_iteration_count": 0,
        "skipped_iteration_count": 0,
        "timeout": {"per_evaluation_seconds": None, "overall_seconds": None},
        "build_mode": "Python source through the project uv environment",
        "built_artifact_hash": source_tree_sha256,
        "build_reuse": False,
        "command": command,
        "source": provenance,
        "environment": {
            "python": platform.python_version(),
            "numpy": np.__version__,
            "platform": platform.platform(),
        },
        "cache_state": (
            "uncontrolled single pass; cold and warm timings are not separated"
        ),
        "claim_wording": (
            "search-quality comparison only; timing is descriptive and does not "
            "support a performance difference claim"
        ),
        "timing": {
            "guided": _timing(guided_seconds, guided_new),
            "random": _timing(random_seconds, random_new),
            "throughput_comparable": False,
            "note": (
                "strategies run sequentially with uncontrolled cache state; resumed "
                "runs also time only newly evaluated candidates"
            ),
        },
        "quality": quality,
        "replay_fidelity": replay_fidelity,
        "backend_parity": backend_parity,
        "rendering": rendering,
        "resource_use": resource_use,
        "artifacts": {
            "guided_archive": "guided/archive.json",
            "random_archive": "random/archive.json",
            "guided_archive_sha256": hashlib.sha256(
                (guided_root / "archive.json").read_bytes()
            ).hexdigest(),
            "random_archive_sha256": hashlib.sha256(
                (random_root / "archive.json").read_bytes()
            ).hexdigest(),
        },
    }
    _atomic_replace(report_path, _canonical_json(report))
    return report_path


def _runtime_evidence(
    guided_root: Path,
    guided: Archive,
    random_root: Path,
    random: Archive,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any], dict[str, Any]]:
    validations: dict[str, dict[str, int | bool]] = {}
    retained_artifact_bytes = 0
    render_source: tuple[ArchiveRecord, Any, Path] | None = None
    for label, root, archive in (
        ("guided", guided_root, guided),
        ("random", random_root, random),
    ):
        checkpoint_count = 0
        for record in archive.records:
            run_path = _archive_member(root, record.run_path)
            case_path = _archive_member(root, record.case_path)
            artifact = read_run_artifact(run_path)
            if artifact.spec.condition != f"expedition:{record.candidate_id}":
                raise ValueError(
                    "archive record candidate identity does not match its artifact"
                )
            if _file_sha256(run_path) != record.run_sha256:
                raise ValueError("archive record run hash does not match its artifact")
            checkpoint_count += len(artifact.states)
            retained_artifact_bytes += (
                run_path.stat().st_size + case_path.stat().st_size
            )
            if label == "guided" and (
                render_source is None
                or (record.scores.composite, record.candidate_id)
                > (
                    render_source[0].scores.composite,
                    render_source[0].candidate_id,
                )
            ):
                render_source = (record, artifact, case_path)
        validations[label] = {
            "archive_records": len(archive.records),
            "validated_run_artifacts": len(archive.records),
            "validated_checkpoints": checkpoint_count,
            "all_retained_artifacts_validated": True,
        }

    replay: dict[str, Any] = {
        "strategies": validations,
        "rerun": {
            "available": False,
            "reason": "guided archive is empty",
        },
    }
    rendering: dict[str, Any] = {
        "available": False,
        "reason": "guided archive is empty",
    }
    backend_parity: dict[str, Any] = {
        "available": False,
        "reason": "guided archive is empty",
    }
    render_working_bytes = 0
    evidence_root = guided_root.parent / "evidence"
    if render_source is not None:
        record, artifact, case_path = render_source
        replay_started = time.perf_counter()
        rerun = execute_experiment(
            artifact.spec,
            case_path,
            project_root=Path(__file__).resolve().parents[2],
            backend=artifact.provenance.backend,
        )
        replay_seconds = time.perf_counter() - replay_started
        matter_match = tuple(state.state_sha256 for state in artifact.states) == tuple(
            state.state_sha256 for state in rerun.states
        )
        resource_match = tuple(
            state.state_sha256 for state in artifact.resource_states
        ) == tuple(state.state_sha256 for state in rerun.resource_states)
        metrics_match = artifact.metrics.to_dict() == rerun.metrics.to_dict()
        original_matter_hashes = [state.state_sha256 for state in artifact.states]
        rerun_matter_hashes = [state.state_sha256 for state in rerun.states]
        original_resource_hashes = [
            state.state_sha256 for state in artifact.resource_states
        ]
        rerun_resource_hashes = [state.state_sha256 for state in rerun.resource_states]
        rerun_document = {
            "available": True,
            "candidate_id": record.candidate_id,
            "run_artifact_sha256": record.run_sha256,
            "backend": artifact.provenance.backend,
            "seconds": replay_seconds,
            "original_matter_state_sha256": original_matter_hashes,
            "rerun_matter_state_sha256": rerun_matter_hashes,
            "original_resource_state_sha256": original_resource_hashes,
            "rerun_resource_state_sha256": rerun_resource_hashes,
            "original_metrics": artifact.metrics.to_dict(),
            "rerun_metrics": rerun.metrics.to_dict(),
            "matter_state_hashes_match": matter_match,
            "resource_state_hashes_match": resource_match,
            "metrics_match": metrics_match,
            "exact_scientific_replay": matter_match
            and resource_match
            and metrics_match,
            "claim_wording": (
                "one source-bound deterministic rerun; no cross-platform parity claim"
            ),
        }
        evidence_root.mkdir(parents=True, exist_ok=True)
        replay_path = evidence_root / "replay-comparison.json"
        _atomic_replace(replay_path, _canonical_json(rerun_document))
        replay["rerun"] = {
            **rerun_document,
            "evidence_artifact": replay_path.relative_to(guided_root.parent).as_posix(),
            "evidence_sha256": _file_sha256(replay_path),
        }

        reference_started = time.perf_counter()
        reference = execute_experiment(
            artifact.spec,
            case_path,
            project_root=Path(__file__).resolve().parents[2],
            backend="numpy_reference",
        )
        reference_seconds = time.perf_counter() - reference_started
        field_differences = [
            float(np.max(np.abs(optimized.fields - expected.fields)))
            for optimized, expected in zip(
                artifact.states, reference.states, strict=True
            )
        ]
        within_tolerance = all(
            np.allclose(
                optimized.fields,
                expected.fields,
                rtol=1e-6,
                atol=1e-7,
            )
            for optimized, expected in zip(
                artifact.states, reference.states, strict=True
            )
        )
        parity_document = {
            "available": True,
            "candidate_id": record.candidate_id,
            "run_artifact_sha256": record.run_sha256,
            "optimized_backend": artifact.provenance.backend,
            "reference_backend": "numpy_reference",
            "reference_seconds": reference_seconds,
            "relative_tolerance": 1e-6,
            "absolute_tolerance": 1e-7,
            "maximum_absolute_field_difference": max(field_differences, default=0.0),
            "within_declared_tolerance": within_tolerance,
            "optimized_state_sha256": [state.state_sha256 for state in artifact.states],
            "reference_state_sha256": [
                state.state_sha256 for state in reference.states
            ],
            "claim_wording": (
                "one generated candidate checked locally against the readable "
                "reference backend; not a cross-platform parity claim"
            ),
        }
        parity_path = evidence_root / "backend-parity.json"
        _atomic_replace(parity_path, _canonical_json(parity_document))
        backend_parity = {
            **parity_document,
            "evidence_artifact": parity_path.relative_to(guided_root.parent).as_posix(),
            "evidence_sha256": _file_sha256(parity_path),
        }

        width, height, repeat_iterations = 640, 360, 3
        fields = artifact.states[-1].fields
        resources = artifact.resource_states[-1].field
        first_started = time.perf_counter()
        first_frame = render_cinematic_frame(
            fields,
            resource_field=resources,
            width=width,
            height=height,
        )
        first_seconds = time.perf_counter() - first_started
        repeat_seconds: list[float] = []
        frame_hashes = [hashlib.sha256(first_frame.tobytes()).hexdigest()]
        for _ in range(repeat_iterations):
            started = time.perf_counter()
            frame = render_cinematic_frame(
                fields,
                resource_field=resources,
                width=width,
                height=height,
            )
            repeat_seconds.append(time.perf_counter() - started)
            frame_hashes.append(hashlib.sha256(frame.tobytes()).hexdigest())
        frame_path = evidence_root / "render-frame.png"
        _atomic_png(frame_path, first_frame)
        render_working_bytes = width * height * (5 * fields.shape[0] + 12) * 8
        rendering = {
            "available": True,
            "scenario": (
                "offline cinematic rendering of the maximum-composite guided "
                "archive record's final checkpoint"
            ),
            "candidate_id": record.candidate_id,
            "run_artifact_sha256": record.run_sha256,
            "renderer_source_sha256": _file_sha256(
                Path(__file__).with_name("capture.py")
            ),
            "width": width,
            "height": height,
            "first_call_seconds": first_seconds,
            "repeat_iterations": repeat_iterations,
            "repeat_seconds": repeat_seconds,
            "median_repeat_seconds": statistics.median(repeat_seconds),
            "deterministic_output": len(set(frame_hashes)) == 1,
            "frame_rgb_sha256": frame_hashes[0],
            "frame_artifact": frame_path.relative_to(guided_root.parent).as_posix(),
            "frame_artifact_sha256": _file_sha256(frame_path),
            "claim_wording": (
                "descriptive offline renderer evidence only; browser interaction "
                "latency and cross-machine performance are not measured"
            ),
        }

    peak_rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    peak_rss_bytes = int(peak_rss if platform.system() == "Darwin" else peak_rss * 1024)
    resource_use = {
        "process_peak_rss_bytes": peak_rss_bytes,
        "process_peak_rss_scope": (
            "process high-water mark after both searches, replay validation, and rendering"
        ),
        "retained_artifact_bytes": retained_artifact_bytes,
        "estimated_render_working_bytes": render_working_bytes,
        "capture_bounds": {
            "maximum_frames": MAX_CAPTURE_FRAMES,
            "maximum_total_pixels": MAX_CAPTURE_PIXELS,
            "maximum_estimated_working_bytes": MAX_CAPTURE_WORKING_BYTES,
        },
        "claim_wording": "descriptive process-level resource evidence; not strategy-attributed",
    }
    return replay, backend_parity, rendering, resource_use


def _archive_member(root: Path, relative: str) -> Path:
    candidate = (root / relative).resolve()
    if not candidate.is_relative_to(root.resolve()) or not candidate.is_file():
        raise ValueError(
            f"archive references an unavailable workspace member: {relative}"
        )
    return candidate


def compare_archives(
    guided: Archive,
    random: Archive,
    spec: ExpeditionSpec,
) -> dict[str, Any]:
    """Compare retained corpora without awarding a pass/fail discovery claim."""

    if guided.evaluated_count != random.evaluated_count:
        raise ValueError("archive quality comparisons require equal evaluation budgets")
    guided_metrics = _archive_metrics(guided, spec)
    random_metrics = _archive_metrics(random, spec)
    deltas = {
        name: guided_metrics[name] - random_metrics[name]
        for name in guided_metrics
        if isinstance(guided_metrics[name], float | int)
    }
    return {
        "guided": guided_metrics,
        "random": random_metrics,
        "guided_minus_random": deltas,
        "descriptor_diversity_improved": deltas["descriptor_diversity"] > 0.0,
        "parameter_diversity_improved": deltas["parameter_diversity"] > 0.0,
        "visual_interest_improved": deltas["mean_visual_interest"] > 0.0,
        "composite_score_improved": deltas["mean_composite"] > 0.0,
        "interpretation": (
            "descriptive paired evidence; signs are reported without tuned "
            "significance thresholds or a discovery claim"
        ),
    }


def _archive_metrics(archive: Archive, spec: ExpeditionSpec) -> dict[str, float | int]:
    records = archive.records
    score_names = (
        "novelty",
        "diversity",
        "stability",
        "surprise",
        "visual_interest",
        "composite",
    )
    return {
        "retained_count": len(records),
        "cluster_count": len({record.cluster for record in records}),
        "descriptor_diversity": _mean_pairwise(
            [record.descriptor.vector for record in records]
        ),
        "parameter_diversity": _parameter_diversity(records, spec),
        **{
            f"mean_{name}": _mean([getattr(record.scores, name) for record in records])
            for name in score_names
        },
    }


def _parameter_diversity(
    records: Sequence[ArchiveRecord], spec: ExpeditionSpec
) -> float:
    vectors = []
    for record in records:
        vector = []
        for name, bounds in spec.parameter_ranges.items():
            span = max(bounds.maximum - bounds.minimum, np.finfo(np.float64).eps)
            vector.append((record.parameters[name] - bounds.minimum) / span)
        vectors.append(tuple(vector))
    return _mean_pairwise(vectors)


def _mean_pairwise(vectors: Sequence[Sequence[float]]) -> float:
    if len(vectors) < 2:
        return 0.0
    distances = [
        math.dist(left, right)
        for left_index, left in enumerate(vectors)
        for right in vectors[left_index + 1 :]
    ]
    return _mean(distances)


def _mean(values: Sequence[float]) -> float:
    return math.fsum(values) / len(values) if values else 0.0


def _timing(seconds: float, new_evaluations: int) -> dict[str, float | int]:
    return {
        "seconds": seconds,
        "new_evaluations": new_evaluations,
        "evaluations_per_second": (new_evaluations / seconds if seconds > 0.0 else 0.0),
    }


def _completed_count(workspace: Path) -> int:
    path = workspace / "checkpoint.json"
    if not path.exists():
        return 0
    values = json.loads(path.read_text(encoding="utf-8"))
    return int(values["completed"])


def _benchmark_provenance(workspace: Path, archive: Archive) -> dict[str, Any]:
    if not archive.records:
        return {
            "source_revision": "unavailable-empty-archive",
            "source_dirty": None,
            "run_artifact_sha256": None,
        }
    record = archive.records[0]
    artifact = read_run_artifact(workspace / record.run_path)
    source = artifact.provenance
    return {
        "source_revision": source.source_revision,
        "source_dirty": source.source_dirty,
        "run_artifact_sha256": record.run_sha256,
        "backend": source.backend,
        "engine": source.engine,
        "alien_garden_version": source.alien_garden_version,
    }


def _file_sha256(path: Path) -> str | None:
    if not path.is_file():
        return None
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _evidence_sha256(root: Path, relative: Any) -> str | None:
    if not isinstance(relative, str) or not relative:
        return None
    candidate = (root / relative).resolve()
    if not candidate.is_relative_to(root.resolve()):
        return None
    return _file_sha256(candidate)


def _source_tree_sha256() -> str:
    root = Path(__file__).resolve().parent
    source_files = sorted(
        path
        for path in root.rglob("*")
        if path.is_file() and path.suffix in {".py", ".js", ".css", ".html"}
    )
    digest = hashlib.sha256()
    for path in source_files:
        digest.update(path.relative_to(root).as_posix().encode("utf-8"))
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def _canonical_json(values: Mapping[str, Any]) -> bytes:
    return (
        json.dumps(values, sort_keys=True, separators=(",", ":"), allow_nan=False)
        + "\n"
    ).encode("utf-8")


def _atomic_replace(path: Path, payload: bytes) -> None:
    with tempfile.NamedTemporaryFile(
        prefix=f".{path.name}.", suffix=".tmp", dir=path.parent, delete=False
    ) as handle:
        temporary = Path(handle.name)
        handle.write(payload)
        handle.flush()
        os.fsync(handle.fileno())
    try:
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def _atomic_png(path: Path, image: np.ndarray) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        prefix=f".{path.name}.",
        suffix=".tmp.png",
        dir=path.parent,
        delete=False,
    ) as handle:
        temporary = Path(handle.name)
    try:
        write_rgb_png(temporary, image)
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)
