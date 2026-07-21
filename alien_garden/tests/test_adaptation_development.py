from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from alien_garden.adaptation_development import (
    ADAPTATION_DEVELOPMENT_SCHEMA,
    AdaptationDevelopmentSpec,
    SpatialResourceEnvironment,
    _periodic_centroid,
    _resource_demand_scale,
    _resource_disk,
    load_adaptation_development_spec,
    write_adaptation_development_result,
)
from alien_garden.contracts import WorldState
from alien_garden.heredity import (
    HeritableParameterSpec,
    ParameterBound,
    initialize_parameter_state,
)


def _environment(name: str, offset_x: float) -> SpatialResourceEnvironment:
    return SpatialResourceEnvironment(
        name=name,
        offset_y=0.0,
        offset_x=offset_x,
        radius=2.0,
        capacity=0.05,
        consumption_rate=0.02,
        matter_growth_rate=0.25,
        matter_growth_cap=0.005,
        metabolic_cost_rate=0.002,
        affinity_effect_strength=1.0 if offset_x else 0.0,
    )


def test_adaptation_spec_round_trips_and_requires_two_named_environments(
    tmp_path: Path,
) -> None:
    specification = AdaptationDevelopmentSpec(
        source_split_index=2,
        clone_child_index=1,
        performance_parameter_name="resource_affinity",
        horizon=12,
        home_environment="home_patch",
        shifted_environment="shifted_patch",
        minimum_shifted_advantage=0.001,
        minimum_interaction_advantage=0.002,
        environments=(
            _environment("home_patch", 0.0),
            SpatialResourceEnvironment(
                **{
                    **_environment("shifted_patch", 0.0).to_dict(),
                    "affinity_effect_strength": 1.0,
                }
            ),
        ),
    )
    path = tmp_path / "spec.json"
    path.write_bytes(specification.document)
    loaded = load_adaptation_development_spec(path)
    assert loaded == specification
    assert loaded.to_dict()["schema_version"] == ADAPTATION_DEVELOPMENT_SCHEMA

    values = loaded.to_dict()
    values["shifted_environment"] = "missing"
    with pytest.raises(ValueError, match="must name both"):
        AdaptationDevelopmentSpec.from_dict(values)

    mismatched = loaded.to_dict()
    mismatched["environments"][1]["offset_x"] = 1.0
    with pytest.raises(ValueError, match="differ only in affinity expression"):
        AdaptationDevelopmentSpec.from_dict(mismatched)

    wrong_parameter = loaded.to_dict()
    wrong_parameter["performance_parameter_name"] = "mobility"
    with pytest.raises(ValueError, match="tests resource_affinity"):
        AdaptationDevelopmentSpec.from_dict(wrong_parameter)


def test_periodic_resource_disk_preserves_budget_across_wraparound() -> None:
    fields = np.zeros((1, 16, 16), dtype=np.float32)
    fields[0, 7:10, 14:16] = 1.0
    fields[0, 7:10, 0:2] = 1.0
    matter = WorldState(step=0, fields=fields)
    center_y, center_x = _periodic_centroid(fields[0])
    assert center_y == pytest.approx(8.0)
    assert center_x == pytest.approx(15.5)

    home = _resource_disk(matter, _environment("home_patch", 0.0))
    shifted = _resource_disk(matter, _environment("shifted_patch", 4.0))
    assert home.shape == shifted.shape == (16, 16)
    assert float(home.sum()) == pytest.approx(float(shifted.sum()))
    assert not np.array_equal(home, shifted)


def test_adaptation_result_writer_is_no_clobber(tmp_path: Path) -> None:
    result = {
        "schema_version": "alien-garden-adaptation-development-result-v0.1",
        "development_only": True,
        "adaptation_supported": False,
    }
    path = tmp_path / "result.json"
    write_adaptation_development_result(path, result)
    assert json.loads(path.read_text()) == result
    with pytest.raises(FileExistsError):
        write_adaptation_development_result(path, result)


def test_resource_affinity_is_neutral_or_scales_local_demand() -> None:
    matter = WorldState(step=0, fields=np.ones((1, 2, 2), dtype=np.float32))
    specification = HeritableParameterSpec(
        parameters=(
            ParameterBound(name="mobility", minimum=0.0, maximum=1.0),
            ParameterBound(name="resource_affinity", minimum=-1.0, maximum=1.0),
        ),
        maximum_mutation_delta=(0.1, 0.25),
    )
    parameters = initialize_parameter_state(matter, (0.5, 0.4), specification)

    neutral = _resource_demand_scale(
        matter,
        parameters,
        specification,
        affinity_parameter_name="resource_affinity",
        effect_strength=0.0,
    )
    expressed = _resource_demand_scale(
        matter,
        parameters,
        specification,
        affinity_parameter_name="resource_affinity",
        effect_strength=1.0,
    )

    assert np.array_equal(neutral, np.ones((2, 2), dtype=np.float32))
    assert expressed == pytest.approx(np.full((2, 2), 1.4))
