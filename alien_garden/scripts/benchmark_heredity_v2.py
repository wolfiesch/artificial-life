"""Bounded raw-versus-step-resolved timing target for Hyperfine."""

from __future__ import annotations

import argparse
import json
import zipfile
from pathlib import Path

from alien_garden.flow_lenia import OptimizedNumpyFlowLenia, seeded_patch_state
from alien_garden.functional_heritage import FunctionalHeritageSpec
from alien_garden.heredity import (
    HeritableParameterSpec,
    advance_behavioral_state,
    initialize_parameter_state,
)
from alien_garden.identity_v2 import DominantIdentityTrackingSpec
from alien_garden.lineage import LineageObservationSpec
from alien_garden.natural_functional import NaturalFunctionalRunSpec
from alien_garden.natural_functional_v2 import simulate_natural_functional_case_v2
from alien_garden.reference_case import parse_reference_case


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("raw", "tracked"))
    parser.add_argument("artifact", type=Path)
    parser.add_argument("--steps", type=int, default=256)
    arguments = parser.parse_args()
    if arguments.steps < 1:
        parser.error("steps must be positive")

    inputs = _inputs(arguments.artifact, arguments.steps)
    if arguments.mode == "raw":
        _run_raw(inputs)
    else:
        result = simulate_natural_functional_case_v2(**inputs)
        if result.summary["natural_reproduction_or_heredity_supported"] is not False:
            raise RuntimeError("development benchmark crossed its proof boundary")
    return 0


def _inputs(path: Path, steps: int) -> dict[str, object]:
    with zipfile.ZipFile(path, "r") as archive:
        source_run = NaturalFunctionalRunSpec.from_dict(
            json.loads(archive.read("run_spec.json"))
        )
        return {
            "case_document": archive.read("case.json"),
            "run_specification": NaturalFunctionalRunSpec(
                steps=steps,
                checkpoints=(0, steps),
                initial_packet=source_run.initial_packet,
                mutation_magnitude=source_run.mutation_magnitude,
                mutation_seed=source_run.mutation_seed,
                backend=source_run.backend,
            ),
            "functional_specification": FunctionalHeritageSpec.from_dict(
                json.loads(archive.read("functional_spec.json"))
            ),
            "parameter_specification": HeritableParameterSpec.from_dict(
                json.loads(archive.read("parameter_spec.json"))
            ),
            "identity_specification": DominantIdentityTrackingSpec.from_dict(
                json.loads(archive.read("identity_spec.json"))
            ),
            "lineage_specification": LineageObservationSpec.from_dict(
                json.loads(archive.read("lineage_spec.json"))
            ),
        }


def _run_raw(inputs: dict[str, object]) -> None:
    case = parse_reference_case(inputs["case_document"])
    run_specification = inputs["run_specification"]
    functional_specification = inputs["functional_specification"]
    parameter_specification = inputs["parameter_specification"]
    engine = OptimizedNumpyFlowLenia(case.config, case.rule)
    matter = seeded_patch_state(
        case.config, patch_size=case.patch_size, amplitude=case.initial_amplitude
    )
    parameters = initialize_parameter_state(
        matter, run_specification.initial_packet, parameter_specification
    )
    for _ in range(run_specification.steps):
        matter, parameters = advance_behavioral_state(
            engine,
            matter,
            parameters,
            parameter_specification,
            mobility_parameter_name=functional_specification.behavior_parameter_name,
        )


if __name__ == "__main__":
    raise SystemExit(main())
