# Motion sprint: creatures that visibly travel

Date: 2026-07-26

Sprint goal: **stock the Living Tank with creatures a visitor can watch move.**

Everything below is grounded in measurements taken while shaping this plan. The
probes are committed under `scripts/` so each number can be reproduced.

## What we already know

### The stillness is real, not a measurement artifact

`scripts/tank_motion_rescore.py` recomputes centroid travel as an unwrapped path
over every saved checkpoint, instead of the first-to-last net displacement the
search records. Across all 24 retained candidates:

| Measure | Result |
|---|---|
| Maximum path length | 0.3 cells over 512 steps |
| Median path length | 0.06 cells |
| Candidates travelling more than 2 cells | 0 of 24 |
| Path vs net ratio | approximately 1.0, so no hidden orbiting |

Fixing the metric alone would have changed nothing. The creatures are genuinely
frozen.

### The search could not have found anything else

`default_expedition.json` mutates exactly three scalars:
`initial_state.amplitude`, `rule.concentration_threshold`, `rule.temperature`.
Every kernel parameter, meaning ring centers, ring widths, ring weights, radius
scales, and growth curves, stayed pinned at the reference values for all 96
evaluations. The expedition explored a three-dimensional slice around one
hand-found case.

### Two structural bugs in the scorer

| Bug | Location | Effect |
|---|---|---|
| `center_displacement` is first-vs-last only | `exploration.py:960` | Measures net displacement, not travel. An orbiting creature, or one that laps the torus, scores zero. |
| `visual_interest = stability * (...)` | `exploration.py:1053` | Stability **multiplies** every other term, so anything that reorganizes while moving scores near zero. This sits on top of the separate additive `stability: 1.0` weight, so motion is penalized twice. |

### Gliders are reachable, and they are slow

`scripts/tank_motion_spike.py` ran 74 rules over a 1024-step horizon, varying the
kernel parameters the search never touched, at three mutation scales, with
symmetric and asymmetric seeding.

| Variant | Travel (cells / 1024 steps) | Straightness |
|---|---|---|
| Best mutant, gentle mutation, asymmetric seed | 2.49 | 0.989 |
| Second best | 2.27 | 0.999 |
| Base rule, asymmetric seed | 1.63 | 0.965 |
| Base rule, symmetric seed | below 0.43 | n/a |

Three findings, in order of importance:

1. **Asymmetric seeding is the dominant lever.** Eleven of the top twelve movers
   used an asymmetric seed. The unmodified reference rule travels 1.63 cells
   with an asymmetric seed and essentially nothing with a symmetric one. This is
   a free change: no search required.
2. **Straightness near 0.99 means these are real directional gliders**, not
   jitter. The motion is persistent and directed, just slow.
3. **Gentle mutation wins.** Scale 0.15 produced almost every mover; scale 0.60
   mostly destroyed the pattern. 49 of 72 mutants survived as localized
   patterns, so the neighbourhood is well behaved and worth searching.

Nothing exceeded 5 cells per 1024 steps, so this is a starting point rather than
a finished result.

### What that speed actually looks like

At 2.5 cells per 1024 steps and 30 steps per second, a creature covers about 4.4
cells per minute. On a 128 grid filling a 1200 pixel canvas, that is roughly 40
pixels per minute: cloud-like drift, clearly perceptible when you watch for a
minute and obvious when you check back an hour later.

For an ambient tank that is arguably already acceptable. The sprint is therefore
about finding **faster and more varied** movers, not about proving motion is
possible at all.

## Optimization first, because throughput sets the sprint's ambition

The spike took 620 seconds for 74 candidates. Every number below is measured on
this machine.

### Where the time goes

Profiled on the reference case, 128 x 128, 2 channels, 8 kernels:

| Stage | Time per step | Share |
|---|---|---|
| Full step | 7.58 ms | 100% |
| Transport (`reintegrate_bincount`) | 5.27 ms | 69.5% |
| Affinity, including all FFTs | 2.05 ms | 27.0% |

Transport dominates, not the FFTs. That inverted the obvious assumption and is
why this was measured before anything was rewritten.

### Ranked optimizations

| Optimization | Measured or derived gain | Risk | Effort |
|---|---|---|---|
| Parallelize candidates across processes | **6.36x** at 8 workers | none | tiny |
| Staged horizon: cheap screen, earned confirm | 4x to 5x effective | none, it is search policy | small |
| Drop the provably dead transport offset | 25 to 16 inner iterations, **1.56x fewer** | none, exact | tiny |
| Cache forward FFT per source channel, use `rfft2` | 8 forward FFTs to 2; `rfft2` is **2.22x** faster than `fft2` | none, exact | small |
| Batch `bincount` across channels | 50 calls to 25 larger ones | none, exact | small |
| `float32` during screening only | approximately 2x | numerics change, screen only | small |

Notes on the two exact wins:

- **Dead offset.** With `temperature = 0.65`, `candidate_radius = ceil(1.15) = 2`,
  so the transport loop tries offsets `-2..+2` on each axis, 25 combinations per
  channel. Offset `-2` has provably zero overlap for every fractional position:
  the source square spans `[frac - T, frac + T]` and cell `-2` covers
  `[-2.5, -1.5]`, which cannot intersect it. Verified numerically over 200,001
  fractional positions, maximum overlap exactly 0. Live offsets are `-1, 0, +1,
  +2`, so 16 combinations.
