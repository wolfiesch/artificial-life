# Case study: rewriting the Flow-Lenia hot path in Rust

Date: 2026-07-27

488 lines of Rust took the live tank from 12.6 to 58.1 simulation steps per
second, and the state it produces is bit-identical to the NumPy reference it
replaced.

This document is the narrative and the lessons. The measurement tables live in
`NATIVE_BACKEND.md`, the pre-decision analysis in `NATIVE_BACKEND_ASSESSMENT.md`,
and the preceding pure-NumPy optimization in `ENGINE_OPTIMIZATION.md`.

## Outcome

Measured on the workload the tank actually runs: sparse worlds at roughly 5
percent occupancy.

| World | Original engine | Optimized NumPy | Native | Total gain |
|---|---|---|---|---|
| 256x256, 2ch | 44.2 ms | 17.6 ms | 5.5 ms | 8.1x |
| 512x512, 2ch | 176.7 ms | 75.2 ms | 11.1 ms | **15.9x** |
| 1024x1024, 2ch | 882.1 ms | 459.9 ms | 66.5 ms | 13.3x |

In production, the 512x512 tank went from 12.6 to **58.1 steps per second**.

That 15.9x compounds two separate pieces of work. The NumPy engine had already
been optimized 2.03x; the native backend contributed **6.8x on top of that**.
Quoting the compound figure against the unoptimized baseline is fair only if
both are named, which is why both columns are above.

## How it went

### Round one: measure, and be wrong about the target

The obvious suspect was the FFT. Profiling said otherwise:

| Stage | Share of a 512x512 step |
|---|---|
| Transport | 85.1% |
| Affinity, including all FFTs | 21.7% |

A second measurement bounded the opportunity. A fused transport needs to move
16.8 MB per step; the host streams 72.9 GB/s; so the bandwidth floor is 0.23 ms
against an actual 53.28 ms. The array formulation was running **231x above its
own hardware limit**, and that gap was materialised intermediates rather than
arithmetic.

Both facts came from measurement that took minutes. Neither matched the
intuition that preceded it.

### Round two: prototype before committing

Rather than argue about language performance, a standalone cargo binary
implemented the same reintegration geometry over synthetic fields at matching
sizes. No PyO3, no packaging, no integration: roughly an hour to a real number.

It produced the finding the whole project turned on:

| Configuration | Time | vs NumPy transport |
|---|---|---|
| Sparse 5 percent, 1 thread | 1.54 ms | 34.6x |
| Sparse 5 percent, 8 threads | 2.13 ms | 25.0x |
| Dense 56 percent, 1 thread | 13.04 ms | 4.1x |
| Dense 56 percent, 8 threads | 4.60 ms | 11.6x |

Dense to dense, the same algorithm in Rust is only 4.1x. The rest of the win is
**skipping empty water**, which a NumPy array expression structurally cannot do.
A stocked tank is about 95 percent empty and the array transport was sweeping
sixteen offset pairs across all of it.

That reframed the work. It was never "Rust is faster than NumPy." It was "a
scatter formulation can exploit sparsity and an array formulation cannot," and
Rust was simply a language where the scatter is expressible.

### Round three: build it

The delivered crate is small.

| File | Lines | Contents |
|---|---|---|
| `native/src/lib.rs` | 335 | Engine, fused transport, affinity, PyO3 bindings |
| `native/src/fft.rs` | 132 | Two dimensional real FFT with cached plans |
| `alien_garden/src/alien_garden/search/native_engine.py` | 152 | Wrapper, fallback, divergence harness |
| `alien_garden/tests/test_native_backend.py` | 113 | Parity, mass conservation, fallback |

Committed as `bfd2294`, made the default in `d9f4902`.

## Two predictions that were wrong

Recording these because both were stated confidently before measurement.

**"Roughly 5x overall."** The written estimate was 84 ms down to about 17 ms.
Actual was 11.1 ms, so 6.8x against the same baseline. The estimate was close in
shape and low in magnitude, because it modelled the FFT and transport costs but
did not model the sparsity skip compounding with the fused flow derivation.

**"A native backend cannot be bit-exact."** The reasoning was that a different
FFT implementation and a different summation order must diverge in the last
bits. Measured divergence against the NumPy reference:

| Steps | Worst relative cell divergence |
|---|---|
| 64 | 0.000e+00 |
| 256 | 0.000e+00 |
| 1024 | 0.000e+00 |
| 2048 | 0.000e+00 |

`state_sha256` matches step for step at one, two, and three channels.

The reasoning was right and the conclusion was wrong, because it ignored the
state contract. `WorldState` stores float32. Both engines compute in float64 and
quantize on output, and that quantization is a contraction that absorbs
sub-epsilon differences before they can accumulate. The float64 divergence is
real; it never survives to the stored state.

This is observed, not guaranteed. A cell sitting exactly on a float32 rounding
boundary could split the two engines and then diverge chaotically. The test
asserts a small bound rather than exactness, and `divergence_report` exists so
any new world can be checked before a long run.

## What made it fast, in order

1. **Sparsity.** Skip empty cells. Worth roughly 8x on top of everything else,
   and available only to the scatter formulation.
