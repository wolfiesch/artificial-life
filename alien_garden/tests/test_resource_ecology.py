from __future__ import annotations

import json
import zipfile
from pathlib import Path

import numpy as np
import pytest

from alien_garden import read_run_artifact, run_matched_cohort
from alien_garden.batch import load_cohort_config
from alien_garden.contracts import WorldState
from alien_garden.ecology import (
    ECOLOGY_SPEC_SCHEMA_V1,
    EcologySpec,
    ResourceCondition,
    ResourceDynamics,
    ResourceFieldState,
    ResourceInput,
)


PROJECT = Path(__file__).parents[1]
COHORT_PATH = PROJECT / "configs/smoke_resource_cohort.json"


def test_resource_field_is_immutable_and_validated() -> None:
    source = np.ones((2, 3), dtype=np.float32)
    state = ResourceFieldState(step=4, field=source)
    source[0, 0] = 9.0

    assert state.field[0, 0] == 1.0
    with pytest.raises(ValueError, match="read-only"):
        state.field[0, 0] = 2.0
    with pytest.raises(ValueError, match="finite and non-negative"):
        ResourceFieldState(step=0, field=np.array([[np.nan]], dtype=np.float32))


def test_capacity_is_a_hard_bound_and_overflow_reconciles_as_loss() -> None:
    specification = EcologySpec(
        condition=ResourceCondition.INERT,
        resource="nutrient",
        input_schedule=(ResourceInput(step=1, amount_per_cell=0.1),),
        consumable=False,
        regeneration_rate=0.0,
        loss_rate=0.0,
        consumption_rate=0.0,
        capacity=0.05,
        coupling_activation_step=None,
        matter_growth_rate=0.0,
        matter_growth_cap=0.0,
    )
    dynamics = ResourceDynamics(specification, (2, 2))
    previous = dynamics.initial_state()
    matter = WorldState(step=0, fields=np.ones((1, 2, 2), dtype=np.float32))

    current, equation, _ = dynamics.advance(previous, matter)

    assert float(current.field.max()) == pytest.approx(0.05)
    assert equation.input_total == pytest.approx(0.4)
    assert equation.loss_total == pytest.approx(0.2)
    assert equation.next_total == pytest.approx(0.2)


def test_resource_demand_scale_changes_consumption_without_breaking_accounting() -> (
    None
):
    specification = EcologySpec(
        condition=ResourceCondition.STATIC_CONSUMABLE,
        resource="nutrient",
        input_schedule=(),
        consumable=True,
        regeneration_rate=0.0,
        loss_rate=0.0,
        consumption_rate=0.1,
        capacity=1.0,
        coupling_activation_step=None,
        matter_growth_rate=0.0,
        matter_growth_cap=0.0,
    )
    dynamics = ResourceDynamics(specification, (2, 2))
    resource = ResourceFieldState(step=0, field=np.full((2, 2), 1.0, dtype=np.float32))
    matter = WorldState(step=0, fields=np.ones((1, 2, 2), dtype=np.float32))

    low_state, low_equation, low_consumption = dynamics.advance(
        resource, matter, demand_scale=np.full((2, 2), 0.5, dtype=np.float32)
    )
    high_state, high_equation, high_consumption = dynamics.advance(
        resource, matter, demand_scale=np.full((2, 2), 1.5, dtype=np.float32)
    )

    assert float(high_consumption.sum()) == pytest.approx(
        3.0 * float(low_consumption.sum())
    )
    assert high_state.total < low_state.total
    assert low_equation.residual == pytest.approx(0.0, abs=low_equation.tolerance)
    assert high_equation.residual == pytest.approx(0.0, abs=high_equation.tolerance)
    with pytest.raises(ValueError, match="match the world shape"):
        dynamics.advance(resource, matter, demand_scale=np.ones((1, 2)))
    with pytest.raises(ValueError, match="finite and non-negative"):
        dynamics.advance(resource, matter, demand_scale=np.full((2, 2), -1.0))


def test_legacy_ecology_document_retains_its_run_identity_shape() -> None:
    legacy = {
        "schema_version": ECOLOGY_SPEC_SCHEMA_V1,
        "condition": "uncoupled_control",
        "resource": "nutrient",
        "input_schedule": [],
        "consumable": False,
        "regeneration_rate": 0.0,
        "loss_rate": 0.0,
        "consumption_rate": 0.0,
        "capacity": 0.0,
        "coupling_activation_step": None,
        "matter_growth_rate": 0.0,
        "matter_growth_cap": 0.0,
    }

    assert EcologySpec.from_dict(legacy).to_dict() == legacy


