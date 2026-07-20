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

EvoGrid v0.2 stores `configuration_id` and the complete `world_config` inside
metadata. The run ID also includes the configuration, condition, and seed so two
worlds cannot silently overwrite one another.

## Causal label values

- `present`: supported by a declared causal test.
- `absent`: ruled out by construction or a declared causal test.
- `unknown`: the evidence is inconclusive.
- `not_applicable`: the property is not meaningful for this fixture.

## Metric result status

- `ok`: the adapter produced a valid score.
- `unsupported`: required source evidence was not present.
- `error`: infrastructure or adapter failure. This blocks the smoke gate.

## Paired analysis

Development-cohort runs write `paired_analysis.json`.

| Field | Meaning |
|---|---|
| `independent_unit` | Always `world_configuration` in EvoGrid v0.2 |
| `seed_values` | Raw positive, control, and paired-difference values for each matched seed |
| `canonical_delta` | Difference after normalizing the metric direction so positive means the first-named condition scored higher |
| `median_canonical_delta` | Median of the 12 configuration-level mean differences |
| `median_hierarchical_bootstrap_95_interval` | Interval from resampling configurations, then seeds within configurations |
| `exact_two_sided_sign_flip_p` | Exact paired randomization result over configuration means |
| `holm_adjusted_p` | Family-wise adjustment across every measure included in that comparison |

A positive metric delta does not automatically mean the metric detects
evolution. The causal reference is reported alongside the proxies precisely so
their behavior can be compared rather than assumed.

## MODES profiles

Runs with `--include-modes` write `modes_profiles.json` for every trajectory with
explicit genealogy.

| Field | Meaning |
|---|---|
| `filter_length_generations` | How far the evaluator looks ahead for descendants; 8 in v0.1 |
| `resolution_generations` | Spacing between evaluated root generations; 1 in v0.1 |
| `observation_times` | Root generations whose descendants survived the filter |
| `change` | Per-time count of persistent genome values absent from the previous persistent set |
| `novelty` | Per-time count of persistent genome values never previously admitted |
| `ecology` | Per-time Shannon entropy of persistent genome counts |
| `complexity` | Per-time maximum of the declared component-complexity function |
| `persistent_component_counts` | Exact genome counts after tracing descendants back through the genealogy |

## Appearance variants

Appearance-only variants retain the source state, event, lineage, sampling, and
label evidence. Their metadata adds:

| Field | Meaning |
|---|---|
| `source_run_id` | Canonical trajectory from which the rendered variant was derived |
| `source_state_sha256` | Required raw-state identity check |
| `source_frame_sha256` | Canonical frame hash before the appearance change |
| `source_event_sha256` | Event evidence that must remain unchanged |
| `source_lineage_sha256` | Genealogy evidence that must remain unchanged |
| `appearance_only` | Declares that no simulator or causal data changed |
| `appearance_transform` | Complete transform ID, family, and parameters |

Visual-robustness runs write `transform_analysis.json`, containing paired score
changes, standardized change, maximum absolute change, and rank correlation for
each metric-transform combination.
