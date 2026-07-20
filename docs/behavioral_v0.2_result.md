# Behavioral metrics v0.2 result

## Outcome

Behavioral metrics v0.2 passed its visible development regression and red-team
gates from a clean checkout of commit
`ea8776150fa08e4a7a044be91fa63f9af2ee6910`.

The v0.1 red team exposed three limitations. With the v0.2 definitions, the
same attack families exposed none:

| Outcome | v0.1 | v0.2 |
|---|---:|---:|
| Attacks resisted | 3 | 4 |
| Invalid evidence rejected | 2 | 4 |
| Limitations exposed | 3 | 0 |

This is successful visible development, not independent confirmation. The v0.2
definitions were designed after inspecting the v0.1 attacks.

## What changed

| v0.1 weakness | v0.2 defense | Result |
|---|---|---|
| A short burst between the 16 review samples was invisible | Combine the 16-sample score with a score over all 128 scientific states | Burst detected |
| An event log could move the environment shift | Check every logged target against the frozen world configuration | Contradictory log rejected |
| An event log could invent reward values | Recompute reward from scientific states and world configuration | Contradictory log rejected |

The adaptive-response metric also verifies that event times are consecutive and
that each logged mean genome matches the corresponding scientific state.

## Clean regression run

| Check | Result |
|---|---:|
| Source trajectories | 48 |
| Rendered trajectories | 576 |
| Rendered metric results | 1,152 |
| Exact rendering-invariance comparisons | 96 / 96 |
| Causal trajectories | 168 |
| Causal metric results | 336 |
| Total development checks | 341 / 341 |

The metrics remained exactly unchanged across all declared visual encodings.
Across the causal conditions, the evolving condition remained above every
non-adaptive control on both metrics.

| Condition | State dynamics novelty | Adaptive response |
|---|---:|---:|
| Evolving | 0.089293 | 0.885354 |
| Broken heredity | 0.059830 | -0.003604 |
| Frozen | 0.000000 | 0.000000 |
| Genotype decoupled | 0.065634 | 0.061119 |
| High churn | 0.058489 | 0.005625 |
| Neutral selection | 0.066869 | 0.021428 |
| No mutation | 0.058634 | 0.000001 |

Regression summary SHA-256:
`3c247598c742925f17813bf9482b2a6ae7b17d86a563e313a54a441b7816509d`

## Clean red-team run

| Check | Result |
|---|---:|
| Attacks run | 8 |
| Attacks resisted | 4 |
| Invalid evidence rejected | 4 |
| Limitations exposed | 0 |
| Red-team checks | 8 / 8 |

The bounded valid-world search covered 672 trajectories. No searched
non-adaptive control outranked the weakest searched evolving trajectory:

| Metric | Strongest control | Weakest evolving | Safety margin |
|---|---:|---:|---:|
| State dynamics novelty | 0.073521 | 0.081708 | 0.008187 |
| Adaptive response | 0.146327 | 0.862121 | 0.715793 |

Red-team summary SHA-256:
`58bb9872b3e811f60166fb9ee2f211380c0ba4795c8b9c18b87d3346976c76cd`

## Tradeoff and proof boundary

The all-step layer closes the hidden-burst attack, but the bounded-search safety
margin for state dynamics novelty narrowed from about 0.0229 in v0.1 to about
0.00819 in v0.2. It remains positive in the declared search, but this narrower
gap is the highest-priority target for future red-team work.

The frozen world configuration is trusted metadata rather than data that is
cryptographically tied to the simulator and trajectory. The current metrics
are also EvoGrid-specific. Passing these visible tests does not establish
open-ended evolution or generalization to other artificial-life systems.

## Evidence

- Protocol: `docs/behavioral_v0.2_protocol.md`
- Regression report: `artifacts/behavioral-regression-v0.2-ea87761/report.md`
- Regression summary: `artifacts/behavioral-regression-v0.2-ea87761/summary.json`
- Red-team report: `artifacts/behavioral-redteam-v0.2-ea87761/report.md`
- Attack records: `artifacts/behavioral-redteam-v0.2-ea87761/attacks.json`
- Red-team summary: `artifacts/behavioral-redteam-v0.2-ea87761/summary.json`

## Next step

Freeze the v0.2 metric code, configuration, simulator functions, and gates.
Then derive a new cohort from a future public randomness round and run it once
without changing the definitions after seeing the result. In parallel, the
next development red team should attack the narrower state-metric margin and
test a cryptographically bound world configuration.
