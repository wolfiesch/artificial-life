# Bounded Ecology and Lineage Sprint v0.2

## Outcome

Alien Garden can now run a small, controlled resource experiment and account for
where both resource and matter go at every step. It can also describe connected
matter regions and flag conservative split candidates without calling them
organisms or offspring.

The first frozen pilot produced a consistent but narrow result: the replenishing
resource condition retained more matter than the matched control in both seeds.
The fixed consumable resource produced a much smaller increase. The inert
resource and uncoupled control were identical.

## What was built

```text
same initial matter + same scheduled nutrient input
                         |
                         v
                 four matched conditions
                         |
          +--------------+--------------+
          |                             |
          v                             v
per-step resource/matter ledger   saved checkpoints
          |                             |
          v                             v
capacity and balance checks       component/split observer
          |                             |
          +--------------+--------------+
                         |
                         v
             immutable paired analysis
```

| Addition | Plain-English role |
|---|---|
| Hard resource capacity | Prevents the nutrient field from exceeding its declared maximum; overflow is counted as loss. |
| Shared matter cost | Removes a small declared fraction of matter after coupling begins, so persistence is not free. |
| Complete matter ledger | Checks `next = transported + growth - cost` for every step. |
| Conservative component observer | Finds connected high-density regions across the world's wraparound edges. |
| Split candidate rule | Flags one qualified region becoming two or more qualified regions within declared mass bounds. |
| Paired cohort analyzer | Rechecks run hashes and balances, writes lineage sidecars, and compares each seed with its own control. |

The package version is 0.4.0. The ecology schema is v0.2, while older v0.1 run
equations remain readable.

## Frozen pilot

The configuration was committed before execution in commit `41b9a70`. Its
cohort identity is
`e465b7d64ea404476641ddb7e47ba5212b1400760eddea610b988a654e7bd35d`.

| Setting | Declared value |
|---|---|
| Seeds | 101 and 202 |
| Duration | 128 steps |
| Checkpoints | 0, 16, 32, 64, 96, 128 |
| Coupling begins | Step 32 |
| Nutrient inputs | 0.02 per cell at step 1; 0.01 per cell at step 64 |
| Capacity | 0.05 per cell |
| Shared matter cost | 0.001 per step after coupling |
| Consumable-arm uptake rate | 0.01 |
| Resource-funded growth rate/cap | 0.1 / 0.01 |
| Dynamic-arm regeneration/loss | 0.05 / 0.01 |

## Results

Matter persistence is final matter divided by initial matter. It is a pattern
measurement, not a survival or fitness score.

| Condition | Seed 101 | Seed 202 | Mean | Mean difference from control |
|---|---:|---:|---:|---:|
| Uncoupled control | 0.907512 | 0.907512 | 0.907512 | 0.000000 |
| Inert resource | 0.907512 | 0.907512 | 0.907512 | 0.000000 |
| Static consumable resource | 0.911679 | 0.911690 | 0.911685 | +0.004173 |
| Dynamic consumable resource | 0.954453 | 0.954763 | 0.954608 | +0.047096 |

This ordering is the same for both declared seeds. With only two seeds, the
report is descriptive; it does not estimate how often the effect will occur in
other worlds or parameter settings.

## Balance and reproducibility checks

| Check | Result |
|---|---|
| All eight declared run hashes match the cohort summary | Passed |
| Every saved resource field stays within capacity | Passed |
| Every step contains complete matter accounting | Passed |
| Largest absolute resource balance residual | 0.000040603 |
| Largest absolute matter balance residual | 0.000001396 |
| Largest absolute transport residual | 0.000001050 |
| Analysis replay SHA-256 | `1f7abbb59226ac9093b4356c06c5ecb3c1e643ccf4012f73aa81de628969bada` in both runs |
| Existing-output protection | Passed; rerun refused to overwrite the first analysis |

Generated evidence is ignored by Git and remains under:

- `artifacts/ecology-pilot-v0.2/`
- `artifacts/ecology-pilot-v0.2-analysis/`
- `artifacts/ecology-pilot-v0.2-analysis-replay/`

## Project verification

| Check | Result |
|---|---|
| Alien Garden tests | 77 passed |
| Python lint and formatting | Passed |
| Spelling check | Passed |
| Source distribution and wheel build | Passed |
| Root project tests unrelated to its old qualification freeze | 139 passed |
| Root qualification freeze-integrity test | 1 expected failure |

The root failure is intentional: its historical cross-system experiment pins
hashes of twelve Alien Garden files that have legitimately changed since that
experiment. This sprint does not silently rewrite an older experiment's inputs.
A later cross-system qualification round can freeze the new version explicitly.

## Split and heredity observations

The pilot observer flagged one split candidate in seed 101 for each of the
uncoupled, inert, and static conditions. Those three conditions share the same
underlying matter path until the static arm receives matter growth, so this is
not evidence that resource coupling caused reproduction. The dynamic condition
had no split candidates in either seed. Seed 202 had none in any condition.

The earlier guided expedition candidate `8e0da168415a` was also read through the
backward-compatible path. Across five checkpoints it contained nine qualified
component observations and one split candidate from step 64 to step 128. The two
child regions had channel-composition similarities of 0.9762 and 0.9455 to the
parent. This is strong visual/compositional resemblance, but all regions still
share one global rule. No localized inherited information was observed.

| Claim | Status | Reason |
|---|---|---|
| Resource coupling changed final matter retention in this pilot | Supported descriptively | Both seeds show the same paired ordering. |
| The patterns are organisms | Not supported | No validated identity or viability rule exists. |
| A split candidate is reproduction | Not supported | Independent offspring persistence is not established. |
| Similar children show heredity | Not supported | There are no localized inherited parameters. |
| The resource arm improved fitness or adaptation | Not supported | The metric is matter persistence in the same environment, not held-out fitness. |
| Evolution or open-endedness occurred | Not supported | There are no generations or inherited variation. |

## Next scientific step

The next sprint should add a small localized parameter packet that travels with
matter, can be copied with bounded variation when a qualified split occurs, and
can be tracked across several checkpoints. Before calling this heredity, the
project needs:

1. A persistent identity rule that handles motion, wraparound, splitting, and
   merging.
2. A controlled parent/child fixture whose inherited parameter can be checked
   directly rather than inferred from appearance.
3. At least one negative control where apparent child resemblance occurs without
   inherited information.
4. Multi-generation runs with a held-out environmental change before discussing
   adaptation.

The immediate target is therefore **mechanically testable inheritance**, not a
claim of evolved organisms.
