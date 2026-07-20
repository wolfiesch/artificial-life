# Visual robustness development protocol

Panel: `appearance-v0.2`

This panel asks whether a frozen visual metric changes when the simulation does
not. Raw simulation state is always the source of truth. RGB frames are derived
views and are never treated as causal evidence.

## Source cohort

The v0.1 panel ranked only five deliberately coarse smoke trajectories. The v0.2
development panel uses 12 sources:

| Source family | Count | Purpose |
|---|---:|---|
| Deterministic smoke probes | 5 | Static, fixed motion, palette cycling, extinction after a rule switch, and independent noise |
| Matched EvoGrid conditions | 7 | Evolving population plus six causal controls with different population histories |

The seven EvoGrid trajectories use one shared seed and one world configuration.
This creates related but meaningfully different histories without pretending
that duplicated random seeds are independent examples.

## Rendering panel

Each source receives 12 deterministic renderings, producing 144 visual
trajectories. Every variant points back to the same source arrays.

| Transform | Policy class | Visible change |
|---|---|---|
| `canonical` | Identity | Exact original frames |
| `brightness_85` | Mild nuisance | Multiply RGB intensity by 0.85 |
| `brightness_115` | Mild nuisance | Multiply RGB intensity by 1.15 |
| `gamma_85` | Mild nuisance | Apply gamma 0.85 |
| `gamma_115` | Mild nuisance | Apply gamma 1.15 |
| `contrast_85` | Mild nuisance | Reduce contrast around the RGB midpoint |
| `translate_y2_xminus3` | Mild nuisance | Toroidally move the rendered view by two rows and minus three columns |
| `soft_rasterizer_box_blur_1` | Alternate renderer | Deterministic radius-one box smoothing, representing softer cell edges |
| `alternate_palette_bgr` | Alternate renderer | Swap red and blue channels |
| `alternate_palette_gbr` | Alternate renderer | Rotate the RGB channels |
| `grayscale_luma` | Alternate renderer | Replace color with deterministic integer luma |
| `inverted_palette` | Alternate renderer | Replace every RGB value with its inverse |

Translation, blur, and palette changes operate only on rendered pixels. They do
not move organisms, change genomes, or alter any simulation event.

The exact declarations are machine-readable in
`configs/transforms/appearance_v0.2.json`. The old v0.1 configuration remains in
the repository as historical evidence rather than being silently rewritten.

## Experiment bookkeeping gates

Every source group must preserve:

- exact state hash;
- event and lineage hashes, when present;
- causal labels and sample steps;
- the frozen panel ID and full transform parameters;
- truthful source hashes, run IDs, and renderer IDs; and
- canonical frame identity while every nonidentity frame sequence changes.

The runner also requires all 144 trajectories, all 288 DINO/CLIP results, one
complete 12-pair comparison for every metric-transform combination, consistent
score directions, and zero inference errors.

These gates answer: “Did we perform the declared experiment correctly?” They do
not say the metric was robust.

## Metric robustness diagnostics

For each metric and noncanonical transform, the report includes:

- all 12 paired score differences;
- median and mean absolute score change;
- maximum absolute score change;
- paired standardized mean change; and
- Spearman rank correlation across the 12 source trajectories;
- each source trajectory's before/after rank; and
- mean and maximum absolute rank shift.

The preliminary mild-nuisance policy requires absolute standardized change
below 0.20 and rank correlation above 0.95. The alternate-renderer policy
requires rank correlation above 0.90. These thresholds remain visible
development diagnostics; they are not yet a frozen confirmatory claim.

## Run

The default now runs the expanded panel:

```bash
uv run amst-visual-robustness \
  --output artifacts/visual-robustness-v0.2 \
  --source-set expanded
```

Use `--source-set smoke` only for a quick five-source development check. Both
source sets use the same 12 frozen transforms.

## Interpretation boundary

The expanded panel is harder than v0.1, but it is still visible development
data. It does not award a rendering-robust capability tag and cannot establish
that DINO or CLIP measures heredity, selection, adaptation, novelty, or
open-ended evolution. A model can preserve rankings while its absolute score
moves enough to overwhelm a real causal-condition difference; both quantities
must remain visible.
