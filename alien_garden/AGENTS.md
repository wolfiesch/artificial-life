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
- Multiple side sessions may share this checkout. Inspect overlapping untracked
  inheritance, identity, or heritage files before editing them, and compose or
  preserve concurrent work rather than replacing it silently.
- The root metric project's cross-system qualification freeze pins hashes of
  selected Alien Garden files. Legitimate Alien Garden changes can therefore
  make its freeze-integrity test fail. Do not silently refresh that external
  experiment from an Alien Garden sprint; report the invalidation for a later,
  deliberate qualification round.
- In `zsh` loops, avoid naming a variable `path`: it is tied to the shell's
  executable search path and can make ordinary commands appear missing.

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
v0.5 foundation has separate evidence lanes: `heritage.py` is a passive marker
replay of a real saved run; `functional_heritage.py` and
`controlled_pedigree.py` qualify behavior-changing packet copying across a
hand-built three-generation pedigree; and the frozen unseen natural-functional
v0.1 cohort records an exact negative result. That unseen cohort produced clean
first-generation packet copying but no run passed all nine gates. Do not
describe either the controlled fixture or the failed v0.1 qualification as
garden-produced multigeneration heredity. The later frozen v0.2 lane establishes
mechanically tested localized functional inheritance in four tuning-withheld
split lineages. A separate, disclosed v0.1 common-garden assay now shows a causal
environment-dependent `resource_affinity` performance effect in one visible q08
lineage; it is a tuned development result, not adaptation evidence. Qualified
organismhood, biological reproduction, adaptation, evolution, and cross-system
adaptation evidence remain planned.

The active Giant Modular Life Sprint 2 lane adds a deterministic 256×256,
three-channel multi-patch search world, a separate six-axis complexity index,
an exact-initial-state 512×512 scale trial, and an additive v0.2 staged search
that uses replay-validated differentiation-gain cells and earned 256-step
horizons. These are development instruments. Their thresholds and search policy
were red-teamed and adjusted during development, so they are not frozen
qualification evidence and do not establish emergent modules or organisms. The
first corrected guided-versus-random result improved coordinated eligibility but
lost on channel-role gain and visual articulation; preserve that negative result
and require multi-seed holdouts before another Colossus promotion.

Heredity v0.2 began as a separate development lane. Its dominant-parent replay may be
used to diagnose retained v0.1 checkpoints, but it must not replace their saved
identity graph or failed gates. Its explicit consecutive-step packet copying
changes the simulated mechanism. The new protocol, source freeze, and future
beacon have now run: round `30600818` passed twice with exact artifacts. Label
earlier known cases as development evidence and the retained frozen cohort as
qualified evidence; neither supports organismhood, biological reproduction,
fitness, adaptation, or evolution.
