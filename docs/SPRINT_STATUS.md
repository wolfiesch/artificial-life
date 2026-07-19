# Sprint status

Updated: July 19, 2026

## Exists today

| Component | Status | Evidence |
|---|---|---|
| Research and benchmark protocol | Complete for v0.1 planning | `research/METRIC_RED_TEAM_RESEARCH_PLAN_2026.md` |
| Tier-0 smoke fixtures | Passing | Five deterministic trajectories; 10/10 artifact gates |
| Cheap metric adapters | Passing | Entropy, compression, handcrafted visual placeholder |
| Missing-input handling | Passing | Lineage-only probe returns `unsupported`; adapter crashes are recorded as `error` |
| Immutable artifacts and provenance | Passing | Array hashes, manifest hashes, Git revision, clean/dirty state, overwrite refusal |
| EvoGrid positive condition | Development-qualified | Reproduction, heredity, mutation, reward-linked selection, and common-garden adaptation pass across five seeds |
| Six causal ablations | Development-qualified | All declared label vectors pass across five matched seeds |
| ASAL temporal formula | Upstream parity passed | Five JAX-generated golden cases at the audited upstream revision |
| DINOv2 visual adapter | Development-qualified | Exact model revision, MPS execution, cache provenance, and Tier-0 gates pass |

## Built in the current sprint

- Initialized the local Git repository and pinned Python 3.13 dependencies with `uv`.
- Implemented the canonical trajectory, event, lineage, manifest, and metric-result schemas.
- Built the smoke runner, Markdown report, machine-readable scores, and evaluator self-tests.
- Built EvoGrid with a resource shift at step 48 and full parent-child event logging.
- Added `no_mutation`, `broken_heredity`, `neutral_selection`, `genotype_decoupled`, `high_churn`, and `frozen` controls.
- Added within-generation shuffled-parent heredity testing, reward/descendant selection testing, and the common-garden adaptation assay.
- Added the exact ASAL temporal formula and an isolated ARM-native JAX parity environment.
- Added pinned DINOv2 inference on MPS and scored all 35 EvoGrid development trajectories.

## Development observations, not conclusions

- Broken heredity and high neutral churn scored above genuine adaptation on entropy and compression.
- Raw lineage-event count was identical across every reproducing condition.
- DINOv2 scored the evolving condition highest in this toy renderer, but also scored a palette-cycling rendering above its raw-state-identical fixed-palette pair.
- These are fixture-development results. They have not passed the hidden or sealed lanes and must not be presented as confirmatory findings.

## Planned next

1. Freeze a 12-configuration development cohort rather than relying on only seed variation.
2. Add the first paired causal-discrimination statistics: `evolving` versus `broken_heredity` and `neutral_selection`.
3. Add the upstream ASAL/CLIP encoder in its isolated environment.
4. Add alternate-renderer and mild appearance-transform pairs.
5. Add the Python MODES subset for explicit genealogy data.
6. Only then begin direct optimization attacks.

## Not built yet

- ASAL's CLIP encoder;
- MODES subset;
- MSPD implementation;
- Flow-Lenia fixtures;
- externally controlled hidden qualification or sealed confirmation;
- direct metric-optimization attacks;
- confirmatory statistics or publication claims.
