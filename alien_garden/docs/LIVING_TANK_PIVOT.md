# Living Tank pivot

Date: 2026-07-26

This document reorients Alien Garden from an evidence-production project into a
continuously running, publicly viewable world. It records what already exists,
what is genuinely reusable, the architecture, and a ranked build order.

## Diagnosis

The project optimized for epistemic defensibility. Every claim is gated,
red-teamed, frozen, and hash-pinned. That produced 52 Python modules, 39
freeze-pinned file hashes, 26 result documents, roughly 2 GB of artifacts, and a
README whose status table runs 40 rows.

The work is real and the rigor is not wasted. The problem is the loop it feeds:

```text
run experiment  ->  write result doc  ->  tighten claim boundary  ->  repeat
```

Nothing in that loop produces something a person can watch. The one artifact
that looks good, the Living Microscope, renders five saved checkpoints as a six
frames per second slideshow.

The project has a strong immune system and no heartbeat.

## The three timescales

The pivot is easier to reason about once the system is split by clock rate.

| Clock | Rate | Owner | Status |
|---|---|---|---|
| Frame time | 16 ms | Browser GPU | Partly built, presentation only |
| World time | 20 to 50 ms per step | CPU NumPy | Built, correct, verified |
| Story time | minutes to weeks | Ecology layer | Built as evidence apparatus, never run continuously |

Every sprint so far built world time and then screenshotted it. The pivot keeps
world time exactly as it is, and invests in frame time and story time.

## What is genuinely reusable

| Asset | Location | Verdict |
|---|---|---|
| Flow-Lenia engine | `src/alien_garden/flow_lenia/` plus `contracts.py` | Keep as-is. Seven files, NumPy only, mass conserving, checked against a JAX reference. |
| WebGL tissue shader | `src/alien_garden/explorer_assets/living_renderer.js` | Extend. Gradient normals, rim light, curvature, optical-flow wake, tone mapping. Cold review rated it 8/10. |
| Design language | `src/alien_garden/explorer_assets/styles.css` | Keep. Phosphor cyan `#1fd7e8` on deep ink `#0b1015` is already the right palette for a bioluminescent tank. |
| Curated creatures | `artifacts/first-garden-expedition-v0.2/` and 23 siblings | Keep as a stocking list. The expedition search already found and scored interesting patterns. |
| Ecology machinery | `ecology.py`, `identity.py`, `heritage.py`, `heredity_v2.py` | Repoint, do not delete. See below. |

### The heredity work is not wasted, it was aimed at the wrong output

Split detection, lineage identity, resource capacity, metabolic cost, and
bounded mutation all exist and are heavily tested. They were built to survive
red-team attacks as evidence. As evidence they are expensive and the claims stay
narrow.

As a **story generator** the same code is exactly right and already written. A
split detector that had to survive eleven attacks does not need to prove
anything in a fish tank. It needs to say "something happened at 04:12, put it in
the journal." Same code, different job, and the bar drops from proof to
plausibility.

The specific entry points are already pure functions over immutable inputs, so
they drop into a live loop with no rework:

| Function | File | Live use |
|---|---|---|
| `root_identities(components)` | `identity.py:409` | Name every component in the first frame. |
| `track_identity_transition(parents, children, parent_identities, ...)` | `identity.py:270` | Diff two consecutive frames; returns edges labelled `continuation`, `split`, or `merge` with stable ids. Each split is one journal entry. |
| `ResourceDynamics(spec, shape)` | `ecology.py:459` | Per-step nutrient field with hard capacity, already NumPy and already reconciled. |
| `compute_metrics(declaration, states)` | `ecology.py:782` | Persistence and collapse signals, repurposed as the health check that triggers stewardship. |

The only new code is the loop that calls them every frame instead of once per
batch experiment, and the namer that turns a component id into `Ashvein`.

## What is missing

1. Nothing runs continuously. Every artifact is a batch run that terminates.
2. Nothing animates. The richest saved trajectory is five frames.
3. There is no server, no persistence loop, and no hosting.
4. There is no sense of time, identity, or narrative. Nothing gives a visitor a
   reason to return tomorrow.
5. **Nothing in the archive moves.** See below. This is the blocking problem.

## The blocking problem: the search selected for stillness

This is the most important finding of the pivot assessment, and it is not a
rendering problem.

