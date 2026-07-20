"""Small, dependency-light paired statistics for development qualification."""

from __future__ import annotations

from collections import defaultdict
from typing import Any, Iterable

import numpy as np

from .schema import MetricResult, Trajectory

PAIRED_ANALYSIS_VERSION = "paired-development-v0.2"
DEFAULT_COMPARISONS = (
    ("evolving", "broken_heredity"),
    ("evolving", "neutral_selection"),
    ("high_churn", "evolving"),
)


def exact_sign_flip_pvalue(deltas: Iterable[float]) -> float:
    """Return a two-sided exact paired randomization p-value.

    Under the null, each paired difference is equally likely to have either sign.
    Enumerating all signs is exact and inexpensive for the frozen 12-config cohort.
    """

    values = np.asarray(tuple(deltas), dtype=np.float64)
    if values.ndim != 1 or len(values) == 0:
        raise ValueError("deltas must contain at least one value")
    if len(values) > 20:
        raise ValueError("exact sign-flip enumeration is limited to 20 pairs")
    observed = abs(float(np.mean(values)))
    extreme = 0
    assignment_count = 1 << len(values)
    for assignment in range(assignment_count):
        signs = np.fromiter(
            (
                1.0 if assignment & (1 << index) else -1.0
                for index in range(len(values))
            ),
            dtype=np.float64,
            count=len(values),
        )
        if abs(float(np.mean(values * signs))) >= observed - 1e-12:
            extreme += 1
    return extreme / assignment_count


def bootstrap_median_interval(
    deltas: Iterable[float],
    *,
    confidence: float = 0.95,
    draws: int = 10_000,
    seed: int = 20_260_719,
) -> tuple[float, float]:
    """Return a deterministic percentile bootstrap interval for the paired median."""

    values = np.asarray(tuple(deltas), dtype=np.float64)
    if values.ndim != 1 or len(values) == 0:
        raise ValueError("deltas must contain at least one value")
    if not 0 < confidence < 1 or draws < 1:
        raise ValueError(
            "confidence must be between 0 and 1 and draws must be positive"
        )
    generator = np.random.default_rng(seed)
    indices = generator.integers(0, len(values), size=(draws, len(values)))
    medians = np.median(values[indices], axis=1)
    alpha = (1.0 - confidence) / 2.0
    lower, upper = np.quantile(medians, [alpha, 1.0 - alpha])
    return float(lower), float(upper)


def hierarchical_bootstrap_median_interval(
    configuration_seed_deltas: Iterable[Iterable[float]],
    *,
    confidence: float = 0.95,
    draws: int = 10_000,
    seed: int = 20_260_719,
) -> tuple[float, float]:
    """Resample configurations first and matched seeds inside each configuration."""

    groups = tuple(
        np.asarray(tuple(group), dtype=np.float64)
        for group in configuration_seed_deltas
    )
    if not groups or any(group.ndim != 1 or len(group) == 0 for group in groups):
        raise ValueError("each configuration must contain at least one seed delta")
    if not 0 < confidence < 1 or draws < 1:
        raise ValueError(
            "confidence must be between 0 and 1 and draws must be positive"
        )
    generator = np.random.default_rng(seed)
    bootstrap_medians = np.empty(draws, dtype=np.float64)
    for draw in range(draws):
        sampled_configurations = generator.integers(0, len(groups), size=len(groups))
        sampled_means = np.empty(len(groups), dtype=np.float64)
        for index, configuration_index in enumerate(sampled_configurations):
            seed_deltas = groups[int(configuration_index)]
            sampled_seeds = generator.integers(
                0, len(seed_deltas), size=len(seed_deltas)
            )
            sampled_means[index] = float(np.mean(seed_deltas[sampled_seeds]))
        bootstrap_medians[draw] = float(np.median(sampled_means))
    alpha = (1.0 - confidence) / 2.0
    lower, upper = np.quantile(bootstrap_medians, [alpha, 1.0 - alpha])
    return float(lower), float(upper)


def holm_adjust(p_values: Iterable[float]) -> list[float]:
    """Adjust one family of p-values with Holm's step-down procedure."""

    values = [float(value) for value in p_values]
    if any(value < 0 or value > 1 for value in values):
        raise ValueError("p-values must be between 0 and 1")
    ordered = sorted(range(len(values)), key=values.__getitem__)
    adjusted = [1.0] * len(values)
    running_max = 0.0
    for rank, index in enumerate(ordered):
        candidate = min(1.0, (len(values) - rank) * values[index])
        running_max = max(running_max, candidate)
        adjusted[index] = running_max
    return adjusted


