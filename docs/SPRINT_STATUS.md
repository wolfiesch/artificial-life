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
| DINOv2 visual adapter | Development-qualified | Exact model revision, MPS execution, cache provenance, and Tier-0 gates pass |

## Built in the project so far

- Initialized the local Git repository and pinned Python 3.13 dependencies with `uv`.
- Implemented the canonical trajectory, event, lineage, manifest, and metric-result schemas.
- Built the smoke runner, Markdown report, machine-readable scores, and evaluator self-tests.
- Built EvoGrid with a resource shift at step 48 and full parent-child event logging.
- Added `no_mutation`, `broken_heredity`, `neutral_selection`, `genotype_decoupled`, `high_churn`, and `frozen` controls.
- Added within-generation shuffled-parent heredity testing, reward/descendant selection testing, and the common-garden adaptation assay.
- Added the exact ASAL temporal formula and an isolated ARM-native JAX parity environment.
- Added pinned DINOv2 inference on MPS and scored all 35 EvoGrid development trajectories.

## Built in this sprint

- Generalized EvoGrid from one fixed world to an explicit, machine-readable world configuration.
- Froze a 12-world development cohort varying shift timing, reward width, selection strength, ordinary step-mutation rate, and target location.
- Kept the high-churn intervention fixed at 80% random replacement after the first full run exposed that scaling it to 92% erased its declared weak-heredity label.
- Ran three matched seeds per world and all seven causal conditions: 252 trajectories and 1,008 cheap-metric results.
- Added exact paired sign-flip tests over the 12 world means, median paired differences, standardized effects, hierarchical bootstrap intervals, and Holm correction.
- Added machine-readable `paired_analysis.json`, a Markdown results table, configuration-completeness gates, and regression tests for the control boundary.

## Development observations, not conclusions

- DINOv2 scored the evolving condition highest in this toy renderer, but also scored a palette-cycling rendering above its raw-state-identical fixed-palette pair.
- The causal common-garden reference separated evolving from both broken heredity and neutral selection in all 12 worlds (median paired improvements about 0.879 in the three-seed pre-commit run).
- Entropy and compression moved in the wrong direction in all 12 worlds for both primary comparisons: the causally broken controls scored higher than genuine adaptation.
- The raw lineage-event count remained exactly tied because every reproducing condition creates the same number of births.
- The handcrafted visual placeholder scored evolving above neutral selection in 11 of 12 worlds, but below broken heredity in all 12. That mixed profile is why it remains a placeholder rather than a validated evolutionary measure.
- These are fixture-development results. They have not passed the hidden or sealed lanes and must not be presented as confirmatory findings.

## Planned next

1. Add the upstream ASAL/CLIP encoder in its isolated environment and verify it against the audited formula.
2. Add alternate-renderer and mild appearance-transform pairs, then quantify whether DINO and CLIP change when the underlying raw trajectory does not.
3. Run DINO and CLIP across the frozen 12-world paired cohort.
4. Add the Python MODES subset for explicit genealogy data.
5. Freeze a new, externally controlled qualification cohort after those adapters and transforms stop changing.
6. Only then begin direct optimization attacks.

## Not built yet

- ASAL's CLIP encoder;
- MODES subset;
- MSPD implementation;
- Flow-Lenia fixtures;
- externally controlled hidden qualification or sealed confirmation;
- direct metric-optimization attacks;
- independently controlled confirmatory statistics or publication claims.
