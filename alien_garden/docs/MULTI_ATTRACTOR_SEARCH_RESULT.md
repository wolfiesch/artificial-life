# Multi-attractor rule search

Date: 2026-07-26

Goal: find a Flow-Lenia rule that supports several different-looking creatures
at once, so the tank can stop being one body replicated four times.

Result, in one line: **one rule really can hold several creatures, the tank's
rule already does, and rule search is the wrong lever for getting them on
screen.** The unsearched reference rule holds one form; the rule the tank runs
today holds five; 106 searched rules produced six; doubling resolution produced
four. A viewer reads three kinds in every one of those cases. Stocking the
existing rule by basin puts 13 bodies and 4 measured forms in one world for 6000
steps, and a reviewer given only that frame names three kinds unprompted.

## Why this was attempted

`search/stock.py` records the constraint:

> Flow-Lenia applies a single rule to the whole world, so different genomes
> cannot keep their own physics on one torus. Seeding five genomes' bodies and
> running them under one genome's rule was tried and it froze the tank within a
> few thousand steps.

So `select_stock` replicates one confirmed mover with rotated seed asymmetry.
Every body in the frame is therefore the same body, which no shader fixes. A
rule with several basins of attraction would escape this: several different
bodies, all genuine solutions of the one rule the torus runs.

## What was built

| Piece | File | Role |
|---|---|---|
| Rotation-invariant morphology | `search/forms.py` | Measures shape so "a different creature" is a number |
| Rule-level search | `search/attractors.py` | One candidate is a *rule*, scored against a fixed probe set |
| Stock selection | `search/stock.py:select_form_stock` | One representative body per basin, all sharing the rule |
| Baseline control | `scripts/tank_attractor_baseline.py` | What do existing rules already hold? |
| Visual check | `scripts/tank_form_contact_sheet.py` | Renders probe outcomes for eye verification |
| Coexistence check | `scripts/tank_coexistence_probe.py` | Do the forms survive together in one world? |
| Contracts | `tests/test_attractor_forms.py` | 12 tests over invariance, scale, gating, probe determinism |

The unit of evaluation changes from a world to a rule. Each rule is run against
eight fixed initial conditions spanning seed mass and asymmetry, and scored on
how many distinct persistent shapes come out. Only the rule mutates
(`Genome.mutated_rule`); the probe set is identical for every candidate, because
redrawing it per rule would make a rule's form count depend on its luck.

`Genome.mutated` was refactored to share the rule-mutation path and verified
bit-identical over 50 trials, so the motion expedition still reproduces.

## Measured results

Eight probes, 768 steps, threshold 0.11, 128x128x2.

| Rule | Distinct forms | Separation | Persistence |
|---|---|---|---|
| `two_channel_teardrop_v0.1`, unsearched | **1** | 0.000 | 0.986 |
| `tank_stock_v1`, motion-searched, running in the tank today | **5** | 0.1527 | 0.923 |
| `attractor-expedition-v3`, 106 rules searched | **6** | 0.150 | 0.970 |

Evidence: `artifacts/attractor-expedition-v3/{archive,summary,baseline-before}.json`.

### The one finding worth acting on

**The tank's monotony is a stocking decision, not a physics limit.** The rule
already running holds five distinct forms depending only on how much matter the
seed carries. `select_stock` picks one seeding and replicates it, which is why
every organism on screen is the same organism. Nothing had measured this before,
because nothing had ever varied the seed under a fixed rule and compared the
outcomes.

### The search did not beat it

Six forms against five, and separation 0.150 against 0.1527, after 106 rule
evaluations. The count is capped at the probe count and saturates early, so +1
on a bounded count with slightly *worse* separation is not a win.

## Coexistence

Five representative bodies from different basins, one rule, one 288x288 world,
6000 steps. This is the test the project failed the last time it was tried.

| Step | Bodies | Distinct forms | Mass |
|---|---|---|---|
| 0 | 5 | 2 | 2724.33 |
| 2000 | 9 | 2 | 2724.33 |
| 4000 | 11 | 3 | 2724.33 |
| 6000 | 10 | 3 | 2724.33 |

