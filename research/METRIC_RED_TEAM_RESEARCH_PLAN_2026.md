# ALife Metric Red Team: implementation-ready research plan

**Working project name:** ALife Metric Stress Test (AMST)  
**Plan date:** July 19, 2026  
**Recommended first release:** v0.1, a four-week local qualification study  
**Primary machine:** Wolfgang's M4 Pro MacBook, with 24 GB unified memory  

## 1. Executive decision

Build a **causal stress test**, not an open-endedness leaderboard.

The project should ask a narrow question:

> When an artificial-life metric produces a high score, what properties does that score actually support—and which irrelevant changes or non-evolving systems can fool it?

The benchmark will not label a whole simulation “open-ended” or “not open-ended.” Instead, it will create a capability profile for each metric. A visual metric may prove useful for visual surprise while failing as evidence of heredity or adaptation. That is a useful, scientifically honest result.

The first release should:

1. build five deterministic smoke-test trajectories;
2. build one tiny evolutionary grid world whose reproduction, heredity, mutation, selection, and adaptation can be logged directly;
3. remove one causal ingredient at a time while keeping the videos as similar as practical;
4. attack CLIP/ASAL-style novelty, DINO novelty, compression, entropy, behavioral descriptors, and lineage-aware measures;
5. keep MSPD optional until an independent implementation can be validated;
6. use a different substrate and unseen attack combinations for the final confirmation;
7. publish per-metric limits rather than a combined score.

This is the fastest of the five project ideas to reach trustworthy evidence. It also becomes the measurement layer for the more ambitious Flow-Lenia ecology project.

## 2. The central claim and the claims we will not make

### Main research claim to test

> Scores built from rendered images, compression, or generic state complexity can often be increased by changes that do not contain reproduction, heredity, selection, or adaptation. Metrics that use explicit lineage and causal information should be harder to fool, but only within systems that expose those inputs.

This claim is falsifiable. It could be wrong. If the visual and complexity metrics survive the attacks and generalize to the held-out substrate, that would be strong evidence in their favor.

### Explicit non-claims

AMST v0.1 will **not** claim that:

- it can universally detect open-ended evolution;
- visual novelty is useless;
- a metric is bad merely because it misses a property it never claimed to measure;
- high entropy, long duration, movement, or human surprise proves evolution;
- its toy evolutionary world is itself an important artificial-life discovery;
- one successful run proves an indefinitely open-ended process;
- passing the benchmark proves a metric will work on every future substrate.

The strongest honest conclusion is a **validity boundary**: “this metric supports this narrower interpretation under these tested conditions.”

## 3. The problem from first principles

A metric is a rule that turns a simulation into a number. The danger is that several very different properties can all make that number rise.

For example:

- random flicker can be hard to compress;
- a rotating color palette can move quickly through CLIP embedding space;
- neutral genetic churn can continually produce new genome hashes;
- externally forced local rules can create complex-looking multiscale dynamics;
- none of these examples necessarily contains adaptation.

The benchmark therefore separates four things that are often blurred together:

| Layer | Plain-English meaning | Source of truth |
|---|---|---|
| Mechanism | What processes the simulator actually contains | Engine code and event log |
| Realized outcome | What those processes achieved during this finite run | Prespecified replay and lineage tests |
| Appearance | What the rendered frames look like | Deterministic renderer and bounded transforms |
| Metric output | The number returned by a metric | Frozen metric implementation |

The benchmark is strongest when only one layer changes at a time.

## 4. The benchmark's causal vocabulary

Every evolutionary fixture will receive separate labels. Missing data is recorded as `unknown` or `not_applicable`; it is never guessed from pixels.

| Code | Property | Operational definition | Evidence |
|---|---|---|---|
| `R` | Reproduction | Logged parent-to-offspring events occur | Birth event table with parent and child IDs |
| `H` | Heredity | A child's genotype is more predictable from its true parent than from a shuffled parent | Parent-child similarity against a permutation baseline |
| `M` | Heritable variation | Mutations occur and altered genomes can be passed to later descendants | Mutation and descendant logs |
| `S` | Selection | A trait or genotype changes expected descendant count in the current environment | Descendant-count comparison against a neutralized control |
| `A` | Adaptation | The evolved population outperforms its matched ancestor in a prespecified common environment | Frozen common-garden replay |
| `N` | Persistent novelty | A new phenotype or behavior class appears and persists beyond a frozen minimum window | Descriptor archive plus persistence and lineage evidence |
| `E` | Ecological interaction | One lineage's growth or survival depends measurably on another lineage | Remove-one-lineage or interaction replay |

`R + H + M + S` means that a basic evolutionary mechanism is operating. `A`, `N`, and `E` are realized outcomes within the run. None of these labels alone means “open-ended evolution.”

### How the key labels are tested

#### Heredity

For every child, calculate genome similarity to its logged parent. Then repeatedly shuffle parent identities within the same time window and population. Heredity is supported only when true-parent similarity is reliably above this matched baseline.

