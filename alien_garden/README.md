# Alien Garden

Alien Garden is an isolated artificial-life simulation and discovery project.
Its destination is a laboratory of fluid, visually captivating artificial
organisms: Flow-Lenia creatures, multispecies ecosystems, automated novelty
search, regeneration experiments, and eventually learned high-resolution
appearance.

It deliberately does not live inside the root `amst` metric-red-team package.
The two projects exchange immutable `.alifetraj` scientific artifacts, but they
do not share private implementation code.

## Start here: the Living Tank

One persistent world that runs forever and is meant to be watched. Its
organisms travel, divide, and persist.

```bash
cd alien_garden
uv run --active python -m alien_garden.tank \
  --size 512 --kernel-radius 13 --steps-per-second 13 \
  --stock configs/tank_stock_v1_large.json
# open http://127.0.0.1:8770/
```

A two-channel Flow-Lenia world steps continuously, publishes quantized frames
over HTTP, and a multi-pass WebGL2 renderer draws it with bloom, motion trails,
and a drifting camera. Events go to an append-only field journal that survives
restarts, with recurring named inhabitants tracked through splits and merges.
Measured live: 16 seeded copies grew past 40 organisms, travelling up to 9.32
cells per 1024 steps. Frames are gzipped, which compresses these smooth fields
17.8x, so a 512x512 world costs about 0.7 Mbit/s per viewer.

Without `--stock` the tank runs an unsearched curated case. That world is
visually rich but static, because Flow-Lenia conserves mass and a fixed rule
relaxes to a static attractor, so seasonal drift is enabled instead.

Read in this order:

| Document | Contents |
|---|---|
| `docs/LIVING_TANK_PIVOT.md` | Why the project pivoted, the architecture, and the hosting plan |
| `docs/MOTION_SPRINT_PLAN.md` | The plan for making creatures move, with measured optimizations |
| `docs/MOTION_SPRINT_RESULT.md` | What that sprint produced, and what is deliberately not claimed |
| `docs/SPRINT2_RESULT.md` | Named inhabitants, the tiling fix, and the larger world |
| `docs/MULTI_ATTRACTOR_SEARCH_RESULT.md` | Whether one rule can hold several different creatures, and why the tank's own rule already does |

The status table below covers the separate research track.

> The problem this solved: nothing in the original archive moved. Maximum
> travel across all 24 retained candidates was 0.3 cells over 512 steps,
> because the search mutated three scalars, never varied a kernel parameter,
> scored `stability` at weight 1.0, and multiplied every other term by it. The
> current best travels 10.08 cells per 1024 steps at 0.975 straightness.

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
| Deterministic resource fields, hard capacity, metabolic cost, and matched-seed cohort runner | Implemented v0.2 |
| Complete per-step resource and matter accounting | Implemented v0.2 |
| Checkpoint component/split observer and paired ecology analyzer | Implemented v0.1; observations are not organism claims |
| Passive matter-bound marker replay artifact | Implemented v0.1; proves transport/copy plumbing, not functional heredity |
| Localized behavioral parameter fields | Development primitives implemented; mobility changes flow and bounded mutation is local |
| Persistent checkpoint identity | Development fixtures handle motion, periodic wraparound, splits, merges, and unmatched lookalikes |
| Controlled three-generation functional inheritance artifact | Implemented v0.1; nine gates pass in a constructed pedigree, not a natural reproduction claim |
| Functional inheritance red-team report | Implemented v0.1; 11/11 visible attacks produce their expected response |
| Functional lineage explorer | Implemented v0.1; real identities, packets, mutations, checkpoints, and gates |
| Frozen unseen natural functional qualification | v0.1 completed and failed honestly; 0/16 passed all nine gates, exact repeat retained |
| Step-resolved heredity development lane | v0.2 qualified: four unseen cases reach three clean split levels and pass every frozen run gate |
| Step-resolved heredity lineage explorer | v0.2 qualified: replay-bound unseen q08 family tree binds the passing summary and exact repeat |
| Step-resolved heredity stress cohort | v0.2 development: 16/16 known cases complete twice with exact artifact hashes; q07, q11, and q13 reach clean depth three |
| Frozen unseen step-resolved qualification | **Passed:** drand round `30600818`, 16/16 complete, 4/16 pass all run gates, 11/11 controls, 5/5 corruptions, exact repeat |
| Held-out adaptation development assay | v0.1 development: 9/9 gates pass for one disclosed q08 affinity case; not frozen unseen evidence and no adaptation claim |
| Manual evidence promotion ladder | Implemented |
| Local scientific replay viewer | Implemented |
| NumPy scaling benchmark | Measured at 128, 256, and 512 square grids |
| Resumable archive-guided and random discovery expeditions | Implemented v0.2 |
| Deterministic branch and remix requests with parent provenance | Implemented v0.1 |
| Searchable static archive and interactive cinematic microscope | Implemented v0.2 |
| Living Microscope presentation renderer | Sprint 1 complete v0.2: WebGL tissue, saved-frame motion traces, Scientific and Raw modes, graceful recovery, and hash-bound presentation bundles |
| Giant Modular Life | Sprint 2 staged-search v0.2: fixed-initial-state 27-value channel-role genotype, replay-validated gain-aware archive, earned 256-step horizons, an honest negative guided-versus-random result, and one earlier exact-initial-state 512×512 Colossus trial |
| Deterministic offline PNG tour renderer and real-time browser recording | Implemented v0.2 with the Living visual recipe and adjacent-checkpoint source binding |
| Equal-budget guided-versus-random benchmark report | Implemented; descriptive quality evidence only |
| Neutral `.alifetraj` exporter and metric-project adapter | Implemented v0.1 |
| Automated creature discovery | Implemented v0.1; discoveries remain pattern candidates |
| Mechanically tested localized functional inheritance | Established under frozen v0.2 rules; not a claim of organismhood or biological reproduction |
| Organismhood, biological reproduction, fitness, adaptation, and evolution | Not established |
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
uv run alien-garden observe-lineage 'path/to/run.agrun' \
  --spec configs/lineage_observation_v0.1.json \
  --output 'path/to/run.aglineage.json'