No freeze, no collapse, mass conserved exactly. The bodies divide rather than
dissolve. Evidence: `artifacts/attractor-expedition-v3/coexistence.json`.

Coexisting-form counts are a conservative lower bound; see
`forms.describe_components` for why.

## Visual verification: the metric refines what the eye sees, and over-splits

Both rules were rendered to contact sheets under identical framing and read back
by a reviewer given only the images and no numbers.

| Rule | Metric forms | Kinds seen | Groups seen |
|---|---|---|---|
| `tank_stock_v1` | 5 | **3** | blobs (1,2,3), short rods (4,5,6), ribbons (7,8) |
| `attractor-expedition-v3` | 6 | **3** | rings (1,2), worms (3,4,6), colonies (5,7,8) |

Two things follow, and they point in opposite directions.

**The descriptor tracks visible morphology.** In both sheets every metric
cluster falls entirely inside one perceived kind: the partition is a strict
refinement, never a contradiction. The reviewer independently confirmed the two
features doing most of the work, calling tiles 3 and 4 "clearly elongated versus
the near-circular tiles 1 and 2" where measured anisotropy is 0.87 and 0.74
against 0.07 and 0.05, and counting multiple pieces exactly where `parts` says
5, 5 and 3. Read a form count as a lower bound on kinds, over-split by roughly a
factor of two.

**The search still did not help.** Three kinds before, three kinds after. The
extra metric form buys nothing a visitor would see.

This section is a correction. Earlier drafts of this document concluded that the
metric failed visual verification outright, on readings of the `v1` and `v2` runs
that were taken before the three bugs below were fixed and before the contact
sheet framed its subject. Those readings were correct about those artifacts. They
do not describe the shipped descriptor.

[INFERENCE, untested] Roughly 2x over-splitting is consistent with these bodies
spanning only 10 to 25 cells at 128x128, which limits how much silhouette detail
exists to agree about. Re-running the probe set at 256x256 would test it.

## Three measurement bugs found and fixed

Recorded because each one produced a confident wrong number, and two were caught
only by rendering the outcomes and looking.

1. **Scale read as diversity.** Flow-Lenia conserves mass, so a bigger seed
   yields a bigger body of the same creature. The first descriptor counted that
   as five distinct forms for the *unsearched* rule. `size` is now measured and
   reported but excluded from the distance; the same rule now correctly reports
   one form.
2. **Segmentation threshold.** `LineageObservationSpec` defaults to
   `threshold_fraction=0.2`, correct for defensible split detection in the
   heredity lane and wrong for "how many bodies are visible". On one probe it
   reported 7 components covering 6.4 percent of the world where every threshold
   from 0.1 down to 0.01 reported 1, and the render showed 1. `forms.VISUAL_SPEC`
   now segments at 0.10.
3. **Global-peak thresholding.** Peak density in a five-body world climbed from
   1.53 to 9.91 while total mass held exactly constant, so a threshold set as a
   fraction of the maximum grew progressively stricter and the coexistence probe
   reported all five bodies dead at step 2250. They were still there. `forms`
   now caps at the 99.9th percentile before segmenting, the same fix
   `tank/world.py:404` already applies before quantizing a frame.

Also corrected: the distinctness threshold was first calibrated on synthetic
binary masks, which differ in only two of seven features and understate real
distance. It is now anchored on human reading of rendered outcomes, and the
disagreement between the two anchors is documented in `forms.DEFAULT_THRESHOLD`.

## Reproducing