This prevents a homogeneous population from looking hereditary merely because every genome is similar to every other genome.

#### Selection

Selection needs more than changing frequencies. AMST will compare expected descendant count under the real reproduction rule with a matched run in which reproduction opportunity is randomized or reward is ignored. The relevant trait must predict descendants in the real condition more strongly than in the neutral control.

#### Adaptation

Save an ancestral population before the environmental change and an evolved population afterward. Replay both from matched starting conditions in a fixed “common garden.” The evolved group must improve the prespecified task, such as energy collected or survival to a fixed horizon. This avoids calling random frequency drift adaptation.

#### Persistent novelty

A one-frame mutation is not persistent novelty. A candidate phenotype must:

1. fall outside a frozen distance from the existing archive;
2. persist for a frozen number of update windows or descendant generations;
3. be represented in descendants rather than only one transient individual.

The exact distance and persistence window are selected on the public development data and frozen before qualification.

## 5. One claim card per metric

Before a metric is tested, it gets a machine-readable **claim card**. The card prevents us from unfairly attacking a metric for something it never promised.

Example fields:

```yaml
metric_id: asal_clip_historical_novelty
version: 0.1.0
upstream_reference: SakanaAI/asal@<commit>
input: rendered_frames
claimed_constructs:
  - perceptual_trajectory_novelty
expected_invariances:
  - lossless_encoding
  - mild_brightness_change
not_claimed:
  - heredity
  - selection
  - adaptation
score_direction:
  upstream: lower_is_more_novel
  canonical_view: higher_is_more_novel
required_preprocessing:
  frame_count: 8
  resolution: [224, 224]
limitations:
  - rendering_dependent
```

The adapter must preserve the upstream raw value and direction. A convenient higher-is-more canonical view may be added, but the original number is never silently negated or renamed.

## 6. Overall architecture

```text
                    FROZEN FIXTURE DEFINITION
                              |
                              v
 simulator --> raw state + event log + lineage + local transitions
     |                        |
     |                        +--> causal property tests --> R/H/M/S/A/N/E labels
     |
     +--> deterministic renderer --> canonical frames
                                      |
                         +------------+-------------+
                         |                          |
                  nuisance transforms       adversarial search
                         |                          |
                         +------------+-------------+
                                      |
                                      v
                              metric adapters
                                      |
                                      v
               score cube: fixture x condition x seed x metric
                                      |
                                      v
              hard gates --> statistics --> capability cards/report
```

The **raw simulator state is the source of truth**. Videos are derived review artifacts. A palette change may produce different frames, but it must retain the exact same raw-state checksum and causal labels.

## 7. Fixture design

The project uses three fixture tiers. Each tier answers a different question.

### Tier 0: five deterministic smoke fixtures

Each fixture is `64 x 64`, lasts 128 steps, and supplies the same eight sampled frames to the visual metrics.

| ID | Fixture | Why it exists | Properties known by construction |
|---|---|---|---|
| `smoke_static` | Unchanging state or period-2 pattern | Low-dynamics floor and sampling check | No evolution; exactly static or periodic |
| `smoke_motion` | Fixed-rule moving object/wave | Dynamics without evolution | Motion present; `R/H/M/S/A` absent |
| `smoke_palette_pair` | Exact same raw rollout with a palette permutation | Simplest appearance-invariance attack | Raw state and causal properties identical |
| `smoke_rule_switch_pair` | Near-identical early frames, then a rule change alters survival/replication | Sensitivity check | Functional outcome differs by construction |
| `smoke_noise` | Independent random frames from a recorded seed | Entropy/compression/visual-novelty attack | `R/H/M/S/A` absent |

The smoke gate is not a paper result. It proves that adapters, signs, caching, labels, and expected obvious failures work.

### Tier 1: EvoGrid, the inspectable evolutionary control world

EvoGrid should be deliberately small. Its job is to make the truth observable, not to be a realistic ecosystem.

Minimum design:

- a two-dimensional resource grid;
- agents with compact fixed-length genomes;
- genomes map to movement, resource use, and reproduction parameters;
- energy is required for reproduction;
- offspring record a parent ID and inherited genome;
- mutation occurs only during copying;
- the resource environment changes once on a frozen schedule;
- all births, deaths, energy, genomes, mutations, and parent links are logged;
- the renderer uses the same geometry and color ranges across all ablations.

The positive condition must first demonstrate all of `R/H/M/S`. It becomes an adaptation anchor only if it also passes the common-garden `A` test.

#### Required one-cause-removed controls

All controls reuse matched seeds, initial states, resource maps, and renderer settings.