uv run alien-garden trace-heritage 'path/to/run.agrun' \
  --trait-spec configs/passive_trait_packet_v0.1.json \
  --output 'path/to/run.agheritage'
uv run alien-garden inspect-heritage 'path/to/run.agheritage' \
  --source 'path/to/run.agrun'
uv run alien-garden build-functional-fixture \
  --output 'path/to/pedigree.agfunctional'
uv run alien-garden inspect-functional-heritage \
  'path/to/pedigree.agfunctional'
uv run alien-garden redteam-functional-heritage \
  --output 'path/to/redteam.json'
uv run alien-garden inspect-functional-redteam \
  'path/to/redteam.json'
uv run alien-garden build-lineage-explorer 'path/to/pedigree.agfunctional' \
  --output 'path/to/lineage-site'
uv run alien-garden analyze-ecology 'path/to/cohort/summary.json' \
  --lineage-spec configs/lineage_observation_v0.1.json \
  --output 'path/to/new-analysis-directory'
uv run alien-garden inspect-run 'path/to/run.agrun'
uv run alien-garden export-exchange 'path/to/run.agrun' \
  --output 'path/to/run.alifetraj'
uv run alien-garden promote-run 'path/to/run.agrun' \
  --output 'path/to/promoted.agrun' --target visual_candidate \
  --evidence-ref 'inspection:reference'
```

### Discovery expedition

Run a bounded search, checkpoint after every completed candidate, and publish
the retained archive as a static explorer:

```bash
uv run alien-garden explore \
  --config configs/default_expedition.json \
  --workspace artifacts/default-expedition \
  --max-candidates 24 \
  --site output/default-expedition
cd output
python3 -m http.server 8765 --bind 127.0.0.1
```

Open `http://127.0.0.1:8765/default-expedition/`. Repeating the `explore`
command with the same workspace resumes from its immutable checkpoint. Omit
`--max-candidates` to run through the specification's complete budget. The
explorer offers full-text search, score and cluster filters, bookmarks, channel
ramps, resource overlays, diagnostics, pan and zoom, tour composition, PNG
stills, and exact branch/remix request downloads.

To republish an existing workspace without rerunning it:

```bash
uv run alien-garden build-explorer artifacts/default-expedition \
  --output output/default-expedition
```

Explorer and capture destinations are no-clobber. Choose a new destination
rather than silently replacing a scientific or visual artifact.

### Human steering and cinematic capture

Download a branch or remix request from the microscope, then start its child
expedition while preserving parent identity:

```bash
uv run alien-garden steer-expedition branch-request.json \
  --source-archive artifacts/default-expedition/archive.json \
  --workspace artifacts/default-expedition-branch
```

Browser recording produces a convenient real-time WebM when the browser
supports `MediaRecorder`. Evidence-bearing capture uses the exported tour JSON
and deterministic offline PNG rendering:

```bash
uv run alien-garden capture-tour 'path/to/run.agrun' \
  --tour alien-garden-tour.json \
  --output output/cinematic-tour
```

### Honest search comparison

The paired benchmark gives archive-guided and independently seeded random
search the same candidate budget:

