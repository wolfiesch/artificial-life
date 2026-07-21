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
| `equations.json` | Per-step resource input/regeneration/consumption/loss plus matter transport/growth/cost totals, tolerances, and state-chain hashes |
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

The v0.2 equation component adds complete matter accounting while the `.agrun`
container remains v0.2. Readers still accept the earlier v0.1 equation component
so the first expedition remains inspectable.

## Lineage and ecology analysis sidecars

`.aglineage.json` is a strict, source-bound observation document. It records the
source `.agrun` hash, the exact observation settings, checkpoint components,
candidate splits, and conservative heredity assessments. It is written
atomically and refuses to replace an existing file.

`analysis.json` validates a complete matched-seed cohort, rechecks every run
hash, publishes one lineage sidecar per run, and summarizes condition means and
paired differences from the uncoupled control. It includes hashes of the
analysis and lineage source files. The whole output directory is no-clobber.

`.agheritage` is a deterministic ZIP sidecar bound to one exact `.agrun`. It
contains the passive marker declaration, frozen identity declaration, source
lineage observation, matter-bound marker checkpoint arrays, persistent identity
records, and bounded split-copy events. Its manifest hashes every member and the
source implementations. Reading can also recheck the exact source `.agrun`.

This artifact establishes passive marker transport/copy only. Functional
behavioral packets, independent child persistence, multiple generations, and
biological claims remain outside v0.1.

`.agfunctional` is a deterministic controlled-qualification ZIP. It stores the
constructed pedigree's matter and packet arrays, the exact behavior reference
case, functional/parameter/identity/lineage declarations, mutation records,
identity graph, nine derived gates, and hashes of the implementations used to
build it. Reading replays the causal mobility probe and every local mutation,
then reconstructs the graph and gates. The v0.1 fixture reaches three split
generations with one later persistence transition per child.

The controlled artifact proves the inheritance mechanism can pass its declared
tests. It is not source-bound evidence that the garden dynamics produced
reproduction, and it explicitly records natural reproduction or heredity as
unsupported.

`controlled-redteam.json` is the canonical no-clobber report for the 11 named
development attacks. It binds the baseline evidence and four specifications by
SHA-256, records the generator source hashes, and stores every expected and
observed response. Its strict reader checks canonical JSON, the exact attack
set, every hash, and a recomputed summary.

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
uv run alien-garden observe-lineage 'path/to/run.agrun' \
  --spec configs/lineage_observation_v0.1.json \
  --output 'path/to/run.aglineage.json'
uv run alien-garden trace-heritage 'path/to/run.agrun' \
  --trait-spec configs/passive_trait_packet_v0.1.json \
  --identity-spec configs/identity_tracking_v0.1.json \
  --output 'path/to/run.agheritage'
uv run alien-garden inspect-heritage 'path/to/run.agheritage' \
  --source 'path/to/run.agrun'
uv run alien-garden build-functional-fixture \
  --output 'path/to/pedigree.agfunctional'
uv run alien-garden inspect-functional-heritage \
  'path/to/pedigree.agfunctional'
uv run alien-garden redteam-functional-heritage \
  --output 'path/to/controlled-redteam.json'
uv run alien-garden inspect-functional-redteam \
  'path/to/controlled-redteam.json'
uv run alien-garden analyze-ecology 'path/to/cohort/summary.json' \
  --lineage-spec configs/lineage_observation_v0.1.json \
  --output 'path/to/new-analysis-directory'
uv run alien-garden inspect-run 'path/to/run.agrun'
cd output
python3 -m http.server 8765 --bind 127.0.0.1
```

Then open `http://127.0.0.1:8765/replay-viewer/`.

Generated artifacts and viewers are ignored by Git. The source case, schemas,
viewer implementation, tests, and design target are committed.
