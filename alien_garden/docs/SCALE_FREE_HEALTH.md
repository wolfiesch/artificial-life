# Scale-free tank health signals

Date: 2026-07-27

The tank's self-healing compares `activity` against a fixed threshold and mass
against fixed limits. Three of those readings changed meaning with world size or
host load, so a large or busy tank could freeze without ever tripping a gate.
Fixed, with `tests/test_tank_scale_invariance.py` defending the contract.

## The defects

### 1. Activity averaged over the whole grid

`activity` was `mean(abs(delta)) / max_density` across every cell. A fixed
population of fixed-size organisms therefore reads four times calmer when the
world goes from 256x256 to 512x512, with no change in behaviour.

Observed on the live 512x512 tank: `activity` sat at `0.000029` against a
threshold of `1.0e-5`. Only 2.9x of margin on a healthy world, and a genuinely
frozen large tank would have sat below the threshold's intent while still
reading above it in absolute terms.

### 2. Activity measured per published frame, not per step

The delta was taken between consecutive published frames. Publishing runs on a
wall clock while stepping runs as fast as the CPU allows, so when the host got
busy the tank stepped fewer times per frame and `activity` sagged. During this
session, machine load average reached 16.3 and the step rate fell from 12.5 to
4.0 per second; the health signal moved with the load rather than with the
world.

### 3. Mass limits were absolute totals

`mass_floor = 100.0` and `mass_ceiling = 10_000.0` are quantities of matter, not
densities. 10,000 units is an overgrown 128x128 world and an almost empty
512x512 one. `bloom_mass` had the same problem: a rescue sized for a small world
is a rounding error in a large one.

### 4. The display scale collapsed on sparse worlds

Found by the new tests rather than by inspection. `max_density` used the 99.9th
percentile over **all** cells. A 512x512 tank is about 95 percent empty, so the
top 0.1 percent of all cells still lands in background, and the percentile
decays toward zero as the world grows. Everything derived from it inflated.

## The fixes

| Signal | Before | After |
|---|---|---|
| `activity` | `mean(abs(delta))` over all cells, per published frame | `sum(abs(delta))` over occupied cells, divided by occupied count, `max_density`, and elapsed steps |
| `mass_floor` | `100.0` absolute | `mass_floor_density = 0.002` |
| `mass_ceiling` | `10_000.0` absolute | `mass_ceiling_density = 0.15` |
| `bloom_mass` | `256.0` absolute | `bloom_density = 0.01` |
| `activity_threshold` | `1.0e-5` | `1.0e-4` against the new scale |
| `max_density` | 99.9th percentile of all cells | 99.5th percentile of cells above 2 percent of peak |

`activity` now reads as mean per-cell per-step change within living matter,
relative to the display scale. It is invariant to grid size, publish cadence,
and host load.

## Evidence

Unit tests assert the invariant directly rather than checking a magic band. The
same blob moved the same distance on 128, 256, and 512 grids now produces
`0.026941841337217724` at every size, identical to the last digit.

| Check | Result |
|---|---|
| Activity across 128, 256, 512 | spread below 1.01x |
| Activity across 1, 4, 16 steps per frame | spread below 1.05x after scaling |
| Mass ceiling at 128 and 512 | both clamp to the same density |
| Mass floor at 128 and 512 | both rescue to the same density |
| Frozen world | trips the inactivity gate |
| Lively world | never intervened with |

On the live 512x512 tank the reading moved from `0.000029` to `0.004393`, which
is 44x above the new threshold rather than sitting ambiguously near the old one.
Mean density is `0.01330`, comfortably inside the `0.002` to `0.15` band.

## Why this mattered before hosting

An unattended public tank has to rescue itself. Every one of these defects made
the rescue less likely exactly as the world got larger or the host got busier,
which is precisely when it would be needed.
