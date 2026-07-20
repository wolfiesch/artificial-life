# Sprint status

Updated: July 20, 2026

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
| ALife Lab replay and live prototype | Passing | 252 saved EvoGrid runs plus real in-memory execution; black Canvas UI; shared adapter contract |
| Expanded appearance panel | Experiment valid; robustness failures exposed | 144 trajectories, 288 DINO/CLIP results, 126/126 experiment gates, 0 model errors |
| Beacon-derived visual qualification | Completed | Public future-round cohort preserved as the visible regression source for later behavioral work |
| Behavioral metrics v0.2 | Public-beacon qualification passed | 18/18 frozen gates across 16 new configurations, two seeds, seven conditions, and 448 metric results |
| Cross-system scientific-state bridge | Development smoke passing | Independent EvoGrid and Alien Garden `.alifetraj` adapters; renderer-free shared-state score |
| Cross-system paired causal descriptor | Development-qualified | Five matched pairs across both systems; exact-prefix, event, environment, channel, checkpoint, and hash checks |
| Cross-system causal red team | Passing | 40/40 required attacks passed twice across both systems |
| Cross-system qualification freeze | Complete | Code, metric, attacks, cohort derivation, gates, claims, and future drand round fixed at `e4f67f6` |
| Cross-system evidence auditor | Development rehearsal passed | 34/34 receipt checks over 28 real exchange files, 16 pairs, and an exact repeated scientific hash |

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

## Built in the MODES sprint

- Audited the published MODES definitions and the archived C++ reference at its exact paper commit.
- Implemented exact genealogy filtering for non-overlapping generations and exact hash-set novelty history.
- Added separate change, novelty, ecological-diversity, and user-defined-complexity adapters.
- Added analytical family trees covering persistence, recurrence, exact novelty, entropy, complexity, missing genealogy, and malformed ancestry.
- Saved complete per-time values and persistent genome counts in `modes_profiles.json` instead of keeping only the scalar summaries.
- Added an explicit high-churn-versus-evolving paired comparison.
- Ran the four adapters across the frozen 12-world, three-seed EvoGrid cohort.

## Built in the evaluator and ALife Lab sprint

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

## Built in the live ALife Lab sprint

- Added a read-only generation observer to EvoGrid and proved that it leaves
  state, event, and lineage hashes unchanged.
- Added bounded in-memory live sessions that start paused and accept play,
  pause, single-step, stop, and speed controls.
- Reused the same browser view model for live and replay so the Canvas, charts,
  timeline, inspection, causal badges, and metrics do not fork into two apps.
- Kept causal badges pending during execution, then ran the existing smoke and
  MODES adapters after completion to publish eight final metric records.
- Added real live controls to the black browser interface and disclosed that
  live runs are not automatically saved as immutable artifacts.

## Built in the ALife Lab comparison sprint

- Added a two-panel workspace that compares either a replay or live primary run
  against a saved, immutable reference run.
- Synchronized both grids to the primary generation without changing either
  trajectory; shorter reference runs remain at their final available step.
- Added an exact cell-difference count for compatible experiment views and an
  explicit unavailable state when experiment, renderer, or grid shape differs.
- Kept charts, metrics, causal labels, provenance, and cell inspection tied to
  the primary run so the right-hand reference cannot be mistaken for merged
  evidence.

## Built in the ALife Lab multi-experiment sprint

- Added explicit immutable export for completed live sessions, using a hashed
  artifact identity, temporary sibling, atomic rename, and no-overwrite rule.
- Registered newly exported artifacts in the running replay catalog without
  changing the completed in-memory trajectory.
- Added a deterministic Gray-Scott reaction-diffusion experiment with three
  conditions, continuous fixed-precision states, event summaries, immutable
  artifact generation, and a command-line entry point.
- Added a second browser adapter and continuous-field renderer with interpolated
  colors, numeric activity inspection, experiment-specific charts, and honest
  non-organism ancestry language.
- Measured complete 64-step trajectory publication from 64 x 64 through
  1024 x 1024 on the 14-core M4 Pro with 24 GB of unified memory.
- Kept CPU as the production backend: it met the 30-step target at 1024 x 1024,
  while the isolated Metal prototype improved the median by only 1.12x, below
  the predeclared 1.25x threshold.

## Built in the current visual robustness sprint

- Expanded the rank-stability cohort from five smoke probes to five smoke probes
  plus all seven matched EvoGrid conditions.
- Expanded the appearance panel from six to 12 renderings, adding opposite
  gamma, reduced contrast, soft rasterization, a second palette permutation,
  grayscale, and inverted-palette views.
- Added an explicit policy class to every transform so mild nuisances and
  alternate renderers are judged by the intended development rule.
- Added a versioned machine-readable v0.2 transform declaration while preserving
  the original v0.1 file as historical evidence.
- Added direct gates for source-cohort completeness and all 12 paired source
  comparisons for every metric-transform combination.
- Kept full state, event, lineage, labels, sample steps, source hashes, renderer
  identity, and transform declarations under the provenance audit.

## Development observations, not conclusions

- The expanded appearance run completed all 144 trajectories and 288 model
  results with 126/126 experiment-integrity gates and zero inference errors.
- CLIP's ordering fell to Spearman 0.825 under the soft rasterizer, with one
  source moving five rank positions. DINOv2 fell to 0.825 under grayscale, with
  a maximum four-position rank shift.
- Only 9 of 22 visible development policies passed: CLIP passed 4 of 11 and
  DINOv2 passed 5 of 11. Thirteen failures show that a correct experiment is not
  the same as a rendering-robust metric.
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

1. Run the untouched 16-pair cross-system qualification after frozen drand round `30584416` publishes.
2. Repeat evaluation over the exact saved trajectories and require the scientific payload hashes to match.
3. Run the post-processing evidence auditor and preserve every failed qualification or receipt check.
4. Complete the nine-item evidence audit in `docs/CROSS_SYSTEM_CAUSAL_QUALIFICATION_PLAN.md`.
5. Treat any later sealed confirmation or v0.2 metric work as a new protocol, never as a rewrite of the observed v0.1 result.

## Not built yet

- MSPD implementation;
- cross-system adaptation or evolutionary metrics;
- externally controlled hidden qualification or sealed confirmation;
- direct metric-optimization attacks;
- independently controlled confirmatory statistics or publication claims.
