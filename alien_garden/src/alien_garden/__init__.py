"""Alien Garden simulation and discovery contracts."""

from ._version import __version__
from .accounting import ResourceAccount, ResourceAccounting, ScientificEvent
from .batch import (
    CohortRunResult,
    ConditionSpec,
    MatchedCohortSpec,
    run_matched_cohort,
)
from .capture import (
    CameraShot,
    CinematicTour,
    default_tour,
    load_tour,
    render_cinematic_frame,
    render_offline_tour,
    write_tour,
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
from .ecology_analysis import analyze_ecology_cohort
from .contracts import WorldState
from .evidence import EvidenceLevel, EvidenceRecord
from .experiment_runner import execute_experiment
from .experiments import (
    ExperimentSpec,
    InterventionKind,
    InterventionSpec,
    NamedRngStreams,
)
from .exploration import (
    Archive,
    BranchRequest,
    ExpeditionSpec,
    NumericRange,
    RemixRequest,
    SteeringWeights,
    load_archive,
    load_expedition_spec,
    run_branch_expedition,
    run_expedition,
    run_random_baseline,
    run_remix_expedition,
)
from .exploration_benchmark import run_benchmark
from .explorer import build_explorer_site
from .integration import export_run_artifact
from .lineage import (
    ComponentObservation,
    HeredityAssessment,
    LineageObservation,
    LineageObservationSpec,
    SplitCandidateObservation,
    load_lineage_spec,
    observe_lineage_states,
    observe_run_lineage,
    read_lineage_observation,
    write_lineage_observation,
)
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
    "Archive",
    "BranchRequest",
    "CameraShot",
    "CinematicTour",
    "CohortRunResult",
    "ConditionSpec",
    "ComponentObservation",
    "EvidenceLevel",
    "EvidenceRecord",
    "EcologySpec",
    "MetricDeclaration",
    "MetricResults",
    "ExperimentSpec",
    "ExpeditionSpec",
    "FlowLeniaConfig",
    "FlowLeniaRule",
    "KernelSpec",
    "HeredityAssessment",
    "InterventionKind",
    "InterventionSpec",
    "ReferenceFlowLenia",
    "ReferenceCase",
    "TrajectoryArtifact",
    "MatchedCohortSpec",
    "LineageObservation",
    "LineageObservationSpec",
    "NamedRngStreams",
    "NumericRange",
    "ResourceAccount",
    "ResourceAccounting",
    "RunArtifact",
    "ResourceCondition",
    "RemixRequest",
    "ResourceEquation",
    "ResourceFieldState",
    "ScientificEvent",
    "SplitCandidateObservation",
    "SteeringWeights",
    "WorldState",
    "analyze_ecology_cohort",
    "build_static_viewer",
    "build_explorer_site",
    "execute_experiment",
    "export_run_artifact",
    "default_tour",
    "compute_metrics",
    "load_reference_case",
    "load_archive",
    "load_expedition_spec",
    "read_trajectory",
    "load_metric_declaration",
    "load_lineage_spec",
    "load_tour",
    "promote_run_artifact",
    "observe_lineage_states",
    "observe_run_lineage",
    "read_run_artifact",
    "read_lineage_observation",
    "record_reference_trajectory",
    "render_cinematic_frame",
    "render_offline_tour",
    "run_matched_cohort",
    "run_benchmark",
    "run_branch_expedition",
    "run_expedition",
    "seeded_patch_state",
    "run_random_baseline",
    "run_remix_expedition",
    "write_trajectory",
    "write_run_artifact",
    "write_lineage_observation",
    "write_tour",
]
