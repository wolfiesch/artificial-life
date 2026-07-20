# ALife Visual Laboratory Research Note

Date: 2026-07-19

## Question

How should this repository grow from one metric-red-team experiment into a
laboratory that can run and inspect many different kinds of artificial-life
experiments without rebuilding the interface each time?

## Current evidence

The repository already saves more than scalar JSON results. Each EvoGrid run
contains:

| Artifact | Meaning |
|---|---|
| `states.npz` | Every raw grid state for every saved generation |
| `frames.npz` | Sampled RGB renderings used by visual metrics |
| `events.npz` | Per-generation population measurements |
| `lineage.npz` | Recorded parent-child relationships |
| `manifest.json` | Shapes, hashes, labels, metadata, and source revision |
| `scores.json` | Metric outputs and their implementation provenance |

The missing piece is therefore a viewer, not a new simulation or video format.

On the local M4 Pro with 24 GB of memory, the existing 24 by 24 EvoGrid panel
ran seven 128-generation conditions in 0.306 seconds. That is about 2,927
condition-generations per second in this small benchmark. It leaves ample room
for interactive playback. This number is a local engineering measurement, not
a promise that substantially larger or more detailed simulations will scale
linearly.

## Product decision

Build one **ALife Lab shell** with experiment-specific adapters.

The shell owns features that every experiment needs:

- finding runs;
- selecting configurations, conditions, and seeds;
- play, pause, step, speed, and timeline controls;
- synchronized charts and intervention markers;
- provenance and causal-label display;
- replaying saved artifacts;
- comparison and export in later versions.

An adapter translates one experiment's saved data into a small, stable browser
contract. It declares what kind of central view it supports and which optional
capabilities are truly present.

```text
saved experiment artifacts
          |
          v
experiment adapter
          |
          v
ALife Lab view model
          |
          +-- categorical grid renderer
          +-- scalar-field renderer
          +-- particle renderer
          +-- graph/network renderer
          +-- image/video renderer
          +-- 3D renderer (future)
```

This keeps the browser independent from EvoGrid's exact NumPy field names while
also keeping interpretation close to the experiment that produced the data.

## Shape of future experiments

| Experiment family | Central data | Likely renderer | Shared lab features |
|---|---|---|---|
| EvoGrid and cellular automata | 2D categorical cells | Canvas grid | Timeline, interventions, charts |
| Neural cellular automata | 2D continuous channels | Canvas/WebGL field | Channel picker, loss and novelty charts |
| Particle worlds | Position and attribute tables | Canvas/WebGL particles | Trails, neighborhoods, population charts |
| Agent ecosystems | Positions plus interaction events | Spatial or network view | Event log, selection, lineage |
| Evolutionary robotics | Body state plus sensor streams | Video or 3D scene | Fitness, controller, genealogy |
| Morphogenesis or soft bodies | Dense fields or meshes | WebGL/3D | Checkpoints, shape measures, replay |

The first prototype only implements the categorical-grid path because that is
the current evidence-backed experiment.

## Live versus replay

Live and replay should use the same view model but different data transports.

```text
LIVE                               REPLAY
simulation process                 immutable artifact folder
       |                                     |
       v                                     v
streamed updates                    adapter reads saved arrays
       |                                     |
       +--------------+----------------------+
                      v
              same browser interface
```

Small experiments can stream every generation. Medium experiments can compute
several generations for every displayed frame. Large experiments can publish
periodic checkpoints and then use full replay after completion. Video export is
useful, but it should be an output of the viewer rather than the only way to see
an experiment.

## Scientific boundaries

1. Raw state remains separate from rendered appearance.
2. The viewer reads immutable artifacts and does not silently rewrite them.
3. Unsupported capabilities are shown as unavailable, never filled with demo
   data.
4. A causal label is displayed only when the artifact declares it.
5. A visual metric remains a measurement of rendered frames; the viewer does
   not turn it into evidence of heredity or adaptation.
6. Per-cell ancestry requires spatial organism identity. Current EvoGrid
   artifacts save parent-child records and genome grids, but not the organism ID
   occupying each coordinate. The prototype must disclose this limit.

## Hardware strategy

Use the M4 Pro for the interactive development loop. Optimize only after a
measured bottleneck appears.

| Scale | Default approach |
|---|---|
| Small or medium local world | Simulate and display live |
| Many seeds or configurations | Run headless, inspect selected replays |
| Large dense world | Lower display frequency, then consider Metal or compiled code |
| Heavy 3D physics | Checkpoint while computing, replay afterward |
| Model-per-agent experiments | Batch or server-assisted model calls |

The browser should not require the neural visual metrics on every displayed
frame. DINO and CLIP can remain sampled, cached analysis channels.

## Prototype scope

The first version will:

- run locally with the Python standard library plus existing NumPy;
- read one or more existing artifact directories;
- detect and adapt EvoGrid artifacts;
- animate real saved states on a Canvas;
- filter runs by configuration, condition, and seed;
- show causal labels, event charts, metrics, and provenance;
- disclose missing per-cell ancestry;
- contain no fabricated future experiments.

Later work can add live streaming, comparisons, export, additional adapters,
and a plugin discovery mechanism after the browser contract has been exercised
by at least a second genuinely different experiment.
