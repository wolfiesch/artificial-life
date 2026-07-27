# What a slower step rate buys

Date: 2026-07-27

If the tank is recorded and replayed rather than watched live, step rate stops
being a latency constraint and becomes a budget. The useful question is which
axis of complexity to spend it on, because the three available axes do not
scale alike.

Measured with `scripts/tank_complexity_budget.py`, min-of-N per-step floor, so
host load only inflates the figures. All ratios are what matter.

## The yardstick

A creature confirmed by the motion search travels about 10 cells per 1024 steps.
"World crossings per day" is therefore how many times a creature could traverse
the world in a day of continuous simulation, which is the honest measure of
whether a daily visitor sees change.

Roughly 1 crossing per day is the floor for a tank worth checking on.

## Axis 1: grid area buys content, not complexity

| Configuration | Kernels | s/step | Crossings/day |
|---|---|---|---|
| 256x256, 2ch | 4 | 0.024 | 138.65 |
| 512x512, 2ch | 4 | 0.127 | 12.95 |
| 1024x1024, 2ch | 4 | 0.538 | 1.53 |
| 2048x2048, 2ch | 4 | 2.334 | 0.18 |

Cost scales slightly worse than area. More importantly, the kernel radius stays
fixed at 13, so at 2048x2048 an interaction spans 0.6 percent of the world.
Quadrupling the grid gives four times as many independent neighbourhoods running
identical local dynamics. That is more content, not richer behaviour, and past
1024x1024 a creature needs five days to cross the tank.

## Axis 2: channels buy real interaction structure, cheaply

| Configuration | Kernels | s/step | Crossings/day |
|---|---|---|---|
| 512x512, 2ch | 4 | 0.107 | 15.41 |
| 512x512, 3ch | 9 | 0.170 | 9.68 |
| 512x512, 4ch | 16 | 0.210 | 7.85 |
| 512x512, 5ch | 25 | 0.373 | 4.42 |

This is the surprise. Kernel count grows quadratically with channels, but cost
does not: going from 2 to 4 channels is **four times the kernels for 1.96 times
the cost**, because transport scales linearly in channels and the shared forward
transforms amortize across kernels.

Every kernel is a distinct channel-to-channel interaction, so this axis buys
qualitatively new structure rather than repetition.

## Axis 3: localized parameter fields buy heterogeneity

`heredity.py` already implements Flow-Lenia's headline mechanism:
`LocalizedParameterState` carries per-cell parameter values that are advected
with the matter and modulate its movement through `apply_mobility_parameter`.
Different matter in the same world can behave differently, which is the only way
to get genuine multi-species coexistence on one torus.

Measured at 512x512, 2 channels:

| Configuration | ms/step | Overhead |
|---|---|---|
| No parameters | 130.3 | 1.00x |
| 1 localized parameter | 329.0 | 2.52x |
| 2 localized parameters | 331.1 | 2.54x |
| 4 localized parameters | 572.7 | 4.40x |

Expensive, because each parameter field is transported alongside matter through
its own reintegration. Note the flat step from one to two parameters: the first
one pays for the machinery and the second is nearly free, so two is much better
value than one.

## Ranking by complexity per unit cost

| Change | Cost | What it gives |
|---|---|---|
| 2 to 4 channels | 1.96x | 4x the interaction types. **Best ratio.** |
| Add 2 localized parameters | 2.54x | Per-creature behaviour in one world. Only route to multi-species. |
| 512 to 1024 grid | 4.24x | 4x area, identical local dynamics. **Worst ratio.** |

## Recommended target

**512x512, 4 channels, 2 localized parameters.**

Estimated cost is about 0.53 s/step, giving roughly 163,000 steps and **3.1
world crossings per day**. That is a world with 16 interaction kernels and
heterogeneous per-creature behaviour that still visibly reorganizes between one
daily visit and the next.

It is about five times slower than the current tank, which is exactly the trade
on offer: give up live-rate stepping, keep daily-cadence evolution, and spend
everything saved on structure rather than pixels.

## The real cost is the search, not the tank

The tank is the cheap part. The motion search confirmed its creatures at
128x128, 2 channels, no parameter fields. Moving the tank into a richer space
means re-running that search in the same space, and the search pays the same
multipliers on every candidate.

At 128x128 with 4 channels and 2 parameters the multiplier is roughly 5x, so the
current rate of 2.34 candidates per second falls to about 0.47. A 2,300 candidate
expedition goes from 16 minutes to roughly 80 minutes.

That is still comfortable, and it is the number to check before committing.

## What this does not resolve

Nothing here says a 4-channel world with parameter fields will actually produce
more interesting creatures. It says the compute is affordable and the structural
capacity is there. Whether the search finds anything worth watching in that
larger space is an empirical question, and the honest way to answer it is a
bounded expedition in the new space compared against the current archive on the
same motion measure.