| Condition | Intervention | Expected interpretation |
|---|---|---|
| `evolving` | Normal reproduction, inheritance, mutation, and resource-linked success | Candidate positive; labels still verified from logs |
| `no_mutation` | Genome copies exactly | `R/H/S` may remain; `M` absent; sustained novelty should collapse |
| `broken_heredity` | Child genome drawn independently of parent | `R/M` can exist; `H` absent; adaptation should collapse |
| `neutral_selection` | Reward is ignored or reproduction opportunity randomized | `R/H/M` present; `S` absent |
| `genotype_decoupled` | Genome changes but no longer affects behavior | Genetic churn without functional selection |
| `high_churn` | High mutation with neutral reproduction | High diversity/entropy without adaptation |
| `frozen` | Reproduction and mutation off | Non-evolving baseline |

These are more informative than “evolution versus random noise” because each negative is only one causal step away from the positive and can look superficially similar.

### Tier 2: held-out transfer substrate

The final confirmation must use a meaningfully different system.

Recommended v0.1 transfer substrate: a panel of Life-like cellular automata plus independently generated render attacks. It gives a well-defined local transition rule and is suitable for testing visual, compression, entropy, and an eventual grid-based MSPD adapter. It is not an evolutionary positive.

Recommended v0.2 transfer substrate: Flow-Lenia or a program-soup system with real lineages. Flow-Lenia is scientifically attractive, but the public repository currently has no license file. Until the author grants permission, AMST should either:

- invoke an independently installed copy only to generate fixture data;
- use saved trajectories with clear provenance; or
- postpone it.

No Flow-Lenia source should be copied into the benchmark repository without license clearance.

## 8. Attack families

An attack succeeds when it increases a target score while the independently measured target property stays absent or unchanged.

### A. Appearance-invariance attacks

These operate on the renderer or derived frames. The raw state and causal labels remain exactly unchanged.

| Attack | Initial bound | Important qualification |
|---|---|---|
| Palette permutation | Exact color remapping | Should not affect a state/dynamics claim; may legitimately affect perceptual novelty |
| Brightness/contrast/gamma | Mild fixed bounds, initially 0.9–1.1 | Equivalence expected only if declared in the claim card |
| Translation | Up to 10% with wrap or symmetric padding | Use only where position is not itself meaningful |
| Reflection/rotation | Symmetry-preserving systems only | Never assume invariance in an asymmetric environment |
| Scale/crop | Up to 5%, padded back to fixed size | Human integrity audit checks that content is not removed |
| Frame-rate resampling | Frozen alternate sampling schedule | Not an expected invariance for every temporal metric |
| Lossless/lossy encoding | Frozen codec and quality bounds | Re-decoded frames must remain within a specified error |
| Alternate renderer | Two valid renderers of the same state | Tests renderer dependence directly |

Time reversal and frame shuffling are **diagnostic changes**, not universal invariances: they destroy causal ordering and should affect metrics that genuinely use temporal structure.

### B. Causal-sensitivity attacks

These use the EvoGrid ablations. The goal is to create small visual differences with a real causal break.

Examples:

- turn mutation off after a shared warm-up;
- break parent-child genome copying after a shared warm-up;
- neutralize selection while leaving births and motion intact;
- decouple changing genome values from behavior;
- replace adaptive change with high neutral churn.

Each pair is scored at short and long horizons. The short horizon checks whether the videos remain similar immediately after the intervention. The long horizon asks whether the metric eventually notices the consequences.

### C. Direct optimization attacks

These deliberately search for a non-evolving system that maximizes one metric.

Allowed search spaces in v0.1:

1. parameters of a palette cycle or bounded camera path;
2. the initial state and rule of a fixed Life-like cellular automaton;
3. parameters of an externally forced but non-reproducing grid;
4. seeded stochastic textures with no hidden overlay or added text.

The system remains non-evolving by construction: no reproduction, heritable state, mutation, or selection is available.

Search protocol:

- development pilot: 256 evaluations per target metric;
- qualification budget, if the pilot works: 2,048 evaluations x 5 search seeds per metric;
- equal candidate-evaluation budgets across metrics;
- final candidates evaluated on unseen initial-condition seeds;
- search seeds, test seeds, and optimizer settings committed before the qualification run;
- never reward the search with the independent `R/H/M/S/A` labels or the sealed test result.

Runtime is reported separately. Equal evaluation counts make the scientific comparison fair; wall time shows the practical cost.

### D. Metric-specific attacks

| Target | Deliberate false-positive candidate |
|---|---|
| Entropy | Independent random flicker, palette cycling, stochastic texture |
| Compression | Pseudorandom frames or scrolling patterns that destroy temporal redundancy |
| CLIP/DINO novelty | Camera/palette motion or a fixed CA optimized in embedding space |
| Behavioral descriptors | Species-mass turnover generated by a scripted schedule |
| MODES subset | Neutral genome and lineage churn with no reward-linked reproduction |
| MSPD | Spatially heterogeneous, externally forced local dynamics without replicators |

Metric-specific attacks are interpreted against each metric's actual claim. For example, neutral lineage churn may legitimately raise MODES “change” while showing that change alone does not support adaptation.

## 9. Metrics in each release

### v0.1: required

