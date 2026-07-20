# Alien Garden working guide

Alien Garden is the simulation and discovery project. Its near-term goal is a
scientifically faithful Flow-Lenia engine that can produce visually rich,
replayable worlds. Its research goal is resource-limited ecology and credible
adaptive lineage evidence, not beauty alone.

## Boundaries

- Keep implementation, tests, dependencies, configs, and generated data inside
  `alien_garden/`.
- Do not import private modules from the root `amst` package.
- Keep the public `.alifetraj` exchange contract versioned in `integration/`.
  Evolve it through explicit versions rather than private cross-project imports.
- Keep scientific state separate from visual rendering. A shader or palette
  change must not alter the simulated trajectory.
- Store generated runs under `alien_garden/artifacts/`; do not commit them.
- The root metric project's cross-system qualification freeze pins hashes of
  selected Alien Garden files. Legitimate Alien Garden changes can therefore
  make its freeze-integrity test fail. Do not silently refresh that external
  experiment from an Alien Garden sprint; report the invalidation for a later,
  deliberate qualification round.

## Scientific defaults

- Begin with a simple deterministic NumPy reference backend.
- Verify mass accounting and known Flow-Lenia behavior before optimization.
- Treat Metal, JAX, MLX, or cloud execution as measured backends, not sources of
  truth.
- Record seeds, parameters, state hashes, environment changes, and backend
  details for every evidence-bearing run.
- `source_dirty` currently reflects the whole enclosing Git repository. Unrelated
  root-project files can therefore make it true even when Alien Garden's source
  is committed. Use the recorded source revision and scoped source-tree hash to
  identify the actual simulation code.
- Distinguish visually interesting motion from reproduction, heredity,
  adaptation, or open-ended evolution.

## Current versus planned

The state/configuration contracts, NumPy reference and optimized equations,
trajectory and experiment artifacts, matched-seed cohorts, hard-bounded resource
fields, shared matter cost, complete resource/matter accounting, conservative
checkpoint split observations, paired ecology reports, static replay viewer,
deterministic cinematic renderer, archive-guided discovery loop, expedition
explorer, and artifact-only `.alifetraj` exporter exist now.
The reference case is an equation-faithful local baseline, not verified parity
with an official published creature. The explorer records visually interesting
patterns; it does not establish organisms. A component split is only a candidate
event, and channel resemblance is only a shape/composition measurement. The
v0.5 development foundation has two separate lanes: `heritage.py` is a passive
marker/replay artifact that cannot establish functional heredity, while
`heredity.py` contains behavioral parameter primitives that are not yet wired
into a qualified multigeneration artifact. Do not collapse those proof
boundaries. Persistent identity fixtures exist, but qualified organism identity,
reproduction, heredity, adaptation, evolution, and cross-system adaptation
evidence remain planned.