Flow-Lenia conserves mass exactly. A world with a fixed rule and conserved mass
therefore relaxes to a static attractor and stays there. Measured over 400 steps
at 192 x 192 with `scripts/tank_liveness_probe.py`, every curated case,
including the verified `two_channel_teardrop_v0.1` reference, converged to
`mass_ratio` exactly 1.000 and per-step activity around `5e-5`. Over 180
consecutive steps the largest change in any cell was 0.009. The world is a
photograph.

The retained discovery archive confirms the search never looked for anything
else. Across all 24 retained candidates in `first-garden-expedition-v0.2`:

| Descriptor | Across the whole archive |
|---|---|
| `center_displacement` | maximum **0.0022**, and exactly 0.0 for 6 of 24 |
| `temporal_activity` | exactly 0.0 for 6 of 24, maximum 0.29 |
| `pattern_stability` | 0.84 to 1.00 |

Nothing in the archive translates across the grid. The cause is in the steering
weights recorded in `archive.json`:

```json
{ "diversity": 1.0, "novelty": 1.5, "stability": 1.0, "surprise": 0.5, "visual_interest": 0.75 }
```

`stability` carries a full weight of 1.0. `center_displacement` is measured and
used for bin labels but **never enters the composite score at all**
(`exploration.py:960` computes it; `exploration.py:1051-1054` omits it).
`temporal_activity` enters only indirectly, through `surprise` and a 0.35
coefficient inside `visual_interest`. The objective was pulling toward stillness
harder than anything was pulling toward motion, and it got exactly what it asked
for.

### What fixes it

1. **Change the search objective, not the shader.** Give `center_displacement`
   and `temporal_activity` real weight, drop or invert `stability`, and extend
   the evaluation horizon well past the point where transients settle. A
   candidate that still moves at step 2000 is the thing worth retaining.
2. **Make the environment non-stationary.** Even a perfect gliding creature
   eventually settles in a closed conserved system. Measured with
   `scripts/tank_seasons_probe.py`, slowly cycling `growth_center`,
   `growth_width`, and `temperature` raised sustained activity from `5e-5` to
   `2.8e-4`, and adding nutrient turnover reached `6.2e-4`, roughly 10x the
   static control. Rebuilding the kernel FFTs every 25 steps costs under 2
   percent of throughput, so seasons are effectively free.
3. **Do not treat activity as the whole objective.** In the same probe, naive
   turnover pushed occupancy to 1.000 and dropped contrast from 0.27 to 0.16.
   That is a boiling uniform soup: numerically active, visually dead. The target
   is moderate occupancy with high contrast and motion concentrated at structure
   edges, so the retention gate needs all three terms.
4. **The rule decides how many organisms exist, and seeding cannot override
   it.** Sweeping initial patch count from 6 to 18, patch size from 40 down to
   12, and amplitude from 0.45 to 0.22 with
   `scripts/tank_seeding_probe.py`, the `giant_modular_three_channel_v0.1` rule
   collapsed to **exactly one** connected organism in all six regimes, at
   occupancy 0.51 to 0.60. That rule was declared a capacity fixture, not a
   creature, and it behaves like one. Switching to the searched
   `two_channel_teardrop_v0.1` rule instead yields five separate persistent
   organisms at occupancy 0.12 to 0.22, which is why it is the tank default.
   Component counts come from the project's own
   `lineage.segment_components`, not a new metric.

## Prototype status

A working end-to-end tank exists at `src/alien_garden/tank/`. It is additive:
no freeze-pinned file was modified, no dependency was added, and the browser
side has no build step.

```bash
cd alien_garden
uv run --active python -m alien_garden.tank
# then open http://127.0.0.1:8770/
```

| Piece | File | State |
|---|---|---|
| Persistent world, stewardship, frame ring | `tank/world.py` | Runs forever on a daemon thread at a measured 30.0 steps/sec |
| Non-stationary environment | `tank/ecosystem.py` | Curated rule loading, seasonal drift, multi-patch seeding |
| Field journal and procedural naming | `tank/events.py` | Append-only `journal.jsonl`, survives restart |
| HTTP surface | `tank/server.py` | `/api/state`, `/api/frame`, immutable `/frames/<seq>.bin` |
| Multi-pass WebGL2 renderer | `tank/assets/tank_renderer.js` | Bloom chain, temporal trails, subsurface tint, particulate background, four palettes, autonomous camera |
| Ambient client | `tank/assets/tank.js`, `index.html`, `styles.css` | Day clock, telemetry, journal panel, ambient mode, graceful reconnect |

