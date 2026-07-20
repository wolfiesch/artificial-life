"""Reusable evaluator-integrity gates for provenance and score semantics."""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import asdict
from typing import Any

from .metrics.modes import validate_lineage_integrity
from .schema import MetricResult, ScoreDirection, Trajectory
from .transforms import APPEARANCE_PANEL_ID, APPEARANCE_TRANSFORMS


def _transform_id(trajectory: Trajectory) -> str | None:
    declaration = trajectory.metadata.get("appearance_transform")
    if not isinstance(declaration, Mapping):
        return None
    transform_id = declaration.get("transform_id")
    return transform_id if isinstance(transform_id, str) else None


def appearance_provenance_checks(
    trajectories: tuple[Trajectory, ...],
) -> list[dict[str, Any]]:
    """Check that every appearance variant truthfully names its causal source."""

    expected_declarations = {
        transform.transform_id: asdict(transform)
        for transform in APPEARANCE_TRANSFORMS
    }
    expected_transform_ids = set(expected_declarations)
    groups: dict[str, list[Trajectory]] = defaultdict(list)
    for trajectory in trajectories:
        source_run_id = trajectory.metadata.get("source_run_id")
        group_id = (
            source_run_id
            if isinstance(source_run_id, str)
            else f"invalid_source_for_{trajectory.run_id}"
        )
        groups[group_id].append(trajectory)

    checks: list[dict[str, Any]] = []
    for source_run_id, group in sorted(groups.items()):
        transform_ids = [_transform_id(trajectory) for trajectory in group]
        counts = Counter(transform_ids)
        canonical_variants = [
            trajectory
            for trajectory in group
            if _transform_id(trajectory) == "canonical"
        ]
        canonical = canonical_variants[0] if len(canonical_variants) == 1 else None

        declarations_frozen = all(
            transform_id in expected_declarations
            and dict(trajectory.metadata.get("appearance_transform", {}))
            == expected_declarations[transform_id]
            for trajectory, transform_id in zip(group, transform_ids, strict=True)
        )
        run_ids_bound = all(
            transform_id is not None
            and trajectory.run_id
            == f"{source_run_id}--render-{transform_id}"
            for trajectory, transform_id in zip(group, transform_ids, strict=True)
        )
        renderers_bound = all(
            transform_id is not None
            and isinstance(trajectory.metadata.get("source_renderer_id"), str)
            and trajectory.metadata.get("renderer_id")
            == (
                f"{trajectory.metadata['source_renderer_id']}+{transform_id}"
            )
            for trajectory, transform_id in zip(group, transform_ids, strict=True)
        )

        source_hash_truth = False
        canonical_frame_identity = False
        nonidentity_frames_changed = False
        if canonical is not None:
            expected_source_hashes = {
                "source_state_sha256": canonical.state_sha256,
                "source_frame_sha256": canonical.frame_sha256,
                "source_event_sha256": canonical.event_sha256,
                "source_lineage_sha256": canonical.lineage_sha256,
            }
            source_hash_truth = all(
                all(
                    trajectory.metadata.get(field) == expected
                    for field, expected in expected_source_hashes.items()
                )
                for trajectory in group
            )
            canonical_frame_identity = (
                canonical.frame_sha256
                == canonical.metadata.get("source_frame_sha256")
            )
            nonidentity_frames_changed = all(
                trajectory.frame_sha256 != canonical.frame_sha256
                for trajectory in group
                if trajectory is not canonical
            )

        labels = {tuple(sorted(trajectory.labels.items())) for trajectory in group}
        sample_steps = {trajectory.sample_steps for trajectory in group}
        checks.extend(
            [
                {
                    "check_id": f"{source_run_id}_appearance_transform_set_complete",
                    "passed": (
                        set(transform_ids) == expected_transform_ids
                        and all(counts[item] == 1 for item in expected_transform_ids)
                    ),
                    "detail": (
                        f"observed={sorted(str(item) for item in transform_ids)}"
                    ),
                },
                {
                    "check_id": f"{source_run_id}_appearance_only_declared",
                    "passed": all(
                        trajectory.metadata.get("appearance_only") is True
                        for trajectory in group
                    ),
                    "detail": f"variants={len(group)}",
                },
                {
                    "check_id": f"{source_run_id}_appearance_panel_version_frozen",
                    "passed": all(
                        trajectory.metadata.get("appearance_panel_id")
                        == APPEARANCE_PANEL_ID
                        for trajectory in group
                    ),
                    "detail": f"panel_id={APPEARANCE_PANEL_ID}",
                },
                {
                    "check_id": f"{source_run_id}_transform_declarations_frozen",
                    "passed": declarations_frozen,
                    "detail": "full_transform_parameters_compared",
                },
                {
                    "check_id": f"{source_run_id}_source_identity_bound",
                    "passed": run_ids_bound and renderers_bound,
                    "detail": "run_and_renderer_ids_compared",
                },
                {
                    "check_id": f"{source_run_id}_source_hashes_truthful",
                    "passed": source_hash_truth,
                    "detail": "declared_hashes_compared_to_canonical_arrays",
                },
                {
                    "check_id": f"{source_run_id}_raw_state_invariant",
                    "passed": len(
                        {trajectory.state_sha256 for trajectory in group}
                    )
                    == 1,
                    "detail": f"variants={len(group)}",
                },
                {
                    "check_id": f"{source_run_id}_causal_evidence_invariant",
                    "passed": (
                        len({trajectory.event_sha256 for trajectory in group}) == 1
                        and len(
                            {trajectory.lineage_sha256 for trajectory in group}
                        )
                        == 1
                        and len(labels) == 1
                        and len(sample_steps) == 1
                    ),
                    "detail": (
                        "events_lineage_labels_and_sample_steps_compared"
                    ),
                },
                {
                    "check_id": f"{source_run_id}_canonical_frame_identity",
                    "passed": canonical_frame_identity,
                    "detail": (
                        "canonical_missing_or_duplicated"
                        if canonical is None
                        else f"frame_sha256={canonical.frame_sha256}"
                    ),
                },
                {
                    "check_id": f"{source_run_id}_nonidentity_frames_changed",
                    "passed": nonidentity_frames_changed,
                    "detail": f"changed_variants={max(0, len(group) - 1)}",
                },
            ]
        )
    return checks


