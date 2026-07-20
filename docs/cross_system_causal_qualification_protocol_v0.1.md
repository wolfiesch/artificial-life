# Cross-system causal qualification protocol v0.1

## Question

Does the paired causal-divergence measurement continue to work on unseen
EvoGrid worlds and unseen Alien Garden ecology settings after its code, checks,
cohort rules, and claim language are fixed?

The qualification can support only this narrow statement: the frozen
measurement robustly records caused scientific-state divergence relative to
matched controls on the declared cohorts. It cannot establish adaptation,
evolution, reproduction, heredity, organism identity, or open-endedness.

## Control boundary

The implementation and freeze manifest are committed before drand quicknet
round `30584416`, scheduled for `2026-07-20T14:10:12Z`. The round derives every
world setting and seed. No trajectory, state, score, or outcome-derived summary
from that cohort exists before the freeze.

This is tuning-withheld and externally timed. The randomness and resulting
cohort become public, so it is not collaborator-hidden or sealed confirmation.
After any qualification outcome becomes visible, the rules and thresholds in
this version cannot change. A failure remains a reported failure; a later
attempt requires a new protocol version and a new future cohort.

## Staged boundary

```text
committed freeze + future drand round
                 |
                 v
       outcome-free cohort manifest
          /                    \
         v                      v
 EvoGrid generator       Alien Garden generator
  root package            alien_garden package
         |                      |
         +---- .alifetraj ------+
                    |
          root pair evaluator
                    |
     immutable results and all gates
```

Alien Garden never imports `amst`. It reads only the public cohort JSON and
produces `.alifetraj` files through its own package. The root evaluator never
imports Alien Garden and consumes only those exchange artifacts.

## Frozen cohort

| System | Unseen settings | Seeds per setting | Pair types | Pair count |
|---|---:|---:|---|---:|
| EvoGrid | 4 worlds | 2 | evolving vs frozen | 8 |
| Alien Garden | 2 ecology settings | 2 | static vs uncoupled; dynamic vs uncoupled | 8 |
| Total | 6 | — | 3 | 16 |

EvoGrid saves all 128 steps. Alien Garden runs 32 steps and saves steps
`0, 1, 2, 3, 4, 5, 6, 8, 12, 16, 24, 32`. Its resource-coupling activation is
derived as step 4, 5, or 6, leaving multiple exact pre-intervention checkpoints.

Seeds `101`, `202`, and `303` are excluded. EvoGrid world parameter vectors are
checked against the complete visible development set. Alien Garden ecology
vectors cannot equal the visible development vector; the input, consumption,
regeneration, loss, growth, cap, and activation choices are all beacon-derived.
No run is removed, replaced, or filtered based on its outcome.

## Frozen measurement

Each treatment and control state is normalized by its own total non-negative
mass. Total-variation distance is computed on five views:

1. exact channel and spatial cells;
2. mass totals by channel;
3. total density by spatial cell;
4. two-by-two spatial block sums; and
5. four-by-four spatial block sums.

Their arithmetic mean is reported at every post-intervention checkpoint, at the
terminal checkpoint, and across the post-intervention period. The range is zero
to one. The qualification does not compare absolute magnitudes between systems.

## Frozen gates

The run passes only if:

- every frozen implementation hash, policy, beacon check, and commit-time check
  passes;
- the derived cohort exactly matches the frozen derivation;
- generator summaries bind every expected exchange artifact and no extra one;
- all 16 pairs pass source, seed, build, geometry, channel, checkpoint, event,
  environment, and exact-prefix validation;
- both source systems are represented;
- every pair has terminal state divergence greater than zero;
- every artifact reports clean provenance from the freeze commit; and
- seed and parameter isolation checks show no development overlap.

There is no magnitude threshold and no gate comparing Alien Garden with
EvoGrid. The scale-invariance tolerance remains `2e-8`, frozen from visible
float32 round-trip evidence.

## Commands after the beacon publishes

```bash
uv run amst-cross-system-qualification fetch-beacon \
  --freeze configs/qualification/cross_system_causal_v0.1_freeze.json \
  --output artifacts/cross-system-qualification-beacon-v0.1

uv run amst-cross-system-qualification derive \
  --freeze configs/qualification/cross_system_causal_v0.1_freeze.json \
  --beacon artifacts/cross-system-qualification-beacon-v0.1/beacon.json \
  --output artifacts/cross-system-qualification-derivation-v0.1

uv run amst-cross-system-qualification generate-evogrid \
  --cohort artifacts/cross-system-qualification-derivation-v0.1/cohort_manifest.json \
  --output artifacts/cross-system-qualification-evogrid-v0.1

cd alien_garden
uv run alien-garden run-cross-qualification \
  ../artifacts/cross-system-qualification-derivation-v0.1/cohort_manifest.json \
  --output ../artifacts/cross-system-qualification-alien-v0.1
cd ..

uv run amst-cross-system-qualification evaluate \
  --freeze configs/qualification/cross_system_causal_v0.1_freeze.json \
  --beacon artifacts/cross-system-qualification-beacon-v0.1/beacon.json \
  --cohort artifacts/cross-system-qualification-derivation-v0.1/cohort_manifest.json \
  --evogrid-directory artifacts/cross-system-qualification-evogrid-v0.1 \
  --alien-directory artifacts/cross-system-qualification-alien-v0.1 \
  --output artifacts/cross-system-causal-qualification-v0.1
```

Generation runs from a clean worktree at the freeze commit. Reproducibility uses
the exact saved exchange artifacts and a second immutable evaluation output.