Verified against a running instance: frame payload is exactly
`24 + channels*height*width` bytes with an `AGTF` header, `/api/state` sends
`Cache-Control: no-store` and permissive CORS, `/frames/<seq>.bin` sends
`immutable`, and the page renders five distinct organisms while the step
counter and day clock advance. A capture is at
`output/tank-live/living-tank-v0.png`.

Honest boundary: the organisms pulse and slowly reorganize, and the component
count changed from five to seven over 1350 steps, but they do not yet swim.
Sustained activity improved roughly 16x over the frozen default. Producing
creatures that visibly travel is the motion-aware search described above, and
it is the next sprint rather than a rendering task.

That sprint is now planned in `MOTION_SPRINT_PLAN.md`, with a reachability
spike showing gliders are attainable: an asymmetric seed alone moves the
unmodified reference rule 1.63 cells per 1024 steps at 0.97 straightness, and a
gently mutated kernel reaches 2.49.


## Measured performance

Optimized NumPy backend, Apple M4 Pro, `kernel_radius=13`, one kernel per
channel pair. Measured with `scripts/tank_perf_probe.py`.

| Grid | Channels | Kernels | ms/step | steps/sec |
|---|---|---|---|---|
| 96 | 2 | 4 | 4.04 | 248 |
| 128 | 2 | 4 | 6.38 | 157 |
| 128 | 3 | 9 | 10.13 | 99 |
| 192 | 2 | 4 | 12.42 | 81 |
| 192 | 3 | 9 | 19.79 | 51 |
| 256 | 3 | 9 | 39.38 | 25 |
| 512 | 2 | 4 | 88.26 | 11 |
| 512 | 3 | 9 | 144.19 | 7 |

A tank does not need 60 simulation steps per second. Flow-Lenia at
`time_step=0.2` moves slowly and hypnotically. The GPU renders at 60 fps and
interpolates; the simulation only has to produce new fields at creature pace.

**192 x 192 x 3 channels at roughly 50 steps per second is the sweet spot** and
leaves headroom for the ecology layer on the same core.

## Architecture

One canonical world. Everyone sees the same tank.

```mermaid
graph TD
  A["The Ark: persistent Python process, NumPy Flow-Lenia, steps forever"] --> B["Steward: mass floor, activity floor, nutrient blooms, restocking"]
  B --> C["Journal: splits, blooms, collapses, named lineages, append-only jsonl"]
  A --> D["Publisher: quantize to uint8, immutable /frames/seq.bin"]
  C --> E["/api/state: step, age, activity, recent events"]
  D --> F["CDN edge cache"]
  E --> F
  F --> G["The Glass: WebGL2 multipass renderer, interpolates and beautifies"]
  G --> H["Ambient page: journal, telemetry, audio, autonomous camera"]
```

### Why this scales cheaply

The tank is identical for every viewer, so every byte is perfectly cacheable.
Frames are published under a monotonic sequence number and served as
**immutable** objects. The origin serves each frame exactly once no matter how
many people are watching; the CDN fans it out. Only `/api/state` needs a short
time-to-live, and it is under 2 KB.

At 192 x 192 x 3 a raw frame is 108 KB. Published at 8 frames per second and
interpolated to 60 fps on the GPU, that is 864 KB/s uncompressed, roughly 2
Mbit/s after brotli on a smooth continuous field.

**Scaling path when 2 Mbit/s per viewer stops being acceptable:** encode the
three channels as RGB video and deliver HLS. The shader consumes a texture; a
`<video>` element is just another texture source, so
`texImage2D(gl.TEXTURE_2D, ..., videoElement)` swaps in with no shader change.
That drops delivery to roughly 1 Mbit/s over the most optimized CDN path that
exists. Video is lossy and 8-bit, so it is a presentation path only and never
the scientific record. That boundary is already project policy in `AGENTS.md`:
"Keep scientific state separate from visual rendering."

### Alternatives considered