```bash
uv run alien-garden benchmark-explorer \
  --config configs/default_expedition.json \
  --reference-case configs/reference_world.json \
  --output artifacts/explorer-benchmark \
  --max-candidates 24
```

The Giant Modular Life staged lane uses the raw-state six-axis descriptor
during search and freezes promotions before longer outcomes are visible:

```bash
uv run alien-garden benchmark-complexity-expedition \
  --config configs/giant_modular_complexity_expedition_v0.2.json \
  --reference-case configs/giant_modular_world_v0.1.json \
  --output artifacts/giant-modular-complexity-benchmark
```

All rule genotypes receive the same initial matter field. The 64-step guided
and random lanes have equal candidate budgets; earned 256-step promotion counts
may differ and are reported rather than backfilled. See
`docs/giant_modular_staged_search_development_result_v0.2.md` for the first
development result and its strict claim boundary.

“Archive-guided” is intentionally narrower than pure behavioral novelty search.
Parents are selected from measured pattern descriptors, while unevaluated
mutation proposals are spread out using normalized parameter distance. The
archive descriptor stores named, bounded measurements for persistence, occupied
area, compactness, temporal activity, movement, density contrast, and channel
balance.

`benchmark.json` records an exact execution-source tree hash, source and run
provenance, environment, build mode, iteration count, timeout policy, archive
hashes, raw search timing, archive-quality summaries, and validated artifact
counts. It persists one scientific rerun comparison, one optimized-versus-
reference candidate audit, and one representative 640x360 PNG, then records
their hashes alongside repeated offline-render
timing, retained-artifact bytes, the process RSS high-water mark, and capture
bounds.
The strategies execute sequentially with uncontrolled cache state, so timing is
descriptive and supports neither a strategy performance claim nor a
cross-machine renderer claim. Browser interaction latency is outside this
benchmark. Search-quality results remain evidence from the declared budget,
not proof of open-ended discovery.

The runtime depends only on NumPy. Scientific reference runs use
`numpy_reference`; discovery expeditions use the parity-tested
`numpy_optimized` backend while preserving the same run-artifact contract.
GPU frameworks remain outside the source-of-truth path.

The frame export writes ignored files under `output/reference-creature-v0.1/`.
Red shows channel 0 and cyan shows channel 1 using a declared linear scale. This
is deliberately a plain scientific view; expedition artifacts use the separate
cinematic explorer and offline capture pipeline.

The replay viewer accepts validated `.agtraj` and `.agrun` artifacts. It writes
ignored files under `output/replay-viewer/`. Serve the `output/` directory
locally, then open `/replay-viewer/`:

```bash
cd output
python3 -m http.server 8765 --bind 127.0.0.1
```

Recording and viewer generation refuse to overwrite existing evidence. Move or
rename an old output intentionally before generating a replacement.

The resource cohorts run four declared conditions over identical seeds: uncoupled
control, inert resource, static consumable resource, and dynamic consumable
resource. They use the same scheduled resource-input field and total budget.
`.agrun` stores immutable resource checkpoints, every resource-equation total,
every matter transport/growth/cost total, the preregistered
pattern-persistence/collapse metric declaration, and its results. Resource
fields cannot exceed their declared capacity. Bounded consumption-fed matter
growth and a shared matter cost begin only at the declared coupling step;
`ReferenceFlowLenia` remains unchanged. Before coupling, matched matter hashes
must be identical.

The frozen two-seed v0.2 pilot produced the same ordering for both seeds. The
dynamic resource condition ended 0.04710 higher in final-to-initial matter ratio
than the uncoupled control; the static resource condition ended 0.00417 higher.
The inert resource and uncoupled control were identical. This is descriptive
evidence that the declared resource coupling changes matter retention. Two seeds
are not enough for a broad claim, and the observer found no split candidate in
the dynamic condition.

These artifacts support pattern persistence/collapse measurements only. They do
not establish organisms, survival, reproduction, heredity, adaptation,
evolution, or ecological fitness.

The v0.5 foundation keeps passive and behavioral information separate. The
passive `.agheritage` replay tests whether a marker follows matter in a real
saved run. The controlled `.agfunctional` fixture tests a stronger mechanism:
the inherited `mobility` packet changes actual Flow-Lenia movement, copies
directly to six split children, receives bounded local mutations, and persists
through three constructed generations. Nine frozen gates pass, including
rejections for lookalikes, excessive mutation, shallow ancestry, ineffective
behavior, and later merges.

