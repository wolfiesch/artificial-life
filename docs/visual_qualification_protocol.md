# Beacon-derived visual qualification protocol

Freeze: `visual-qualification-freeze-v0.1`

## What this lane is

This lane tests the complete frozen visual-robustness harness on world
configurations that could not be chosen after seeing their results.

```text
freeze code, bounds, models, thresholds, and target beacon round
                              |
                              v
                  commit before round exists
                              |
                              v
              drand publishes unpredictable value
                              |
                              v
        derive every configuration and seed mechanically
                              |
                              v
              run once without replacing cases
```

The control mechanism is the drand League of Entropy quicknet beacon. The exact
future round was committed before publication. Its value deterministically
selects every world parameter and seed.

This is a **public-beacon-derived, tuning-withheld qualification**. It is stronger
than choosing another local seed after looking at development results. It is not
collaborator-hidden, because the manifest becomes inspectable after derivation,
and it is not sealed confirmation.

## Frozen contract

The machine-readable contract is
`configs/qualification/visual_v0.1_freeze.json`. It freezes:

- the byte hashes of the appearance, DINOv2, and CLIP declarations;
- `appearance-v0.2` and all 12 transform parameters;
- DINOv2 and CLIP model revisions, preprocessing, metric versions, and score
  direction;
- EvoGrid version and the 16 sampled generations;
- the parameter choices available to the beacon-derived generator;
- 24 independent world configurations and two seeds per configuration;
- configuration-first averaging; and
- the mild-nuisance and alternate-renderer policy thresholds.

The freeze manifest's Git commit time must precede the target beacon round's
scheduled publication time. The qualification runner checks this automatically.

## External randomness record

The declared drand quicknet chain has a three-second period. The frozen fetcher
requires the exact target round from three HTTPS relays:

- `api.drand.sh`;
- `api2.drand.sh`; and
- `drand.cloudflare.com`.

All three round numbers, signatures, and randomness values must match. The
runner also checks that the reported randomness equals `SHA256(signature)`.
This implementation does not independently perform the BLS signature pairing
check, so that limitation remains explicit in every beacon record.

## Cohort derivation

SHA-256 domain separation turns the beacon value into parameter choices. The
available values were checked on synthetic development randomness before the
freeze. After the freeze:

- duplicate parameter vectors are skipped deterministically before simulation;
- no case is removed for weak adaptation, surprising metric scores, or failed
  robustness;
- seed collisions fail the run instead of triggering a replacement; and
- the derived manifest records `performance_based_filtering: false`.

Each of the 24 configurations produces two evolving EvoGrid trajectories. Scores
are averaged across those two seeds before the configuration enters the rank and
effect analysis. Thus, 24 configurations—not 48 seeded executions or hundreds
of rendered frames—are the independent units.

Each source receives all 12 renderings:

| Quantity | Count |
|---|---:|
| Independent configurations | 24 |
| Seeds per configuration | 2 |
| Source trajectories | 48 |
| Renderings per source | 12 |
| Visual trajectories | 576 |
| DINO/CLIP metric results | 1,152 |
| Paired configuration means per metric-transform comparison | 24 |

## Two-step run

After the target round has been published:

```bash
uv run amst-fetch-qualification-beacon \
  --freeze configs/qualification/visual_v0.1_freeze.json \
  --output artifacts/visual-qualification-beacon-v0.1

uv run amst-visual-qualification \
  --freeze configs/qualification/visual_v0.1_freeze.json \
  --beacon artifacts/visual-qualification-beacon-v0.1/beacon.json \
  --output artifacts/visual-qualification-v0.1 \
  --device mps
```

Both output directories are immutable.

## Pass boundaries

Experiment-integrity gates and scientific policy results remain separate.

- An experiment gate failure means the qualification run itself is invalid.
- A frozen policy failure means the metric was not robust under that declared
  rendering comparison.
- Passing this public qualification still does not authorize a hidden or sealed
  capability claim.

No result from this lane may be used to adjust v0.1 and then still be described
as v0.1 qualification. Any revision requires a new version, a new freeze, and a
new future beacon round.
