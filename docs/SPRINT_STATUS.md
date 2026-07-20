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
| Exact-set MODES subset | Development-qualified | Four lineage-aware adapters; analytic genealogy conformance tests; full per-time profiles |
| Full MODES causal cohort | Development-qualified | 252 trajectories, 2,016 results, 296/296 gates, and 0 metric errors in the pre-commit run |
| Evaluator mutation suite | Passing | 4/4 corruptions caught by exactly the intended gates |
| ALife Lab replay prototype | Passing | 252 real EvoGrid runs; black Canvas UI; generic adapter contract; 76/76 repository tests pass |

## Built in the project so far

- Initialized the local Git repository and pinned Python 3.13 dependencies with `uv`.
- Implemented the canonical trajectory, event, lineage, manifest, and metric-result schemas.
- Built the smoke runner, Markdown report, machine-readable scores, and evaluator self-tests.
- Built EvoGrid with a resource shift at step 48 and full parent-child event logging.
- Added `no_mutation`, `broken_heredity`, `neutral_selection`, `genotype_decoupled`, `high_churn`, and `frozen` controls.
- Added within-generation shuffled-parent heredity testing, reward/descendant selection testing, and the common-garden adaptation assay.
- Added the exact ASAL temporal formula and an isolated ARM-native JAX parity environment.
- Added pinned DINOv2 inference on MPS and scored all 35 EvoGrid development trajectories.

## Built in the earlier cohort sprint

- Generalized EvoGrid from one fixed world to an explicit, machine-readable world configuration.
- Froze a 12-world development cohort varying shift timing, reward width, selection strength, ordinary step-mutation rate, and target location.
- Kept the high-churn intervention fixed at 80% random replacement after the first full run exposed that scaling it to 92% erased its declared weak-heredity label.
- Ran three matched seeds per world and all seven causal conditions: 252 trajectories and 1,008 cheap-metric results.
- Added exact paired sign-flip tests over the 12 world means, median paired differences, standardized effects, hierarchical bootstrap intervals, and Holm correction.
- Added machine-readable `paired_analysis.json`, a Markdown results table, configuration-completeness gates, and regression tests for the control boundary.

## Built in the previous sprint

- Audited the published MODES definitions and the archived C++ reference at its exact paper commit.
- Implemented exact genealogy filtering for non-overlapping generations and exact hash-set novelty history.
- Added separate change, novelty, ecological-diversity, and user-defined-complexity adapters.
- Added analytical family trees covering persistence, recurrence, exact novelty, entropy, complexity, missing genealogy, and malformed ancestry.
- Saved complete per-time values and persistent genome counts in `modes_profiles.json` instead of keeping only the scalar summaries.
- Added an explicit high-churn-versus-evolving paired comparison.
- Ran the four adapters across the frozen 12-world, three-seed EvoGrid cohort.

## Built in this sprint

- Added exact checks that compare every declared appearance-source hash with the
  actual canonical arrays.
- Added transform-set, full transform-parameter, run-ID, renderer-ID, and
  `appearance_only` declaration checks.
- Made complete parent-chain validation a direct EvoGrid qualification gate, so
  it runs even when MODES scoring is disabled.
- Made paired analysis reject contradictory score directions instead of silently
  using whichever result appeared last.
- Added a second score-direction gate against the frozen adapter declaration, so
  a consistent system-wide reversal is also rejected.
- Added four deterministic evaluator mutations and immutable JSON/Markdown
  artifacts that prove the clean baseline passes and each corruption fails only
  its expected gate.
- Added the local, read-only ALife Lab browser with a generic experiment view
  model and EvoGrid as its first adapter.
- Added real-state animation, run filters, causal audit badges, synchronized
  event charts, MODES scores, provenance, timeline controls, and cell inspection.
- Documented the live-versus-replay architecture, future experiment renderer
  shapes, the measured M4 Pro baseline, and the missing spatial-identity boundary.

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
- Broken heredity exceeded genuine evolution on MODES change, novelty, and ecology in all 12 worlds. This is not a formula failure: MODES measures those hallmarks, not adaptation.
- Evolving exceeded neutral selection on MODES change in all 12 worlds and novelty in 11 of 12, but neutral selection had much higher ecological diversity in all 12.
- High neutral churn exceeded evolving on MODES ecology in all 12 worlds and novelty in 11 of 12, while its 8-generation-filtered change was lower in all 12.
- EvoGrid complexity was exactly tied at 1 because every genome has one declared informative categorical locus; this substrate cannot test complexity growth.
- These are fixture-development results. They have not passed the hidden or sealed lanes and must not be presented as confirmatory findings.

## Planned next

1. Add more diverse, state-identical renderers so rank stability is tested on more than five coarse smoke fixtures.
2. Freeze transform bounds and metric versions, then create a new externally controlled qualification cohort.
3. Begin bounded direct optimization attacks only after the qualification harness is frozen.
4. Keep MSPD optional until an independent implementation can be validated.

## Not built yet

- MSPD implementation;
- Flow-Lenia fixtures;
- externally controlled hidden qualification or sealed confirmation;
- direct metric-optimization attacks;
- independently controlled confirmatory statistics or publication claims.