- **Redundant forward FFTs.** `periodic_convolution` recomputes
  `np.fft.fft2(source_channel)` once per kernel. The reference case has 8 kernels
  over 2 source channels, so each channel's forward transform is computed four
  times per step. Caching by source channel cuts 8 forward FFTs to 2. Switching
  the same calls to `rfft2`/`irfft2` on real input is a further 2.22x each.

**Do not oversubscribe.** A pool of 12 measured *slower* than a pool of 8 on this
14-core M4 Pro (4.85x versus 6.36x), because the efficiency cores and NumPy's own
threading fight each other. Pin workers to 8 and force
`OMP_NUM_THREADS=1` inside each, as `scripts/tank_search_scaling.py` does.

### Expected combined effect

Roughly 6.4x from parallelism, times about 1.3 from transport, times about 1.1
from the FFT work, is around 9x raw. With a staged horizon on top, effective
search throughput improves by roughly 35x.

That turns the 620-second, 74-candidate spike into **about 2,500 candidates in
ten minutes**, which is what makes a real search worth running.

### Where the optimized code has to live

`flow_lenia/kernels.py`, `transport.py`, `reference.py`, and `optimized.py` are
all freeze-pinned by the root project. The fast path must be a **new subclass in
a new module**, in the same additive style `OptimizedNumpyFlowLenia` already uses
when it overrides `transport`. No pinned file is edited.

## Sprint shape

### Sprint 0: instrument and optimize, roughly half a day

Everything downstream depends on throughput and on a motion metric that works,
so this comes first.

- New `search/fast_engine.py`: subclass with cached `rfft2` per source channel,
  live-offset transport, optional `float32` screening mode.
- New `search/runner.py`: process pool at 8 workers, single-threaded NumPy per
  worker, resumable checkpointing.
- New motion descriptor: `path_length`, `net_displacement`, `straightness`,
  `component_coherence` from `lineage.segment_components`, and `survival`.
- **Exit gate:** reproduce the spike's 74 candidates in under 30 seconds with
  the same ranking as the slow path, and exact parity on a fixed seed when
  screening mode is off.

### Sprint 1: widen and re-aim the search, roughly one day

- Mutation space grows to the kernel parameters. `_set_path` already resolves
  list indices, so paths like `rule.kernels.0.ring_centers.1` work today, and
  `giant_modular_complexity_expedition_v0.2.json` already demonstrates
  `mutation_groups` over `rule.kernels.N.*`. This is configuration, not new
  machinery.
- Seed asymmetry becomes a searched parameter rather than a constant, given it
  was the strongest single effect in the spike.
- Objective rewritten: motion carries real weight, `stability` becomes a
  survival **gate** instead of a multiplier, novelty and diversity stay.
- Staged budget: 128-step screen, then an earned 1024-step confirm for the top
  fraction only.
- **Exit gate:** at least five candidates travelling more than 5 cells per 1024
  steps, with straightness above 0.7, surviving as localized patterns, found on
  seeds held out from tuning.

### Sprint 2: stock the tank, roughly one day

- Multi-species worlds: several confirmed rules sharing one tank.
- Bind procedural names to identities from `lineage.segment_components`, so the
  field journal gains recurring characters instead of one-off names.
- **Exit gate:** the tank runs 24 hours unattended and the journal contains real
  arrival, division, and departure entries.

### Parallel track: environmental currents

Independent of the search, and worth doing regardless.

Add a slow advection field to the tank's flow. Real aquaria have currents, this
is roughly twenty lines, and it guarantees visible drift even if the search
underdelivers. It is presentation-side and must be disclosed as environmental
motion, never described as organism locomotion. That keeps it inside the
existing project boundary in `AGENTS.md`: scientific state stays separate from
visual rendering.

## Decision gate

After Sprint 1, if nothing clears 5 cells per 1024 steps:

- promote environmental currents to the primary source of motion,
- keep the best gliders found as a secondary, slower layer,
- and record the negative result rather than widening the search again.

The spike already shows 2.5 cells is reachable, so the downside case is a slower
tank, not a static one.

## What this sprint deliberately does not do

The previous convolution came from treating every result as a claim needing
defence. This sprint is stocking an aquarium.

- No public randomness beacon, no source freeze, no red-team attack suite, no
  nine-gate qualification ladder.
- One held-out seed set, an honest yes or no against the exit gate, and a short
  result note.
- No claims about organisms, locomotion as biology, adaptation, or evolution.
  "This pattern travels 6 cells per 1024 steps and stays in one piece" is the
  entire claim, and it is a measurement.

## Reproducing the evidence

```bash
cd alien_garden
uv run --active python scripts/tank_motion_rescore.py     # archive travel audit
uv run --active python scripts/tank_motion_spike.py       # glider reachability, ~10 min
uv run --active python scripts/tank_search_scaling.py     # parallel scaling
uv run --active python scripts/tank_perf_probe.py         # engine throughput by grid
uv run --active python scripts/tank_liveness_probe.py     # static-attractor evidence
uv run --active python scripts/tank_seasons_probe.py      # seasonal drift effect
uv run --active python scripts/tank_seeding_probe.py      # organism count by seeding
```
