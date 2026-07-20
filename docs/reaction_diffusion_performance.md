# Reaction-Diffusion Performance on the M4 Pro

Date: July 19, 2026

## Question

Can larger continuous cellular worlds run interactively on the current MacBook,
and does the complete ALife Lab workload justify a production Metal backend?

The decision rule was frozen before the final run:

- Interactive target: at least 30 published simulation steps per second.
- Metal threshold: at least 1.25 times the CPU speed at a size where CPU falls
  below the interactive target.
- Measure the complete publication workload, not only the update equation.

"Complete publication" means evolving the field, retaining all 64 states,
computing event summaries, quantizing the continuous field, creating 16 review
frames, and returning the trajectory to CPU memory where it can be hashed and
saved.

## Machine and software

| Component | Value |
|---|---|
| Computer | 14-core Apple M4 Pro MacBook Pro |
| Memory | 24 GB unified memory |
| Operating system | macOS 26.2, build 25C5031i |
| Python | 3.13 |
| NumPy | 2.5.1 |
| Metal prototype | PyTorch 2.13.0 MPS |

## Results

Each size ran in a fresh process so one backend's cached memory could not bias
the other. Sizes through 512 used three repeats. The 1024 frontier used seven
repeats because unified-memory pressure produced greater variation.

| World size | Published trajectory | CPU steps/s | Metal prototype steps/s | Metal / CPU |
|---:|---:|---:|---:|---:|
| 64 x 64 | 0.72 MB | 6,665 | 1,657 | 0.25x |
| 128 x 128 | 2.88 MB | 2,726 | 1,419 | 0.52x |
| 256 x 256 | 11.54 MB | 1,037 | 951 | 0.92x |
| 512 x 512 | 46.14 MB | 294 | 286 | 0.97x |
| 1024 x 1024 | 184.55 MB | 30.6 | 34.3 | 1.12x |

At 1024 x 1024, individual CPU runs ranged from 1.03 to 8.43 seconds and Metal
runs ranged from 0.83 to 3.90 seconds. The medians are useful for routing, but
the wide tails mean neither backend should be advertised as guaranteed
real-time performance under memory pressure.

## Decision

Do **not** ship a production Metal backend yet.

CPU meets the 30-step interactive target through the largest tested world.
Metal's 1.12x median gain at 1024 x 1024 is below the predeclared 1.25x threshold,
and Metal is slower at every smaller size. The update equation alone can run
much faster on Metal, but preserving and returning the full immutable
trajectory removes that advantage.

That intervention is now complete for saved trajectories. New continuous-field
and explicit-export artifacts store states in bounded compressed chunks, and
the browser fetches compact binary generations on demand.

## Post-transport measurement

The transport benchmark used 30-step trajectories at 64, 256, 512, and 1024
cells per side. At 1024 x 1024:

| Measurement | Result |
|---|---:|
| Run metadata response | 4.7 KB |
| One binary generation | 2.0 MB |
| Median checked chunk read | 8.6 ms |
| Compressed 30-generation state storage | 35.7 MB |
| Estimated former all-at-once JSON | 103.3 MB |
| Initial payload reduction | 49.1x |

The JSON comparison is an estimate made by measuring the exact first frame and
multiplying by 30; it is not presented as a captured old HTTP response. Binary
chunk size and metadata size are exact. Physical chunks adapt from 16 frames at
64 x 64 to one frame at 512 x 512 and above, keeping reads bounded.

The seven-repeat 1024 x 1024 backend comparison was then rerun with the existing
frozen decision rule:

| Backend | Median steps/s | Median runtime for 30 steps |
|---|---:|---:|
| CPU | 30.4 | 0.986 s |
| Metal prototype | 40.1 | 0.747 s |

Metal reached a 1.32x speedup in this rerun, but CPU still met the declared
30-step interactive target. The rule requires both a CPU miss and a 1.25x Metal
gain, so the decision remains: **do not add production Metal yet**. This avoids
maintaining a second numerical backend for a frontier case the CPU still
handles. Reconsider it when worlds exceed 1024 x 1024, the step budget grows,
or measured CPU throughput falls below the target in a real experiment.

## Reproduction

```bash
.venv/bin/python benchmarks/reaction_diffusion_scaling.py \
  --output artifacts/performance/reaction-diffusion-m4-pro.json \
  --sizes 64 128 256 512 1024 \
  --steps 64 \
  --repeats 3 \
  --frontier-repeats 7 \
  --devices cpu mps
```

The JSON output contains every individual runtime, median throughput, published
trajectory size, the decision thresholds, and the resulting Metal decision.

The transport measurement is reproducible with:

```bash
uv run python benchmarks/lab_transport_scaling.py \
  --output artifacts/performance/alife-lab-transport-m4-pro.json \
  --sizes 64 256 512 1024 \
  --steps 30 \
  --repeats 3
```
