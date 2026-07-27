# Does parameter localization homogenize?

Date: 2026-07-27

Gate before committing to Flow-Lenia's second half. `COMPLEXITY_BUDGET.md` names
localized parameters as "the only way to get genuine multi-species coexistence
on one torus", and the paper's own title is "mass conservation **and parameter
localization**". This project implemented the first half and cites "equations
1-7"; the tank runs one global rule.

The failure mode that would kill the whole direction is homogenization: matter
mixes, parameters average, and a world seeded with five species becomes one grey
rule everywhere. The published demo runs 500 steps, which is far too short to
show it. The tank runs millions.

**Answer: it does not homogenize.** Rule diversity relaxes to 78 percent of its
seeded value by step 20,000 and then holds flat for another 30,000 steps.

## Method

The authors' own `FlowLeniaParams` model, loaded from the same notebook the
golden trajectories came from, driven by
`scripts/legacy_2212_multispecies_longrun.py`. Five species, each seeded as a
patch carrying one uniform parameter vector, 128x128, 40 kernels, 50,000 steps,
22.5 steps/s.

Two deviations from the pinned golden, both deliberate and both recorded in the
run summary:

* **Kernel count.** The notebook assigns `M` and `nb_k` twice, so its demo runs
  160 kernels where the setup reads as 40. `generate_legacy_2212_golden.py`
  mirrors that literally because it is producing parity evidence. This is a
  dynamics question, 160 kernels costs 4x for an accident, and the quirk is
  behind `--upstream-quirk`.
* **Grid.** 128x128 rather than 256x256, with the seed patch scaled to hold
  occupancy at the upstream value. Measured occupancy at step 0 is 0.1213
  against upstream's 0.1214, so the density the question depends on is matched.

Harness fidelity check: at 256x256 with the quirk on, this script reproduces the
golden's step-0 mass of 8041.68 exactly.

## Parameter diversity holds

`param_spread` is the mass-weighted RMS deviation of each occupied cell's
parameter vector from the world's mean. Empty water cannot vote.

| Step | Spread | vs step 0 | Incoherence | Mass |
|---|---|---|---|---|
| 0 | 1.6914 | 1.000 | 0.0000 | 2009.2 |
| 2,000 | 1.4938 | 0.883 | 0.0791 | 2008.6 |
| 8,000 | 1.3549 | 0.801 | 0.0642 | 2006.8 |
| 20,000 | 1.3180 | 0.779 | 0.0215 | 2003.2 |
| 30,000 | 1.3158 | 0.778 | 0.0115 | 2000.2 |
| 40,000 | 1.3181 | 0.779 | 0.0348 | 1997.3 |
| 50,000 | 1.3189 | **0.780** | 0.0278 | 1994.3 |

Two things to read here.

**The curve is not decay, it is relaxation to an equilibrium.** From step 20,000
to 50,000 the spread moves between 0.774 and 0.780 and ends where it started
that stretch. Species pay a one-off cost at their mixing boundaries and then
hold what is left indefinitely.

**Rules stay locally coherent.** `param_incoherence` is the mean parameter
difference between neighbouring occupied cells. It falls to roughly 0.02 against
a spread of 1.32, so adjacent matter differs by about two percent of the global
spread. The parameter field is organized into coherent regions, not spread-out
noise. That is the paper's claim of "locally coherent update rules", measured.

Mass drifts 0.7 percent over 50,000 float32 steps, which is accumulation, not
leakage.

## Visible form diversity rises and holds

Same descriptor and same calibrated threshold as the tank work, applied to the
matter checkpoints by `scripts/multispecies_form_timeline.py`.

| Step | Bodies | Distinct forms |
|---|---|---|
| 0 | 5 | 1 |
| 2,000 | 1 | 1 |
| 20,000 | 7 | 3 |
| 32,000 | 4 | **4** |
| 50,000 | 5 | 4 |

The five seeded squares collapse into one mass by step 2,000, then re-emerge as
a population that carries three to four measured forms from step 20,000 onward.

## What a viewer sees, and the honest split

A reviewer given only the rendered frames, no numbers:

> Structured, not soup. Sharp closed boundaries, consistent interior layering,
> discrete well-separated bodies, and no dissolution into uniform texture after
> 50k steps.

That retires the specific risk this gate existed to test.

The same reviewer on variety:

> Same kind repeated. They're all the pink-blob-with-cyan-rim-and-internal-swirl
> template at different sizes and deformation levels. Blunt version: it's one
> species, not an ecosystem.

So the metric reads four forms and the eye reads one morphotype, the same split
recorded in `MULTI_ATTRACTOR_SEARCH_RESULT.md`. The eye wins on the variety
question and the measurement wins on the homogenization question, because they
are different questions and each instrument is answering the one it can see.

### The caveat that changes the expected payoff

**These are five random rules, not five confirmed creatures.** The species come
from `model.rule_space.sample()`, and this project's entire premise is that
random Flow-Lenia parameters mostly give uninteresting blobs, which is why
`search/` exists. So this run demonstrates that *the mechanism* keeps distinct
rules distinct. It does not demonstrate that a tank built on it looks like an
ecosystem, and it should not be cited for that.

Getting interesting creatures still requires the search, run in the localized
space. The mechanism is the substrate, not the content.

## Verdict

Proceed, with a corrected expectation.

| Risk | Status |
|---|---|
| Parameters average into one grey rule | **Retired.** Flat at 0.78x from step 20,000 to 50,000. |
| Parameter field degenerates into noise | **Retired.** Incoherence roughly 2 percent of spread. |
| World dissolves into uniform soup | **Retired.** Independent visual read at 50,000 steps. |
| A localized tank automatically looks varied | **Not supported.** One morphotype from random rules. |

## Next, with prices

1. **A 4-channel case does not exist yet.** The three cases in `configs/` are
   2ch, 3ch, and 3ch. "Channels first" is the best cost ratio in
   `COMPLEXITY_BUDGET.md` at 1.96x for 4x the kernels, but it is not a config
   flip: it needs its own expedition in 4-channel space before the tank can run
   one. Budget the roughly 80 minutes that document already estimated.
2. **Close the gap between this project's localization and upstream's.**
   `heredity.py` localizes **mobility**, one scalar modulating movement.
   Upstream localizes the full kernel weight vector, `P` shaped
   `[height, width, nb_k]`. That is the difference between each creature having
   its own speed and each creature having its own physics. This is the actual
   build.
3. **Only then re-run the search in the localized space**, and compare against
   the current archive on the same measures rather than on impressions.

## Reproducing

```bash
uv run --project alien_garden/environments/legacy-2212-reference \
  python alien_garden/scripts/legacy_2212_multispecies_longrun.py \
  --notebook alien_garden/environments/legacy-2212-reference/upstream/flow_lenia_colab.ipynb \
  --size 128 --steps 50000 --checkpoint-every 2000 \
  --output alien_garden/artifacts/multispecies-longrun-v0.1     # about 37 min

cd alien_garden
uv run --active python scripts/multispecies_form_timeline.py \
  artifacts/multispecies-longrun-v0.1 \
  --render output/multispecies --render-steps 0 2000 20000 50000 \
  --output artifacts/multispecies-longrun-v0.1/forms.json
```

Evidence: `artifacts/multispecies-longrun-v0.1/{summary,forms}.json`, matter
checkpoints in `matter.npz`, frames under `output/multispecies/`.
