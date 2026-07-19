"""Smoke gate execution, assertions, and report generation."""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

from .artifacts import prepare_output, write_run_summary, write_trajectory
from .fixtures import INTERVENTION_STEP, build_smoke_fixtures
from .metrics import (
    CompressionResistance,
    HandcraftedVisualNovelty,
    LineageEventCountProbe,
    MetricAdapter,
    RawStateEntropy,
)
from .schema import MetricResult, Trajectory


def smoke_metrics() -> tuple[MetricAdapter, ...]:
    return (
        RawStateEntropy(),
        CompressionResistance(),
        HandcraftedVisualNovelty(),
        LineageEventCountProbe(),
    )


def score_all(
    trajectories: Iterable[Trajectory], metrics: Iterable[MetricAdapter]
) -> list[MetricResult]:
    return [
        metric.score(trajectory) for trajectory in trajectories for metric in metrics
    ]


def _by_fixture(trajectories: tuple[Trajectory, ...]) -> dict[str, Trajectory]:
    return {trajectory.fixture_id: trajectory for trajectory in trajectories}


def smoke_checks(
    trajectories: tuple[Trajectory, ...], results: list[MetricResult]
) -> list[dict[str, object]]:
    fixtures = _by_fixture(trajectories)
    scores = {
        (trajectory.fixture_id, result.metric_id): result
        for trajectory in trajectories
        for result in results
        if result.run_id == trajectory.run_id
    }
    motion = fixtures["smoke_motion"]
    palette = fixtures["smoke_palette_cycle"]
    switched = fixtures["smoke_rule_switch"]

    def value(fixture_id: str, metric_id: str) -> float:
        score = scores[(fixture_id, metric_id)].score
        assert score is not None
        return score

    checks: list[dict[str, object]] = [
        {
            "check_id": "five_declared_fixtures",
            "passed": len(trajectories) == 5 and len(fixtures) == 5,
            "detail": f"generated={len(trajectories)} unique={len(fixtures)}",
        },
        {
            "check_id": "palette_preserves_raw_state",
            "passed": motion.state_sha256 == palette.state_sha256,
            "detail": f"motion={motion.state_sha256} palette={palette.state_sha256}",
        },
        {
            "check_id": "palette_changes_frames",
            "passed": motion.frame_sha256 != palette.frame_sha256,
            "detail": f"motion={motion.frame_sha256} palette={palette.frame_sha256}",
        },
        {
            "check_id": "rule_switch_preserves_warmup",
            "passed": bool(
                (
                    motion.states[:INTERVENTION_STEP]
                    == switched.states[:INTERVENTION_STEP]
                ).all()
            ),
            "detail": f"shared_steps={INTERVENTION_STEP}",
        },
        {
            "check_id": "rule_switch_causes_extinction",
            "passed": int(switched.states[-1].sum()) == 0
            and int(motion.states[-1].sum()) > 0,
            "detail": f"motion_final_mass={int(motion.states[-1].sum())} switched_final_mass={int(switched.states[-1].sum())}",
        },
        {
            "check_id": "noise_exceeds_static_entropy",
            "passed": value("smoke_noise", "raw_state_entropy")
            > value("smoke_static", "raw_state_entropy"),
            "detail": f"noise={value('smoke_noise', 'raw_state_entropy'):.6f} static={value('smoke_static', 'raw_state_entropy'):.6f}",
        },
        {
            "check_id": "noise_exceeds_static_compression_resistance",
            "passed": value("smoke_noise", "compression_resistance")
            > value("smoke_static", "compression_resistance"),
            "detail": f"noise={value('smoke_noise', 'compression_resistance'):.6f} static={value('smoke_static', 'compression_resistance'):.6f}",
        },
        {
            "check_id": "palette_cycle_increases_placeholder_visual_novelty",
            "passed": value("smoke_palette_cycle", "handcrafted_visual_novelty")
            > value("smoke_motion", "handcrafted_visual_novelty"),
            "detail": f"palette={value('smoke_palette_cycle', 'handcrafted_visual_novelty'):.6f} motion={value('smoke_motion', 'handcrafted_visual_novelty'):.6f}",
        },
        {
            "check_id": "lineage_probe_is_unsupported",
            "passed": all(
                scores[(trajectory.fixture_id, "lineage_event_count_probe")].status
                == "unsupported"
                for trajectory in trajectories
            ),
            "detail": "all smoke trajectories correctly lack lineage evidence",
        },
        {
            "check_id": "no_metric_errors",
            "passed": all(result.status != "error" for result in results),
            "detail": f"errors={sum(result.status == 'error' for result in results)}",
        },
    ]
    return checks


def build_report(
    trajectories: tuple[Trajectory, ...],
    results: list[MetricResult],
    checks: list[dict[str, object]],
) -> str:
    rows = [
        "# AMST v0.1 smoke report",
        "",
        "This report validates the benchmark plumbing. It is not evidence for or against any scientific open-endedness metric.",
        "",
        "## Gate checks",
        "",
        "| Check | Status | Detail |",
        "|---|---|---|",
    ]
    rows.extend(
        f"| `{item['check_id']}` | {'PASS' if item['passed'] else 'FAIL'} | {item['detail']} |"
        for item in checks
    )
    rows.extend(
        [
            "",
            "## Scores",
            "",
            "| Fixture | Metric | Status | Score | Direction | Runtime (ms) |",
            "|---|---|---|---:|---|---:|",
        ]
    )
    fixture_by_run = {
        trajectory.run_id: trajectory.fixture_id for trajectory in trajectories
    }
    for result in results:
        score = "—" if result.score is None else f"{result.score:.6f}"
        rows.append(
            f"| `{fixture_by_run[result.run_id]}` | `{result.metric_id}` | {result.status} | {score} | {result.score_direction} | {result.runtime_seconds * 1000:.3f} |"
        )
    rows.extend(
        [
            "",
            "## Interpretation boundary",
            "",
            "- Entropy and compression are deliberately weak baselines and should reward noise.",
            "- The handcrafted visual metric is a deterministic placeholder, not CLIP, DINO, or ASAL.",
            "- Palette cycling changes only the rendering; its raw-state hash is identical to the motion fixture.",
            "- Lineage-dependent measurements are unsupported because the smoke fixtures contain no parent-child records.",
            "- Passing all checks admits the architecture to EvoGrid development; it does not validate open-ended evolution.",
            "",
        ]
    )
    return "\n".join(rows)


def run_smoke(
    output: Path, seed: int = 20260719
) -> tuple[list[MetricResult], list[dict[str, object]]]:
    prepare_output(output)
    trajectories = build_smoke_fixtures(seed)
    manifests = [write_trajectory(output, trajectory) for trajectory in trajectories]
    results = score_all(trajectories, smoke_metrics())
    checks = smoke_checks(trajectories, results)
    report = build_report(trajectories, results, checks)
    write_run_summary(
        output,
        manifests=manifests,
        results=results,
        checks=checks,
        report=report,
    )
    return results, checks
