# Top Five Artificial-Life Research Programs: Deep Comparison

Updated: 2026-07-19

## Executive conclusion

The five ideas are not five completely separate paths.

```text
                    2. Metric red-team layer
                    tests every other project
                      /       |        \
                     v        v         v
      1. Flow-Lenia ecology   3. Program soup   5. PD-NCA evolution
                |
                v
      4. Major transition in individuality
```

The best research sequence is:

1. Build the metric red-team harness as shared infrastructure.
2. Use resource-limited Flow-Lenia as the first primary scientific study.
3. Attempt a major transition only after the ecology produces stable cooperation and reliable lineages.
4. Keep program-soup parasites as a cheaper, independent second substrate.
5. Treat PD-NCA evolution as a later GPU-intensive project.

A major literature update changes the original ranking: a July 10, 2026 paper already combines spontaneous program replication, metabolic constraints, and spatial task niches. The original program-soup proposal is therefore too close to existing work and must pivot toward endogenous parasite-host ecology or dependency networks.

## Comparison at a glance

Scores use 5 as most favorable for starting now. “Novelty confidence” means confidence that a carefully narrowed version still has a meaningful open gap; it is not a priority claim.

| Criterion | 1. Flow ecology | 2. Metric red-team | 3. Soup parasites | 4. Major transition | 5. PD-NCA heredity |
|---|:---:|:---:|:---:|:---:|:---:|
| Clear falsifiable claim | 4 | 5 | 4 | 2 | 3 |
| Signal within 2–4 weeks | 4 | 5 | 4 | 1 | 3 |
| Fits the Mac locally | 3 | 4 | 5 | 2 | 3 |
| Valuable negative result | 5 | 5 | 4 | 3 | 4 |
| Novelty confidence after current literature | 4 | 3 | 3 | 5 | 3 |
| Long-run scientific upside | 5 | 4 | 4 | 5 | 5 |
| Low measurement risk | 3 | 4 | 4 | 1 | 2 |
| Low compute cost | 3 | 5 | 5 | 1 | 2 |
| Best role | First primary project | Shared measurement layer | Independent second project | Moonshot extension | Later GPU program |

## 1. Resource-limited Flow-Lenia ecology

### The real question

Which external resource conditions cause persistent, heritable ecological change instead of early novelty followed by a stable monoculture or noise?

Flow-Lenia is a continuous cellular world that conserves mass and allows local rule parameters to live inside the world. Existing work has already found diverse ecosystem-like activity, feeding-like behavior, obstacles, parameter mixing, and long scaling runs. The open gap is therefore not “put food into Flow-Lenia.” It is a causal and reproducible study of whether energy/resource flows create adaptive lineages and ecological dependence.

Closest prior work:

