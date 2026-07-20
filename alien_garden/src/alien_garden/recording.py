"""Evidence-bearing recording workflow for declared reference cases."""

from __future__ import annotations

from pathlib import Path

from .flow_lenia import ReferenceFlowLenia, seeded_patch_state
from .reference_case import load_reference_case
from .trajectory import write_trajectory


def record_reference_trajectory(case_path: str | Path, output_path: str | Path) -> Path:
    """Run declared checkpoints, verify them, and write one trajectory artifact."""

    source = Path(case_path)
    destination = Path(output_path)
    if destination.exists():
        raise FileExistsError(f"refusing to overwrite trajectory: {destination}")
    case = load_reference_case(source)
    engine = ReferenceFlowLenia(case.config, case.rule)
    state = seeded_patch_state(
        case.config,
        patch_size=case.patch_size,
        amplitude=case.initial_amplitude,
    )
    checkpoints = []
    for step in range(case.steps + 1):
        if step in case.checkpoints:
            expected_hash = case.expected_sha256[step]
            if state.state_sha256 != expected_hash:
                raise RuntimeError(
                    f"reference state hash mismatch at step {step}: "
                    f"expected {expected_hash}, got {state.state_sha256}"
                )
            checkpoints.append(state)
        if step < case.steps:
            state = engine.step(state)

    return write_trajectory(
        destination,
        case_document=source.read_bytes(),
        config=case.config,
        states=tuple(checkpoints),
    )