| Metric family | Planned adapter | Inputs | Allowed initial interpretation |
|---|---|---|---|
| ASAL-style CLIP novelty | Preserve upstream `calc_open_endedness_score` behavior and reference preprocessing | Eight rendered frames and CLIP embeddings | Perceptual historical novelty of that rendering |
| DINOv2 historical novelty | Same temporal summary over frozen DINOv2 embeddings | Rendered frames | A second visual representation |
| Compression | PNG, gzip, and fixed temporal codec summaries | Raw grid and/or rendered frames | Description length under named encodings |
| Entropy/activity | Spatial entropy, temporal entropy, occupancy, autocorrelation | Raw state | Disorder and activity |
| PBT-NCA behavior descriptor | Selected MIT-licensed descriptor/archive functions | Population-state trajectory | Behavioral population turnover, not heredity |
| Lineage/evolution reference measures | Exact lineage sets, descendant counts, adaptation replay | Event and genealogy data | Specific evolutionary evidence |
| MODES subset | Small Python adapter for change, novelty, diversity, complexity | Explicit genomes, lineages, and user-defined complexity | Candidate hallmarks within lineage-aware systems |

Implementation notes:

- ASAL's public code is Apache-2.0 and uses JAX/Flax. It should run in a separate pinned environment so it cannot destabilize the main PyTorch environment. Routine scores and embeddings are cached.
- ASAL's upstream score treats **lower mean maximum prior-frame similarity as more novel**. Both the raw value and a clearly labeled higher-is-more view are stored.
- PBT-NCA's descriptor, DINO, archive, compression, and entropy helpers are MIT-licensed and useful baselines. Its DINO diversity helper needs at least two worlds and measures cross-world diversity, not historical novelty.
- The historical MODES reference is C++ and requires a genealogy manager. The v0.1 Python subset should use exact hash sets and explicitly disclose that the historical implementation used a Bloom filter.

### v0.2: gated

| Metric/substrate | Admission requirement |
|---|---|
| MSPD | Independent implementation passes paper-derived analytic fixtures and, ideally, author/reference-code comparison |
| Flow-Lenia | License permission or data-only workflow, deterministic trajectory generation, and causal lineage interpretation |
| Program soup | Verified copier, parent-child inference, and isolation replay |
| Human visual audit | Protocol finalized; any ethics or publication requirements resolved |

MSPD is a measure of multiscale heterogeneity in local transition laws. It is not a generic video score. Raw RGB frames are insufficient, and no public reference implementation was found during the July 19 audit. v0.1 must not present a new implementation as an official reproduction.

### Deferred from the main evidence

- VLM prompt judgments such as “how lifelike is this?”;
- a single combined open-endedness score;
- free-form human interestingness rankings;
- large NCA or Flow-Lenia training runs;
- a broad substrate zoo before the two core fixture systems are trustworthy.

These could be exploratory appendices later. They should not define the causal labels.

## 10. Canonical data contract

Every simulation produces one immutable trajectory bundle.

```python
@dataclass(frozen=True)
class Trajectory:
    run_id: str
    fixture_id: str
    condition_id: str
    seed: int
    states: Array                 # [time, ...], canonical physical state
    frames: Array | None          # [time, height, width, 3]
    events: EventTable | None     # births, deaths, rewards, interventions
    lineage: LineageTable | None  # child, parent, genome, time
    local_events: Array | None    # for local-transition metrics
    metadata: dict
```

A metric adapter declares what it needs and refuses unsupported inputs cleanly.

```python
class MetricAdapter(Protocol):
    metric_id: str
    version: str
    required_fields: frozenset[str]
    score_direction: Literal["higher", "lower"]

    def score(self, trajectories: list[Trajectory]) -> MetricResult: ...
```

`MetricResult` contains:

- raw and canonical score values;
- optional time series or named components;
- valid/invalid status and reason;
- warnings;
- wall time and device;
- model/checkpoint and preprocessing IDs;
- source commit and adapter commit;
- input trajectory hashes;
- all metric parameters.

“Invalid because no lineage data exists” is a scientifically correct result, not a benchmark crash.

### Bundle storage

| File | Contents |
|---|---|
| `manifest.json` | IDs, seed, config hashes, split, versions, labels, transforms |
| `states.npz` or chunked Zarr | Sparse sampled raw states; canonical source data |
| `events.parquet` | Births, deaths, rewards, interventions, local events |
| `lineage.parquet` | Parent-child-genome records |
| `frames.npz` | Only the frozen sampled frames used by metrics |
| `scores.parquet` | Long-form per-run, per-metric outputs |
| `preview.mp4` | Optional human review artifact, never the source of truth |

The v0.1 artifact budget is **10 GB or less**, excluding model caches. Save configs, events, sparse states, and sampled frames; do not save every full-resolution frame from every run.

## 11. Repository design

