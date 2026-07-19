# Artificial Life in 2026: Research Frontier and Solo-Research Roadmap

Updated: 2026-07-19

## Bottom line

Artificial life is unusually open to a strong solo researcher right now. The basic simulators are cheap enough to prototype on a laptop, much of the best code is open source, and foundation models can now help write substrates, propose experiments, classify behaviors, and search large parameter spaces.

The unsolved problem is not making something that looks alive. It is producing and measuring **sustained evolutionary innovation**: new structures, behaviors, niches, and levels of organization that keep arising without a human continually supplying new goals.

The best first research program for this machine is:

1. Build a reproducible Flow-Lenia resource ecology.
2. Compare visual AI novelty scores against lineage, dynamical, compression, and intervention-based measurements.
3. Search for which environmental mechanisms cause persistent evolutionary turnover.
4. Use the Mac for development, a CPU server for large seed sweeps, and rented CUDA GPUs only after a small result is promising.

## The video

The linked video is [Artificial Life by Emergent Garden](https://www.youtube.com/watch?v=2g-CrQfYNtE), uploaded July 18, 2026. It is 35:07 long.

The full timestamped auto-transcript and source metadata have been saved locally:

- `research/video-2g-CrQfYNtE/transcript-timestamped.txt`
- `research/video-2g-CrQfYNtE/2g-CrQfYNtE.info.json`
- `research/video-2g-CrQfYNtE/2g-CrQfYNtE.en-orig.srt`

The video progresses from genetic algorithms and hand-designed evolution simulations to emergent artificial life, self-replication, and open-ended evolution. The section beginning at 27:32 is the key research argument:

- Evoloops tend to evolve toward smaller, faster replicators and then stall.
- Real evolution produced nested levels such as cells, multicellular organisms, and colonies, while virtual systems usually plateau.
- Possible missing ingredients include richer physics and chemistry, changing environments, more time and scale, mass/energy/metabolism, three dimensions, and hybrid algorithms.
- At 30:10 the creator predicts that smooth systems such as Lenia, especially systems trainable by machine learning, are promising.
- At the linked point around 30:29, the creator discusses Flow-Lenia, hybrid algorithms, ALIEN, metabolism, and program-based artificial life.

That framing is broadly accurate. The video is an excellent map of the central puzzle, but its spoken discussion does not fully cover several 2024-2026 developments below.

## What exists today versus what remains unsolved

| Area | What exists today | What remains unsolved |
|---|---|---|
| Discrete cellular automata | Emergent structures, designed and emergent replicators, and some measured ongoing innovation | Biology-like functional innovation and major transitions |
| Lenia and Flow-Lenia | Smooth organisms, mass conservation, localized parameters, multi-species competition, food and environmental constraints | Sustained heritable novelty rather than a visually active plateau |
| Neural cellular automata | Learned local rules that grow, repair, compete, and continually adapt | A convincing combination of learning, heredity, evolution, and ecological complexity |
| Self-replicating programs | Replicators can emerge from random program soups without a hand-written fitness function | Rich ecosystems, parasites, niches, and increasing functional complexity |
| Foundation-model search | ASAL searches many ALife substrates using visual embeddings and can map diverse behaviors | Whether AI visual novelty is a sound scientific measure rather than an aesthetic preference |
| Agentic worlds | JaxLife shows rudimentary communication, agriculture, and tool use; OpenLife explores persistent LLM agents in the open world | Controlled evidence of cumulative culture and safe, reproducible open-endedness |
| Artificial chemistry | Catalytic networks, reaction systems, and metabolism-like processes can be modeled | Spontaneous compartments, heredity, metabolism, and major transitions in one system |

The most important scientific warning is simple: a long simulation or a surprising animation is not proof of open-ended evolution. A strong claim needs multiple measures, multiple random seeds, lineage tracking, controls, and tests that remove one proposed mechanism at a time.

## Important frontier work

### 1. Foundation models searching for artificial life

[ASAL](https://arxiv.org/abs/2412.17799) uses vision-language models to search Lenia, Boids, Particle Life, Game of Life, and neural cellular automata. It can search for a text-described target, find temporal novelty, and build a diverse atlas of simulations. The [official code](https://github.com/SakanaAI/asal) is open source and uses JAX.

[ASAL++](https://arxiv.org/abs/2509.22447) adds a second multimodal model that proposes a sequence of increasingly complex targets. It reported more visual novelty or more coherent trajectories depending on the search strategy. This is promising, but it is “open-ended-like” guidance, not proof that the simulated world itself evolves open-endedly.

### 2. Flow-Lenia and resource ecologies

[Flow-Lenia](https://arxiv.org/abs/2506.08569) adds mass conservation to Lenia and allows the local update parameters to become part of the world. This supports multi-species competition, food, environmental constraints, and lineage-like evolutionary analysis. It is an especially good substrate because mass, resources, and spatial niches can be changed one at a time and tested causally.

### 3. Continually learning cellular organisms

[Petri Dish Neural Cellular Automata](https://pub.sakana.ai/pdnca/) places multiple neural cellular automata in one grid and keeps training them during the simulation. The researchers observed cyclic dynamics, territorial defense, cooperation, and persistent complexity signals. Their search used grids up to 256 by 256, up to 15 agents, up to 15 neural-network layers, and up to roughly 500,000 parameters per agent on a single GPU.

The follow-up [Digital Ecosystems](https://pub.sakana.ai/digital-ecosystem/) runs entirely in a browser and lets a human alter niches and environmental rules in real time. This is direct evidence that meaningful frontier prototyping can run on a MacBook.

### 4. Spontaneous self-replicating programs

[Computational Life](https://arxiv.org/abs/2406.19108) found well-formed self-replicating programs emerging from random interactions in several small programming substrates without an explicit fitness function. A strong next step is not merely reproducing it, but adding spatial locality, conserved execution energy, parasites, and environmental cycles, then testing which additions cause ecological diversification.

### 5. Culture, tools, and open worlds

[JaxLife](https://arxiv.org/abs/2409.00853) evolves neural agents in an expressive world with programmable systems and reports rudimentary communication, agriculture, and tool use. This moves the research target from molecular-looking forms toward cumulative behavior and culture.

[OpenLife](https://arxiv.org/abs/2606.31046), posted June 30, 2026, argues for open-world artificial life using persistent LLM agents with memory, tools, network access, and budget-based “metabolism.” It is conceptually important but methodologically and ethically harder to control. A solo project should begin in a sealed simulated economy with no open internet, payments, or external actions.

### 6. The measurement problem

The [MODES toolbox](https://direct.mit.edu/artl/article/25/1/50/2915/The-MODES-Toolbox-Measurements-of-Open-Ended) measures several kinds of evolutionary activity. Recent work continues to debate whether open-endedness can be captured by any one metric. This is not paperwork around the real problem; it is part of the real problem. Every novelty score creates pressure that evolution can exploit.

## Ranked research ideas

Scores use 1 as low and 5 as high. Novelty means “plausibly underexplored after this survey,” not “confirmed never attempted.” Any first-of-its-kind claim needs a dedicated literature review before publication.

| Rank | Experiment | Feasibility | Plausible novelty | Potential impact | Compute |
|---:|---|---:|---:|---:|---|
| 1 | **Resource-limited Flow-Lenia ecology:** vary food renewal, mass loss, mutation, barriers, and seasonal change; measure when heritable species turnover persists | 4 | 4 | 5 | Mac development; CPU/GPU sweeps |
| 2 | **Red-team AI novelty metrics:** compare CLIP/VLM scores with lineage novelty, dynamical behavior, compression, and causal intervention; deliberately evolve cases that fool each metric | 5 | 4 | 5 | Mac plus occasional GPU/API |
| 3 | **Program soup with metabolism and parasites:** reproduce spontaneous program replicators, then add conserved compute energy, spatial locality, and parasitic copying | 4 | 4 | 5 | Mostly CPU; ideal for server batches |
| 4 | **Major transitions in individuality:** test whether resource exchange and enclosure make several Flow-Lenia organisms form a higher-level unit whose parts lose independent viability | 3 | 5 | 5 | One GPU for serious sweeps |
| 5 | **Evolution plus lifetime learning in PD-NCA:** add division, mutated descendants, explicit lineages, and seasonal niches to continuously learning neural organisms | 3 | 4 | 5 | CUDA GPU; multi-GPU only later |
| 6 | **Artificial chemistry under environmental cycles:** test whether day/night-like resource cycles cause catalysts, mutualism, or compartment boundaries to emerge more reliably | 4 | 4 | 4 | CPU/Mac initially |
| 7 | **Model as scientist, not judge:** have ChatGPT propose hypotheses, mechanisms, and ablations while fixed non-LLM measurements decide whether a result holds | 4 | 3 | 4 | API plus normal simulation compute |
| 8 | **Co-evolving organisms and world rules:** allow organisms to locally modify not just the environment but limited aspects of the interaction laws, creating new niches | 2 | 5 | 5 | GPU-heavy; difficult controls |
| 9 | **Three-dimensional mass-conserving Lenia:** search for division, enclosure, predation, and nested structures in 3D | 2 | 4 | 4 | High-memory GPU; optimize sparsely |
| 10 | **Cumulative culture in JaxLife:** test whether tools and communication persist and improve across population turnover, not merely within one generation | 2 | 4 | 5 | Large GPU campaign |
| 11 | **Sealed LLM-agent ecology:** agents live in a simulated economy with finite tokens, memory, and tool access; measure niche construction and cultural inheritance | 3 | 3 | 4 | API cost; strict sandbox required |
| 12 | **Physical collective system:** transfer a learned local rule to modular robots or smart cellular bricks and test damage recovery | 1 | 4 | 5 | Hardware laboratory required |

## Recommended first program

The highest-value combination is ideas 1 and 2:

```text
Flow-Lenia world
      |
      v
food + mass loss + mutation + barriers + seasonal cycles
      |
      +--> visual AI novelty
      +--> lineage and survival novelty
      +--> behavior and interaction novelty
      +--> compression / information measures
      +--> remove-one-mechanism tests
      |
      v
Which world rules cause durable evolutionary innovation,
and which measurements detect it without being fooled?
```

This is stronger than “search for cool creatures.” It can produce a useful result even if open-ended evolution does not appear. A carefully measured negative result—showing which plausible mechanisms fail and why—would still advance the field.

## What this MacBook can do

Current machine, verified locally:

- Apple M4 Pro
- 14 CPU cores
- 20 GPU cores
- 24 GB unified memory shared by the CPU, GPU, and operating system
- PyTorch Metal acceleration is installed and currently available
- JAX is not currently installed
- Approximately 40 GB free on the internal drive; the drive is 96% full

This is a strong prototyping machine, but it is not a CUDA research server.

| Work | MacBook verdict |
|---|---|
| Browser-based Digital Ecosystems, Game of Life, Particle Life, and interactive Lenia | Easy |
| Flow-Lenia at modest 2D grid sizes, one or a few runs, metric development | Good fit |
| Program-soup experiments and many small CPU simulations | Good fit, though a server helps with batches |
| Small neural cellular automata in PyTorch | Practical using the Metal GPU |
| Original ASAL JAX code | Possible on CPU; Apple JAX Metal is experimental and may need code changes |
| Large quality-diversity archives, thousands of long runs, broad hyperparameter sweeps | Rent a CUDA GPU |
| PD-NCA at its larger settings or multi-GPU scaling | Cloud CUDA GPU |
| 3D high-resolution worlds or very large agentic-evolution studies | Cloud GPUs or a cluster |

The official ASAL repository says GPU acceleration is strongly recommended. Its implementation is JAX-oriented, while Apple’s JAX Metal plug-in remains experimental and does not support every JAX operation or data type. Porting work is possible, especially with coding-agent help, but a rented NVIDIA GPU is the faster scientific path once experiments become large.

The immediate local constraint is storage. Forty gigabytes disappears quickly when saving videos, checkpoints, arrays, and full experimental histories. An external SSD or a careful, separately approved disk cleanup should come before a large local campaign.

## Do you need to buy a workstation?

No—not now.

Use this progression:

```text
M4 Pro MacBook
interactive development + small falsification runs
        |
        v
previously approved private CPU server (live status not rechecked in this research pass)
many seeds + program soups + analysis + overnight batches
        |
        v
rented single NVIDIA GPU
large batched searches + neural cellular automata
        |
        v
multi-GPU run only after a smaller result survives controls
```

Current Runpod list prices provide a rough cost scale: about $0.27/hour for an RTX A5000, $0.39/hour for an L4, $0.69/hour for an RTX 4090, and $1.39/hour for an 80 GB A100. Prices and availability change. At those rates, $25 buys roughly 36 hours of RTX 4090 time or 64 hours of L4 time, before storage charges.

A permanent workstation only becomes sensible after months of measured utilization show that cloud rental, data movement, or privacy is the real bottleneck. It should not be the first purchase.

## How ChatGPT changes the feasible frontier

Frontier-model assistance can act as:

- a simulator and visualization engineer;
- a literature mapper and citation checker;
- an experiment generator that proposes mechanisms and ablations;
- a debugging and performance team;
- a run-analysis assistant that clusters failures and identifies anomalies;
- a paper-writing and reproducibility assistant.

It does not remove:

- the need to run many independent random seeds;
- the wall-clock cost of billions of simulation updates;
- the risk that a novelty score rewards meaningless noise;
- the need for causal controls and honest negative results;
- the need to check whether someone already published the idea.

The best use is therefore **model as scientist and engineer, not sole judge**. Let it invent experiments and inspect failures, but decide claims with frozen measurements and holdout tests.

## A practical 90-day path

| Phase | What to build | Exit condition |
|---|---|---|
| Weeks 1-2 | Reproduce several Flow-Lenia creatures and the published baseline metrics | Runs are deterministic, saved, replayable, and benchmarked on the Mac |
| Weeks 3-4 | Build lineage logs and four independent novelty measurements | Each metric passes simple sanity and adversarial tests |
| Weeks 5-7 | Add one mechanism at a time: food, dissipation, barriers, then cycles | Ablations show which mechanisms change the dynamics |
| Weeks 8-10 | Run 20-50 seeds per promising condition on server/GPU | Effect survives seeds and held-out initial conditions |
| Weeks 11-12 | Reproduce the strongest result from a clean environment and write a workshop/paper draft | Another machine can regenerate plots and videos from recorded configs |

## Evidence standard

Before using “novel,” “state of the art,” or “open-ended”:

1. Freeze the research question and measurements before the large run.
2. Compare with Flow-Lenia, Leniabreeder, ASAL, or the closest published baseline.
3. Save code version, seed, rules, initial state, parameters, lineage events, measurements, and video.
4. Report failed runs as well as successful ones.
5. Hold out initial conditions and environmental settings.
6. Remove one mechanism at a time to test causality.
7. Use multiple novelty measures and show how each can fail.
8. Run a dedicated literature review before making a priority claim.

## Primary sources

- [What Is Artificial Life Today, and Where Should It Go?](https://direct.mit.edu/artl/article/30/1/1/120293/What-Is-Artificial-Life-Today-and-Where-Should-It)
- [ASAL paper](https://arxiv.org/abs/2412.17799) and [code](https://github.com/SakanaAI/asal)
- [ASAL++](https://arxiv.org/abs/2509.22447)
- [Flow-Lenia](https://arxiv.org/abs/2506.08569)
- [Leniabreeder / quality-diversity in Lenia](https://arxiv.org/abs/2406.04235)
- [Petri Dish Neural Cellular Automata](https://pub.sakana.ai/pdnca/)
- [Digital Ecosystems](https://pub.sakana.ai/digital-ecosystem/)
- [Computational Life](https://arxiv.org/abs/2406.19108)
- [JaxLife](https://arxiv.org/abs/2409.00853)
- [OpenLife](https://arxiv.org/abs/2606.31046)
- [Open-Endedness in Genelife](https://direct.mit.edu/artl/article/30/3/356/119274/Open-Endedness-in-Genelife)
- [Emergent hierarchical self-replication in a binary cellular automaton](https://direct.mit.edu/artl/article/31/1/96/124149/Emergence-of-Self-Replicating-Hierarchical)
- [MODES measurement toolbox](https://direct.mit.edu/artl/article/25/1/50/2915/The-MODES-Toolbox-Measurements-of-Open-Ended)
- [Apple JAX Metal plug-in](https://developer.apple.com/metal/jax/)
- [PyTorch Metal backend](https://docs.pytorch.org/docs/stable/notes/mps)
- [Runpod current GPU pricing](https://www.runpod.io/pricing)
