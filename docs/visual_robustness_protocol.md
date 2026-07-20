# Visual robustness development protocol

This panel asks whether a frozen visual metric changes when the simulation does
not. The raw state is always the source of truth; RGB frames are derived views.

## Panel

Each of the five deterministic smoke trajectories receives six renderings.

| Transform | Type | Change |
|---|---|---|
| `canonical` | Identity | Exact original frames |
| `brightness_85` | Mild nuisance | Multiply RGB intensity by 0.85 |
| `brightness_115` | Mild nuisance | Multiply RGB intensity by 1.15, clipping at 255 |
| `gamma_85` | Mild nuisance | Apply gamma 0.85 |
| `translate_y2_xminus3` | Mild nuisance | Toroidally move every rendered frame by two rows and minus three columns |
| `alternate_palette_bgr` | Alternate renderer | Permute red and blue channels without changing geometry |

The translation is a camera/view operation on rendered pixels. It does not move
the underlying grid state.

## Hard gates

Every group must preserve:

- exact state hash;
- event and lineage hashes, when present;
- causal labels;
- sample steps;
- canonical frame hash for the identity transform.

Every nonidentity variant must change the frame hash. Missing model results and
inference failures fail the run rather than becoming low scores.

## Reported quantities

For each metric and transform, the report includes the paired score difference,
mean and maximum absolute change, paired standardized mean change, and Spearman
rank correlation across the five source fixtures.

The preliminary mild-invariance policy requires absolute standardized change
below 0.20 and rank correlation above 0.95. The alternate-renderer policy checks
rank correlation above 0.90. These labels are development diagnostics only: five
visible fixtures are not enough to award a capability tag.

## Interpretation boundary

A model can preserve the ordering of five visually distinct fixtures while its
absolute scores still move enough to rival a causal-condition difference. Both
facts must be reported. The panel does not infer heredity, selection, adaptation,
or open-ended evolution from either CLIP or DINO.
