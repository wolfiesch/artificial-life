# Renderer-independent behavioral metric protocol

## Question

Can an artificial-life metric describe meaningful change without changing its
answer when only the visualization changes?

The visual qualification showed that DINOv2 and CLIP often reorder identical
worlds after changes such as grayscale, palette swaps, blur, or small image
translations. This development lane tests a different approach: read the
simulation's scientific state and event records directly, and never read its
RGB frames.

```text
EvoGrid engine
   |
   +-- states: genome at every grid location and time --------+
   |                                                          |
   +-- events: reward, environment target, population mean ---+--> behavioral scores
   |                                                          |
   +-- frames: colored pictures ------------------------------X    deliberately ignored
```

These are transparent EvoGrid-specific candidates. They are not claimed to be
general artificial-life metrics yet.

## Candidate 1: state-dynamics novelty

At each of the 16 declared sample times, the metric records:

1. The fraction of the population carrying each of EvoGrid's 16 genome values.
2. How often neighboring grid cells carry different genomes.
3. The fraction of cells whose genome changed since the preceding sample.

For each new sample, it measures the distance to the most similar earlier
sample. The final score is the mean of those nearest-history distances.

This construction is intended to distinguish the arrival of a new organized
population regime from raw churn. A population that changes individual cells
rapidly but maintains the same overall genome distribution and spatial
organization does not automatically receive a high score.

The score still has important limits:

- It is descriptive, not proof of adaptation or open-ended evolution.
- It assumes EvoGrid genome values `0` through `15` have stable scientific
  meaning.
- Its three feature families currently receive equal weight.
- It observes only the 16 declared sample times.

## Candidate 2: adaptive response

EvoGrid changes its environment target once. The metric finds that change in
the event log and computes:

```text
adaptive response = mean reward over final 8 steps - reward at shift step
```

A positive score means the population recovered reward after the environment
changed. Reported components also include the immediate reward change and the
improvement in the distance between the mean genome and the new target.

This score is intentionally narrow. It measures response to one declared
environmental shift; it is not a novelty score and cannot establish
open-endedness.

## Development regression design

The runner has two lanes.

| Lane | Inputs | Purpose |
|---|---|---|
| Exact rendering invariance | 48 beacon-derived sources, each with 12 renderings | Scores and every component must be exactly identical across renderings whose states and events are unchanged |
| Causal usefulness | 12 fixed development worlds, 2 seeds, 7 causal conditions | Metrics must run without error, state dynamics must separate evolving from frozen, and adaptive response must separate evolving from all controls |

The visible beacon-derived cohort is now a development regression set. It must
not be described as a new qualification of these metrics because the candidate
definitions were created after that cohort became visible.

## Run

```bash
uv run amst-behavioral-regression \
  --source-qualification artifacts/visual-qualification-v0.1-9595b96-r30571836-attempt2 \
  --output artifacts/behavioral-regression-v0.1-COMMIT \
  --causal-seeds 101 202
```

The output directory is immutable. It contains the complete rendering scores,
causal scores, configuration-level paired analysis, condition means, checks,
summary, and report.

## Qualification boundary

Passing this regression means the candidate implementation is renderer
independent on the current causal fixtures and visible rendering panel. It does
not mean the candidates generalize to another artificial-life system.

Before making a qualification claim:

1. Freeze metric code, feature weights, sampling, gates, simulator version, and
   a new future randomness round.
2. Derive a new cohort only after the freeze.
3. Do not remove or replace worlds based on their metric outcomes.
4. Report failures without changing thresholds on that cohort.

The stronger future stretch goal is a cross-system state representation that
works on both EvoGrid and reaction-diffusion worlds without using renderer- or
system-specific labels.
