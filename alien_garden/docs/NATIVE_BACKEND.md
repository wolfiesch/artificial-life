# Native backend

Date: 2026-07-27
Branch: `native-backend`

A Rust implementation of the Flow-Lenia step, reaching **7x to 16x** over the
NumPy engines on the workload the tank actually runs, while producing an
identical float32 state.

## Results

Measured on sparse worlds at about 5 percent occupancy, which is what a stocked
tank looks like. `fast` is the optimized NumPy engine, itself already 2x over
the pinned reference.

| World | Kernels | NumPy fast | Native | Gain | steps/s |
|---|---|---|---|---|---|
| 512x512, 2ch | 4 | 53.9 ms | **7.5 ms** | 7.2x | 132.7 |
| 512x512, 4ch | 16 | 140.1 ms | **15.4 ms** | 9.1x | 64.8 |
| 512x512, 5ch | 25 | 190.0 ms | **16.0 ms** | 11.9x | 62.4 |
| 1024x1024, 2ch | 4 | 245.2 ms | **22.6 ms** | 10.9x | 44.3 |
| 1024x1024, 4ch | 16 | 610.7 ms | **69.8 ms** | 8.7x | 14.3 |
| 2048x2048, 2ch | 4 | 2686.3 ms | **201.9 ms** | 13.3x | 5.0 |

Against the original pinned engine on the stocked tank world, 512x512 is
**15.9x**: 176.7 ms to 11.1 ms.

The host was heavily loaded throughout, so absolute figures are pessimistic and
the ratios are the trustworthy part.

## Why it is fast

In descending order of measured effect.

### Sparsity

A stocked world is about 95 percent empty. The array transport sweeps sixteen
offset pairs across every cell regardless, because an array expression cannot
skip. The scatter walks the source once and skips empty water outright.

This is the dominant term. On dense random fields the same code is only 2x to
6x; the rest of the gain is entirely the skip.

### Fusing flow into transport

Velocity is never materialised. It is derived per cell inside the transport
loop, from the affinity and total-matter fields, only where there is matter to
move. So the Sobel gradient work also skips the empty 95 percent, and three
full-size intermediate arrays disappear.

### Parallel kernel transforms

The per-kernel inverse transforms are independent. They run across cores with
rayon and are reduced by target channel afterwards. Forward transforms are still
computed once per distinct source channel rather than once per kernel, as in the
NumPy engine.

### Real transforms

Row passes are real-to-complex through `realfft`, which halves both the work and
the spectrum. Column passes are complex through `rustfft`. Plans and scratch are
built once.

## Correctness

The state contract stores float32. Both engines compute in float64 and quantize
on output, which absorbs the last-bit differences an alternative FFT introduces,
so divergence does not accumulate.

Measured on a 256x256 stocked world against the NumPy reference:

| Steps | Worst relative cell divergence |
|---|---|
| 64 | 0.000e+00 |
| 256 | 0.000e+00 |
| 1024 | 0.000e+00 |
| 2048 | 0.000e+00 |

Exactly zero, and `state_sha256` matches the reference step for step at 1, 2,
and 3 channels.

This is stronger than expected and it should still not be described as
guaranteed. Float32 quantization is a contraction that absorbs sub-epsilon
differences, but a cell sitting exactly on a rounding boundary could split the
two engines and then diverge chaotically. The test asserts a small bound rather
than exactness, and `divergence_report` exists so any new world can be checked
before a long run.

`alien_garden.flow_lenia` remains the source of truth. This is a measured
backend in the sense `AGENTS.md` already uses for Metal, JAX, and MLX.

## What it unlocks

Recomputing the complexity budget with native timings, where "crossings/day" is
how many times a creature could traverse the world in a day of continuous
simulation:

| Target | Before (NumPy) | After (native) |
|---|---|---|
| 512x512, 4ch | 3.1 | **106.9** |
| 1024x1024, 4ch | below 1 | **11.8** |
| 2048x2048, 2ch | 0.18 | **2.0** |

The earlier recommendation was 512x512 with 4 channels and 2 localized
parameters, at 3.1 crossings per day, accepting a slow non-live tank. That is
now comfortably live, and two better targets open up:

- **1024x1024, 4 channels, 2 localized parameters.** Roughly 175 ms per step and
  about 4.7 crossings per day. Four times the area of the old recommendation
  with a better motion budget.
- **512x512, 5 channels, 4 localized parameters.** Roughly 70 ms per step and
  about 23 crossings per day. Twenty-five interaction kernels and rich
  per-creature genomes, still live-watchable.

It also cuts search cost by the same factor, which matters more than the tank:
a richer search space costs about 5x per candidate, and the native backend more
than cancels it.

## Using it

```bash
cd native && ./build.sh          # builds against the project venv
cd ../alien_garden
uv run --active pytest tests/test_native_backend.py -q
```

```python
from alien_garden.search.native_engine import best_available

engine = best_available(config, rule)   # native if built, NumPy otherwise
```

`best_available` falls back silently, and the tests skip cleanly when the crate
has not been built, so nothing requires the toolchain.

## Packaging

The crate lives at `native/`, outside the Python package, with its own
`pyproject.toml`. `alien_garden/pyproject.toml` and `uv.lock` are freeze-pinned
by the root project's cross-system qualification and are untouched. The built
extension is copied to `src/alien_garden_native.so` and gitignored.

Two build details that are easy to lose:

- `PYO3_PYTHON` must point at the project venv. Cargo otherwise picks up the
  system interpreter, which here is Python 3.14 and beyond PyO3 0.23's support.
- macOS extension modules need `-undefined dynamic_lookup`, set in
  `native/.cargo/config.toml`. Without it the link fails on undefined `_Py*`
  symbols. `panic = "abort"` also has to stay off, because PyO3 converts panics
  into Python exceptions and that needs unwinding.

## Where the ceiling is now

Transport has gone from 85 percent of the step to a minority of it. The
remaining time is dominated by the FFT, and the next real step would be a
compute-shader backend rather than more CPU work. There is no reason to reach
for that yet.
