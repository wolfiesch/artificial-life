# Sprint status

Updated: July 19, 2026

## Exists today

| Component | Status | Evidence |
|---|---|---|
| Research and benchmark protocol | Complete for v0.1 planning | `research/METRIC_RED_TEAM_RESEARCH_PLAN_2026.md` |
| Tier-0 smoke fixtures | Passing | Five deterministic trajectories; 10/10 artifact gates |
| Cheap metric adapters | Passing | Entropy, compression, handcrafted visual placeholder |
| Missing-input handling | Passing | Lineage-only probe returns `unsupported`; adapter crashes are recorded as `error` |
| Immutable artifacts and provenance | Passing | Array hashes, manifest hashes, Git revision, clean/dirty state, overwrite refusal |
| EvoGrid positive condition | Development-qualified | Reproduction, heredity, mutation, reward-linked selection, and common-garden adaptation pass across five seeds |
| Six causal ablations | Development-qualified | All declared label vectors pass across five matched seeds |
| 12-world EvoGrid cohort | Development-qualified | 252 trajectories across 12 configurations, three seeds, and seven conditions; 292/292 gates passed in the pre-commit run |
| Paired statistical analysis | Implemented | Exact configuration-level sign-flip test, standardized effect, hierarchical bootstrap, and Holm adjustment |
| ASAL temporal formula | Upstream parity passed | Five JAX-generated golden cases at the audited upstream revision |
| ASAL CLIP visual adapter | Upstream parity passed | Pinned model revision; Flax versus PyTorch CPU/MPS score error at or below 5.97e-8 |
| DINOv2 visual adapter | Development-qualified | Exact model revision, MPS execution, cache provenance, and Tier-0 gates pass |
| Appearance-only robustness panel | Development-qualified | Six renderings per smoke source; all 22 raw-state and metric gates pass |
| Full visual causal cohort | Development-qualified | DINO and CLIP scored 252 EvoGrid trajectories with 0 metric errors |

## Built in the project so far

- Initialized the local Git repository and pinned Python 3.13 dependencies with `uv`.
- Implemented the canonical trajectory, event, lineage, manifest, and metric-result schemas.
- Built the smoke runner, Markdown report, machine-readable scores, and evaluator self-tests.
- Built EvoGrid with a resource shift at step 48 and full parent-child event logging.
- Added `no_mutation`, `broken_heredity`, `neutral_selection`, `genotype_decoupled`, `high_churn`, and `frozen` controls.
- Added within-generation shuffled-parent heredity testing, reward/descendant selection testing, and the common-garden adaptation assay.
- Added the exact ASAL temporal formula and an isolated ARM-native JAX parity environment.
- Added pinned DINOv2 inference on MPS and scored all 35 EvoGrid development trajectories.

## Built in the previous sprint

- Generalized EvoGrid from one fixed world to an explicit, machine-readable world configuration.
- Froze a 12-world development cohort varying shift timing, reward width, selection strength, ordinary step-mutation rate, and target location.
- Kept the high-churn intervention fixed at 80% random replacement after the first full run exposed that scaling it to 92% erased its declared weak-heredity label.
- Ran three matched seeds per world and all seven causal conditions: 252 trajectories and 1,008 cheap-metric results.
- Added exact paired sign-flip tests over the 12 world means, median paired differences, standardized effects, hierarchical bootstrap intervals, and Holm correction.
- Added machine-readable `paired_analysis.json`, a Markdown results table, configuration-completeness gates, and regression tests for the control boundary.

## Built in this sprint

- Audited ASAL's exact CLIP model, preprocessing, resize path, embedding normalization, and upstream dependency versions.
- Pinned the previously unpinned Hugging Face model revision and expanded the isolated Flax reference environment.
- Added a PyTorch/MPS ASAL CLIP adapter with model-and-frame-bound embedding caches.
- Generated two Flax golden sequences and verified the PyTorch adapter on CPU and MPS.
- Added six deterministic renderings per smoke source: canonical, two brightness levels, gamma, translation, and an alternate palette.
- Added hard gates proving raw states, events, lineages, sample steps, and labels do not change across rendered variants.
- Added paired transform-effect reporting and preliminary development-only invariance policy results.
- Scored DINO and CLIP across all 252 trajectories in the 12-world EvoGrid cohort.

## Development observations, not conclusions

- DINOv2 scored the evolving condition highest in this toy renderer, but also scored a palette-cycling rendering above its raw-state-identical fixed-palette pair.
- The causal common-garden reference separated evolving from both broken heredity and neutral selection in all 12 worlds (median paired improvements about 0.879 in the three-seed pre-commit run).
- Entropy and compression moved in the wrong direction in all 12 worlds for both primary comparisons: the causally broken controls scored higher than genuine adaptation.
- The raw lineage-event count remained exactly tied because every reproducing condition creates the same number of births.
- The handcrafted visual placeholder scored evolving above neutral selection in 11 of 12 worlds, but below broken heredity in all 12. That mixed profile is why it remains a placeholder rather than a validated evolutionary measure.
- DINO and CLIP both scored evolving above broken heredity and neutral selection in all 12 worlds under the canonical renderer.
- DINO's median causal difference was about 0.047 versus broken heredity and 0.036 versus neutral selection. A tiny rendered translation changed its score by 0.029 at the median and as much as 0.056 on one smoke fixture.
- CLIP's median causal difference was about 0.0038 versus broken heredity and 0.0041 versus neutral selection. The alternate palette changed its score by about 0.0079 at the median and as much as 0.0113.
- Both visual models preserved the five-fixture ordering under every tested transform, so the current failure is magnitude sensitivity rather than a demonstrated rank reversal.
- These are fixture-development results. They have not passed the hidden or sealed lanes and must not be presented as confirmatory findings.

## Planned next

1. Add the Python MODES subset for explicit genealogy data and validate its exact-set behavior.
2. Add more diverse, state-identical renderers so rank stability is tested on more than five coarse smoke fixtures.
3. Freeze transform bounds and metric versions, then create a new externally controlled qualification cohort.
4. Add evaluator mutation tests that deliberately corrupt transform provenance and score direction.
5. Begin bounded direct optimization attacks only after the qualification harness is frozen.

## Not built yet

- MODES subset;
- MSPD implementation;
- Flow-Lenia fixtures;
- externally controlled hidden qualification or sealed confirmation;
- direct metric-optimization attacks;
- independently controlled confirmatory statistics or publication claims.