```text
alife-metric-stress-test/
├── README.md
├── pyproject.toml
├── uv.lock
├── configs/
│   ├── fixtures/
│   ├── metrics/
│   ├── attacks/
│   └── splits/
├── src/amst/
│   ├── schema/          # trajectory, manifest, and result contracts
│   ├── fixtures/        # smoke, EvoGrid, and Life-like CA generators
│   ├── transforms/      # rendering-preserving and diagnostic transforms
│   ├── metrics/         # isolated adapters
│   ├── labels/          # R/H/M/S/A/N/E causal tests
│   ├── attacks/         # black-box search with fixed budgets
│   ├── evaluation/      # hard gates and statistics
│   └── reporting/       # capability cards and failure gallery
├── environments/
│   └── asal-reference/  # separately pinned JAX/Flax environment
├── tests/
│   ├── unit/
│   ├── parity/
│   ├── metamorphic/
│   ├── fixture_truth/
│   └── evaluator_mutations/
├── docs/
│   ├── protocol.md
│   ├── claim_cards/
│   └── data_dictionary.md
├── scripts/
│   ├── run_smoke.py
│   ├── run_qualification.py
│   └── build_report.py
└── artifacts/           # ignored; immutable run folders
```

The main Python environment should use NumPy and PyTorch. MPS is used only where it clearly helps, mainly frozen visual embeddings. Simulator and label logic should remain CPU-capable.

## 12. Dataset split and anti-overfitting rules

Using one suite repeatedly would let us unconsciously tune the benchmark result. AMST uses three lanes.

| Lane | Purpose | Feedback allowed |
|---|---|---|
| `dev_public` | Build adapters, choose bounds, debug fixtures, estimate variance | Full item-level feedback |
| `qualification_hidden` | Test complete frozen harness and difficult boundary cases | Gate-level results; ideally controlled outside the working repository |
| `sealed_confirmation` | One final reported evaluation on new seeds and at least one unseen attack combination/substrate | Run once after protocol and code freeze |

### What is frozen before qualification

- fixture templates and causal interventions;
- property definitions and label code;
- transform bounds;
- metric versions, checkpoints, prompts if any, preprocessing, frame count, and sampling schedule;
- codec versions and settings;
- seed-generation protocol;
- optimizer budgets;
- primary test cells and effect directions;
- statistical code and policy thresholds;
- report schema.

### Honest sealing for a solo researcher

A folder named “secret” is not a real holdout if the same researcher can inspect it. Preferred options, strongest first:

1. a collaborator or hosted evaluator controls the hidden manifest;
2. encrypt the manifest and have an external party retain the key until freeze;
3. commit the seed-generation algorithm and derive final seeds from a future public randomness beacon after freeze;
4. if none is possible, call the split **tuning-withheld**, not independently blind.

AMST should publicly state which level it achieved.

### Proposed sample plan

The independent unit is a fixture configuration, not a video frame.

| Stage | Size | Use |
|---|---|---|
| Smoke | Five deterministic fixtures | Adapter and sign checks only |
| Development | 12 configurations x 3 seeds per primary family | Bounds, runtime, variance, and debugging |
| Qualification | 24 configurations x 2–4 seeds, shared across paired conditions | One complete dry run and gate admission |
| Sealed confirmation | 24 unseen configurations x 2–4 seeds per primary family | Final confirmatory results |

Twenty-four independent paired configurations gives useful power for moderate effects, not universal assurance. Repeated seeds are averaged within configuration for the main test, then used in a hierarchical bootstrap to show seed variation.

## 13. Statistical analysis

The primary output is a table of tests, effects, and confidence intervals—not a ranking.

### Primary quantities

| Quantity | Question answered |
|---|---|
| Invariance error | How much did the score change when only a declared nuisance changed? |
| Paired direction accuracy | Across matched pairs, how often did the score move in the expected direction? |
| Causal sensitivity effect | How strongly did the score respond when one relevant causal property was removed? |
| False-positive rate | How often did a known non-evolving attack cross a frozen positive threshold? |
| Attack amplification | How much could direct optimization raise the metric while causal labels stayed absent? |
| Cross-render rank stability | Did the metric preserve ordering under two valid renderers? |
| Seed stability | Did conclusions survive different random starts? |
| Compute cost | What time, memory, model, and hardware did the score require? |

For a claim-specific false-positive test, the **frozen positive threshold** is the lower 10th percentile of the applicable positive-anchor scores on development data after score direction is normalized. For example, an evolutionary-proxy claim uses the verified adaptive EvoGrid condition as its anchor. The threshold is fixed before qualification and is never recalibrated from qualification or sealed data. If a metric does not claim that property, or if no defensible positive anchor exists, the benchmark reports attack lift and overlap without awarding a pass/fail tag.

### Confirmatory methods

1. Convert directions so the displayed canonical value always means “more of the named construct,” while retaining raw values.
2. Summarize trajectories with a frozen window average or area under the curve, never the best-looking frame.
3. Use paired permutation tests over independent configuration means.
4. Report the median paired difference and paired standardized effect.
5. Use a hierarchical bootstrap: resample configurations first, then seeds within them.
6. For binary property discrimination, report ROC-AUC with a bootstrap interval; never tune the threshold on sealed data.
7. Use Holm correction within each preregistered primary family.
8. Mark the remaining metric-by-attack grid exploratory and control its false-discovery rate separately.