def genealogy_integrity_check(
    trajectories: Iterable[Trajectory],
    *,
    conditions_without_genealogy: frozenset[str] = frozenset({"frozen"}),
) -> dict[str, Any]:
    """Check complete parent chains and declared genealogy absence."""

    errors: dict[str, str] = {}
    checked = 0
    expected_absent = 0
    for trajectory in trajectories:
        if trajectory.condition_id in conditions_without_genealogy:
            expected_absent += 1
            if trajectory.lineage is not None:
                errors[trajectory.run_id] = "genealogy should be absent"
            continue
        checked += 1
        try:
            validate_lineage_integrity(trajectory)
        except (AssertionError, ValueError) as error:
            errors[trajectory.run_id] = f"{type(error).__name__}: {error}"
    return {
        "check_id": "genealogy_parent_chains_integrity",
        "passed": not errors,
        "detail": (
            f"validated={checked} expected_absent={expected_absent}"
            if not errors
            else "; ".join(
                f"{run_id}={reason}" for run_id, reason in sorted(errors.items())
            )
        ),
    }


def _directions_by_metric(
    results: Iterable[MetricResult],
) -> dict[str, set[ScoreDirection]]:
    directions: dict[str, set[ScoreDirection]] = defaultdict(set)
    for result in results:
        directions[result.metric_id].add(result.score_direction)
    return dict(directions)


def validate_metric_directions(
    results: Iterable[MetricResult],
    expected_directions: Mapping[str, ScoreDirection] | None = None,
) -> dict[str, ScoreDirection]:
    """Return one direction per metric or reject ambiguous/reversed semantics."""

    directions = _directions_by_metric(results)
    inconsistent = {
        metric_id: sorted(values)
        for metric_id, values in directions.items()
        if len(values) != 1
    }
    if inconsistent:
        raise ValueError(f"inconsistent metric score directions: {inconsistent}")
    resolved = {
        metric_id: next(iter(values)) for metric_id, values in directions.items()
    }
    if expected_directions is not None and resolved != dict(expected_directions):
        raise ValueError(
            "metric score directions do not match declared adapters: "
            f"observed={resolved} expected={dict(expected_directions)}"
        )
    return resolved


def metric_direction_checks(
    results: Iterable[MetricResult],
    expected_directions: Mapping[str, ScoreDirection] | None = None,
) -> list[dict[str, Any]]:
    """Return named gates for internal and adapter-declared score direction."""

    directions = _directions_by_metric(results)
    inconsistent = {
        metric_id: sorted(values)
        for metric_id, values in directions.items()
        if len(values) != 1
    }
    checks = [
        {
            "check_id": "metric_score_directions_consistent",
            "passed": not inconsistent,
            "detail": (
                f"metrics={len(directions)}"
                if not inconsistent
                else f"inconsistent={inconsistent}"
            ),
        }
    ]
    if expected_directions is not None:
        mismatches = {
            metric_id: {
                "observed": sorted(directions.get(metric_id, set())),
                "expected": expected_direction,
            }
            for metric_id, expected_direction in expected_directions.items()
            if directions.get(metric_id) != {expected_direction}
        }
        unexpected = sorted(set(directions) - set(expected_directions))
        checks.append(
            {
                "check_id": "metric_score_directions_match_declared_adapters",
                "passed": not mismatches and not unexpected,
                "detail": (
                    f"metrics={len(expected_directions)}"
                    if not mismatches and not unexpected
                    else f"mismatches={mismatches} unexpected={unexpected}"
                ),
            }
        )
    return checks
