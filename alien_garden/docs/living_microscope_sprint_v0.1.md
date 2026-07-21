# Living Microscope 2.0 — Sprint 1 checkpoint v0.1

This checkpoint begins the visual half of the Living Evolution epic. It changes
how saved Alien Garden fields are presented in the expedition explorer. It does
not change a simulation rule, a saved field, or a scientific measurement.

The human-readable epic roadmap is
[`living_evolution_epic.html`](living_evolution_epic.html). The generated visual
target is
[`design/living-microscope-2-target-v1.png`](design/living-microscope-2-target-v1.png).

## What exists now

| Part | Current result |
|---|---|
| Living mode | A WebGL2 shader derives membrane light, tissue depth, curvature, local glow, resource tint, and a vignette from exact saved fields. |
| Scientific mode | The existing channel colors use smooth interpolation without the derived tissue treatment. |
| Raw mode | The original saved pixels remain visible with hard edges for direct inspection. |
| Fallback | A browser without WebGL2 receives Scientific mode and a visible notice instead of a blank canvas. |
| Evidence binding | The browser exports a canonical render receipt containing the renderer version, settings, source artifact hash, field hash, and scientific-state hash. |
| Capture | PNG stills and real-time tour recording use the active presentation canvas. |

The renderer is a separate static asset,
`src/alien_garden/explorer_assets/living_renderer.js`. The explorer builder now
hashes and publishes it beside the existing HTML, CSS, and application code.

## Why the modes are separate

```text
saved scientific frame
          |
          +---- Raw: exact pixels
          |
          +---- Scientific: smooth false-color field
          |
          +---- Living: presentation-only light and tissue shader
                            |
                            +---- render receipt points back to frame hashes
```

Raw is the easiest place to check what the simulation actually saved. Living is
the easiest place to see the same structure as a layered specimen. Switching
between them does not rerun or mutate the world.

## Render receipt v0.1

The new `alien-garden-presentation-receipt-v0.1` document records:

- candidate and source run identity;
- frame index and simulation step;
- matter, resource, state, and scientific-state SHA-256 hashes;
- presentation mode and renderer version;
- palette, exposure, channel visibility and gains;
- resource and grid overlays;
- camera center, zoom, and output canvas size; and
- the explicit statement that presentation settings do not qualify the saved
  scientific state.

It is a display receipt, not a new scientific artifact format and not a claim
that the resulting pattern is an organism.

## Visual result

The old microscope enlarged a 128 by 128 field with nearest-neighbor pixels.
The v0.1 Living mode keeps the three-part geometry but gives it a continuous
cyan membrane, separated magenta tissue, internal field contours, soft depth,
and a dark-field optical treatment. The generated target deliberately goes
further than this first implementation; it remains the direction for later
Sprint 1 slices rather than evidence of a shipped result.

Review captures are ignored runtime output under
`output/playwright/living-microscope-v0.1/`:

- `before-raw-microscope.png`
- `after-living-microscope.png`
- `review-raw-mode.png`
- `review-render-receipt.json`

## Verification at this checkpoint

- JavaScript syntax checks pass for the explorer and renderer assets.
- The focused explorer publication test passes and checks that
  `living_renderer.js` is present in the build manifest.
- Chromium initializes the WebGL2 shader with zero console warnings or errors.
- The same step-512 candidate switches between Living and Raw modes in place.
- The browser exported a valid receipt bound to scientific state
  `3c3d499d49307eef747f210602b49aed1d3d791074a2739472b0317977e64f8d`.
- A fresh no-clobber explorer build is published under
  `output/living-microscope-v0.1-final/`.

## What remains in Sprint 1

This is a strong first renderer slice, not the end of Living Microscope 2.0.
The next slice should:

1. add motion-aware trails and field-flow cues that are derived from adjacent
   saved frames;
2. bring the deterministic offline PNG renderer into visual parity with the
   browser recipe;
3. capture three distinct retained specimens and one 15–30 second scene;
4. add a downloadable PNG-plus-receipt bundle rather than two manual exports;
5. test WebGL context loss and the one-to-four-channel limit; and
6. tune membrane thickness and internal detail across the full archive rather
   than one hero specimen.

Sprint 2 begins only after those shared visual pieces are stable enough to reuse
inside the qualified lineage explorer.
