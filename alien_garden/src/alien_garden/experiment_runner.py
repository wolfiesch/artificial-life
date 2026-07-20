"""Deterministic execution of one declared Alien Garden experiment."""

from __future__ import annotations

import hashlib
from dataclasses import replace
from pathlib import Path

from .accounting import ResourceTracker
from .experiments import ExperimentSpec
from .flow_lenia import ReferenceFlowLenia, seeded_patch_state
from .provenance import RunProvenance, capture_run_provenance
from .reference_case import load_reference_case
from .run_artifact import RunArtifact, create_run_artifact


def execute_experiment(
    spec: ExperimentSpec,
    case_path: str | Path,
    *,
    project_root: str | Path | None = None,
    provenance: RunProvenance | None = None,
) -> RunArtifact:
    """Execute one experiment and return a validated in-memory run artifact."""

    source = Path(case_path)
    case_document = source.read_bytes()
    if hashlib.sha256(case_document).hexdigest() != spec.case_sha256:
        raise ValueError("case document hash does not match the experiment specification")
    case = load_reference_case(source)
    if case.identifier != spec.case_id:
        raise ValueError("case_id does not match the experiment specification")

    config = replace(
        case.config, seed=spec.named_rng.seed_for("initialization")
    )
    engine = ReferenceFlowLenia(config, case.rule)
    state = seeded_patch_state(
        config,
        patch_size=case.patch_size,
        amplitude=case.initial_amplitude,
    )
    tracker = ResourceTracker(spec.run_id)
    scheduled: dict[int, list] = {}
    for intervention in spec.interventions:
        scheduled.setdefault(intervention.step, []).append(intervention)

    checkpoints = []
    for step in range(spec.steps + 1):
        for intervention in scheduled.get(step, ()):
            tracker.apply(intervention)
        if step in spec.checkpoints:
            checkpoints.append(state)
        if step < spec.steps:
            state = engine.step(state)

    root = Path(project_root) if project_root is not None else Path(__file__).parents[2]
    captured = provenance or capture_run_provenance(spec.run_id, root)
    return create_run_artifact(
        spec=spec,
        provenance=captured,
        case_document=case_document,
        config=config,
        states=tuple(checkpoints),
        events=tracker.events,
        accounting=tracker.accounting,
    )