```bash
cd alien_garden
uv run --active python -m pytest tests/test_attractor_forms.py

uv run --active python scripts/tank_attractor_baseline.py \
  --output artifacts/attractor-expedition-v3/baseline-before.json   # about 1 min

uv run --active python -m alien_garden.search.attractors \
  --waves 14 --wave-size 32 --seed 4127 \
  --output artifacts/attractor-expedition-v3                        # about 16 min

uv run --active python scripts/tank_build_form_stock.py \
  artifacts/attractor-expedition-v3/archive.json \
  --output configs/tank_stock_forms_v1.json --count 5

uv run --active python scripts/tank_coexistence_probe.py \
  configs/tank_stock_forms_v1.json --steps 6000 --render output/forms

uv run --active python scripts/tank_form_contact_sheet.py \
  --attractor-archive artifacts/attractor-expedition-v3/archive.json \
  --output output/forms/attractor-v3-forms.png

# The stock runs in the tank unchanged; 5 bodies need the larger world.
uv run --active python -m alien_garden.tank \
  --size 288 --kernel-radius 13 --steps-per-second 20 \
  --stock configs/tank_stock_forms_v1.json
```

## What is not claimed

Not that these are species, organisms, or reproduction. A "form" is a cluster of
rotation-invariant shape measurements over the dominant connected component, and
"division" is a connected-component count under `lineage.segment_components`.
The search ran one seed; there is no preregistered holdout.

Above all, not that the search improved the tank. Three visible kinds before and
three after. What the work delivers is the measurement that shows the existing
rule already holds them.

## Is rule search the right tool? No.

Three levers were measured against the same question. All three give the same
visible answer.

| Lever | Cost | Metric forms | Visible kinds |
|---|---|---|---|
| Do nothing, current tank rule | 0 | 5 | **3** |
| Rule search, 106 rules | 16 min | 6 | **3** |
| 2x resolution, same rule | 7 min per rule | 4 | **3** |

Three kinds every time. It looks like a property of the two-channel Flow-Lenia
family under conserved mass, not something a rule search inside that family
reaches past.

### What the resolution arm actually showed

Scaling grid, kernel radius, and seed patch together by 2x is a real refinement:
median body width went from 23 cells to 51. Form count went *down*, 5 to 4, and
`parts` fell to 1 on seven of eight probes where 1x reported up to 4.

So some of the fragmentation measured at 128x128 is discretization, not
structure, and form counts at 1x are mildly inflated. Resolution is worth
spending on for a different reason: at 2x the same bodies were read back as
"well-resolved organic shapes, continuous curved contours, no visible pixel
blockiness", against "frayed pixel fringes" at 1x. It is a fidelity lever, not a
diversity lever. Evidence: `artifacts/attractor-expedition-v3/resolution.json`.

### The lever that works is stocking

The tank shows one kind because `select_stock` replicates one seeding, while the
rule it already runs offers three. Stocking that same rule by basin, with no
search and no new rule:

| Step | Bodies | Distinct forms | Mass |
|---|---|---|---|
| 0 | 5 | 1 | 4031.25 |
| 3000 | 12 | 3 | 4031.25 |
| 6000 | **13** | **4** | 4031.25 |

A reviewer given only the final frame counted 21 to 23 bodies and named three
kinds unprompted: "big coiled shells, little worms/rods, eggs/dots". The bodies
also still travel, 0.74 to 7.29 cells per 768 steps at up to 0.99 straightness,
because the rule is still the motion-searched one. The attractor-searched stock
managed 0.4 to 1.1 cells over the same horizon, so searching for form diversity
cost most of the motion and bought no visible variety.

Config: `configs/tank_stock_basins_v1.json`. Evidence:
`artifacts/attractor-expedition-v3/coexistence-basins.json`.

```bash
uv run --active python -m alien_garden.tank \
  --size 288 --kernel-radius 13 --steps-per-second 20 \
  --stock configs/tank_stock_basins_v1.json
```

## Next

1. Ship `tank_stock_basins_v1.json`. It is the whole win, it needs no new code
   in the tank, and it is verified for 6000 steps.
2. Treat resolution as a fidelity decision, priced separately. 2x costs roughly
   4x the compute per step and buys organic-looking bodies, not more of them.
3. Do not spend more compute on rule search inside this family. If three kinds
   is the ceiling, raising it needs a different axis: more channels, or the
   "wall of tanks" running different rule families that `LIVING_TANK_PIVOT.md`
   already lists as Tier 4. Note the existing counter-evidence for the cheap
   version of the first option: `giant_modular_three_channel_v0.1` collapses to
   exactly one organism across all six seeding regimes.
