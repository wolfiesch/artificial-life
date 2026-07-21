# Adaptation development result v0.1

## Outcome

Alien Garden now has a deterministic common-garden assay for one inherited
`resource_affinity` difference. The final disclosed q08 development case passes
all nine development gates. It shows a causal, environment-dependent
performance effect in cloned matter with matched resource budgets.

This is **development evidence**, not a frozen unseen qualification. The trait,
environment, and conversion strength were selected after inspecting earlier
failures. The result therefore does not establish adaptation, population
fitness, selection, evolution, organismhood, or biological reproduction.

## What was built

```text
strict .agheredity2 replay
        |
        v
select split 2 at step 165
(its parent was already a prior split child)
        |
        v
isolate one exact child shape
        |
        +------------------------------+
        |                              |
        v                              v
low-affinity packet              high-affinity packet
mobility = 0.5                   mobility = 0.5
affinity = -0.227902             affinity = 0.172098
        |                              |
        +---------------+--------------+
                        |
             +----------+----------+
             |                     |
             v                     v
       neutral home          affinity-active garden
       same resource         same resource
       same geometry         same geometry
             |                     |
             +----------+----------+
                        v
          compare final / initial matter mass
```

The resource engine now accepts an optional, non-negative local demand scale.
Existing callers receive an all-ones scale, so their equations are unchanged.
In this assay, local affinity in `[-1, 1]` maps to demand in `[0, 2]` only when
the environment declares affinity active. The neutral environment forces an
exact scale of one.

The sprint also fixed a real localized-parameter bug. Negative declared values
could not pass through the non-negative matter transporter. Parameter transport
now shifts each value by its declared lower bound, transports that non-negative
quantity, and shifts it back. A real-engine regression test covers the case.

## Source lineage

| Item | Value |
|---|---|
| Source artifact | `artifacts/adaptation-development-v0.1/q08-affinity-source.agheredity2` |
| Artifact SHA-256 | `76b794a9cea3930b30f8025348e7a6e95a117abafec5664fc118e784a4326670` |
| Strict independent replay | Passed |
| Split events | 3 |
| Maximum recorded generation depth | 3 |
| Selected split | Index 2, step 165 |
| Selected parent came from an earlier split | Yes |
| Parent packet | `[0.5, -0.0279018466]` |
| Children immediately after exact copy | `[0.5, -0.0279018469]`, `[0.5, -0.0279018468]` |
| Assayed packets after bounded mutation | Low `[0.5, -0.2279018458]`; high `[0.5, 0.1720981596]` |

## Final common-garden result

| Measurement | Neutral home | Affinity-active garden |
|---|---:|---:|
| High minus low final-mass ratio | `0.0` | `0.0016152379` |
| Required minimum | n/a | `0.001` |
| Resource geometry and starting budget matched | Yes | Yes |
| Matter and resource equations reconciled | Yes | Yes |

The environment interaction is `0.0016152379`: the affinity-active advantage
minus the exactly zero home advantage. The neutralized-packet repeat also ends
with identical matter, parameter, and resource hashes.

| Artifact field | Value |
|---|---|
| Result | `artifacts/adaptation-development-v0.1/q08-affinity-common-garden-v4.json` |
| Result SHA-256 | `55d83b45b683ff744429438f53926600eddddd5f2c4bf724d3ffacc29e6e3faa` |
| Scientific payload SHA-256 | `369e1c84bcb5155a4bd88376775091a7a1862969423db946bd967eb10250ebe4` |
| Development gates | 9/9 passed |
| `development_only` | `true` |
| `adaptation_supported` | `false` |

## Disclosed tuning history

The negative results were retained rather than relabeled:

| Attempt | Result | What it taught us |
|---|---|---|
| Mobility with shifted disks and rings | Failed | Higher mobility never produced a meaningful advantage; mobility was the wrong trait for this assay. |
| Affinity with growth cap `0.005` | Failed | High affinity consumed more but the cap discarded the added uptake. |
| Affinity with cap `0.05`, conversion `0.25` | Failed threshold | Direction became positive, but interaction was only `0.0001515`. |
| Affinity with cap `0.5`, conversion `2.0` | Passed development gates | Interaction reached `0.0016152` without changing the packets, resource budget, geometry, or threshold. |

Because those choices used visible q08 outcomes, this case cannot be promoted to
unseen evidence.

## Reproduction commands

```bash
uv run alien-garden-heredity-v2 verify \
  artifacts/adaptation-development-v0.1/q08-affinity-source.agheredity2

uv run alien-garden-adaptation-development \
  --source artifacts/adaptation-development-v0.1/q08-affinity-source.agheredity2 \
  --spec configs/adaptation_development_v0.1.json \
  --output artifacts/adaptation-development-v0.1/new-common-garden.json
```

The writer refuses to overwrite an existing result.

## Next scientific step

Freeze a v0.2 protocol before deriving new cases. It should hold the trait,
environment, conversion, thresholds, identity rules, and controls fixed; use
tuning-withheld lineages; require more than one passing lineage; and repeat all
artifacts exactly. Even a successful common-garden qualification would support
an inherited conditional performance effect. A stronger adaptation claim would
still require showing that the environment consistently changes variant
frequency across inherited generations.
