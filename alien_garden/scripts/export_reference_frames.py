"""Run the fixed reference case and export scientifically plain channel frames."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from alien_garden import ReferenceFlowLenia, load_reference_case, seeded_patch_state
from alien_garden.raw_preview import two_channel_rgb, write_rgb_png


def main() -> int:
    project_root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--case",
        type=Path,
        default=project_root / "configs" / "reference_world.json",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=project_root / "output" / "reference-creature-v0.1",
    )
    parser.add_argument("--maximum-density", type=float, default=1.0)
    parser.add_argument("--pixel-scale", type=int, default=4)
    args = parser.parse_args()

    case = load_reference_case(args.case)
    engine = ReferenceFlowLenia(case.config, case.rule)
    state = seeded_patch_state(
        case.config,
        patch_size=case.patch_size,
        amplitude=case.initial_amplitude,
    )
    args.output.mkdir(parents=True, exist_ok=True)
    records = []
    for step in range(case.steps + 1):
        if step in case.checkpoints:
            image = two_channel_rgb(
                state.fields,
                maximum_density=args.maximum_density,
                pixel_scale=args.pixel_scale,
            )
            filename = f"step-{step:04d}.png"
            write_rgb_png(args.output / filename, image)
            records.append(
                {
                    "step": step,
                    "file": filename,
                    "state_sha256": state.state_sha256,
                    "expected_sha256": case.expected_sha256[step],
                    "hash_matches": state.state_sha256 == case.expected_sha256[step],
                    "channel_mass": state.channel_mass,
                }
            )
        if step < case.steps:
            state = engine.step(state)

    manifest = {
        "case_id": case.identifier,
        "scientific_note": (
            "Raw linear view only: channel 0 is red, channel 1 is cyan. "
            "Color does not feed back into simulation state."
        ),
        "maximum_density": args.maximum_density,
        "pixel_scale": args.pixel_scale,
        "all_hashes_match": all(record["hash_matches"] for record in records),
        "frames": records,
    }
    (args.output / "manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(manifest, indent=2))
    return 0 if manifest["all_hashes_match"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
