# Alien Garden

Alien Garden is an isolated artificial-life simulation and discovery project.
Its destination is a laboratory of fluid, visually captivating artificial
organisms: Flow-Lenia creatures, multispecies ecosystems, automated novelty
search, regeneration experiments, and eventually learned high-resolution
appearance.

It deliberately does not live inside the root `amst` metric-red-team package.
The two projects exchange immutable `.alifetraj` scientific artifacts, but they
do not share private implementation code.

## Status

| Area | Status |
|---|---|
| Independent Python package and lockfile | Implemented |
| Immutable world-state contract | Implemented |
| Validated world configuration | Implemented |
| Flow-Lenia reference equation | Implemented in deterministic NumPy |
| Alien Garden reference case | Implemented; frozen through step 512 |
| Published-creature parity | Not yet established |
| Raw two-channel frame export | Implemented |
| Versioned `.agtraj` recording and validation | Implemented |
| Versioned `.agrun` experiment artifacts | Implemented |
| Deterministic experiment specs and named RNG streams | Implemented |
| Deterministic resource fields, equation accounting, and matched-seed cohort runner | Implemented |
| Manual evidence promotion ladder | Implemented |
| Local scientific replay viewer | Implemented |
| NumPy scaling benchmark | Measured at 128, 256, and 512 square grids |
| Neutral `.alifetraj` exporter and metric-project adapter | Implemented v0.1 |
| Automated creature discovery | Planned after the experiment spine |
| Resource ecology claims, lineage, inheritance, adaptation, and evolution | Not implemented |
| Neural appearance decoder | Stretch phase |

## Local setup

From this directory:

```bash
uv sync
uv run pytest
uv run alien-garden info
uv run python scripts/export_reference_frames.py
uv run alien-garden record
uv run alien-garden inspect artifacts/two_channel_teardrop_v0.1.agtraj
uv run alien-garden build-viewer artifacts/two_channel_teardrop_v0.1.agtraj
uv run alien-garden run-cohort configs/smoke_resource_cohort.json \
  --output artifacts/experiment-spine-smoke
uv run alien-garden inspect-run 'path/to/run.agrun'
uv run alien-garden export-exchange 'path/to/run.agrun' \
  --output 'path/to/run.alifetraj'
uv run alien-garden promote-run 'path/to/run.agrun' \
  --output 'path/to/promoted.agrun' --target visual_candidate \
  --evidence-ref 'inspection:reference'
```

The initial scaffold depends only on NumPy at runtime. GPU frameworks are not
included yet; backend choices will follow measurements from the reference
implementation.

The frame export writes ignored files under `output/reference-creature-v0.1/`.
Red shows channel 0 and cyan shows channel 1 using a declared linear scale. This
is deliberately a plain scientific view, not the future cinematic renderer.

The replay viewer accepts validated `.agtraj` and `.agrun` artifacts. It writes
ignored files under `output/replay-viewer/`. Serve the `output/` directory
locally, then open `/replay-viewer/`:

```bash
cd output
python3 -m http.server 8765 --bind 127.0.0.1
```

Recording and viewer generation refuse to overwrite existing evidence. Move or
rename an old output intentionally before generating a replacement.

The smoke cohort runs four declared conditions over identical seeds: uncoupled
control, inert resource, static consumable resource, and dynamic consumable
resource. They use the same scheduled resource-input field and total budget.
`.agrun` stores immutable resource checkpoints, every resource-equation total,
the preregistered pattern-persistence/collapse metric declaration, and its
results. Bounded consumption-fed matter growth begins only at the declared
coupling step; `ReferenceFlowLenia` remains unchanged. Before coupling, matched
matter hashes must be identical.

These artifacts support pattern persistence/collapse measurements only. They do
not establish organisms, survival, reproduction, heredity, adaptation,
evolution, or ecological fitness.

## Current proof boundary

The fixed `two_channel_teardrop_v0.1` case starts from seeded random matter and
settles into a persistent localized loop. Its mass and hashes are checked at
steps 0, 64, 128, 256, and 512. That supports deterministic replay and stable
self-organization. It does not show reproduction, heredity, adaptation, or
organism identity.

The engine follows equations 1-7 in the published Flow-Lenia paper. It does not
copy the authors' source repository, which currently lacks a license. Because
the paper does not freeze every low-level numerical convention, official
creature parity remains a separate future milestone. See
`docs/reference_engine.md` for the exact boundary.

See `docs/trajectory_artifacts.md` for the trajectory and experiment-run formats
and `docs/reference_benchmarks.md` for current NumPy performance.

## Project shape

```text
alien_garden/
  src/alien_garden/      simulation contracts and future engines
  tests/                 project-local verification
  configs/               declared experiment configurations
  docs/                  architecture and scientific proof boundaries
  integration/           versioned public cross-project artifact contract
  artifacts/             ignored generated scientific runs
  output/                ignored visual previews
```

See `docs/architecture.md` for the planned system and
`../docs/PROJECT_BOUNDARIES.md` for the repository-level split.