- [Flow-Lenia](https://arxiv.org/abs/2506.08569)
- [Exploring Flow-Lenia Universes with a Curiosity-driven AI Scientist](https://arxiv.org/abs/2505.15998)
- [FlowLenia code](https://github.com/erwanplantec/FlowLenia)

The curiosity-driven work has already used evolutionary activity, compression, multi-scale entropy, 256×256 grids, 10,000-step searches, obstacles, and a 1,680-run space/time scaling study. A new contribution needs genuine resource accounting, lineages, adaptation tests, and causal controls.

### Strong hypothesis

> Moderate temporal and spatial variation in renewable resources, combined with controlled mass loss, will produce more persistent adaptive lineage turnover than either static resources or highly erratic resources.

This predicts a middle regime:

```text
environment never changes  -> one strategy wins and freezes
moderate change             -> niches and continued adaptation
environment changes wildly -> extinction or meaningless churn
```

### Smallest credible pilot

Use a 64×64 or 128×128 two-field world:

- organism matter;
- renewable resource;
- every update loses a small amount of organism mass;
- consuming a local resource offsets that loss.

Qualification conditions:

1. No resource field.
2. Resource exists but cannot be consumed.
3. Static consumable resource.
4. Slowly changing consumable resource.

Run 20 frozen seeds per condition. The pilot is successful if it provides deterministic replay, stable resource accounting, clear collapse/survival differences, and a measured scaling estimate. It does not need to show evolution yet.

### Minimum publishable experiment

Use a pre-registered factorial study varying:

- resource renewal: static versus periodic;
- spatial structure: uniform versus patchy;
- mass loss: low versus moderate;
- mutation or parameter mixing: off versus on.

Primary outcome:

- appearance of a descendant lineage with a heritable behavior that survives a held-out resource regime better than its ancestor.

Secondary outcomes:

- lineage turnover and persistence;
- ecological interaction diversity;
- resource-use specialization;
- evolutionary activity;
- visual, compression, and multi-scale information scores.

### Required controls

- Same total resource input in every comparable world.
- No-mutation and no-parameter-localization controls.
- Shuffled environmental cycles with the same resource total.
- Replay descendants and ancestors in identical held-out environments.
- Remove the proposed resource mechanism after evolution and test whether the effect disappears.
- Confirmation seeds that are never used while tuning parameters.

### Hardest technical problem

Defining an individual and a lineage in a continuous field. Matter can split, merge, and mix parameters. The project must explicitly decide whether a lineage follows:

- connected spatial matter;
- localized parameter identity;
- a reconstructed parent–descendant event;
- or some combination.

Without this, “species turnover” could just mean colors mixing.

### Compute and timeline

Planning estimate, to be replaced by a benchmark:

- 2–4 weeks for the deterministic substrate and resource pilot;
- 4–8 additional weeks for lineage tracking and a small causal study;
- local CPU initially;
- a single rented CUDA GPU for broad 20–50-seed confirmation;
- likely tens to low hundreds of GPU-hours, depending on grid and horizon.

### Valuable result if the hypothesis fails

- A map showing that resource variation increases visual or information activity without producing adaptive lineages.
- Evidence that a common “evolutionary activity” score grows while actual ecological adaptation stalls.
- A robust definition and benchmark for lineage inference in continuous cellular worlds.

### Overall judgment

Best first primary project. It has a concrete mechanism, permits negative results, and naturally leads toward the major-transition moonshot.

## 2. Red-team AI novelty metrics

### The real question

Do visual foundation-model scores recognize meaningful artificial-life innovation, or do they mostly recognize changes in color, texture, movement, and resemblance to familiar biological imagery?

[ASAL](https://arxiv.org/abs/2412.17799) uses visual embeddings to search artificial-life worlds. This is powerful, but its score represents movement through a learned visual space—not heredity, function, adaptation, or ecological novelty.

The measurement problem is fundamental. [On the Open-Endedness of Detecting Open-Endedness](https://pubmed.ncbi.nlm.nih.gov/36848499/) argues that a genuinely open-ended system will eventually move outside the model used to measure it, so generic metrics must be supplemented with system-specific analysis.

Recent nearby work makes this area more crowded:

- [ASAL](https://arxiv.org/abs/2412.17799)
- [ASAL++](https://arxiv.org/abs/2509.22447)
- [VLM replication of Picbreeder](https://arxiv.org/abs/2605.23908)
- [MODES toolbox](https://direct.mit.edu/artl/article/25/1/50/2915/The-MODES-Toolbox-Measurements-of-Open-Ended)
- [Multi-Scale Path Divergence (MSPD)](https://arxiv.org/abs/2606.17091), a June 2026 intervention-oriented structural-complexity proposal

The strongest gap is an adversarial benchmark specifically designed to distinguish visual novelty from dynamic, hereditary, functional, and adaptive novelty.

### Strong hypothesis

> Visual embedding novelty can be increased substantially through biologically irrelevant changes while failing to recognize some small-looking but functionally important evolutionary changes.

### Smallest credible pilot

Create 30–50 short trajectories across simple cellular worlds, including deliberately controlled cases:

- a static world;
- a perfect oscillator;
- global translation of an unchanged object;
- color remapping of an unchanged trajectory;
- random flicker;
- camera zoom or crop;
- a visually subtle change that enables resource survival;
- an actual birth, extinction, predation, or niche transition.

Score each trajectory with:

1. CLIP/ASAL visual novelty;
2. DINO-like visual novelty;
3. video compression or prediction error;
4. hand-defined dynamic and ecological events;
5. lineage/fitness evidence where available.

### Minimum publishable experiment

Build a benchmark containing three test families:

1. **Invariance tests:** appearance changes while underlying dynamics stay fixed.
2. **Sensitivity tests:** function changes while appearance changes very little.
3. **Optimization attacks:** search specifically for simulations that maximize the visual score while remaining low on held-out behavioral measures.

Use one substrate for development and a different held-out substrate for confirmation. Collect blinded pairwise judgments from knowledgeable humans for a small, carefully balanced subset.

### Required controls

- Never use the held-out behavioral measurements as search rewards.
- Freeze the prompt, model, preprocessing, sampling times, and image resolution.
- Compare several visual encoders rather than attacking only one implementation.
- Balance static, periodic, chaotic, adaptive, and reproductive examples.
- Separate “surprising to a human” from “evolutionarily meaningful.”
- Include independent test cases created after the metric design is frozen.

### Hardest technical problem

There is no perfect ground truth for interestingness. Human judgments are also biased and inconsistent. The benchmark therefore needs multiple explicit targets:

- visual surprise;
- dynamic novelty;
- adaptive novelty;
- lineage novelty;
- causal novelty.

The purpose is not to crown one universal metric. It is to show what each metric can and cannot support.

### Compute and timeline

- 1–2 weeks for the controlled trajectory suite;
- 2–4 more weeks for adversarial search and held-out testing;
- practical on the Mac using saved trajectories and batched embeddings;
- likely under tens of GPU-hours for the first serious study;
- storage burden is manageable if states are saved sparsely and videos are derived artifacts.

### Valuable result if the hypothesis fails

If visual metrics remain well-calibrated across all adversarial and held-out tests, that is a strong validation of a widely useful ALife tool. A negative result is therefore unusually valuable.

### Overall judgment

Fastest path to a rigorous paper and essential shared infrastructure. On its own, it is less likely to produce the dramatic “new lifeform” outcome the user is excited about. Build it alongside project 1.

## 3. Spontaneous program soup with host–parasite ecology

### Literature-driven pivot

The original idea—add metabolism and spatial niches to spontaneously emerging program replicators—is no longer sufficiently distinct.

[Co-evolution of self-replication and function in a digital primordial soup](https://arxiv.org/abs/2607.09211), submitted July 10, 2026, already starts with random 32-byte Z80 programs and reports:

- spontaneous self-replication;
- co-evolution with polynomial computation;
- metabolic constraints;
- conditional halting strategies;
- spatial task niches;
- an emergent curriculum from simple to complex functions.

The viable pivot is:

> Can parasites emerge without being explicitly inserted, and can the resulting host–parasite arms race produce new dependency networks or functional complexity?

Older Stringmol and digital-life work already studies parasites, so the contribution must specifically connect **spontaneous origin from random code** to **endogenous ecological diversification**.

### Strong hypothesis

> Spatially limited interaction will allow spontaneously arising hosts and parasites to coexist, producing longer-lived arms races and more functional diversification than a globally mixed soup.

### Smallest credible pilot

Before adding ecology:

1. Reproduce spontaneous takeover from a random BFF- or Z80-like soup.
2. Build an actual copy detector.
3. Record parent–descendant ancestry and memory dependencies.
4. Verify the detected replicator by replaying it in isolation and through controlled pair interactions.

Then compare:

- global mixing;
- local spatial interaction;
- local interaction with small transient compartments.

Do not label anything a parasite solely because it is shorter. A parasite must depend on another program’s machinery or interaction while reducing that host’s reproduction or survival.

### Minimum publishable experiment

Start every run from random non-replicating code. Pre-register definitions for:

- autonomous replicator;
- hypercycle or mutual dependency;
- parasite;
- host resistance;
- ecological coexistence;
- functional task repertoire.

Primary outcome:

- frequency and duration of endogenous host–parasite arms races across spatial regimes.

Secondary outcomes:

- replication architecture complexity;
- dependency-network depth;
- functional task diversity;
- lineage turnover;
- resistance/counter-resistance events.

### Required controls

- Disable cross-program copying while keeping mutation.
- Preserve interaction counts while removing spatial locality.
- Replay detected hosts and parasites separately and together.
- Compare against injected known parasites to validate the detector.
- Hold instruction set, program length, and compute budget constant.
- Confirm that “complexity” is not merely dead or unreachable instructions.

### Hardest technical problem

Correctly identifying causal copying and dependency in self-modifying machine code. Visual takeover or opcode frequency is not enough.

### Compute and timeline

- Lowest hardware risk of the five;
- mostly CPU and therefore a good fit for the Mac and CPU VPS;
- 2–4 weeks for a validated replication and lineage detector;
- 4–8 more weeks for a small spatial parasite study;
- broad rare-event estimates may require hundreds or thousands of parallel CPU runs.

### Valuable result if the hypothesis fails

- A causal taxonomy showing why apparent parasites are merely copying artifacts.
- Evidence that locality protects hosts but reduces functional innovation.
- A replicator/parasite detector and reproducible benchmark for spontaneous program soups.

### Overall judgment

Excellent lower-cost independent project, but its novelty fell sharply after the July 10 paper. The host–parasite pivot needs a dedicated Stringmol and digital-ecology literature review before implementation.

## 4. Major transition in individuality

### The real question

Can formerly independent artificial organisms become parts of a new higher-level organism that reproduces as a unit?

This is much stronger than showing cooperation or two species living next to each other. Biological work defines a major transition using properties such as:

- the lower-level parts become mutually dependent;
- within-group conflict is controlled;
- the group reproduces as a unit;
- traits of the group are inherited;
- division of labor appears;
- isolated parts lose some ability to survive or reproduce independently.

[Major evolutionary transitions in individuality](https://pmc.ncbi.nlm.nih.gov/articles/PMC4547252/) distinguishes formation of a cooperative group from transformation of that group into a genuine higher-level individual.

There is also important artificial-life prior art. [DISHTINY](https://pubmed.ncbi.nlm.nih.gov/31150287/) was built specifically to study hierarchical transitions and already includes resource sharing, division of labor, propagules, programmed cell death, kin/group identifiers, and multiple group levels. A [2022 follow-up](https://www.frontiersin.org/journals/ecology-and-evolution/articles/10.3389/fevo.2022.750837/full) studies evolved multicellular life histories, while explicitly noting that its highlighted cases are manually selected and anecdotal. That leaves room for a controlled, population-level causal study, but it means ordinary cooperation or grouping is not novel.

### Strong hypothesis

> Repeated environmental cycles that alternate between tasks requiring different local capabilities will favor stable resource exchange, division of labor, and eventually obligate dependence between lineages.

### Why a Flow-Lenia version cannot sensibly be project one

It assumes capabilities that do not yet exist:

- reliable individual segmentation;
- reliable family trees;
- reproduction events;
- stable coexistence;
- resource exchange;
- a way to measure group inheritance;
- counterfactual viability tests.

These should come from the resource-ecology project first.

If this topic were selected as a standalone project, the faster scientific route would be to reproduce and extend DISHTINY rather than first invent group instrumentation inside Flow-Lenia. The Flow-Lenia route is more visually and physically emergent, but it has far more prerequisite engineering.

### Smallest credible precursor

Do not initially claim a major transition. Test **evolved obligate mutualism**:

1. Identify a repeatedly co-occurring pair or group.
2. Isolate each component and the intact group.
3. Test survival and reproduction under the same environment.
4. Break resource exchange without otherwise changing the environment.
5. Transfer each component to unfamiliar partners.
6. Test whether descendants reconstruct the same group organization.

The precursor succeeds if the intact group has a repeatable inherited advantage and its parts become measurably dependent.

### Minimum publishable experiment

Compare conditions that change how groups form:

- clonal growth, where descendants remain physically attached;
- aggregation of unrelated individuals;
- environments favoring alternating specialist functions;
- environments favoring one generalist function.

A sharper DISHTINY study would use a factorial design such as reproductive bottleneck present/absent × pulsed/uniform resource delivery × low/high spatial mixing. The primary question would be whether these conditions cause loss of independent-cell fitness and repeatable group-level heredity, not merely more grouping.

Primary outcomes:

- group-level reproduction and heredity;
- loss of independent component viability;
- reduced within-group conflict;
- evolved division of labor;
- resistance to cheater invasion.

### Required controls

- Physically separate components without altering resources.
- Replace one component with a close relative or unrelated lineage.
- Introduce a cheater that receives benefits without contributing.
- Compare group performance to the summed performance of parts.
- Test whether group traits survive several group generations.
- Confirm group behavior on held-out environments.

### Hardest technical problem

Operationalizing the individual. If the analysis defines a group only after seeing the result, almost any cluster can be narrated as an organism. The group detector and counterfactual tests must be frozen before the confirmatory run.

### Compute and timeline

- Months rather than weeks for a Flow-Lenia route, and at least 6–12 weeks for a bounded DISHTINY causal study;
- high chance of long runs with no interpretable transition;
- DISHTINY is primarily a parallel CPU/HPC problem; a Flow-Lenia version would likely need CUDA for broad sweeps;
- output storage can become large unless checkpointing is sparse;
- no amount of compute rescues an ambiguous definition.

### Valuable result if the hypothesis fails

- A demonstration that stable cooperation does not imply new individuality.
- Evidence distinguishing facultative mutualism from obligate dependence.
- A test suite that prevents overclaiming major transitions in continuous worlds.

### Overall judgment

Highest conceptual upside and highest ambiguity. Treat it as the moonshot extension of project 1, not a starting project.

## 5. Evolution plus lifetime learning in PD-NCA

### Literature-driven refinement

[Petri Dish Neural Cellular Automata](https://pub.sakana.ai/pdnca/) already contains several neural cellular species learning continuously through gradient descent while competing.

[PBT-NCA](https://arxiv.org/abs/2604.11248), posted in April 2026, adds population-based meta-evolution that rewards historical behavioral novelty and visual diversity. Its authors report that ordinary PD-NCA worlds are sensitive to hyperparameters and often collapse into frozen states or noise.

Therefore “add evolution to PD-NCA” is no longer precise enough. The stronger gap is organism-level heredity and the interaction between inherited information and learning during life.

### Strong hypothesis

> PBT-NCA's apparent persistence comes from several kinds of inherited state, not lifetime learning alone: learned weights may drive immediate behavior, while optimizer state and the inherited world carry much of the longer-lived memory.

This is a more precise and current question than simply comparing Darwinian and Lamarckian inheritance, because the existing PBT-NCA code already supports those broad modes.

### Inheritance-boundary ablation

| Child inherits | What the condition isolates |
|---|---|
| Neural weights only | Learned agent behavior |
| Weights plus optimizer state | Learning momentum and optimizer statistics |
| Weights plus world state | Ecological memory outside the neural networks |
| Hyperparameters only | Outer-loop tuning without learned behavior |
| Nothing except fixed birth configuration | Fresh-start baseline |

### Smallest credible pilot

1. Reproduce the supplied tiny PBT-NCA configuration on CPU.
2. Verify identical seeded runs produce identical saved summaries.
3. Run the same tiny configuration using the Mac’s PyTorch Metal device.
4. Introduce explicit birth, death, descendant IDs, and parentage.
5. Compare inherited-state ablations before adding a seasonal environment.

The pilot should focus on separating adaptation within one lifetime from inherited evolutionary change.

### Minimum publishable experiment

First run the inherited-state ablation at matched compute. Then, if it reveals a real learning/evolution interaction, vary environmental timescale:

- fixed environment;
- change slower than a generation;
- change approximately once per generation;
- change several times within a lifetime.

Compare inherited-state conditions plus Darwinian/Lamarckian controls already supported by the repository.

Primary outcomes:

- adaptation to held-out seasonal sequences;
- fitness and survival across generations;
- amount of useful behavior present at birth versus learned;
- persistence of lineage-specific strategies;
- genetic assimilation or continued reliance on learning.

### Required controls

- Learning without reproduction.
- Reproduction with frozen neural weights.
- Shuffled parentage.
- Equal total gradient-update and simulation budgets.
- Random replacement instead of fitness-based selection.
- Held-out environments never used by the visual novelty search.
- Behavior-based confirmation that ignores the PBT novelty reward.

### Hardest technical problem

Separating three sources of change:

1. gradient learning inside a lifetime;
2. selection among worlds or organisms;
3. inherited mutation across generations.

A beautiful trajectory can result entirely from continuing gradient descent. That is not evidence of Darwinian evolution.

### Compute and timeline

- Best engineered starting repository of the five;
- supports CPU, MPS, CUDA, small configs, checkpoints, and summary artifacts;
- meaningful full experiments used server-class NVIDIA hardware;
- 2–4 weeks for reproduction and inheritance instrumentation;
- 2–4 months for a careful first study;
- likely hundreds of GPU-hours for broad population-based comparisons.

### Valuable result if the hypothesis fails

- Evidence that lifetime learning overwhelms selection and prevents stable heritable strategies.
- A clean decomposition of learning, selection, and inherited change in a competitive neural cellular world.
- A benchmark showing when novelty-rewarded meta-evolution produces visually rich but non-adaptive worlds.

### Overall judgment

Technically exciting and aligned with frontier AI, but crowded, expensive, and easy to misinterpret. Best after the measurement harness and at least one simpler ecological study.

## Decision by goal

| If the main goal is… | Best choice | Why |
|---|---|---|
| Fastest rigorous paper | Metric red-team | Short feedback loop, low compute, valuable either way |
| Best overall first scientific program | Flow-Lenia ecology + metric harness | Mechanistic, ambitious, and still tractable |
| Lowest-cost origin-of-life experiment | Program-soup parasites | CPU-friendly and causally inspectable |
| Highest moonshot upside | Major transition | Directly targets a defining jump in biological complexity |
| Closest connection to modern AI research | PD-NCA heredity and learning | Combines neural learning, evolution, ecology, and open-endedness |
| Best chance of a visually spectacular demo | PD-NCA or Flow-Lenia | Both yield strong visible dynamics |
| Best chance of avoiding an ambiguous result | Metric red-team or program soup | Events and failure cases can be defined more sharply |

## Recommended program architecture

### Phase A: shared measurement foundation

Build controlled trajectories, causal event labels, visual metrics, compression metrics, and held-out tests. The success condition is not agreement; it is knowing what each measure means.

### Phase B: first scientific substrate

Build the resource-limited Flow-Lenia pilot and deterministic run format. Test one mechanism at a time.

### Phase C: confirmation

Freeze hypotheses, metrics, seeds, resource budgets, and code version. Run the first CUDA-backed multi-seed study only after the local qualification produces a scaling estimate.

### Phase D: branch based on evidence

```text
stable coexistence + resource dependence -> major-transition precursor
metric disagreement                    -> metric benchmark paper
ecological arms race interest          -> program-soup parasite branch
learning/evolution question            -> PD-NCA heredity branch
```

## Revised ranking

For starting work now:

1. **Flow-Lenia resource ecology plus the metric red-team layer**
2. **Metric red-team as a standalone benchmark paper**
3. **Spontaneous program-soup host–parasite ecology**
4. **PD-NCA heredity and lifetime learning**
5. **Major transition in individuality**, explicitly as the highest-upside follow-on rather than an initial build

This ranking favors time to trustworthy evidence. It does not mean project 4 has less ultimate importance; it means project 4 needs the results and instrumentation of project 1 before it becomes scientifically legible.