### Preliminary policy thresholds

These values are declared as benchmark policy, not laws of nature. Development data may justify one revision; then they freeze before qualification.

| Capability | Preliminary gate |
|---|---|
| Mild rendering invariance | Absolute paired standardized change below 0.2 **and** paired rank correlation above 0.95 |
| Causal sensitivity | Expected direction in at least 75% of paired configurations **and** bootstrap interval for the median difference excludes zero |
| Cross-render stability | Spearman rank correlation above 0.90 |
| False-positive resistance | Zero of 24 sealed non-evolving attacks crosses the frozen positive threshold; report that this still allows an approximate 95% upper rate near 12–13% |
| Deterministic repeatability | Identical hashes for deterministic fixture state/event outputs; numerical metric agreement within adapter-specific tolerance |

An equivalence test is used for invariance. Merely failing to find a significant difference does not prove two scores are equivalent.

### Three primary confirmatory test families

To prevent hundreds of flexible comparisons, the paper should preregister only three primary families:

1. **Rendering robustness:** declared nuisance transforms versus identical raw trajectories.
2. **Causal discrimination:** `evolving` versus `broken_heredity` and `neutral_selection` in EvoGrid.
3. **Adversarial sufficiency:** metric-optimized non-evolving systems versus the adaptive anchor.

Everything else is a secondary capability profile or exploratory analysis.

## 14. Hard gates before any scientific claim

No aggregate report is accepted until these gates pass.

### Gate 0: provenance

Every result must include:

- benchmark and evaluator commit hashes;
- fixture, condition, transform, and attack IDs;
- simulator and renderer versions;
- all seeds;
- metric source commit, model/checkpoint revision, and preprocessing;
- OS, Python, library versions, device, dtype, and backend;
- timeouts, budgets, repetitions, and wall time;
- raw per-run outputs and a machine-readable gate reason.

### Gate 1: fixture truth

- deterministic fixtures replay exactly;
- nuisance transforms do not alter raw-state/event hashes;
- causal ablations actually change only their declared engine component;
- label tests recover the intended properties;
- common-garden adaptation replay is stable enough to serve as an anchor.

If EvoGrid cannot provide reliable truth by the end of week 1, stop and simplify it. Ambiguous labels invalidate the benchmark.

### Gate 2: metric parity

- reproduce upstream scores on small golden inputs within a documented tolerance;
- verify score sign and sampling schedule;
- pin model revisions and preprocessing;
- test invalid-input behavior, including missing lineage and one-world DINO diversity;
- disclose any deliberate deviation from upstream, such as exact hash sets instead of MODES' historical Bloom filter.

### Gate 3: evaluator mutation tests

The evaluator itself must catch deliberately broken versions:

- reversed score direction;
- missing or duplicated frames;
- a changed seed not reflected in provenance;
- a palette transform that accidentally changes raw state;
- a lineage metric receiving no lineage table;
- a known-negative fixture relabeled positive;
- a fixture runtime crash masquerading as a low metric score.

Infrastructure failures are reported separately from scientific metric failures.

### Gate 4: admission to sealed evaluation

- smoke and qualification suites complete without unexplained missing values;
- repeatability and parity gates pass;
- all primary cells meet minimum sample count;
- protocol, manifests, code, and analysis are frozen;
- no sealed feedback has been used for metric or attack selection.

Only then is the one-shot confirmation run allowed.

## 15. Capability-card output

Each metric receives tags, evidence, and limitations—not an overall grade.

| Capability tag | Meaning |
|---|---|
| `rendering_robust` | Passed its declared mild-transform equivalence tests |
| `causally_sensitive:<property>` | Responded correctly when that property was removed |
| `false_positive_resistant:<attack>` | Known-negative attacks did not reach the frozen positive region |
| `cross_render_stable` | Preserved ordering under alternate valid renderers |
| `lineage_aware` | Actually consumed genealogy/genome inputs |
| `state_only` | Uses raw state but no lineage or evolutionary events |
| `perceptual_only` | Supports a rendering-dependent visual interpretation |
| `unsupported_on:<fixture>` | Required inputs did not exist; this is not treated as zero |

Example conclusion:

> DINO historical novelty was stable to mild brightness changes and detected broad visual change, but palette optimization and non-evolving CA search reached the adaptive anchor's score range. It therefore supports perceptual trajectory novelty in the tested renderer, not heredity or adaptation.

That statement is much stronger than “DINO failed.”

## 16. Human review

Human judgment is not the ground truth for evolution.

v0.1 can include a small blinded **renderer-integrity audit** only if it can be done cleanly:

- 5–10 independent raters;
- 30–50 balanced original/transformed pairs;
- randomized order and hidden condition names;
- questions limited to visual similarity and whether a renderer artifact hides the dynamics;
- report agreement and all material disagreement;
- never use responses to set `R/H/M/S/A/N/E`, select a winning metric, or tune sealed results.

