# Cross-system causal development result v0.1

## Outcome

The first clean paired causal-development cohort passed. The same evaluator read
one EvoGrid treatment/control pair and four Alien Garden treatment/control pairs
through the public `.alifetraj` v0.1 boundary. All five pairs passed source,
seed, build, geometry, channel, checkpoint, event/environment, and exact
pre-intervention-prefix checks.

This result establishes a working cross-system **causal-divergence descriptor**.
It does not establish a shared adaptation, evolution, or open-endedness metric.

## Clean verification

| Check | Result |
|---|---:|
| Root implementation commit | `db6e31b137be20078b247b1db9314f466ebda22a` |
| EvoGrid source dirty | `false` |
| Alien Garden source revision | `e5890f94eda795f61d399c5a9475b60670b0e3e0` |
| Alien Garden source dirty | `false` |
| Root tests | 126 passed |
| Alien Garden tests | 50 passed |
| Root package build | Passed |
| Alien Garden package build | Passed |
| Declared causal pairs | 5 |
| Source systems | 2 |
| Repeated scientific payload hash | Exact match |
| Scientific payload SHA-256 | `5da1e7b8dd6b9623cacae04910a7faaccff61f38fe1e747004692a06d7791231` |

The two EvoGrid inputs were generated from a temporary clean worktree so
unrelated untracked files in the main workspace could not mark their provenance
dirty. The earlier pre-commit inputs were preserved in an ignored backup folder.

## Pair results

| Pair | Exact prefix checkpoints | Terminal state divergence | Mean post-change divergence | Terminal environment divergence |
|---|---:|---:|---:|---:|
| EvoGrid evolving vs frozen, seed 101 | 1 | 0.800000000 | 0.623673994 | 0.000000000 |
| Alien static resource vs uncoupled, seed 101 | 3 | 0.000043217 | 0.000039913 | 0.078410867 |
| Alien dynamic resource vs uncoupled, seed 101 | 3 | 0.000160259 | 0.000120340 | 0.049038614 |
| Alien static resource vs uncoupled, seed 202 | 3 | 0.000043588 | 0.000040122 | 0.078121575 |
| Alien dynamic resource vs uncoupled, seed 202 | 3 | 0.000160512 | 0.000120542 | 0.048887205 |

These magnitudes are intentionally **not compared between systems**. EvoGrid's
categorical population and Alien Garden's continuous matter fields have
different physics and meanings. Inside Alien Garden, the dynamic resource
condition caused about four times the mean state divergence of the static
resource condition on both visible seeds. That is a development observation,
not a frozen threshold or an adaptation claim.

## What the evaluator now checks

- treatment and control match the declared source, seed, conditions, engine
  build, time unit, time step, spatial geometry, channels, and checkpoints;
- every pre-intervention state checkpoint is exactly equal;
- EvoGrid event targets match the frozen world configuration and reconstructed
  resource fields;
- Alien Garden resource events form an ordered arithmetic balance chain, use
  the declared resource, and agree with saved environment totals; and
- every output binds both complete artifact hashes plus configuration and event
  hashes.

The descriptor averages exact, channel-total, spatial-total, and two coarser
spatial views. This avoided a flaw found by the visible scramble test: exact
cell distance alone saturated when EvoGrid's evolved channel support no longer
overlapped the frozen starting population.

## Reproduction

After generating the declared `.alifetraj` inputs at the paths in
`configs/cross_system/development_v0.1.json`:

```bash
uv run amst-cross-system-causal \
  --suite configs/cross_system/development_v0.1.json \
  --output artifacts/cross-system-causal-development-v0.1-db6e31b
```

The output directory is immutable. A repeated run must use a new output path.

## Remaining proof boundary

The source-aware checks catch the declared event and environment attacks used so
far, but the full production red-team runner has not yet been built. In
particular, Alien Garden v0.1 exposes aggregate resource-event balances rather
than per-cell resource deltas. The next phase must test whether the planned
environment/state mismatch can be detected without importing private simulator
code. If it cannot, the exchange contract needs an explicit next version or the
qualification gate must remain failed.
