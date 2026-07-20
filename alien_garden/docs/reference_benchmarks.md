# NumPy Reference Benchmarks

## July 20, 2026 checkpoint

These measurements describe the readable reference engine, not a performance
backend. They were recorded locally on an Apple M4 Pro (`Mac16,8`) running
macOS 26.2, Python 3.13.9, and NumPy 2.5.1. Each world used two channels, eight
kernels, a fixed radius of 13 cells, two warm-up steps, and nine measured steps.

| Grid | Median step | Approximate steps/second | Largest channel-mass rounding error |
|---:|---:|---:|---:|
| 128 × 128 | 10.44 ms | 95.8 | 0.0 |
| 256 × 256 | 37.75 ms | 26.5 | 0.0000305 |
| 512 × 512 | 160.20 ms | 6.2 | 0.0000305 |

Hyperfine separately measured the complete five-step commands, including
Python startup, kernel construction, and one warm-up: 151 ms at 128, 323 ms at
256, and 1.072 seconds at 512 (five runs each).

Raw JSON is generated under `artifacts/benchmarks/` and ignored by Git. Recreate
it with:

```bash
hyperfine --warmup 1 --runs 5 \
  'uv run python scripts/benchmark_reference.py --size 128 --steps 5 --warmup 1 >/dev/null' \
  'uv run python scripts/benchmark_reference.py --size 256 --steps 5 --warmup 1 >/dev/null' \
  'uv run python scripts/benchmark_reference.py --size 512 --steps 5 --warmup 1 >/dev/null'
```

The near-fourfold time increase each time width and height double is expected:
the number of cells grows by four. This gives us a concrete reason to add an
optimized backend before broad 512-square discovery sweeps, while retaining the
NumPy engine as the correctness reference.

## Optimized NumPy checkpoint

Profiling showed that mass transport took about 73% of reference step time at
128 × 128. About 32% of total step time was spent in `numpy.add.at`, which adds
arrivals one source cell at a time. The optimized backend replaces that one
operation with `numpy.bincount`, which totals arrivals grouped by destination.
It also reuses the fixed grid coordinates instead of recreating them each step.
The Flow-Lenia equations and kernel calculations are unchanged.

These Hyperfine results include Python startup, kernel construction, and the
declared number of simulation steps:

| Grid | Steps per command | Reference | Optimized | Speedup |
|---:|---:|---:|---:|---:|
| 128 × 128 | 100 | 1.121 s | 0.845 s | 1.33× |
| 256 × 256 | 30 | 1.229 s | 0.902 s | 1.36× |
| 512 × 512 | 10 | 1.706 s | 1.258 s | 1.36× |

Recreate the comparison with `scripts/benchmark_backends.py`, for example:

```bash
hyperfine --warmup 1 --runs 7 \
  'uv run python scripts/benchmark_backends.py reference --size 128 --steps 100' \
  'uv run python scripts/benchmark_backends.py optimized --size 128 --steps 100'
```

The optimized backend is dependency-free and deterministic. For the fixed
128-square case, every float32 state hash matched the reference through 64
steps, and both channel masses had zero measured drift. Its contract still
allows small float32-level differences on other machines or world shapes,
because grouped floating-point additions can occur in a different order. The
readable backend remains the source of truth.
