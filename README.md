# ALife Metric Stress Test

This repository is the implementation of the metric red-team research plan in
[`research/METRIC_RED_TEAM_RESEARCH_PLAN_2026.md`](research/METRIC_RED_TEAM_RESEARCH_PLAN_2026.md).

The benchmark asks what an artificial-life metric's score actually supports. It
does not produce a universal open-endedness score.

## Current checkpoint

The v0.1 smoke gate contains five deterministic trajectories:

- a static state;
- a fixed moving pattern without evolution;
- the same moving raw states rendered with a changing palette;
- the same moving pattern until a fixed rule switch causes extinction;
- seeded independent noise.

It evaluates three cheap metrics—raw-state entropy, compression resistance, and
a deterministic handcrafted visual-novelty placeholder—and confirms that
lineage-only measurements refuse trajectories without genealogy.

## Run it

```bash
uv sync
uv run pytest
uv run amst-smoke --output artifacts/smoke-v0.1
```

The output folder is intentionally immutable: the runner refuses to overwrite a
non-empty directory. Each fixture includes states, sampled frames, and a manifest
with hashes. The top-level folder includes machine-readable scores and a Markdown
report.

## Scientific boundary

The handcrafted visual metric is an interface and adversarial-test placeholder.
It is not a substitute for CLIP, DINO, or ASAL and must never be described as a
foundation-model result.

## EvoGrid causal fixture

The second local gate adds a 24 x 24 evolutionary population and six matched
ablations. It records every birth and parent-child genome relationship, tests
heredity against within-generation shuffled parents, measures reward-linked
descendant counts, and compares ancestral and evolved populations in the same
post-shift environment.

```bash
uv run amst-evogrid --output artifacts/evogrid-pilot --seeds 101 202 303
```

See [`docs/evogrid_protocol.md`](docs/evogrid_protocol.md) for the deliberately
narrow label definitions and non-claims.
