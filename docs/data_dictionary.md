# Data dictionary

## Trajectory bundle

| Field | Meaning |
|---|---|
| `run_id` | Content-stable identifier for one generated trajectory |
| `fixture_id` | Fixture family name |
| `condition_id` | Specific intervention or rendering condition |
| `seed` | Seed controlling every stochastic state transition |
| `states` | Canonical physical state, shaped `[time, height, width]` in the smoke suite |
| `frames` | Derived RGB samples, shaped `[sample, height, width, 3]` |
| `sample_steps` | Source state indices used for `frames` |
| `events` | Optional aggregate or individual event records |
| `lineage` | Optional parent-child data; absent in all smoke fixtures |
| `labels` | Causal-property statuses known from construction or tests |
| `metadata` | Generator, renderer, intervention, and version information |

## Causal label values

- `present`: supported by a declared causal test.
- `absent`: ruled out by construction or a declared causal test.
- `unknown`: the evidence is inconclusive.
- `not_applicable`: the property is not meaningful for this fixture.

## Metric result status

- `ok`: the adapter produced a valid score.
- `unsupported`: required source evidence was not present.
- `error`: infrastructure or adapter failure. This blocks the smoke gate.