That result supports controlled functional inheritance machinery only. The
pedigree shapes were built deliberately rather than produced by the garden, so
natural reproduction, organism identity, heredity in a discovered creature,
adaptation, and evolution remain unestablished. The later frozen unseen cohort
also failed: no run passed all nine gates, although three passed eight and
failed only the three-generation requirement. The exact negative result is in
`docs/natural_functional_qualification_result_v0.1.md`; the live requirement
ledger remains in `docs/HEREDITY_UNDER_FIRE_PLAN.md`.

The separate v0.2 development lane does not rewrite that result. Its
identity-only replay reduces weak cross-match tangles while retaining close
ambiguity, and its step-resolved runner explicitly copies packets only after an
accepted consecutive-step split. The known q11 case now reaches three clean
split levels, its compact archive independently replays, and five corruption
attacks pass. This is changed development machinery, not unseen evidence that
the frozen cohort inherited naturally. Exact findings and the next checkpoint
are in `docs/heredity_v2_development_result_v0.1.md`.

That disclosed v0.2 mechanism was later frozen at commit `1c4067e` before a new
future beacon. All sixteen newly derived cases completed, and q08, q13, q14,
and q15 each reached three clean split levels while passing exact copy,
bounded-mutation, persistence, no-merge, and no-ambiguity gates. The entire
cohort repeated with the same scientific payload and all sixteen artifact
hashes; eleven false-claim controls and five unseen-artifact corruptions also
passed. This establishes mechanically tested localized functional inheritance
under the frozen v0.2 rules, not organismhood, biological reproduction,
fitness, adaptation, or evolution. The exact result is in
`docs/natural_functional_qualification_result_v0.2.md`.

The separate adaptation-development lane now replays a later q08 split into two
matched common gardens. A copied and then mutated `resource_affinity` value is
neutral in the home garden and causally changes resource uptake in the
affinity-active garden. The final disclosed case passes all nine development
gates with a `0.001615` high-minus-low final-mass-ratio interaction. Earlier
mobility and weaker affinity settings failed and remain part of the tuning
history. Because q08 was visible while the assay was designed, this is a working
causal instrument, not unseen adaptation evidence. Exact hashes and boundaries
are in `docs/adaptation_development_result_v0.1.md`.

The first real passive-marker replay used the earlier guided candidate
`8e0da168415a`. Its step-64 parent had two identity-qualified children at step
128. Both carried the exact pre-mutation marker value `0.5`; deterministic
bounded variation changed them to `0.527524` and `0.455719`. Later identity
transitions became ambiguous, so this does not establish independently
persistent offspring or functional heredity. The exact result and artifact
hashes are in `docs/passive_heritage_sprint_v0.1.md`.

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
and `docs/reference_benchmarks.md` for current NumPy performance. The bounded
ecology and lineage sprint is recorded in `docs/ecology_lineage_sprint_v0.2.md`.

## Project shape

```text
alien_garden/
  src/alien_garden/      engines, artifacts, discovery, rendering, and explorer
  tests/                 project-local verification
  configs/               declared experiment configurations
  docs/                  architecture and scientific proof boundaries
  integration/           versioned public cross-project artifact contract
  artifacts/             ignored generated scientific runs
  output/                ignored visual previews
```

See `docs/architecture.md` for the planned system,
`docs/living_evolution_epic.html` for the eight-sprint research and visual epic,
`docs/living_microscope_sprint_v0.1.md` for the first Living Microscope renderer checkpoint,
`docs/living_microscope_sprint_v0.2.md` for the completed first visual sprint,
`docs/giant_modular_life_development_result_v0.1.md` for the first capacity and
Colossus checkpoint, `docs/giant_modular_staged_search_development_result_v0.2.md`
for the search-time complexity and earned-horizon result,
`docs/first_garden_expedition_v0.2.md` for the first full expedition result,
`docs/ecology_lineage_sprint_v0.2.md` for the first bounded ecology result,
`docs/passive_heritage_sprint_v0.1.md` for the first matter-bound marker replay,
`docs/functional_heritage_sprint_v0.1.md` for the controlled three-generation
functional qualification, `docs/functional_heritage_redteam_result_v0.1.md`
for the machine-readable attack result,
`docs/lineage_explorer_sprint_v0.1.md` for the real-artifact family-tree viewer,
`docs/natural_functional_qualification_result_v0.1.md` for the frozen unseen
v0.1 negative result,
`docs/heredity_v2_development_result_v0.1.md` for the separate v0.2 development
and failure-analysis lane, `docs/natural_functional_qualification_result_v0.2.md`
for the passing frozen v0.2 result, and
`docs/heredity_completion_audit_v0.2.md` for the final objective audit, and
`docs/adaptation_development_result_v0.1.md` for the disclosed common-garden
affinity result. The
repository-level split is documented in `../docs/PROJECT_BOUNDARIES.md`.
