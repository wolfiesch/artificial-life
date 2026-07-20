# Behavioral regression v0.1 result

Date: July 19, 2026 (Pacific) / July 20, 2026 (UTC)

## Outcome

Two renderer-independent EvoGrid metric candidates passed the complete visible
development regression:

- `evogrid_state_dynamics_novelty`
- `evogrid_adaptive_response`

All 341 checks passed from clean source commit
`3984f690e1cdd1fc95168b9febe613b39b252430`. This is development evidence,
not a hidden, sealed, or beacon-derived qualification of the new metrics.

## What was tested

| Lane | Scale | Result |
|---|---:|---:|
| Rendering invariance | 48 source worlds x 12 renderings x 2 metrics | 1,152/1,152 results OK |
| Exact source/metric comparisons | 48 source worlds x 2 metrics | 96/96 exactly invariant |
| Causal controls | 12 worlds x 2 seeds x 7 conditions x 2 metrics | 336/336 results OK |
| Combined integrity and behavior gates | 341 checks | 341 passed |

For every source world, the 12 variants had different RGB frame hashes but the
same state, event, and genealogy hashes. Both metric scores and all of their
reported component values were exactly equal across those variants.

## Mean development scores

| Condition | State-dynamics novelty | Adaptive response |
|---|---:|---:|
| Evolving | 0.144040 | 0.885354 |
| No mutation | 0.097537 | 0.000001 |
| Neutral selection | 0.097090 | 0.021428 |
| Genotype decoupled | 0.093636 | 0.061119 |
| Broken heredity | 0.082127 | -0.003604 |
| High churn | 0.079925 | 0.005625 |
| Frozen | 0.000000 | 0.000000 |

The state-dynamics result for high churn is useful: changing many individual
cells does not automatically produce a high novelty score when the population's
genome distribution and organization remain in a statistically similar regime.

The adaptive-response result is deliberately narrower. It shows that the
evolving condition recovered reward after the environment shifted, while the
controls recovered little or none.

## Configuration-level comparisons

Each comparison first averaged the two matched seeds within a world. The 12
world configurations, not the seeds or trajectories, were the independent
units.

| Comparison | Metric | Median direction-adjusted difference | Positive worlds | Holm-adjusted p |
|---|---|---:|---:|---:|
| Evolving vs broken heredity | State dynamics | 0.061960 | 12/12 | 0.001465 |
| Evolving vs broken heredity | Adaptive response | 0.889462 | 12/12 | 0.001465 |
| Evolving vs neutral selection | State dynamics | 0.046439 | 12/12 | 0.001465 |
| Evolving vs neutral selection | Adaptive response | 0.862295 | 12/12 | 0.001465 |
| High churn vs evolving | State dynamics | -0.064032 | 0/12 | 0.001465 |
| High churn vs evolving | Adaptive response | -0.879761 | 0/12 | 0.001465 |

These p-values describe the fixed visible development cohort. They should not
be presented as fresh confirmatory evidence because the metric definitions were
created with knowledge of this benchmark and its causal controls.

## Evidence

- Clean artifact: `artifacts/behavioral-regression-v0.1-3984f69/`
- Summary hash: `63ea577e4de5b65e9f0028d9688013844a118d6ed458ea10143a8bbe276ab0b9`
- Prior visual-qualification summary hash:
  `438f65bf07fa715ba59b316e437e66407e251640041ac5ebffe7e2b4b8710b7c`
- Full report: `artifacts/behavioral-regression-v0.1-3984f69/report.md`
- Exact invariance scores:
  `artifacts/behavioral-regression-v0.1-3984f69/render_invariance_scores.json`
- Causal paired analysis:
  `artifacts/behavioral-regression-v0.1-3984f69/causal_analysis.json`

## Limits

- Both candidates are EvoGrid-specific.
- State dynamics uses 16 sampled times and equal weighting across three feature
  families; different sampling or weights could change the result.
- Adaptive response assumes exactly one environment-target change and measures
  recovery rather than novelty or open-endedness.
- Exact rendering invariance follows from excluding RGB frames. It does not by
  itself prove that the underlying state features capture everything important.
- The new metrics have not yet faced direct optimization attacks.

## Next red-team sprint

The next sprint should attack the behavioral candidates rather than add more
positive demonstrations:

1. Sampling-alias attack: hide short behavioral bursts between the 16 sample
   times.
2. Oscillation attack: alternate between a small set of regimes and check that
   recurrence is not mistaken for sustained novelty.
3. Spatial-scramble attack: preserve genome counts while destroying spatial
   organization.
4. Event-log attacks: remove, duplicate, move, or falsify the environment shift
   and verify that adaptive response refuses invalid evidence.
5. Direct score optimization: search for high-scoring worlds that fail the
   causal adaptation labels.
6. Cross-system extension: design a state representation shared by EvoGrid and
   reaction-diffusion rather than silently forcing EvoGrid assumptions onto a
   different system.
