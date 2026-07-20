# Behavioral qualification v0.2 protocol

## Purpose

This is the first tuning-withheld qualification of the defended behavioral
metrics. The metric definitions, simulator code, cohort generator, parameter
ranges, pass/fail gates, and target public-randomness round are committed before
that round exists.

The qualification must be preserved and reported whether it passes or fails.
No metric, threshold, world, seed, or gate may be changed after the beacon is
known and still be called this v0.2 qualification.

## How the control works

```text
commit exact code, ranges, gates, and future drand round
                         |
                         v
wait for externally generated randomness that did not exist at freeze time
                         |
                         v
derive every world and seed with fixed SHA-256 domain separation
                         |
                         v
run all seven causal conditions and both v0.2 metrics once
                         |
                         v
preserve pass or failure without outcome-based replacement
```

Three HTTPS relays must agree on the round, signature, and randomness. The
runner also checks that randomness equals `SHA256(signature)`. It does not
independently verify the BLS signature, so this is a public externally timed
qualification rather than sealed or collaborator-hidden confirmation.

## Frozen cohort

The beacon derives 16 unique EvoGrid world configurations and two unique seeds
per configuration. Every derived world runs all seven conditions:

1. evolving;
2. no mutation;
3. broken heredity;
4. neutral selection;
5. genotype decoupled;
6. high churn; and
7. frozen.

This produces 224 trajectories and 448 metric results. Duplicate parameter
vectors and the 12 visible development parameter vectors are skipped by the
declared derivation algorithm before any simulation. Nothing is filtered using
metric outcomes.

Each configuration receives a SHA-256 commitment. Every trajectory manifest
binds its scientific states, events, world configuration, cohort commitment,
and source Git revision. This closes the earlier trusted-metadata gap within
the scope of the preserved qualification artifact.

## Frozen gates

The qualification passes only if all of these statements hold:

1. Every expected trajectory and metric result exists.
2. Every metric result has status `ok`.
3. Every trajectory's configuration and causal labels match the derived cohort.
4. State-dynamics novelty ranks evolving above frozen in all 32 matched panels.
5. Adaptive response ranks evolving above every control in all 32 panels.
6. For each metric, the weakest evolving score exceeds the strongest control
   score across the entire new cohort.
7. The paired analysis contains all 16 world configurations for every declared
   comparison.

The global floor-above-ceiling gate is deliberately strict because v0.2's state
metric had only a `0.00819` safety margin in the visible red-team search.

## Frozen beacon declaration

| Field | Value |
|---|---|
| Network | drand League of Entropy quicknet |
| Chain | `52db9ba70e0cc0f6eaf7803dd07447a1f5477735fd3f661792ba94600c84e971` |
| Last observed round before freeze | `30575460` |
| Target round | `30575760` |
| Expected publication | `2026-07-20T06:57:24Z` |
| Gap | 300 rounds, or 15 minutes |

The machine-readable declaration is
`configs/qualification/behavioral_v0.2_freeze.json`.

## Execution

After the target round is published, fetch it once:

```bash
uv run amst-fetch-qualification-beacon \
  --freeze configs/qualification/behavioral_v0.2_freeze.json \
  --output artifacts/behavioral-qualification-beacon-v0.2
```

Then run the CPU-only qualification:

```bash
uv run amst-behavioral-qualification \
  --freeze configs/qualification/behavioral_v0.2_freeze.json \
  --beacon artifacts/behavioral-qualification-beacon-v0.2/beacon.json \
  --output artifacts/behavioral-qualification-v0.2
```

## Interpretation boundary

A pass supports generalization across new, externally selected worlds and seeds
inside the declared EvoGrid parameter range. It does not establish open-ended
evolution, transfer to another artificial-life system, or performance on
collaborator-hidden evidence. A failure is scientific information and must not
be erased by changing this frozen run.
