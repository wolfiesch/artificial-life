# Trajectory Artifacts and Replay

## Why the artifact exists

A replay should show saved scientific state, not quietly rerun the simulation.
Alien Garden therefore records evidence in one `.agtraj` file before building a
viewer. The viewer reads only that validated file.

```text
declared case JSON
        +
verified checkpoint states
        |
        v
one atomic .agtraj file
        |
        +--> validation and CLI inspection
        |
        +--> static replay viewer
```

## Format v0.1

`.agtraj` is a ZIP container with exactly three members:

| Member | Contents |
|---|---|
| `manifest.json` | Schema, engine/backend versions, world shape, steps, masses, and hashes |
| `case.json` | The complete declared case used to generate the trajectory |
| `fields.npy` | Float32 checkpoint arrays shaped as `[frames, channels, height, width]` |

The manifest hashes both `case.json` and `fields.npy`. Loading also reconstructs
every immutable `WorldState` and verifies its state hash and channel masses.
Unknown, missing, duplicated, reordered, or changed contents are rejected.

## Safe publication behavior

Artifact creation writes a temporary file beside the destination, finishes and
flushes it, then creates the final path with an atomic no-clobber operation. If
the final path already exists, recording fails instead of replacing evidence.
The same no-clobber default applies to generated viewer directories.

## Commands

From `alien_garden/`:

```bash
uv run alien-garden record
uv run alien-garden inspect artifacts/two_channel_teardrop_v0.1.agtraj
uv run alien-garden build-viewer artifacts/two_channel_teardrop_v0.1.agtraj
cd output
python -m http.server 8765 --bind 127.0.0.1
```

Then open `http://127.0.0.1:8765/replay-viewer/`.

Generated artifacts and viewers are ignored by Git. The source case, schemas,
viewer implementation, tests, and design target are committed.
