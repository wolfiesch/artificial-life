# Sprint 2 result: inhabitants, and one world instead of wallpaper

Date: 2026-07-27

Two things shipped: the tank has recurring named characters, and panning no
longer reveals the same world tiled forever.

## The tiling fix

The world is a torus, and the renderer sampled it with `fract()` under `REPEAT`
wrapping, so panning past an edge re-entered the same period and the tank read
as infinite wallpaper.

Fixed in `tank/assets/tank_renderer.js` and `tank.js`:

- **Fit zoom is a hard floor.** Zoom 1 is by construction the zoom at which the
  world exactly fills the viewport's smaller axis. Zooming out past it is
  impossible.
- **Panning clamps to one period.** Per axis, if the visible extent is smaller
  than the world the centre is clamped to `[extent/2, 1 - extent/2]`; if the
  frame is wider than the world on that axis there is nowhere to pan and it
  locks to centre. One definition, `renderer.clampCamera()`, shared by drag,
  wheel, and double-click.
- **One camera, not two.** `tank.js` no longer keeps a duplicate camera. It
  reads `renderer.camera` before each gesture and writes through `setCamera`,
  which returns the clamped result, so dragging into a wall stops there instead
  of banking invisible offset.
- **The surplus is water, not a repeat.** At fit the frame is wider than one
  period on the long axis, so the region beyond the world has to be drawn as
  something. Content fades to zero across the outer 4 percent of each axis and
  the water deepens over a wider 13.5 percent band that continues past the
  boundary, so the band and the region beyond are one gradient.
- **Ambient drift is bounded by the clamp.** Drift is capped by whatever slack
  the clamp leaves, so at fit the view holds still instead of grinding against
  the wall, and drift returns as you zoom in.

Verified directly against the running 512x512 tank:

| Check | Result |
|---|---|
| Default load | camera exactly `(0.5, 0.5, zoom 1)`, whole world in frame |
| Hard pan, all four directions | camera holds at `(0.500, 0.500)` |
| Zoom out to 0.02 | clamped to 1 |
| Zoom 8, pan to corners | `(0.0625, 0.1383)` and `(0.9375, 0.8617)`, exactly half-extent inside bounds |
| Console | zero errors, `gl.getError()` 0 |

## A larger world, which gzip made free

The tank moved from 256x256 to **512x512**, four times the area.

Bandwidth was the expected blocker and turned out not to be one. Quantized
matter fields are smooth and highly redundant, so gzip is worth far more here
than on typical binary data.

| Grid | Raw frame | Gzipped | Ratio |
|---|---|---|---|
| 256x256 | 128 KB | 13 KB | 9.6x |
| 512x512 | 512 KB | 15 KB | 34.4x |
| 640x640 | 800 KB | 16 KB | 51.6x |

Measured live on the running server: **512 KB to 29 KB, 17.8x**. At 6 frames per
second that is about 0.7 Mbit/s per viewer, so the larger world costs
essentially nothing to serve.

The tank also switched from the pinned engine to `search.fast_engine.FastFlowLenia`,
which is bit-exact and 1.38x faster. Measured effect at 512x512: **8.8 to 12.58
steps per second**.

## Inhabitants

`tank/inhabitants.py` binds procedural names to tracked component identities, so
the field journal has recurring characters instead of one-off names. It reuses
`lineage.segment_components` and `identity.track_identity_transition` rather
than inventing new tracking.

`InhabitantTracker.update(state)` returns journal-ready `(kind, text, x, y)`
tuples and self-throttles, so the world loop can call it every step. Names
follow `continuation` edges unchanged; splits number children within the
lineage stem; merges keep the oldest name; absent forms expire.

Live journal from the running tank:

```
[split] Where Coriara had been, separate forms now drift in the eastern
        reaches: Coriara II and Coriara III.
[calm]  A close pass in the northern reaches left Coris and Ashvein joined in
        one form, still marked Ashvein.
[calm]  The outlines of Draiara and Moravein met near the center and now move
        as one; my notes retain Draiara.
```

### Three bugs found by reading the output

The first acceptance run looked fine until the names were read closely.

1. **Compounding numerals.** Children were named by appending to the parent's
   display name, which produced `Vorelyx II II` and eventually
   `Coriara II II II II`. Fixed by giving each `Inhabitant` a `stem` and
   numbering within the stem, so a lineage reads `Vorelyx`, `Vorelyx II`,
   `Vorelyx III`, `Vorelyx IV`.
2. **Splits with one child.** A split that yields a single child is a
   continuation that changed identity key. Reporting it invented a division
   that never happened and burned a lineage number. Now treated as
   continuation.
3. **Merges with one parent.** Same class of error in the opposite direction,
   reporting a meeting where nothing joined. Now suppressed.

All three were only visible by reading the journal text, not from event counts.

## Live state

512x512, 2 channels, 12.5 steps per second, stocked from
`configs/tank_stock_v1_large.json` with 16 copies of the confirmed mover. The
population grew past 40 components; the journal tracks named lineages through
splits and merges.

```bash
cd alien_garden
uv run --active python -m alien_garden.tank \
  --size 512 --kernel-radius 13 --steps-per-second 13 \
  --stock configs/tank_stock_v1_large.json
```

## What is still open

- **The 24 hour unattended soak has not been run.** Longest observed continuous
  run is about 20 minutes. Stability past that is unverified.
- Inhabitant names are not yet surfaced in the browser UI beyond the journal
  text; there is no hover-to-identify on a creature.
- `snapshot()` on the tracker is implemented but not yet exposed through
  `/api/state`.

## What is not claimed

Splits and merges here are connected-component observations under
`lineage.segment_components`. The journal voice is deliberately evocative, but
nothing in this sprint establishes organisms, reproduction, heredity, or
evolution. A creature "dividing" means one qualified component became two.
