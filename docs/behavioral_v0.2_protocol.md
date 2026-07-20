# Behavioral metrics v0.2 protocol

## Purpose

Version 0.2 addresses the three limitations exposed by the first behavioral
red team while preserving the v0.1 implementation and artifact.

| v0.1 limitation | v0.2 defense |
|---|---|
| Short behavior between 16 sample points was invisible | Compute a second novelty score over every scientific state step |
| Event logs could move the environment shift | Verify the full target schedule against frozen world configuration |
| Event logs could falsify reward | Recompute reward from scientific states, targets, and reward width |

This remains visible development work. The metrics were changed after observing
the v0.1 attacks, so these results are not confirmation.

## Multi-resolution state dynamics

Version 0.2 computes the same transparent features at two time scales:

```text
long scale: the 16 declared review samples
fine scale: all 128 scientific state steps

v0.2 score = 0.5 x long-scale historical novelty
           + 0.5 x all-step historical novelty
```

At each observed time, the feature contains:

1. the 16-value genome distribution;
2. horizontal and vertical neighbor disagreement; and
3. the fraction of cells changed since the preceding observation.

Each observation is compared with every earlier observation. Its novelty is the
distance to the nearest historical match. This prevents repeatedly revisiting
the same state from accumulating full novelty on every cycle.

The two scales solve different problems. The all-step score detects short
bursts. The declared-sample score keeps sustained, large-scale regime changes
from being diluted by 128 small transitions. Both component scores are saved in
every metric result.

## State-verified adaptive response

Version 0.2 requires states, events, and frozen `world_config` metadata. Before
scoring, it verifies:

```text
event time       == consecutive scientific steps
event target     == target implied by world_config.shift_step
event mean genome == mean of the state array
event mean reward == reward recomputed from state and resource field
```

The reward calculation uses the same public EvoGrid scientific functions as the
engine:

```text
resource field = spatial field around the declared target
reward          = 0.02 + exp(-(genome - field)^2 / (2 x reward_sigma^2))
```

If any event value disagrees with the state/configuration evidence, the metric
returns `unsupported` with a precise reason. It does not silently repair or
score contradictory input.

After verification, the score remains:

```text
mean recomputed reward over final 8 steps
    - recomputed reward at the environment-shift step
```

## Compatibility

The v0.1 classes and commands remain available. The version is selected
explicitly:

```bash
uv run amst-behavioral-regression --metric-version v0.1 ...
uv run amst-behavioral-regression --metric-version v0.2 ...

uv run amst-behavioral-redteam --metric-version v0.1 ...
uv run amst-behavioral-redteam --metric-version v0.2 ...
```

The v0.1 red team must continue to report three exposed limitations. The v0.2
red team changes only those expected classifications:

| Attack | v0.1 | v0.2 |
|---|---|---|
| Hidden between-sample burst | Limitation exposed | Resisted |
| Retimed event shift | Limitation exposed | Invalid evidence rejected |
| Falsified event reward | Limitation exposed | Invalid evidence rejected |

## Development gates

The v0.2 panel must pass both existing development lanes:

1. Exact rendering invariance across 48 source worlds and 12 visual encodings.
2. Causal checks across 12 worlds, two matched seeds, and seven conditions.

The full red team then runs eight attacks, including a bounded search across 672
valid trajectories. A green harness requires:

- four attacks resisted;
- four invalid-evidence attacks rejected;
- zero exposed v0.1 limitations; and
- no valid non-adaptive control outranking the weakest evolving trajectory in
  the declared search.

## Remaining limitations

- Equal weighting of the long and fine time scales is still a development
  choice.
- The all-step layer narrows the state metric's bounded-search safety margin and
  therefore needs continued adversarial testing.
- World configuration is trusted metadata. A future frozen artifact should bind
  it cryptographically to simulator version and trajectory hashes.
- The method remains EvoGrid-specific and does not yet generalize to the
  reaction-diffusion adapter.
- Passing the visible regression and red team does not establish open-ended
  evolution.

## Next qualification boundary

Do not reuse the visible beacon cohort as confirmation. After v0.2 code,
configuration, simulator functions, gates, and model-free metric versions are
committed, select a new future public randomness round and derive a new cohort.
Any failure on that cohort must be reported without changing these definitions.
