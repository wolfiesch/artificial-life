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

