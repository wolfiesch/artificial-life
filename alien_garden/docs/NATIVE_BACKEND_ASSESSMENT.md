# Would a native backend help, and what would it unlock

Date: 2026-07-27

Answered by building the hot kernel in Rust and benchmarking it against the
NumPy engine at the same size, not by reasoning about language speed.

Prototype: `output/native-probe/` (gitignored). Mass in equals mass out to the
last digit in every configuration, which is the correctness check for a
mass-conserving transport.

## The headroom that exists

At 512x512, 2 channels, 8 kernels, measured on this host:

| Quantity | Value |
|---|---|
| Full NumPy step | 84.03 ms |
| ...transport | 53.28 ms |
| ...affinity | 24.91 ms |
| Effective stream bandwidth | 72.9 GB/s |
| Traffic a fused transport actually needs | 16.8 MB |
| Bandwidth-bound floor for transport | 0.23 ms |

The array formulation runs **231x above its own bandwidth floor**. That gap is
not arithmetic, it is materialised intermediates: sixteen offset sweeps, each
allocating and traversing several full-size arrays.

## The bigger lever is sparsity, not language

A stocked tank measures about 5 percent occupancy. The NumPy transport does
dense work on every cell of a 95 percent empty world in all sixteen sweeps,
because an array expression cannot skip.

A scatter formulation walks the source once and skips empty cells outright.

## Measured Rust transport

Same geometry, same reintegration, `opt-level = 3` with LTO:

| Configuration | Time | vs NumPy transport (53.28 ms) |
|---|---|---|
| Sparse 5 percent, 1 thread | **1.54 ms** | **34.6x** |
| Sparse 5 percent, 8 threads | 2.13 ms | 25.0x |
| Dense 56 percent, 1 thread | 13.04 ms | 4.1x |
| Dense 56 percent, 8 threads | 4.60 ms | 11.6x |

Two results worth keeping.

**Threading hurts the sparse case.** Each worker accumulates into a private
full-size buffer and the buffers are reduced afterwards, so eight threads pay
eight buffer allocations and a reduction pass to parallelise 1.5 ms of real
work. Single-threaded wins on the configuration the tank actually runs. A
halo-partitioned scatter would fix this, but at 34x single-threaded there is no
reason to bother.

**Most of the win is sparsity, not Rust.** Dense-to-dense, the same kernel is
4.1x. The other 8x comes from skipping empty water.

## What it does to a whole step

Substituting the measured Rust transport into the measured NumPy step:

| Step composition | Time | Speedup |
|---|---|---|
| NumPy today | 84.03 ms | 1.0x |
| Rust transport, NumPy affinity | about 32.5 ms | **2.6x** |
| Rust transport, Rust FFT (estimated) | about 17 ms | about 5x |

After the transport is native, **affinity becomes 77 percent of the step**, and
affinity is FFT. A native FFT would plausibly add 1.5x to 2x on that portion,
which is where the estimated 5x comes from. That figure is an extrapolation, not
a measurement, and should be treated as such.

Past roughly 5x the bottleneck is entirely FFT, which is what GPUs are good at.
The honest next step at that point is a compute-shader backend, not more CPU
work.

## Try the cheap version first

The sparsity win is not exclusive to Rust. Gathering the occupied cell indices
and running the existing scatter over a compacted array would capture a real
share of the 34x while staying in NumPy, with no toolchain, no build step, and
no packaging problem.

That experiment costs an afternoon and should be run before committing to a
native extension, because if it lands anywhere near the Rust number the case for
Rust weakens considerably.

## The packaging constraint is real

`alien_garden/pyproject.toml` and `uv.lock` are freeze-pinned by the root
project's cross-system qualification. A compiled extension needs a build backend
and a dependency entry, so it cannot be added without either retiring that
freeze or shipping the native code as a separate out-of-tree package that
`alien_garden` imports optionally with a NumPy fallback.

The optional-import shape fits the existing architecture. `AGENTS.md` already
says to treat Metal, JAX, and MLX as measured backends rather than sources of
truth, and there is a backend protocol plus a parity harness in place.

## Bit-exactness would be lost

The current `FastFlowLenia` is bit-exact against the pinned engine: identical
SHA-256 after 128 steps. A native backend cannot hold that, because a different
FFT implementation and a different summation order diverge in the last bits.

That matters more here than it usually would. These dynamics are demonstrably
knife-edge: seasonal drift at depth 0.45 cut a confirmed glider from 4.98 to
0.40 cells per 1024 steps. Over a hundred thousand steps, last-bit divergence
compounds, so a creature confirmed under NumPy is not guaranteed to behave the
same under Rust.

This is survivable but it changes the contract. Search and tank would both have
to run the native backend, with NumPy retained as the scientific reference, and
the parity test would become bounded divergence over a fixed horizon rather than
an identical hash.

## What 5x would unlock

Against the recommended target from `COMPLEXITY_BUDGET.md` of 512x512, 4
channels, 2 localized parameters at about 0.53 s/step and 3.1 world crossings
per day, a 5x engine buys exactly one of:

- the same world at **15 crossings per day**, back to live-watchable rates;
- **1024x1024** at 4 channels and 2 parameters, four times the area, still about
  3.6 crossings per day;
- **6 channels** at 512x512, 36 interaction kernels instead of 16;
- **4 localized parameters** instead of 2, richer per-creature genomes.

It also cuts search time by the same factor, which matters more than the tank:
a richer search space costs about 5x per candidate, and a native backend would
cancel that exactly.

## Recommendation

1. Run the NumPy sparse-gather experiment first. It is cheap and may capture
   most of the win.
2. If that falls short, build the native transport only. It is 2.6x on its own,
   it is the smallest possible surface, and it leaves the FFT path untouched.
3. Treat a native FFT and a GPU backend as separate later decisions, made
   against measurements rather than the 5x estimate above.
4. Do not start any of this until persistence and hosting are done. The tank is
   not currently compute-limited; it is unhosted.
