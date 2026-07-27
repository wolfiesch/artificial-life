# Engine optimization: 2x, bit-exact

Date: 2026-07-27

`search/fast_engine.py` now runs a step about twice as fast as the pinned
engine, producing an identical SHA-256 state hash. Every change is exact
arithmetic reordering; none of them alters the equations.

## Method note

Two earlier optimization guesses were wrong, so every change here was profiled
first and verified for parity before speed.

The host was heavily loaded during this work (load average reached 53), so
absolute millisecond figures below are inflated and only the **ratios** are
trustworthy. Both engines are timed interleaved under identical conditions, and
the speedup was measured twice under different load: **2.03x** and **2.37x**.

An independent confirmation: the project's own test suite dropped from 148s to
71s, a 2.1x wall-clock improvement, because many tests step the engine.

## Where the time was

Profiled at 512x512, 2 channels, 8 kernels:

| Stage | Share of step |
|---|---|
| Transport | 85.1% |
| Affinity, including all FFTs | 21.7% |

Inside transport, per-iteration cost multiplied by the 16 offset pairs:

| Operation | Cost per step | Share of transport |
|---|---|---|
| Flat destination index with two integer modulos | 56.5 ms | 36% |
| Column and row overlap arrays | 42.7 ms | 27% |
| `bincount` scatter-add | 28.2 ms | 18% |
| Weight products | 7.7 ms | 5% |

The two dominant costs were both **loop-invariant work done sixteen times**.

## The changes

### Hoist the column axis out of the row loop

Column overlap and the column component of the destination index depend only on
the column offset, yet both were recomputed inside the row loop. They are now
computed four times instead of sixteen, before the row loop begins.

### Replace integer modulo with conditional correction

Integer modulo compiles to a division. The base index is wrapped into range
once, and the live offset window spans at most three cells for every valid
temperature, so a shifted index can only fall one period out on either side. A
single `np.where` replaces the division.

### Fold the constant divisor into matter

`matter * overlap_y * overlap_x / square_area` divided by a constant on every
inner iteration. The division now happens once against `matter`.

### Earlier changes, retained

- Forward transforms cached per source channel. With 8 kernels over 2 source
  channels, each channel's forward transform previously ran four times per step.
- `rfft2`/`irfft2` on real input, measured 2.22x faster than the complex pair.
- The provably dead transport offset removed: 16 inner iterations instead of 25,
  verified over 200,001 fractional positions with maximum overlap exactly zero.

## Parity

```
parity after 128 steps
  max_absolute     0.000e+00
  max_relative     0.000e+00
  mean_absolute    0.000e+00
  identical_hash   1.000e+00
```

Reproduce with `scripts/tank_fast_engine_check.py`. Full suite: 184 passed.

## What was rejected

**float32.** Measured at 512x512, it would help affinity by roughly 1.6x:
`irfft2` from 1.27 ms to 0.75 ms and the growth curve from 1.23 ms to 0.74 ms.
But `rfft2` measured *slower* in float32 (0.97 ms to 1.18 ms), and the change
breaks bit-exact parity.

That parity is worth more than the speed here. These dynamics proved extremely
sensitive during the motion sprint: seasonal drift at depth 0.45 cut a confirmed
glider's travel from 4.98 to 0.40 cells per 1024 steps. A creature confirmed in
float64 by the search is not guaranteed to behave the same in a float32 tank,
and silently introducing that gap to buy speed the tank does not need is a bad
trade. If more throughput is ever required, the honest next step is a GPU port,
not reduced precision.

**Threading inside a step.** `bincount` holds the GIL, and the candidate search
already parallelizes across candidates at 6.36x, which is where the parallelism
belongs.

## Headroom this buys

At 512x512 the engine now has roughly twice the throughput it had, so the tank
can either run at a higher step rate or grow again. A 640x640 world was
previously 8.1 steps per second on the old engine and gzips 51.6x, which makes
it a viable next size if a bigger tank is wanted.

Reproduce the profile with `scripts/tank_step_profile.py`.
