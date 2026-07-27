# Motion sprint result

Date: 2026-07-26

Sprint goal was to stock the Living Tank with creatures a visitor can watch
move. **Met.** The tank now runs organisms that travel, divide, and persist.

## Headline numbers

| Measure | Before | After | Change |
|---|---|---|---|
| Best travel found (cells per 1024 steps) | 0.30 | **10.08** | 34x |
| Straightness of the best mover | n/a | **0.975** | directed, not jitter |
| Candidates evaluated per second | 0.12 | **2.34** | 20x |
| Organisms alive in the tank | 1 merged mass | **13** from 4 seeds | they divide |
| Tank travel, measured live | 0.00 | **9.32** max, 5.20 mean | |

Evidence: `artifacts/motion-expedition-v1/summary.json`, screenshots under
`output/tank-v1/`.

## Sprint 1 exit gate

Required at least five candidates travelling more than 5 cells per 1024 steps
with straightness above 0.7.

| Travel | Straightness | Components |
|---|---|---|
| 10.08 | 0.975 | 2 |
| 9.14 | 0.906 | 2 |
| 7.95 | 0.967 | 1 |
| 7.84 | 0.944 | 1 |
| 6.64 | 0.801 | 6 |

Five of five. **Gate met.**

Honest caveat on the holdout: run `v1` used a different search seed (7717) from
the run whose results shaped the objective (20260726). That is a fresh seed, not
a true preregistered holdout, because the scoring function was tuned while `v0`
results were visible. Treat the numbers as a development result.

## What actually mattered

Ranked by measured effect, largest first.

### 1. Seed asymmetry

The single strongest lever, and it needed no search at all. A radially symmetric
seed settles into a radially symmetric and therefore non-translating attractor.
Eleven of the top twelve movers in the reachability spike used an asymmetric
seed; the unmodified reference rule travels 1.63 cells with one and under 0.43
with a symmetric one.

Exploration restarts therefore sample asymmetry across its whole range rather
than random-walking up from zero.

### 2. Widening the search space

`default_expedition.json` mutated three scalars and left every kernel pinned.
The new genome exposes ring centers, widths, weights, radius scales, and growth
curves, which is where the gliders were.

### 3. Turning seasons off for a stocked tank

Seasonal parameter drift was the right fix for a world with a fixed rule that
relaxes to a static attractor. It is exactly wrong once the tank runs a
confirmed glider, because it perturbs the very growth parameters the creature
was confirmed under.

| Tank | Travel (cells per 1024 steps) |
|---|---|
| Stocked, seasons at 0.45 | 0.40 |
| Stocked, seasons off | **4.98** |

12x. `--season-depth` now defaults to 0.0 for a stocked tank and 0.45 for an
unstocked one.

### 4. Matching the world size to the copy count

Flow-Lenia conserves mass, so N copies carry N times the mass the genome was
confirmed with. Four copies dropped into a confirm-sized world quadrupled
density and the creature that behaved itself alone grew into a space-filling
labyrinth instead. Scaling world area by copy count fixes it:
`recommended_size(4, 128, 128)` returns 256.

### 5. One rule per world

The first stocking attempt seeded five different genomes' bodies and ran them
under the strongest one's rule. The tank froze within a few thousand steps: the
foreign bodies are not solutions of that rule and collapse into its attractor.
Flow-Lenia has one rule per world, so the tank now replicates **one** confirmed
creature with rotated seed asymmetry.

## Optimizations

Parity was verified before speed. The search engine is bit-exact against the
pinned engine: identical SHA-256 state hash after 128 steps, maximum absolute
difference 0.0.

| Component | Pinned | Search | Gain |
|---|---|---|---|
| affinity | 1.97 ms | 0.99 ms | 1.99x |
| transport | 4.93 ms | 3.88 ms | 1.27x |
| full step | 7.44 ms | 5.39 ms | **1.38x** |

Two exact wins:

- **Cached real transforms.** `periodic_convolution` recomputed
  `fft2(source_channel)` once per kernel, so with 8 kernels over 2 source
  channels each channel's forward transform ran four times per step. Caching by
  source channel plus `rfft2` on real input gave the predicted 2x on affinity.
- **Dead transport offset.** `candidate_radius = ceil(temperature + 0.5)` sweeps
  a symmetric window, but the most negative offset can never overlap the source
  square. Verified over 200,001 fractional positions, maximum overlap exactly
  zero. At temperature 0.65 that is 16 inner iterations instead of 25.

Parallelism measured 6.36x at 8 workers; 12 workers measured *slower* at 4.85x
because the efficiency cores and NumPy's threading contend. Combined with
rank-based staging the pipeline reached 2.34 candidates per second.

An absolute promotion threshold did not stage anything: nearly every surviving
candidate creeps a little, so a small cutoff promoted 29 of 32. Promotion is now
rank-based within each wave, which fixes the confirm budget regardless.

## What is not claimed

The claim is a measurement: these patterns travel up to 10.08 cells per 1024
steps with 0.975 straightness, persist, and divide from 4 seeds into 13
components. That is not locomotion as biology, not organisms, not reproduction,
not adaptation, and not evolution. Division here is a connected-component split
under `lineage.segment_components`, which is a shape observation.

## Reproducing

```bash
cd alien_garden
uv run --active python scripts/tank_fast_engine_check.py        # parity and speedup
uv run --active python scripts/tank_search_scaling.py           # parallel scaling
uv run --active python -m alien_garden.search \
  --waves 36 --wave-size 64 --seed 7717 \
  --output artifacts/motion-expedition-v1                       # about 16 minutes
uv run --active python scripts/tank_build_stock.py \
  artifacts/motion-expedition-v1/archive.json \
  --output artifacts/motion-expedition-v1/stock.json \
  --count 4 --max-components 2 --min-straightness 0.7
uv run --active python -m alien_garden.tank \
  --size 256 --kernel-radius 13 --steps-per-second 20 \
  --stock configs/tank_stock_v1.json
```

## Next

- **Sprint 2 remains open.** Bind procedural names to identities from
  `lineage.segment_components` so the field journal gains recurring characters
  instead of one-off names, then run the tank 24 hours unattended.
- The environmental-currents track is no longer needed as a fallback, since
  creatures travel on their own. It may still be worth adding as a slow drift
  layer, disclosed as environmental.
- A true preregistered holdout would upgrade this from development result to
  qualified evidence, if that ever matters for this track.