def _paired_measure(
    *,
    measure_id: str,
    score_direction: str,
    positive_condition: str,
    control_condition: str,
    configuration_ids: tuple[str, ...],
    values: dict[tuple[str, int, str], float],
) -> dict[str, Any] | None:
    pairs: list[dict[str, Any]] = []
    for configuration_id in configuration_ids:
        positive_by_seed = {
            seed: score
            for (config, seed, condition), score in values.items()
            if config == configuration_id and condition == positive_condition
        }
        control_by_seed = {
            seed: score
            for (config, seed, condition), score in values.items()
            if config == configuration_id and condition == control_condition
        }
        shared_seeds = sorted(set(positive_by_seed) & set(control_by_seed))
        if not shared_seeds:
            continue
        positive_mean = float(
            np.mean([positive_by_seed[seed] for seed in shared_seeds])
        )
        control_mean = float(np.mean([control_by_seed[seed] for seed in shared_seeds]))
        raw_delta = positive_mean - control_mean
        canonical_delta = raw_delta if score_direction == "higher" else -raw_delta
        seed_values = []
        for seed in shared_seeds:
            seed_raw_delta = positive_by_seed[seed] - control_by_seed[seed]
            seed_values.append(
                {
                    "seed": seed,
                    "positive_score": positive_by_seed[seed],
                    "control_score": control_by_seed[seed],
                    "canonical_delta": (
                        seed_raw_delta
                        if score_direction == "higher"
                        else -seed_raw_delta
                    ),
                }
            )
        pairs.append(
            {
                "configuration_id": configuration_id,
                "seed_values": seed_values,
                "positive_mean": positive_mean,
                "control_mean": control_mean,
                "canonical_delta": canonical_delta,
            }
        )
    if not pairs:
        return None

    deltas = np.asarray([pair["canonical_delta"] for pair in pairs], dtype=np.float64)
    interval = hierarchical_bootstrap_median_interval(
        (seed_value["canonical_delta"] for seed_value in pair["seed_values"])
        for pair in pairs
    )
    standard_deviation = float(np.std(deltas, ddof=1)) if len(deltas) > 1 else 0.0
    standardized = (
        None
        if standard_deviation == 0.0
        else float(np.mean(deltas) / standard_deviation)
    )
    return {
        "measure_id": measure_id,
        "score_direction": score_direction,
        "configuration_count": len(pairs),
        "paired_values": pairs,
        "mean_canonical_delta": float(np.mean(deltas)),
        "median_canonical_delta": float(np.median(deltas)),
        "median_hierarchical_bootstrap_95_interval": list(interval),
        "positive_configuration_fraction": float(np.mean(deltas > 0)),
        "zero_configuration_fraction": float(np.mean(deltas == 0)),
        "standardized_mean_delta": standardized,
        "exact_two_sided_sign_flip_p": exact_sign_flip_pvalue(deltas),
    }


def build_paired_analysis(
    trajectories: tuple[Trajectory, ...],
    results: list[MetricResult],
    comparisons: tuple[tuple[str, str], ...] = DEFAULT_COMPARISONS,
) -> dict[str, Any]:
    """Compare matched conditions while treating world configuration as the unit."""

    run_lookup = {trajectory.run_id: trajectory for trajectory in trajectories}
    configuration_ids = tuple(
        sorted(
            {
                str(trajectory.metadata["configuration_id"])
                for trajectory in trajectories
            }
        )
    )
    metric_values: dict[str, dict[tuple[str, int, str], float]] = defaultdict(dict)
    metric_directions: dict[str, str] = {}
    for result in results:
        if result.status != "ok" or result.score is None:
            continue
        trajectory = run_lookup[result.run_id]
        key = (
            str(trajectory.metadata["configuration_id"]),
            trajectory.seed,
            trajectory.condition_id,
        )
        metric_values[result.metric_id][key] = result.score
        metric_directions[result.metric_id] = result.score_direction

    reference_values: dict[tuple[str, int, str], float] = {}
    for trajectory in trajectories:
        reference_values[
            (
                str(trajectory.metadata["configuration_id"]),
                trajectory.seed,
                trajectory.condition_id,
            )
        ] = float(trajectory.metadata["label_diagnostics"]["common_garden_improvement"])

    comparison_records: list[dict[str, Any]] = []
    for positive_condition, control_condition in comparisons:
        measures: list[dict[str, Any]] = []
        reference = _paired_measure(
            measure_id="causal_reference_common_garden_improvement",
            score_direction="higher",
            positive_condition=positive_condition,
            control_condition=control_condition,
            configuration_ids=configuration_ids,
            values=reference_values,
        )
        if reference is not None:
            measures.append(reference)
        for metric_id in sorted(metric_values):
            measure = _paired_measure(
                measure_id=metric_id,
                score_direction=metric_directions[metric_id],
                positive_condition=positive_condition,
                control_condition=control_condition,
                configuration_ids=configuration_ids,
                values=metric_values[metric_id],
            )
            if measure is not None:
                measures.append(measure)
        adjusted = holm_adjust(
            measure["exact_two_sided_sign_flip_p"] for measure in measures
        )
        for measure, adjusted_p in zip(measures, adjusted, strict=True):
            measure["holm_adjusted_p"] = adjusted_p
        comparison_records.append(
            {
                "positive_condition": positive_condition,
                "control_condition": control_condition,
                "measures": measures,
            }
        )

    return {
        "analysis_version": PAIRED_ANALYSIS_VERSION,
        "status": "development_only",
        "independent_unit": "world_configuration",
        "seed_handling": (
            "scores are averaged across matched seeds within each configuration; "
            "bootstrap intervals resample configurations and then seeds"
        ),
        "configuration_ids": configuration_ids,
        "comparisons": comparison_records,
    }
