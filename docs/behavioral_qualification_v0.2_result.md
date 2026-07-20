# Behavioral qualification v0.2 result

## Outcome

Behavioral metrics v0.2 passed their first public-beacon-derived,
tuning-withheld qualification. All 18 frozen gates passed on a cohort whose
worlds and seeds were unknowable when the metric code, parameter ranges, gates,
and target beacon round were committed.

This supports generalization within the declared EvoGrid parameter range. It is
not collaborator-hidden or sealed confirmation, does not test another
artificial-life system, and does not establish open-ended evolution.

## Freeze and external randomness

| Field | Preserved value |
|---|---|
| Freeze commit | `7cab3b6639d9d436e060c858579424dadf7df88f` |
| Freeze commit time | `2026-07-20T06:44:07Z` |
| Target drand round | `30575760` |
| Target publication time | `2026-07-20T06:57:24Z` |
| Freeze-to-beacon lead | 797 seconds |
| Beacon randomness | `a3a07204fab9a121dc6882b6376e14248b034b8e0f07ad8a4aa1e5a5d47c536d` |
| Beacon receipt SHA-256 | `ed5ed280faf5a012e1224a358c620a4af41ba9a1b464ebd5b3770832ceb3f56a` |

Three independent HTTPS relays returned the same round, signature, and
randomness. The fetcher also confirmed that the randomness equals the SHA-256
of the signature. Independent BLS verification remains outside this protocol.

## Frozen run

| Item | Result |
|---|---:|
| World configurations | 16 |
| Seeds per configuration | 2 |
| Causal conditions | 7 |
| Trajectories | 224 |
| Metric results | 448 |
| Successful metric results | 448 / 448 |
| Frozen gates | 18 / 18 |
| Failed gates | 0 |

The run used a detached, clean checkout of the freeze commit on an Apple Silicon
Mac. The package built successfully, the complete checkout passed 110 tests,
and the qualification itself required no server-grade hardware.

## Mean qualification scores

| Condition | State dynamics novelty | Adaptive response |
|---|---:|---:|
| Evolving | 0.088535 | 0.883705 |
| Broken heredity | 0.058722 | 0.000722 |
| Frozen | 0.000000 | 0.000000 |
| Genotype decoupled | 0.068048 | 0.063226 |
| High churn | 0.059247 | -0.000475 |
| Neutral selection | 0.066699 | 0.055782 |
| No mutation | 0.059687 | 0.000020 |

## Strict global boundaries

The frozen gate compared the weakest evolving trajectory with the strongest
non-evolving control anywhere in the new cohort:

| Metric | Weakest evolving | Strongest control | Safety margin |
|---|---:|---:|---:|
| State dynamics novelty | 0.083259 | 0.073210 | 0.010049 |
| Adaptive response | 0.861098 | 0.169637 | 0.691461 |

Both margins remained positive. The state margin was about `0.00819` in the
visible v0.2 red-team search and is `0.01005` here. That is reassuring within
EvoGrid, but the gap is still small enough to remain a priority for adversarial
testing. The adaptive margin remains much larger.

## Integrity audit

- Every world configuration has its own SHA-256 commitment.
- Every trajectory manifest binds its scientific states, events, lineage,
  configuration, cohort commitment, and source revision.
- All 224 trajectory manifests and scientific-array hashes were independently
  reloaded and revalidated after the run.
- No world, seed, condition, or result was removed or replaced.
- Cohort manifest SHA-256:
  `8743482cb47c934e8e0e824fc65af544110a35aba67004d4e1227cf266bf551a`
- Qualification summary SHA-256:
  `456c508d86f1d2c530319c28948bd0955856036c9436ccdbb4ebdefdd8c30c99`

## Preserved evidence

- Protocol: `docs/behavioral_qualification_v0.2_protocol.md`
- Freeze: `configs/qualification/behavioral_v0.2_freeze.json`
- Beacon receipt:
  `artifacts/behavioral-qualification-beacon-v0.2-7cab3b6-r30575760/`
- Qualification artifact:
  `artifacts/behavioral-qualification-v0.2-7cab3b6-r30575760/`
- Generated report:
  `artifacts/behavioral-qualification-v0.2-7cab3b6-r30575760/report.md`
- Machine-readable summary:
  `artifacts/behavioral-qualification-v0.2-7cab3b6-r30575760/summary.json`
- Derived cohort:
  `artifacts/behavioral-qualification-v0.2-7cab3b6-r30575760/cohort_manifest.json`
- Per-trajectory metric results:
  `artifacts/behavioral-qualification-v0.2-7cab3b6-r30575760/scores.json`

## Next boundary

Do not tune v0.2 against this now-visible qualification cohort and then reuse it
as confirmation. The next stronger evidence should come from a different
artificial-life system with a shared state representation, followed by a new
freeze and future beacon. A collaborator-held or sealed lane would add a
stronger control than another public-beacon EvoGrid run.
