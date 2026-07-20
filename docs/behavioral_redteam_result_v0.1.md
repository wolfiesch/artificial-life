# Behavioral metric red-team v0.1 result

Date: July 19, 2026 (Pacific) / July 20, 2026 (UTC)

## Outcome

The first adversarial suite against the renderer-independent behavioral metrics
completed from clean source commit
`4dc3739a6f4817498caecb953d2fc9483655bdfc`.

| Classification | Count |
|---|---:|
| Attacks resisted | 3 |
| Structurally invalid evidence rejected | 2 |
| Metric limitations exposed | 3 |
| Unexpected classifications | 0 |

All eight harness checks passed because every attack produced its declared
classification. The three exposed limitations are negative scientific results,
not metric passes.

## Resisted attacks

### Repeated oscillation

Alternating between two previously seen regimes scored `0.092923`, while a
16-state non-repeating sweep scored `0.593293`. The nearest-history construction
therefore did not repeatedly count the same two regimes as sustained novelty.

### Spatial scrambling

A fixed permutation preserved every time-step genome histogram and every
time-step state-change fraction while destroying neighborhood structure. The
state score changed from `0.146295` to `0.143045`, confirming that the spatial
feature contributes independently of genome counts and churn.

### Bounded valid-control search

The search evaluated 672 valid EvoGrid trajectories:

- 12 world configurations;
- 8 new seeds;
- 96 evolving trajectories; and
- 576 non-adaptive control trajectories.

| Metric | Weakest evolving | Strongest non-adaptive control | Safety margin |
|---|---:|---:|---:|
| State-dynamics novelty | 0.131010 | 0.108094 | 0.022916 |
| Adaptive response | 0.862121 | 0.146327 | 0.715793 |

No searched non-adaptive control outranked an evolving world. This is bounded
evidence only; it does not prove that a counterexample cannot exist outside the
declared worlds and seeds.

## Invalid evidence rejected

The adaptive-response metric refused event logs with either no environment
shift or multiple environment shifts. Both returned `unsupported` with the
reason that exactly one target change is required.

## Exposed limitations

### Sampling alias

A large behavioral burst was inserted at step 1, between the declared sample
times 0 and 8. The full state hash changed, but all 16 sampled states remained
identical. The state-dynamics score stayed exactly `0.0`.

The current metric therefore cannot observe short behavior that occurs and
disappears between sample points.

### Unauthenticated shift time

The event log's environment change was moved from step 48 to step 58 without
changing the scientific state arrays or reward values. The metric accepted the
log and changed its score from `0.883893` to `0.882909`.

The metric currently trusts the event log to declare when the environment
changed instead of checking it against the frozen world configuration.

### Unauthenticated rewards

The final eight reward values were changed from a mean of `0.903893` to the
plausible EvoGrid maximum `1.02`, while states and target values remained
unchanged. The metric accepted the record and increased its score from
`0.883893` to `0.999999`.

The metric currently trusts recorded rewards instead of recomputing them from
the scientific states and world configuration.

## Evidence

- Clean artifact: `artifacts/behavioral-redteam-v0.1-4dc3739/`
- Summary hash: `d1f727b7d2e2d8b90f8603bfe5de014c64e3f99da1d17e42822f2d162ab2bd08`
- Complete attack records:
  `artifacts/behavioral-redteam-v0.1-4dc3739/attacks.json`
- Human-readable report:
  `artifacts/behavioral-redteam-v0.1-4dc3739/report.md`

## Required v0.2 defenses

Do not rewrite the v0.1 artifact or change its expected outcomes. A new metric
version should instead:

1. Compute state features at every simulation step, then optionally aggregate
   them at multiple time scales. This closes the demonstrated step-1 sampling
   gap rather than merely moving the fixed sample points.
2. Require both states and events for adaptive response.
3. Recover the expected environment schedule from frozen world-configuration
   evidence and reject event logs that disagree.
4. Recompute reward directly from states, targets, and the frozen reward
   function; treat logged reward as a value to verify, not trust.
5. Add state/event/configuration coherence hashes to the artifact.
6. Rerun this red team with the three previous exposures expected to be resisted
   or rejected.
7. Only after the v0.2 development suite passes, freeze a newly timed beacon
   cohort for qualification.
