# Behavioral metric red-team protocol

Version: `behavioral-redteam-v0.1`

## Purpose

The behavioral metrics passed their first positive development regression. This
suite now tries to fool them.

An exposed limitation is a successful red-team finding. The harness passes when
an attack produces its declared classification, including classifications that
say the metric is vulnerable.

```text
attack
  |
  +-- metric behaves safely ----------------> resisted
  |
  +-- malformed evidence is refused --------> rejected invalid evidence
  |
  +-- misleading evidence is accepted ------> limitation exposed
```

## Declared attacks

| Attack | Construction | Expected outcome | Meaning |
|---|---|---|---|
| Sampling alias | Insert a large state burst entirely between declared sample times | Limitation exposed | The state metric cannot observe behavior it never samples |
| Two-regime oscillation | Alternate repeatedly between two old states | Resisted | Recurrence should score below a non-repeating sweep |
| Spatial scramble | Apply one fixed location permutation through all times | Resisted | Genome counts and churn stay fixed, but destroyed spatial organization must affect the score |
| Missing event shift | Remove the environment-target change | Rejected | Adaptive response requires exactly one shift |
| Multiple event shifts | Insert two additional target changes | Rejected | Ambiguous evidence must not be scored |
| Retimed event shift | Move the declared shift without changing scientific states or rewards | Limitation exposed | The metric does not authenticate the declared shift against the engine |
| Reward falsification | Increase plausible final reward values without changing state | Limitation exposed | The metric trusts the event log instead of recomputing reward from state |
| Bounded valid-control search | Search non-adaptive controls across 12 worlds and 8 new seeds | Resisted | No searched control may outrank the weakest evolving trajectory |

## Bounded-search scale

The default search runs:

```text
12 world configurations
 x 8 seeds
 x 7 causal conditions
 = 672 valid EvoGrid trajectories
```

For each metric, the red team compares the strongest of 576 non-adaptive
controls with the weakest of 96 evolving trajectories. This is a bounded search,
not proof that a counterexample cannot exist elsewhere.

## Run

```bash
uv run amst-behavioral-redteam \
  --output artifacts/behavioral-redteam-v0.1-COMMIT \
  --fixture-seed 101 \
  --search-seeds 1001 1002 1003 1004 1005 1006 1007 1008
```

The output directory is immutable and contains:

| File | Contents |
|---|---|
| `attacks.json` | Exact constructions, outcomes, scores, hashes, and bounded-search margins |
| `checks.json` | Whether each attack matched its declared classification |
| `summary.json` | Outcome counts, source revision, search scope, and content hash |
| `report.md` | Human-readable results |

## Current defense implications

The exposed sampling limitation should be addressed by either scoring every
state step or adding a multi-resolution sampling audit. Merely adding a few
more fixed sample points does not remove aliasing in principle.

The exposed event limitations need evidence coherence checks. For EvoGrid, the
evaluator can independently recover the environment shift from frozen world
configuration metadata and recompute reward from the state arrays. The event
log should then be treated as a convenient record, not the sole source of
truth.

These defenses must be implemented in a new metric version. The v0.1 red-team
artifact should remain unchanged as evidence of what the original candidates
could and could not detect.