| Option | Verdict |
|---|---|
| Simulate client-side on the GPU | A 27 x 27 radial kernel across 9 channel pairs is 6561 texture taps per pixel as a direct convolution. It needs a GPU FFT or a separable Gaussian-sum approximation, and every visitor's world drifts apart. Right for a future "fork your own tank" feature, wrong for *the* tank. |
| Server keyframes plus client GPU extrapolation | Best long-term fidelity per byte, but it requires the GPU port anyway. Adopt only if the audience makes bandwidth the binding constraint. |
| Server streams frames (**chosen**) | One source of truth, trivial to host, cacheable to effectively free, and the binary frame contract works unchanged for all three options. |

## Build order

### Tier 1: makes it a destination

1. ~~**Persistent world age.**~~ Shipped: `DAY 0 · 00:01:29` ticks from
   `born_at`. It does not yet survive a restart; the journal does.
2. ~~**The field journal.**~~ Shipped as append-only `journal.jsonl` plus a
   panel in the page. Entries already read like a log:
   "Draiara stirred in the first current."
3. **Named lineages.** Partly shipped. Names are generated, but they are not yet
   bound to identities from `lineage.segment_components`, so the journal has no
   recurring characters. Binding them is small and high value.
4. ~~**Ambient mode.**~~ Shipped behind the `AMBIENT` control.
5. **While you were gone.** On return, elapsed days, births, deaths, and a short
   timelapse. Not started.

### Tier 2: makes it beautiful

6. ~~**Real separable bloom and temporal trails.**~~ Shipped in
   `tank/assets/tank_renderer.js`.
7. ~~**A background that is not a void.**~~ Shipped: depth gradient, drifting
   particulate, and grain. Cold review had flagged the empty frame specifically.
8. **Generative audio.** WebAudio driven by mass, activity, and events. Roughly
   doubles perceived immersion for a couple hundred lines.
9. **Autonomous camera.** Slow drift and occasional push-in on the most active
   region. Converts an image into a shot.
10. **Daily poster.** One 4K still auto-rendered per day, archived as a gallery.

### Tier 3: makes it social

11. **Visitor nudges.** Rate-limited nutrient blooms, attributed in the journal.
    Very high engagement per line of code. Needs abuse limits before launch.
12. **Adopt a lineage.** Claim a name, get notified on split or extinction.
13. **Seed voting.** When the tank needs restocking, visitors choose among
    candidates from the existing expedition archive.
14. **Timelapse permalinks.** `/day/47` deep-links any past day.

### Tier 4: later

15. Multiple biomes running different rule families, as a wall of tanks.
16. Client-side GPU simulation for "fork this tank."
17. The neural appearance decoder already listed as a stretch goal.

## Handling the research track

Do not delete it, and do not move it yet.

`configs/qualification/cross_system_causal_v0.1_freeze.json` pins SHA-256 hashes
for 39 files by exact path, including `pyproject.toml`, `uv.lock`, `cli.py`,
`contracts.py`, and everything under `flow_lenia/`. Relocating any of them
breaks an unrelated qualification test in the root project.

The convolution the reader feels is mostly **the front page, not the file
layout**. The lowest-risk fix, with zero code impact:

1. ~~Rewrite `alien_garden/README.md` around the tank.~~ Done: the tank is now
   the first section, ahead of the status table.
2. Move the 40-row status table and the 20 result-document links into
   `docs/RESEARCH_STATUS.md` and link to it once, as an appendix.
3. Add new work under new paths only. `tank/` is additive and touches nothing
   pinned.

### The freeze was already stale before this work

Worth recording so it is not mistaken for pivot damage. All 39 pinned files are
byte-identical to committed `HEAD`, and none were modified here. The freeze was
computed at commit `e4f67f6`; two later Alien Garden commits, `7961f69` and
`ac29a47`, legitimately changed pinned files, so 39 of 39 hashes no longer
match the freeze document.

`alien_garden/AGENTS.md` covers exactly this case and says to report the
invalidation rather than silently refresh it from an Alien Garden sprint. It
needs a deliberate re-qualification round in the root project. The Alien Garden
test suite is unaffected: 166 passed after this work.

Physically splitting the package can wait until the cross-system freeze is
deliberately retired.

## Constraints that shaped the prototype

- No new dependencies: `pyproject.toml` and `uv.lock` are freeze-pinned, so the
  server is stdlib plus NumPy and the browser side has no libraries and no build
  step.
- Entry point is `python -m alien_garden.tank`, because `cli.py` cannot register
  a console script without breaking its pinned hash.
- The world is periodic, so field textures must use `REPEAT` wrapping or the
  torus seam becomes visible.
