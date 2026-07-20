# Metric implementation notes

## ASAL historical score

The formula adapter matches `SakanaAI/asal` commit
`677ba0ea4d3b3ca78273c9906c6e84d2b1481ce7`.

For normalized embeddings `z`, upstream ASAL computes:

```text
similarity = z @ z.T
prior_only = lower_triangle(similarity, diagonal excluded, fill = 0)
raw_score = mean(row_max(prior_only))
```

Lower raw score means more historical visual novelty. AMST also reports
`1 - raw_score` as a clearly labeled higher-is-more view.

Because excluded entries are filled with zero:

- the first frame always contributes zero to the upstream raw score;
- negative similarities can be clipped by the fill zeros;
- the higher-is-more view of an identical `T`-frame sequence is `1/T`, not zero;
- results with different frame counts must not be compared directly.

AMST preserves this behavior for parity. A future alternative formula may remove
the baseline, but it must use a different metric ID.

## ASAL CLIP adapter

- Upstream model name: `openai/clip-vit-base-patch32`
- AMST model revision: `3d74acf9a28c67741b2f4f2ea7635f0aaf6f0268`
- Upstream encoder backend: `FlaxCLIPModel` with Transformers 4.47.1
- Routine benchmark backend: `CLIPModel` with Transformers 5.14.1
- Representation: normalized 512-dimensional image projection
- Preprocessing: convert uint8 RGB to 0–1, bilinear resize to 224 x 224, then apply the upstream CLIP channel mean and standard deviation
- Temporal formula: exact ASAL historical score, displayed with higher-is-more direction

The audited ASAL source specifies the model name but does not pin its Hugging
Face repository revision. AMST pins the revision above as an explicit additional
reproducibility constraint.

Two deterministic golden sequences cover native 224 x 224 input and the resize
path. Against the isolated Flax reference, both CPU and MPS PyTorch inference
reached minimum embedding cosine similarity above 0.9999997 and final score error
at or below `5.97e-8`.

Transformers 5 returns a structured image-model output where Transformers 4
returned the projected tensor directly. The adapter explicitly selects the
projected `pooler_output`; a regression test covers both API forms.

## DINOv2 adapter

- Model: `facebook/dinov2-base`
- Revision: `f9e44c814b77203eaa57a6bdbbd535f21ede1415`
- Representation: normalized class token for every sampled rendered frame
- Temporal formula: exact ASAL historical score, displayed with higher-is-more direction
- Preferred local device: Apple MPS, with CPU fallback

The embedding cache key binds the model ID, exact revision, frame hash, and
processor implementation. Each cache file records the device, Torch version, and
Transformers version used to create it.

The adapter supports claims about DINO-rendered trajectory novelty only. It does
not support heredity, selection, adaptation, or open-ended evolution claims.

## Exact-set MODES subset

- Paper: `10.1162/artl_a_00280`
- Audited C++ reference commit: `5171c8713e2fcba9dd58b5b77abefe7529050f1d`
- Persistence window: 8 generations
- Observation spacing: 1 generation
- Component: exact genome value on a persistent organism lineage
- Scalar benchmark summary: arithmetic mean of the per-time values

The historical implementation used a Bloom filter for the permanent novelty
history, with a declared false-positive probability of 0.0001. That saves memory
but can conservatively call a new component old. This small Python subset uses an
exact hash set, so its analytic fixtures have no approximate membership errors.

Change and novelty count unique genome values. Ecological diversity is Shannon
entropy over the genome counts among the surviving lineage roots. Complexity is
the largest value returned by a named user-supplied function. EvoGrid contains
one informative categorical genome locus, so its declared complexity is exactly
1 in every supported observation. This is a plumbing check, not complexity
growth.

The adapter requires non-overlapping generations and complete parent-child
records. It returns `unsupported` when genealogy is absent or shorter than the
filter window, and `error` when a purported ancestry chain is malformed.
