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

## Experiment run format v0.1

`.agrun` is the strict evidence container produced by the experiment spine. It
has exactly eight members:

| Member | Contents |
|---|---|
| `manifest.json` | Run identity, backend, world, frame hashes, resources, evidence level, and component hashes |
| `spec.json` | Canonical experiment specification and derived named RNG seeds |
| `provenance.json` | Source revision/dirty state, backend, package, Python, NumPy, and platform versions |
| `case.json` | Exact reference-case document |
| `fields.npy` | Float32 scientific checkpoints consumable by replay and rendering |
| `events.json` | Ordered intervention event stream |
| `accounting.json` | Resource inputs, consumption, loss, and final reconciled balances |
| `evidence.json` | Explicit promotion history with automated claims disabled |

The run ID is the SHA-256 hash of canonical `spec.json`. Loading verifies every
member hash, reconstructs every state, regenerates scheduled events, reconciles
resource accounting, and rejects undeclared members. Promotion creates a new
no-clobber artifact and advances exactly one evidence level with caller-supplied
references. It does not infer scientific claims.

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
uv run alien-garden run-cohort configs/smoke_resource_cohort.json \
  --output artifacts/experiment-spine-smoke
uv run alien-garden inspect-run 'path/to/run.agrun'
cd output
python3 -m http.server 8765 --bind 127.0.0.1
```

Then open `http://127.0.0.1:8765/replay-viewer/`.

Generated artifacts and viewers are ignored by Git. The source case, schemas,
viewer implementation, tests, and design target are committed.
