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

## Experiment run format v0.2

`.agrun` is the strict evidence container for an experiment run. It has exactly
twelve members:

| Member | Contents |
|---|---|
| `manifest.json` | Run identity, matter/resource/scientific frame hashes, metric-declaration hash, and component hashes |
| `spec.json` | Canonical experiment specification, explicit ecology parameters, and derived named RNG seeds |
| `provenance.json` | Source revision/dirty state, backend, package, Python, NumPy, and platform versions |
| `case.json` | Exact reference-case document |
| `fields.npy` | Float32 matter checkpoints used by replay and rendering |
| `resource_fields.npy` | Float32 immutable scientific resource checkpoints; never a rendering input |
| `equations.json` | Per-step resource input, regeneration, consumption, loss, totals, tolerance, and state-chain hashes |
| `metric_declaration.json` | Versioned pattern-persistence/collapse formulas, directions, checkpoints, and thresholds |
| `metrics.json` | Deterministic metric results under that declaration |
| `events.json` | Ordered resource event stream |
| `accounting.json` | Resource inputs, regeneration, consumption, loss, and final reconciled balances |
| `evidence.json` | Explicit promotion history with automated claims disabled |

The run ID is the SHA-256 hash of canonical `spec.json`. Loading verifies every
member hash, reconstructs immutable matter and resource states, validates
resource equations and checkpoints, recomputes metric results, reconciles
accounting, and rejects undeclared members. It performs these checks from the
artifact alone; it does not invoke a runner. Promotion creates a new no-clobber
artifact and advances exactly one evidence level with caller-supplied references.
It does not infer scientific claims.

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
