# First Garden Expedition v0.2

This sprint ran Alien Garden's first full, equal-budget comparison between the
archive-guided search and an independently seeded random search. It also built a
browser archive and deterministic evidence stills for a six-pattern shortlist.

## Proof boundary

These are persistent, replayable Flow-Lenia patterns. Their shapes and movement
can be measured, but this run does **not** establish organisms, reproduction,
heredity, adaptation, or open-ended evolution.

## Frozen run

| Field | Value |
|---|---|
| Expedition | `f441e49cbeb6cf3a936f737fd55143a4ee12ecea7ecb5de3d73ee101276a46a5` |
| Source revision | `45d171af1f1b5015358d48aa3a4e5beee61da599` |
| Scoped source-tree SHA-256 | `d5a16fa76debf28b4dcf90393a916c3655e71a4ec97df1a7b218c21ab5df296e` |
| Budget | 96 guided and 96 random candidates |
| Retained | 24 guided and 24 random candidates |
| Failed or skipped | 0 |
| Engine | Flow-Lenia on the optimized NumPy backend |

The report's `source_dirty` flag is true because it observes the enclosing Git
repository, which had unrelated root-project files. The Alien Garden source used
by the run was committed at the revision above, and the report records a scoped
hash covering the package source and browser assets.

Run command:

```text
uv run alien-garden benchmark-explorer \
  --config configs/default_expedition.json \
  --reference-case configs/reference_world.json \
  --output artifacts/first-garden-expedition-v0.2
```

## Result

| Retained-archive measurement | Guided | Random | Guided minus random |
|---|---:|---:|---:|
| Descriptor diversity | 0.1814 | 0.1016 | **+0.0798** |
| Parameter diversity | 0.7041 | 0.5650 | **+0.1391** |
| Mean novelty | 0.0633 | 0.0586 | +0.0047 |
| Mean composite score | 0.3437 | 0.3465 | -0.0029 |
| Mean visual-interest heuristic | 0.5482 | 0.5678 | -0.0196 |
| Mean pattern stability | 0.9568 | 0.9748 | -0.0180 |
| Clusters represented | 3 | 3 | 0 |

The archive-guided search spread across the measured descriptor space and input
parameter space more than random search in this single paired run. It did not
improve the mean composite or visual-interest heuristic. These signs are
descriptive evidence from one seeded comparison, not a statistical discovery
claim.

Timing is descriptive too: the guided arm took 347.3 seconds and the random arm
took 334.4 seconds. They ran sequentially with uncontrolled cache state, so this
does not support a performance difference claim.

## Evidence checks

| Check | Result | Boundary |
|---|---|---|
| Retained artifact validation | 24/24 in each arm | Validates saved artifacts and all 120 retained checkpoints per arm |
| Exact replay | Passed | One source-bound guided candidate on the optimized backend |
| Deterministic render | Passed | Repeated local offline render of one guided candidate |
| Optimized/reference agreement | Maximum field difference `0.0`; passed `rtol=1e-6`, `atol=1e-7` | One generated candidate, on this machine; not cross-platform parity |
| Guided archive SHA-256 | `033362f5ba5b60456958e082cf29079a9ba88e3d16a1d7c54c273ba4c3815ef9` | Identifies the retained guided archive |
| Random archive SHA-256 | `5be8b1be222ecde3bd9b9ed0b1d8b5ad886736ae8ad42b410fcbc552c7ed7b30` | Identifies the retained random archive |

The machine-readable report is
`artifacts/first-garden-expedition-v0.2/benchmark.json`. Its replay, renderer,
and backend evidence live beside it under `evidence/`.

## Six-pattern shortlist

The shortlist is intentionally varied rather than simply taking the six highest
composite scores.

| Candidate | Why it was selected | Cluster / behavior bin |
|---|---|---|
| `589c1e3f03fc…` | Highest composite and novelty; useful boundary case | `cluster-03-01` / `motion-01-shape-07` |
| `8e0da168415a…` | Strong segmented loop with relatively high activity | `cluster-03-01` / `motion-02-shape-08` |
| `0a6e6cf66e56…` | Quiet, stable texture-like contrast case | `cluster-03-00` / `motion-00-shape-08` |
| `957d20e5b70a…` | Highest visual-interest heuristic in the archive | `cluster-03-01` / `motion-02-shape-08` |
| `89bc521e85b5…` | Highest temporal activity and contrast; the only `03-02` cluster member | `cluster-03-02` / `motion-02-shape-08` |
| `627aeee37fe0…` | Largest measured center displacement | `cluster-03-01` / `motion-02-shape-08` |

Each selected run has a one-frame, 1280×720 deterministic capture at simulation
step 512 under `output/first-garden-shortlist-v0.2/`. Every capture includes a
manifest with the source artifact hash, state hash, tour hash, and PNG hash. The
shared recipe is `configs/shortlist_capture.json`.

## Human-facing outputs

- Full explorer: `output/first-garden-expedition-v0.2/`
- Desktop archive screenshot:
  `output/playwright/first-expedition/final-gallery-desktop.png`
- Desktop microscope screenshot:
  `output/playwright/first-expedition/final-microscope-desktop.png`
- Generated visual target: `docs/design/expedition-explorer-mockup-v1.png`

Serve the explorer from the ignored output directory:

```text
python3 -m http.server 8765 --bind 127.0.0.1 --directory output
```

Then open `http://127.0.0.1:8765/first-garden-expedition-v0.2/`.

## Verification and the root qualification freeze

| Check | Result |
|---|---|
| Alien Garden tests | 71 passed |
| Alien Garden lint and formatting | Passed |
| Alien Garden spelling check | Passed |
| Alien Garden source and wheel builds | Passed |
| Root tests unrelated to the old freeze | 139 passed |
| Root cross-system freeze-integrity test | 1 expected failure |

The single root failure is
`test_committed_cross_system_freeze_matches_runtime_and_future_round`. That test
correctly reports that nine Alien Garden file hashes no longer match an older,
externally timed qualification freeze. Several were mechanically formatted and
the CLI was extended during this work. Updating that freeze would create a new
metric-project qualification round, so it is intentionally left untouched and
must not be described as a green historical freeze.

## Next scientific step

The current world has no resource field, so it cannot test competition,
metabolism, reproduction, or inheritance. The next sprint should introduce one
bounded resource field and a simple uptake cost, define explicit reproduction
and heredity observations, then rerun the same equal-budget and replay discipline
without calling a visual pattern an organism.

That follow-up is now complete as a bounded first pilot. Resource capacity,
shared matter cost, complete matter accounting, and conservative split
observations were added in Alien Garden v0.4.0. The result and its narrow proof
boundary are recorded in `ecology_lineage_sprint_v0.2.md`. Reproduction and
heredity remain unestablished because the world still lacks localized inherited
information and a validated persistent identity rule.