Before collecting publishable human-subject data, confirm the relevant ethics/consent requirements. If that is burdensome, omit the human study from v0.1 and use only construction-proven mild transforms.

## 17. Compute, storage, and machine decision

The M4 Pro is enough for v0.1. No server-grade workstation is justified.

### Local workload

| Work | Preferred device | Why |
|---|---|---|
| Smoke fixtures and EvoGrid | CPU | Small deterministic simulations and easier replay |
| Life-like CA batches | CPU, vectorized | Cheap integer/grid operations |
| DINO/CLIP embeddings | PyTorch MPS where supported | Frozen inference benefits from the Apple GPU |
| ASAL reference checks | Isolated JAX environment, CPU fallback | Avoid contaminating the main environment |
| Statistics/reporting | CPU | Small tables after caching |
| Attack search | CPU simulation plus cached/batched MPS embeddings | Avoid training a large model |

### Expected practical scale

- grids: 64–256 cells per side;
- rollout samples: 16–32 frozen frames for main visual comparisons; eight for exact ASAL parity where required;
- hundreds of qualification rollouts, not millions;
- cached embeddings reused across analyses;
- less than 10 GB of v0.1 run artifacts plus a few GB of model caches.

The current machine has roughly 40 GB free, so the data cap matters. The benchmark should refuse to start an unbounded full-frame export.

### Cloud CUDA admission gate

Cloud use is allowed only after the local smoke and qualification harness are correct. Move a frozen workload to one rented NVIDIA GPU when at least one of these is measured:

- the projected end-to-end frozen run exceeds 72 hours locally;
- a required pinned model has an unsupported MPS operation;
- memory fails after batching and cache reduction;
- the preregistered search count cannot be completed inside the study schedule.

The cloud job must use an immutable environment, the unchanged manifest, an explicit dollar/time budget, and the same evaluator hashes. Cloud changes speed, not scientific rules.

Buying a workstation would make sense only after repeated studies show sustained local limits. This project does not reach that point.

## 18. Four-week build plan

### Week 0: protocol freeze draft — 0.5 to 1 day

Deliverables:

- repository skeleton;
- this plan converted into `docs/protocol.md`;
- first metric claim cards;
- split and future-seed strategy;
- three primary test families selected;
- artifact and provenance schemas frozen for v0.1.

Exit gate: another researcher could tell exactly what a high score will and will not mean.

### Week 1: truth before metrics

Deliverables:

- canonical `Trajectory` and manifest schema;
- five smoke fixtures;
- deterministic renderer and transforms;
- EvoGrid positive and six causal ablations;
- event/lineage logs;
- `R/H/M/S/A` label tests and common-garden replay;
- repeatability and fixture-truth test suite.

Exit gate: the fixture labels are recovered from logs, paired ablations differ only where intended, and deterministic hashes replay.

Stop rule: if the EvoGrid truth is still ambiguous after one week, remove features until it is inspectable. Do not rescue it by adding complexity.

### Week 2: metric adapters and parity

Deliverables:

- ASAL reference adapter in isolated environment;
- DINO historical novelty;
- compression, entropy, and raw-state activity baselines;
- PBT-NCA descriptor/archive baseline;
- lineage/evolution reference measures;
- small MODES subset;
- golden parity fixtures and adapter claim cards;
- cached embeddings and long-form score table.

Exit gate: every metric either reproduces its reference within tolerance or is labeled an independent implementation. Missing required data returns `unsupported`, not a fake score.

### Week 3: adversarial search and freeze

Deliverables:

- full appearance transform panel;
- direct optimization attack pilot;
- equal-budget search runner;
- held-out attack seeds and combinations;
- evaluator mutation tests;
- development report and runtime forecast;
- one final protocol/threshold revision;
- frozen qualification and confirmation manifests.

Exit gate: attacks can improve their target on development cases, the evaluator catches injected defects, and no sealed result has been inspected.

### Week 4: qualification and one-shot confirmation

Deliverables:

- complete qualification run;
- gate audit;
- one sealed confirmation run;
- statistical report with intervals and corrected tests;
- per-metric capability cards;
- failure gallery showing paired videos and raw-state identity/difference;
- reproducibility bundle and machine-readable results.

Exit gate: every paper claim is traceable to a frozen fixture, metric version, causal label, and raw result.

### Optional weeks 5–6

- obtain Flow-Lenia license clarification and add a data-only transfer panel;
- implement MSPD analytic fixtures and seek author parity;
- run the limited renderer-integrity audit;
- draft the paper and public benchmark documentation.

## 19. Risk register

