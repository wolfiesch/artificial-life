# Alien Garden working guide

Alien Garden is the simulation and discovery project. Its near-term goal is a
scientifically faithful Flow-Lenia engine that can produce visually rich,
replayable worlds. Its research goal is resource-limited ecology and credible
adaptive lineage evidence, not beauty alone.

## Boundaries

- Keep implementation, tests, dependencies, configs, and generated data inside
  `alien_garden/`.
- Do not import private modules from the root `amst` package.
- Put any future ALife Lab exchange format in `integration/` and version it.
- Keep scientific state separate from visual rendering. A shader or palette
  change must not alter the simulated trajectory.
- Store generated runs under `alien_garden/artifacts/`; do not commit them.

## Scientific defaults

- Begin with a simple deterministic NumPy reference backend.
- Verify mass accounting and known Flow-Lenia behavior before optimization.
- Treat Metal, JAX, MLX, or cloud execution as measured backends, not sources of
  truth.
- Record seeds, parameters, state hashes, environment changes, and backend
  details for every evidence-bearing run.
- Distinguish visually interesting motion from reproduction, heredity,
  adaptation, or open-ended evolution.

## Current versus planned

The state/configuration contracts, NumPy reference equation, one Alien Garden
reference pattern, trajectory and experiment artifacts, matched-seed cohorts,
resource accounting, a static scientific replay viewer, and a parity-tested
optimized NumPy backend exist now. The reference case is an equation-faithful
local baseline, not verified parity with an official published creature. A
cinematic renderer, discovery loop, resource feedback into the simulation,
lineage inference, and integration adapter remain planned. Do not describe
those as implemented until tests and saved evidence demonstrate them.
