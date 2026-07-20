# Cross-system scientific-state result v0.1

## Outcome

The first clean cross-system development smoke passed. EvoGrid and Alien Garden
exported different scientific systems through the same `.alifetraj` v0.1
contract, and the metric project validated and scored both without importing
Alien Garden code or reading rendered images.

This establishes a working scientific-data bridge and a generic state-change
descriptor. It does not establish a shared adaptation, evolution, or
open-endedness metric.

## Clean execution

| Check | Result |
|---|---:|
| Source commit | `30d233db440bfe52085d6270e8a94a5f7589c0c2` |
| Source dirty | `false` |
| Root metric-project tests | 115 passed |
| Alien Garden tests | 50 passed |
| Root package build | Passed |
| Alien Garden package build | Passed |
| Exchange artifacts | 2 / 2 validated |
| Cross-system development gates | 4 / 4 passed |
| Metric errors | 0 |

## Shared artifacts and scores

| Source | Condition | Scientific shape | Artifact SHA-256 | Score |
|---|---|---|---|---:|
| Alien Garden | Dynamic consumable resource, seed 101 | `[5, 2, 128, 128]` | `2efaab9e7d0e2dcc7807b7fe44c9231949a914259a371df1ce064f692ad82873` | 0.049966 |
| EvoGrid | Evolving baseline, seed 101 | `[128, 16, 24, 24]` | `38c251914a9cd49be9ec5f3acd9158930eca63ff3a69cc071a1e60c4d7abb0dc` | 0.007141 |

The scientific shape is `[saved time, channel, vertical position, horizontal
position]`. The score values summarize within-run change. They are not an
across-system ranking because the two systems have different physics, time
sampling, channel meanings, and world sizes.

## Representation defenses

The development tests demonstrate that:

- multiplying every density by 37 leaves the score unchanged;
- reversing channel order leaves the score unchanged;
- an unchanged scientific trajectory scores exactly zero;
- changing only visual data cannot affect the artifact because visual members
  are forbidden;
- an extra ZIP member is rejected;
- writers refuse to overwrite an existing artifact; and
- state, environment, configuration, event, and complete-container hashes are
  checked before scoring.

## Alien Garden condition observation

The visible two-seed resource cohort showed that ordinary Flow-Lenia motion
dominates the generic scalar:

| Condition | Seed 101 | Seed 202 |
|---|---:|---:|
| Uncoupled control | 0.049963708 | 0.049392267 |
| Inert resource | 0.049963708 | 0.049392267 |
| Static consumable resource | 0.049965729 | 0.049394417 |
| Dynamic consumable resource | 0.049965919 | 0.049394633 |

The control and inert conditions tie exactly because their matter trajectories
are identical. Coupling changes the score consistently but only by about two
millionths. This visible observation is too small and too development-exposed
to become an adaptation threshold.

## Preserved evidence

- Contract: `alien_garden/integration/trajectory_exchange_v0.1.json`
- Contract explanation: `alien_garden/integration/README.md`
- Scientific protocol: `docs/cross_system_state_protocol_v0.1.md`
- Exchange artifacts:
  `artifacts/cross-system-exchange-v0.1-30d233d/`
- Generated report:
  `artifacts/cross-system-state-smoke-v0.1-30d233d/report.md`
- Machine-readable summary:
  `artifacts/cross-system-state-smoke-v0.1-30d233d/summary.json`
- Summary SHA-256:
  `0439473b562a19f005435769c8f1be8c7fe893d642e2fac4747394143feb1c51`

## Next sprint

Build a paired causal comparison rather than comparing raw scores between
substrates. The next development lane should measure each treatment against its
own matched control, verify identical pre-intervention prefixes, and red-team
checkpoint removal, event falsification, environment/state mismatch, channel
merging, and spatial scrambling. Only after those rules are frozen should a new
future-beacon cross-system qualification run begin.
