# Living Microscope 2.0 — Sprint 1 completion v0.2

Sprint 1 of the Living Evolution epic is complete. Alien Garden can now present
saved simulations as luminous dark-field specimens in the browser and in a
deterministic offline PNG sequence. The visual layer remains separate from the
simulation and from the scientific claims.

The human-readable epic roadmap is
[`living_evolution_epic.html`](living_evolution_epic.html). The earlier browser
renderer checkpoint is recorded in
[`living_microscope_sprint_v0.1.md`](living_microscope_sprint_v0.1.md).

## What shipped

| Part | Sprint 1 result |
|---|---|
| Living browser mode | WebGL2 tissue, membrane, curvature, local depth, haze, resource tint, and saved-frame motion traces |
| Motion evidence | Cyan arrival, magenta recession, and a faint wake are derived from the current and previous saved checkpoints |
| Inspection modes | Scientific mode preserves smooth false color; Raw mode preserves exact source pixels |
| Deterministic capture | NumPy uses the same tissue and membrane visual language and records the current and previous source-state hashes for every PNG |
| Evidence bundle | One click downloads the PNG, canonical render receipt, and a hash manifest in a deterministic uncompressed ZIP |
| Recovery | WebGL context loss reveals the Scientific canvas and a notice, then restores Living mode when the context returns |
| Limits | Worlds outside the supported one-to-four-channel Living range receive a visible Scientific fallback |
| Visual proof | Three distinct retained specimens and a 15.6-second three-subject scene were captured |

## How motion stays honest

```text
previous saved checkpoint ----+
                              +--> display-only difference --> color and wake
current saved checkpoint -----+

saved simulation data ----------------------------------------> unchanged
```

The browser uses a small one-step optical-flow estimate. The offline renderer
uses the same arrival and recession differences with a softened wake. Neither
renderer creates motion when no previous saved checkpoint exists. The render
receipt identifies both checkpoints whenever the trace is active.

These cues help a person see where a pattern expanded or receded. They do not
prove locomotion, life, intention, heredity, or adaptation.

## Versioned output

| Document or renderer | Version |
|---|---|
| Browser renderer | `living-microscope-webgl-v0.2` |
| Offline renderer | `living-microscope-numpy-v0.2` |
| Offline capture manifest | `alien-garden-offline-capture-v0.2` |
| Render receipt | `alien-garden-presentation-receipt-v0.2` |
| Presentation ZIP manifest | `alien-garden-presentation-bundle-v0.1` |

The receipt advances to v0.2 because its structure now includes the temporal
reference and motion settings. Its job remains narrow: bind a presentation to
its exact inputs and settings.

## Visual evidence

Ignored runtime outputs are under:

- `output/playwright/living-microscope-v0.2/specimen-8e0da168.png`
- `output/playwright/living-microscope-v0.2/specimen-957d20e5.png`
- `output/playwright/living-microscope-v0.2/specimen-89bc521e.png`
- `output/living-microscope-scene-v0.2/alien-garden-living-microscope-v0.2.mp4`

The film is 15.6 seconds, 1280 by 720 pixels, 30 frames per second, H.264, and
contains no synthetic in-between simulation states. Camera positions ease
between recorded checkpoints, but every picture identifies one actual saved
checkpoint. Its SHA-256 is
`f80b1e3d65ba043253ea0f26c6794bb6ceb04f7d6d3ab116c98fed0567f605c3`.

A fresh no-clobber explorer build is available at
`output/living-microscope-v0.2-final/`. Generated outputs are intentionally not
tracked by Git.

## Verification

- The full Alien Garden suite passes: 150 tests.
- Focused capture and explorer tests prove repeatable PNG bytes, temporal source
  binding, validation of the previous state, and publication of the WebGL asset.
- Chromium loaded the shader and the final retained specimens with zero console
  warnings or errors.
- Browser export produced a valid three-file ZIP; CRC checks and both stored
  SHA-256 hashes passed inspection.
- Forced WebGL context loss showed the Scientific fallback, then restored
  `living-microscope-webgl-v0.2` without a warning.
- `ffprobe` confirmed the final film is H.264, 1280 by 720, 30 fps, and 15.6
  seconds long.

## Next sprint

Sprint 2 is Giant Modular Life. It reuses this stable visual foundation while
expanding the scientific search space in three bounded stages:

1. **Capacity:** establish a deterministic 256×256, three-channel, multi-scale
   world with exact replay, complete provenance, and measured compute cost.
2. **Complexity Foundry:** add versioned descriptors for body scale, persistent
   modularity proxies, multi-scale structure, channel specialization, and
   coordinated motion, with gates that reject size alone, noise, fragmentation,
   and renderer-only changes.
3. **Colossus Trials:** promote a declared shortlist to 512×512, retain failed
   trials, and produce an evidence-bound macro-to-micro scene. Controlled
   perturbation and recovery remain a later extension rather than a Sprint 2
   requirement.

Lineage recording remains passive so later work can trace provenance without
changing the simulation. The family-tree interface is postponed; Sprint 2
prioritizes larger candidate patterns, honest complexity measurements, and an
unmistakable visual change. Candidate bodies and modules are measurements or
presentation language, not claims of organisms, organs, adaptation, or
open-ended evolution.

Before broadening the renderer again, use the full retained archive to tune
membrane thickness and internal detail for unusually faint, dense, or
multi-part patterns.
