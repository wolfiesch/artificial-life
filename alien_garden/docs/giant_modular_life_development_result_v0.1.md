# Giant Modular Life — development result v0.1

## Outcome

The first Giant Modular Life development checkpoint is implemented end to end:

1. an additive 256×256, three-channel, multi-scale Flow-Lenia case;
2. deterministic single- and multi-patch initialization contracts;
3. a six-axis complexity descriptor and quality-diversity index;
4. explicit anti-gaming gates;
5. a bounded 16-candidate expedition;
6. a predeclared 512×512 Colossus scale trial whose initial state is the exact
   2× nearest-neighbor expansion of the selected 256×256 state.

This is a development result, not a frozen qualification. It establishes that
the larger search, measurement, selection, scale-up, artifact, and rendering
path works. It does not establish an organism or the spontaneous emergence of
biological modules.

## Implemented contracts

| Contract | Version | Result |
|---|---|---|
| Capacity case | `giant_modular_three_channel_v0.1` | 256×256, three channels, six kernels, effective radii 8–32 cells, seven golden checkpoints |
| Initialization | `uniform_random_patches` | One or more normalized patch centers; optional integer cell scale for exact spatial expansion |
| Complexity descriptor | `alien-garden-complexity-descriptor-v0.2` | Six normalized raw-state axes plus named gates and full proof boundary |
| Complexity index | `alien-garden-complexity-index-v0.1` | Hash-bound records and separate extent, structure, and dynamics archive cells |
| Colossus trial | `alien-garden-colossus-trial-v0.1` | Predeclared top eligible candidate scaled from 256×256 to 512×512 |

The six descriptor axes are macro extent, module-diversity proxy, multi-scale
richness, regional channel differentiation, coordinated dynamics, and temporal
sustainment. The UI-only `large_coordinated_interest` value is zero unless all
gates pass and is explicitly not called a complexity or life score.

## Red-team correction retained

The first four single-patch candidates exposed a metric failure. Two smooth
rectangular patches passed the initial activity gates because coherent internal
smoothing looked coordinated. A nontrivial-geometry gate based on periodic
boundary shape was added before any Colossus promotion. Re-indexing the same
four runs reduced the eligible count from two to zero.

The failure remains part of the development record. It is the reason the
descriptor thresholds and formulas in this result must not be described as
preregistered or qualified.

The same single-patch capacity world remained visibly tied to its rectangular
initial footprint even after a separate 256-step probe. The search
representation was therefore expanded to five nearby activation patches. That
scaffold creates the broad four-lobed starting geometry; the later persistence
of that geometry is not evidence that modularity emerged from an unstructured
seed.

## Bounded multi-patch expedition

The development expedition evaluated 16 candidates and retained all 16 before
indexing:

| Measurement | Observed value |
|---|---:|
| Evaluated and indexed | 16 |
| Passed all development gates | 10 |
| Occupied archive cells | 8 |
| Comparable normalized checkpoint schedules | yes |
| Source archive SHA-256 | `e62c4ad7e7ae5c49822eabbb4d85674ec89df1d22ce670f1087fc3057dccfbba` |
| Complexity index SHA-256 | `753978231bde3f8521c73244cdf76db69428dbcdaee173bb07fc7e369a55ea09` |

Candidate `285a476de9ef…` was selected by the declared rule: highest
`large_coordinated_interest` among candidates passing every gate in the bound
16-candidate index.

| Selected-candidate axis | 256×256 value |
|---|---:|
| Macro extent | 0.14922 |
| Module-diversity proxy | 0.05050 |
| Multi-scale richness | 0.84995 |
| Regional channel differentiation | 0.00130 |
| Coordinated dynamics | 0.88499 |
| Temporal sustainment | 0.95540 |
| Large coordinated interest | 0.9207 |

The near-zero channel-differentiation value is important negative evidence:
three channels exist, but this run does not show meaningful spatial channel
specialization under the current measurement.

## First Colossus trial

The selected candidate was scaled to 512×512 by doubling world dimensions,
kernel radius, and activation-patch size. The builder replaced the generated
case seed with the actual named initialization seed recorded by the source run,
quantized patch centers to the source grid, and expanded each source activation
cell to an exact 2×2 block.

The scaled checkpoint-zero array is bitwise equal to
`source.fields.repeat(2, y).repeat(2, x)`. This prevents a new random draw from
being mistaken for a scale comparison.

| Axis | 256×256 source | 512×512 trial | Delta |
|---|---:|---:|---:|
| Macro extent | 0.14922 | 0.13874 | -0.01048 |
| Module-diversity proxy | 0.05050 | 0.05625 | +0.00574 |
| Multi-scale richness | 0.84995 | 0.95355 | +0.10360 |
| Regional channel differentiation | 0.00130 | 0.00065 | -0.00065 |
| Coordinated dynamics | 0.88499 | 0.85871 | -0.02627 |
| Temporal sustainment | 0.95540 | 0.92777 | -0.02764 |

The candidate remained a coherent four-lobed pattern through step 64. The
trial has four times as many scientific cells and twice the linear resolution,
but approximately the same normalized body scale. It is therefore a larger
discretized candidate, not evidence of biological growth or a larger evolved
individual.

## Hash-bound artifacts

| Item | SHA-256 |
|---|---|
| 256×256 capacity case | `3bd5438d3e23b84ae40e1c0b9974fbbdf60ee68bcde238a22635d16b3a7b9564` |
| Expedition specification / ID | `7924b3d41d58c6df4897a7db1d2f813080a19531a2cdbd087c69f16db2df59ea` |
| Selected source case | `6936b82e8b562f98d0688e9f6b2a793ec83e9d14cc43617bb3f96a8cfd69e214` |
| Selected source run | `bf20929d3d7940b1eeb3078347e7c3efdc37fad173947b3415bb0d643ba761a4` |
| Selected descriptor | `f1b6fa0417bb5e7b86ca49b4c3b84aa425b3a464433541087a8e5ff7fb4f9af7` |
| Tracked 512×512 Colossus case | `cd0985edf6710a2f4b1309a954eabf5e6b2631f7ca86de3473be148f7a1e001b` |
| Exact Colossus trajectory artifact | `d1a6d90283f1290a17f5e24c6889a0dbedf6b16360aa294af162da26b6c5e6f7` |

Generated development data remains ignored under
`artifacts/giant-modular-sprint2-multipatch-v01/`. The 16-candidate Living
Explorer and 512×512 stills remain ignored under `output/`.

## Proof boundary

The result supports deterministic larger-world execution, deterministic
multi-patch initialization, raw-state descriptor computation, explicit
development gates, bounded post-search indexing, predeclared candidate
selection, and an exact-initial-state spatial scale trial.

It does not support biological modules, organs, organismhood, spontaneous
development, regeneration, reproduction, fitness, adaptation, selection,
evolution, intelligence, or open-endedness. The five-patch scaffold contributes
directly to the visible geometry, and the current expedition still uses the
older visual-interest search objective before the new index is applied.

## Next development checkpoint

The first three items below were completed in the staged-search v0.2
development checkpoint:

1. The six-axis descriptor now participates in archive retention and parent
   selection instead of being applied only after the expedition.
2. A fixed-initial-state 27-value rule genotype can vary every source-to-target
   kernel relationship independently.
3. Eligible 64-step archive champions earn frozen 256-step observations, with
   no replacement after promotion outcomes are visible.

The measured result and its negative causal control are recorded in
`giant_modular_staged_search_development_result_v0.2.md`. Holdout seeds,
differentiation-gain gates, a cloned-channel control, and a genotype/search
ablation remain required before another Colossus promotion or comparative
search claim.