def test_declared_ecology_cohort_reconciles_and_replays_without_runner(
    tmp_path, monkeypatch
) -> None:
    loaded = load_cohort_config(COHORT_PATH)
    conditions = {
        condition.ecology.condition.value: condition
        for condition in loaded.spec.conditions
    }

    assert set(conditions) == {
        "uncoupled_control",
        "inert_resource",
        "static_consumable_resource",
        "dynamic_consumable_resource",
    }
    schedules = {
        tuple(
            (item.step, item.amount_per_cell)
            for item in condition.ecology.input_schedule
        )
        for condition in loaded.spec.conditions
    }
    budgets = {
        sum(item.amount_per_cell for item in condition.ecology.input_schedule)
        for condition in loaded.spec.conditions
    }
    assert len(schedules) == len(budgets) == 1

    result = run_matched_cohort(COHORT_PATH, tmp_path / "cohort", project_root=PROJECT)
    assert result.created == 8
    runs = [read_run_artifact(path) for path in result.run_paths]
    for run in runs:
        assert run.metrics.declaration_sha256 == loaded.metric_declaration.sha256
        assert run.metrics.to_dict()["pattern_collapse"] in (True, False)
        assert run.metrics.to_dict()["pattern_persistence"] in (True, False)
        assert len(run.equations) == run.spec.steps
        for equation in run.equations:
            assert equation.matter_accounting_available is True
            assert equation.matter_transport_residual == pytest.approx(0.0, abs=1e-3)
            assert equation.matter_residual == pytest.approx(0.0, abs=1e-3)
            assert equation.next_total == pytest.approx(
                equation.previous_total
                + equation.input_total
                + equation.regeneration_total
                - equation.consumption_total
                - equation.loss_total,
                abs=equation.tolerance,
            )
        account = run.accounting.accounts[run.spec.ecology.resource]
        assert account.final == pytest.approx(run.resource_states[-1].total, abs=1e-3)
        assert all(
            float(resource.field.max(initial=0.0)) <= run.spec.ecology.capacity + 1e-7
            for resource in run.resource_states
        )

        active = [
            equation
            for equation in run.equations
            if equation.step >= (run.spec.ecology.coupling_activation_step or 10**9)
        ]
        assert all(
            (equation.matter_metabolic_cost_total or 0.0) > 0 for equation in active
        )
        if run.spec.ecology.consumable:
            assert any((equation.matter_growth_total or 0.0) > 0 for equation in active)
        else:
            assert all(
                (equation.matter_growth_total or 0.0) == 0 for equation in active
            )

    activation = loaded.spec.coupling_activation_step
    assert activation is not None

    for seed in loaded.spec.seeds:
        paired = [run for run in runs if run.spec.seed == seed]
        for checkpoint_index, step in enumerate(loaded.spec.checkpoints):
            if step < activation:
                assert (
                    len({run.states[checkpoint_index].state_sha256 for run in paired})
                    == 1
                )

    artifact_path = result.run_paths[0]
    import alien_garden.experiment_runner as runner

    monkeypatch.setattr(
        runner,
        "execute_experiment",
        lambda *args, **kwargs: (_ for _ in ()).throw(
            AssertionError("runner must not be invoked")
        ),
    )
    replayed = read_run_artifact(artifact_path)
    assert replayed.metrics.to_dict() == runs[0].metrics.to_dict()
    assert (
        replayed.resource_states[-1].state_sha256
        == runs[0].resource_states[-1].state_sha256
    )

    tampered = tmp_path / "tampered.agrun"
    with (
        zipfile.ZipFile(artifact_path, "r") as source,
        zipfile.ZipFile(tampered, "w") as destination,
    ):
        for name in source.namelist():
            payload = source.read(name)
            if name == "metrics.json":
                values = json.loads(payload)
                values["final_mass"] = 0.0
                payload = json.dumps(values).encode("utf-8")
            destination.writestr(name, payload)
    with pytest.raises(ValueError, match="metrics.json hash"):
        read_run_artifact(tampered)
