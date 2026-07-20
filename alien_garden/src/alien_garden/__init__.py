"""Alien Garden simulation and discovery contracts."""

from ._version import __version__
from .accounting import ResourceAccount, ResourceAccounting, ScientificEvent
from .batch import (
    CohortRunResult,
    ConditionSpec,
    MatchedCohortSpec,
    run_matched_cohort,
)
from .ecology import (
    EcologySpec,
    MetricDeclaration,
    MetricResults,
    ResourceCondition,
    ResourceEquation,
    ResourceFieldState,
    compute_metrics,
    load_metric_declaration,
)
from .contracts import WorldState
from .evidence import EvidenceLevel, EvidenceRecord
from .experiment_runner import execute_experiment
from .experiments import (
    ExperimentSpec,
    InterventionKind,
    InterventionSpec,
    NamedRngStreams,
)
from .integration import export_run_artifact
from .flow_lenia import (
    FlowLeniaConfig,
    FlowLeniaRule,
    KernelSpec,
    ReferenceFlowLenia,
    seeded_patch_state,
)
from .reference_case import ReferenceCase, load_reference_case
from .recording import record_reference_trajectory
from .run_artifact import (
    RunArtifact,
    promote_run_artifact,
    read_run_artifact,
    write_run_artifact,
)
from .trajectory import TrajectoryArtifact, read_trajectory, write_trajectory
from .viewer import build_static_viewer

__all__ = [
    "__version__",
    "CohortRunResult",
    "ConditionSpec",
    "EvidenceLevel",
    "EvidenceRecord",
    "EcologySpec",
    "MetricDeclaration",
    "MetricResults",
    "ExperimentSpec",
    "FlowLeniaConfig",
    "FlowLeniaRule",
    "KernelSpec",
    "InterventionKind",
    "InterventionSpec",
    "ReferenceFlowLenia",
    "ReferenceCase",
    "TrajectoryArtifact",
    "MatchedCohortSpec",
    "NamedRngStreams",
    "ResourceAccount",
    "ResourceAccounting",
    "RunArtifact",
    "ResourceCondition",
    "ResourceEquation",
    "ResourceFieldState",
    "ScientificEvent",
    "WorldState",
    "build_static_viewer",
    "execute_experiment",
    "export_run_artifact",
    "compute_metrics",
    "load_reference_case",
    "read_trajectory",
    "load_metric_declaration",
    "promote_run_artifact",
    "read_run_artifact",
    "record_reference_trajectory",
    "run_matched_cohort",
    "seeded_patch_state",
    "write_trajectory",
    "write_run_artifact",
]