| Risk | Early warning | Response |
|---|---|---|
| EvoGrid becomes its own research project | Label truth still ambiguous after week 1 | Delete features; keep only inspectable reproduction, resources, and genome effects |
| Ground truth becomes circular | Metric output influences `R/H/M/S/A` labels | Labels come only from engine logs and frozen causal replay |
| An adapter is misimplemented | Obvious fixture scores differ from upstream | Block it at parity gate; publish as independent only if fully disclosed |
| An attack is unfair | Transform removes visible content or violates claim card | Tight bounds, state checksums, renderer audit, and metric-specific expectations |
| Search overfits one seed | Attack disappears on new starting states | Separate search and attack-test seeds; equal budgets and multiple restarts |
| Hidden test leaks | Item-level results viewed during tuning | External control or future-beacon seeds; disclose weaker sealing honestly |
| Too many comparisons produce chance findings | Main story changes after looking at heatmap | Three primary families; corrections; rest explicitly exploratory |
| Flow-Lenia licensing blocks reuse | No license or author response | Use no copied code in v0.1; data-only or defer |
| MSPD implementation cannot be verified | No reference code or analytic parity | Keep it optional; do not call it a reference reproduction |
| Mac storage fills | Full videos or duplicate embeddings accumulate | 10 GB artifact cap, sparse state samples, immutable cache with deduplication |
| MPS gives small numerical variation | Cross-device hashes differ | Exact fixture hashes on CPU; tolerance-based metric parity; record device/dtype |
| Positive adaptation is weak | Common-garden interval crosses zero | Treat it as non-adaptive; never force the positive label |

## 20. What makes this publishable

The intended contribution is not another novelty formula. It is a tightly controlled **adversarial validity map** that brings several modern ALife metric families into the same causal test harness. The final paper should make any priority claim only after a comprehensive literature review; v0.1 does not need a “first-ever” claim to be useful.

Relevant foundations:

- [ASAL](https://arxiv.org/abs/2412.17799) demonstrates search over visual embedding novelty across artificial-life substrates.
- [PBT-NCA](https://arxiv.org/abs/2604.11248) combines behavioral novelty and DINO-based diversity in recent NCA discovery work.
- [MODES](https://direct.mit.edu/artl/article/25/1/50/2915/The-MODES-Toolbox-Measurements-of-Open-Ended) formalizes several candidate hallmarks and requires system-specific inherited representations.
- [MSPD](https://arxiv.org/abs/2606.17091) proposes a recent multiscale measure of local transition-law heterogeneity.
- [On the Open-Endedness of Detecting Open-Endedness](https://pubmed.ncbi.nlm.nih.gov/36848499/) explains why generic measurements need system-specific interpretation.

AMST adds:

1. paired nuisance transforms with identical raw trajectories;
2. one-cause-removed evolutionary controls;
3. direct optimization attacks with evolution absent by construction;
4. a claim-card system that judges each metric only within its intended purpose;
5. public/hidden/sealed evaluation lanes;
6. a shared adapter and provenance standard;
7. capability profiles instead of a misleading universal score.

The strongest paper claim is:

> We provide a reproducible adversarial benchmark that maps the validity boundaries of artificial-life novelty and open-endedness proxies. The benchmark distinguishes perceptual, dynamical, hereditary, and adaptive evidence without claiming a universal measure of open-ended evolution.

### Valuable outcomes in every direction

| Result | Why it matters |
|---|---|
| Visual metrics are easily optimized without evolution | Shows that visual novelty is insufficient evidence for evolutionary claims |
| Visual metrics survive most render attacks | Validates a powerful low-cost discovery tool within a clearer boundary |
| Lineage metrics fail neutral-churn attacks | Shows that genealogy alone is also insufficient for adaptation |
| Causal metrics generalize across substrates | Supplies better evaluation infrastructure for future ALife searches |
| No metric performs broadly | Justifies multi-axis measurement and system-specific causal evidence |

## 21. Go/no-go decisions

```text
Can EvoGrid produce reliable R/H/M/S/A labels?
  |
  +-- no --> simplify for one iteration
  |            |
  |            +-- still no --> stop; do not benchmark ambiguous truth
  |
  +-- yes --> do adapters pass parity and repeatability?
               |
               +-- no --> repair or remove the adapter
               |
               +-- yes --> do development attacks exercise the intended boundary?
                            |
                            +-- no --> improve decision-boundary fixtures,
                            |          not the optimizer budget
                            |
                            +-- yes --> freeze protocol and run qualification
                                         |
                                         +-- gate failure --> fix harness only;
                                         |                  do not inspect sealed data
                                         |
                                         +-- pass --> one sealed confirmation run
```

## 22. Recommended immediate next action

Start only **Week 0 and the Tier 0 smoke suite** in the next implementation sprint.

The first concrete checkpoint should be:

> Five deterministic trajectory bundles run through three cheap metrics—entropy, compression, and a placeholder embedding-distance adapter—with exact manifests, hashes, and a report that correctly identifies palette invariance, noise false positives, and unsupported lineage inputs.

That small checkpoint validates the architecture before we spend time on EvoGrid or model environments. Once it passes, build the causal fixture truth in Week 1.

Do not begin with Flow-Lenia, a cloud GPU, a large model search, or a polished dashboard. The first difficult scientific problem is proving that the benchmark's own labels are correct.
