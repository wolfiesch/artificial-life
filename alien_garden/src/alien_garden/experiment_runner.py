"""Deterministic execution of one declared Alien Garden experiment."""

from __future__ import annotations

import hashlib
from dataclasses import replace
from pathlib import Path

from .accounting import ResourceTracker
from .ecology import (
    MetricDeclaration,
    ResourceDynamics,
    compute_metrics,
    default_metric_declaration,
    load_metric_declaration,
)
from .experiments import ExperimentSpec, InterventionKind, InterventionSpec
from .flow_lenia import (
    OptimizedNumpyFlowLenia,
    ReferenceFlowLenia,
    seeded_patch_state,
)
from .provenance import RunProvenance, capture_run_provenance
from .reference_case import load_reference_case
from .run_artifact import RunArtifact, create_run_artifact


def execute_experiment(
    spec: ExperimentSpec,
    case_path: str | Path,
    *,
    project_root: str | Path | None = None,
    provenance: RunProvenance | None = None,
    metric_declaration: MetricDeclaration | None = None,
    metric_declaration_path: str | Path | None = None,
    backend: str = "numpy_reference",
) -> RunArtifact:
    """Execute matter and its declared scientific resource field deterministically."""

    if metric_declaration is not None and metric_declaration_path is not None:
        raise ValueError("provide either a metric declaration or its path, not both")
    engines = {
        "numpy_reference": ReferenceFlowLenia,
        "numpy_optimized": OptimizedNumpyFlowLenia,
    }
    if backend not in engines:
        raise ValueError(f"unsupported Flow-Lenia backend: {backend}")
    if provenance is not None and provenance.backend != backend:
        raise ValueError("declared provenance backend does not match execution backend")
    declaration = metric_declaration or (
        load_metric_declaration(metric_declaration_path)
        if metric_declaration_path is not None
        else default_metric_declaration()
    )
    source = Path(case_path)
    case_document = source.read_bytes()
    if hashlib.sha256(case_document).hexdigest() != spec.case_sha256:
        raise ValueError(
            "case document hash does not match the experiment specification"
        )
    case = load_reference_case(source)
    if case.identifier != spec.case_id:
        raise ValueError("case_id does not match the experiment specification")

    config = replace(case.config, seed=spec.named_rng.seed_for("initialization"))
    engine = engines[backend](config, case.rule)
    state = seeded_patch_state(
        config, patch_size=case.patch_size, amplitude=case.initial_amplitude
    )
    dynamics = ResourceDynamics(spec.ecology, (config.height, config.width))
    resource = dynamics.initial_state()
    tracker = ResourceTracker(spec.run_id)
    scheduled: dict[int, list[InterventionSpec]] = {}
    for intervention in spec.interventions:
        scheduled.setdefault(intervention.step, []).append(intervention)

    checkpoints = []
    resource_checkpoints = []
    equations = []
    for intervention in scheduled.get(0, ()):
        tracker.apply(intervention)
    if 0 in spec.checkpoints:
        checkpoints.append(state)
        resource_checkpoints.append(resource)

    for step in range(1, spec.steps + 1):
        resource, equation, consumption = dynamics.advance(resource, state)
        for kind, amount in (
            (InterventionKind.RESOURCE_INPUT, equation.input_total),
            (InterventionKind.RESOURCE_REGENERATION, equation.regeneration_total),
            (InterventionKind.RESOURCE_CONSUME, equation.consumption_total),
            (InterventionKind.RESOURCE_LOSS, equation.loss_total),
        ):
            if amount > 0:
                tracker.apply(
                    InterventionSpec(step, kind, spec.ecology.resource, amount)
                )
        previous = state
        transported = engine.step(previous)
        state, growth_total, metabolic_cost_total = dynamics.coupled_matter(
            previous,
            transported,
            consumption,
        )
        equations.append(
            equation.with_matter_accounting(
                previous=previous,
                transported=transported,
                growth_total=growth_total,
                metabolic_cost_total=metabolic_cost_total,
                next_state=state,
            )
        )
        for intervention in scheduled.get(step, ()):
            tracker.apply(intervention)
        if step in spec.checkpoints:
            checkpoints.append(state)
            resource_checkpoints.append(resource)

    root = Path(project_root) if project_root is not None else Path(__file__).parents[2]
    captured = provenance or capture_run_provenance(spec.run_id, root)
    if provenance is None:
        captured = replace(captured, backend=backend)
    states = tuple(checkpoints)
    return create_run_artifact(
        spec=spec,
        provenance=captured,
        case_document=case_document,
        config=config,
        states=states,
        resource_states=tuple(resource_checkpoints),
        equations=tuple(equations),
        metric_declaration=declaration,
        metrics=compute_metrics(declaration, states),
        events=tracker.events,
        accounting=tracker.accounting,
    )