2. **Fusing flow into transport.** Velocity is never materialised. It is derived
   per cell inside the transport loop, so the Sobel gradient work also skips the
   empty 95 percent and three full-size intermediates disappear.
3. **Parallel kernel transforms.** The per-kernel inverse FFTs are independent,
   so rayon runs them across cores and reduces by target channel afterwards.
4. **Real transforms.** Row passes are real-to-complex, halving both work and
   spectrum size.

Notably absent from that list: SIMD, unsafe, and manual memory tricks. None were
needed. The wins were all structural.

**Threading made the production case slower.** Eight workers took 2.13 ms
against 1.54 ms single-threaded, because each worker accumulates into a private
full-size buffer and the buffers are reduced afterwards. Paying eight
allocations and a reduction pass to parallelise 1.5 ms of real work is a loss. A
halo-partitioned scatter would fix it; at 34x single-threaded there was no
reason to.

## Engineering friction worth remembering

Four things cost real time and none were about the algorithm.

- **PyO3 picked the wrong interpreter.** Cargo resolved the system Python 3.14,
  which is past PyO3 0.23's supported maximum of 3.13, and failed with a version
  error rather than anything about paths. `PYO3_PYTHON` must point at the
  project venv explicitly. This is now handled in `native/build.sh`.
- **macOS extension modules need `-undefined dynamic_lookup`.** Without it the
  link fails on undefined `_Py*` symbols. Set in `native/.cargo/config.toml`.
- **`panic = "abort"` breaks PyO3.** It converts panics into Python exceptions,
  which requires unwinding.
- **The built extension must sit inside `src/`.** Placed beside the package
  instead, it imports fine from a shell but is invisible to pytest, and the
  parity tests skip silently while looking like they passed.

That last one generalises: a skipped test and a passing test are visually
identical. The CI job now asserts `NATIVE_AVAILABLE` before running the suite,
so a build that silently failed to load cannot report green.

## Architecture decisions

**Out of tree.** `alien_garden/pyproject.toml` and `uv.lock` are freeze-pinned by
the root project's cross-system qualification, so a build backend and dependency
entry could not be added to them. The crate lives at `native/` with its own
`pyproject.toml`, and the extension is imported optionally.

**Optional with a real fallback.** `best_available(config, rule)` returns the
native engine when the extension is present and the NumPy engine otherwise.
Nothing in the project requires the Rust toolchain. The parity tests skip
cleanly when the crate is absent.

**Reference preserved.** `alien_garden.flow_lenia` remains the source of truth.
This is a measured backend in the sense `AGENTS.md` already used for Metal, JAX,
and MLX. The project had the right architecture for this before the work
started, which is most of why it was a weekend rather than a rewrite.

**CI proves both paths.** One job runs with the extension absent, which is the
only way to know the fallback still works. Another builds the crate, asserts it
loaded, and runs parity against the reference. Both green on first run.

## What it unlocked

The speed is not interesting on its own; the tank was already watchable. What
changed is which configurations became affordable:

| Configuration | Before | After |
|---|---|---|
| 512x512, 4 channels | 7.1 steps/s | 64.8 steps/s |
| 1024x1024, 2 channels | 4.1 steps/s | 44.3 steps/s |
| 2048x2048, 2 channels | 0.4 steps/s | 5.0 steps/s |

Most importantly, localized parameter fields cost about 2.5x. A world with
per-creature heritable traits at 512x512 with four channels lands near 26 steps
per second, against roughly 2.5 before. The evolutionary loop the project has
had the parts for all along became affordable to actually run.

## Known gap

`NativeFlowLenia` exposes only `step()`. The `BehavioralTransportEngine` protocol
that localized parameter fields depend on requires `affinity`, `flow`, and
`transport` separately. So the parameter-field path cannot use the native
backend today, and would fall back to NumPy exactly where the speed matters
most.

Closing it means either exposing the three methods from Rust or advecting the
parameter fields inside the native step. The second is better and is not large.

## Transferable lessons

1. **Profile before optimizing, then profile again after.** Three rounds of
   measurement, and each one overturned the assumption that preceded it. The
   FFT was not the bottleneck. Threading did not help. Bit-exactness was not
   lost.
2. **Prototype the kernel standalone.** An hour with a plain cargo binary
   produced the sparsity finding that determined everything, with no packaging,
   no bindings, and nothing to unwind if the answer had been no.
3. **Name the mechanism, not the tool.** "Rust is faster" would have predicted a
   uniform speedup. The real mechanism was sparsity, which predicts 4x on dense
   worlds and 16x on sparse ones. Only the second framing tells you whether the
   work is worth doing for your workload.
4. **The cheap alternative deserves a real hearing.** The assessment recommended
   trying a NumPy gather over occupied indices first, since the sparsity win is
   not exclusive to Rust. That experiment was skipped when the decision was made
   to proceed. It might still have captured a meaningful share for an afternoon
   of work, and skipping it is the one step of this project that was not
   evidence-led.
5. **Correctness first, and make it cheap to recheck.** Parity was verified
   before any speed number was quoted, and `divergence_report` makes rechecking
   a one-line call. That is what made it safe to swap the default.
