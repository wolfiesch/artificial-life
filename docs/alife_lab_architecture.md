# ALife Lab Architecture

## Purpose

ALife Lab is a local browser interface for running and replaying artificial-life
experiments. EvoGrid is the first adapter, not the permanent shape of the app.

The selected visual target is
[`design/alife-lab-black-ui-target-v1.png`](design/alife-lab-black-ui-target-v1.png).

## Repository boundary

```text
src/amst/lab/
  __main__.py       local launch command
  catalog.py        artifact discovery and experiment adapters
  live.py           bounded, in-memory EvoGrid live sessions
  server.py         local HTTP and JSON service
  static/
    index.html      semantic application shell
    styles.css      black scientific-instrument design system
    app.js          Canvas renderer, filters, charts, and playback
```

The browser package observes the simulation through a read-only callback. The
same seed and condition produce identical state, event, and lineage hashes with
or without that callback. A viewer bug therefore cannot silently change a
scientific result. Replay artifacts remain read-only. A completed live session
is saved only when the user presses the explicit immutable-export control.

## Browser contract

The browser receives `alife-lab-catalog-v0.1` and
`alife-lab-run-view-v0.1` documents. Replay and live modes use the same broad
run-view sections:

| Section | Meaning |
|---|---|
| `identity` | Experiment, artifact, run, configuration, condition, and seed |
| `timeline` | Generation bounds and named intervention markers |
| `viewport` | Renderer kind, dimensions, palette, and frame transport |
| `charts` | Named numeric series aligned to the timeline |
| `metrics` | Scalar scores with status and direction |
| `audit` | Explicit causal labels and their status |
| `capabilities` | Honest feature negotiation for optional UI panels |
| `provenance` | Artifact hashes and source revision |

A live response also includes `session`, with its ID, running state, newest
completed generation, and speed. `timeline.available_end` tells the browser how
far it can scrub while the rest of the run is still being computed.

Saved replays use `raw-little-endian-v0.1`. `GET /api/run` returns the run's
identity, charts, metrics, dimensions, numeric type, and a recommended chunk
size, but no state frames. The browser then requests only the required bounded
range from `GET /api/run/frames`. That endpoint returns compact binary values
instead of expanding every cell into JSON text. The browser keeps fetched
chunks in memory and quietly fetches the next one before playback reaches it.

```text
immutable artifact                     browser

manifest + charts ---- GET /api/run --> run shell and timeline
state chunk N ----- GET /api/run/frames --> requested generations
state chunk N+1 -------- prefetch ------> smooth next playback step
```

New reaction-diffusion and explicit live-export artifacts store states as
individually hashed compressed chunks. Each chunk is checked against its
manifest hash when read. Existing artifacts with one `states.npz` remain
readable: the server extracts the requested bounded slice and sends it through
the same browser protocol. The original full-trajectory `state_sha256` remains
the scientific identity in both formats.

Chunk size adapts to world area. Small worlds normally travel 16 generations at
a time; large worlds reduce that count toward one generation so one request
does not unexpectedly consume browser memory. Live sessions remain ordinary
short JSON polling because their state is already bounded by the in-memory
session and the existing live contract.

## Side-by-side comparison

Comparison is a browser workspace built from two ordinary run-view documents;
it is not a new simulation mode or a new artifact format. The left side is the
primary run and may be either a saved replay or an in-memory live session. The
right side is always a saved, immutable run loaded through the existing
`GET /api/run` endpoint.

```text
primary replay or live run ----> left grid ----+---- one generation control
                                                |
saved artifact run -----------> right grid ----+---- cell-difference summary
```

The shared control requests the same generation from both runs. If the saved
reference ends earlier, its final available generation remains visible and the
interface states that it was clamped. Direct cell differences are shown only
when both views declare the same experiment, renderer kind, and grid size.
Charts, metrics, causal labels, provenance, and cell inspection continue to
describe the primary left-hand run; the panel labels make that boundary
explicit. Comparison does not write either run or change a live trajectory.

## Adapter rule

An experiment adapter must answer four questions:

1. Can it recognize this artifact without guessing from colors?
2. How does it list runs and their filterable identity?
3. How does it map raw state into a declared renderer kind?
4. Which charts, audits, and inspection abilities are genuinely supported?

The EvoGrid adapter recognizes the trajectory manifest and exposes a
`categorical-grid` viewport. The reaction-diffusion adapter recognizes its own
manifest and exposes a quantized `continuous-field` viewport with an explicit
numeric display range. A future particle adapter might expose `particles` with
positions and radii; the application shell would remain the same.

## Capability negotiation

Optional panels depend on explicit flags:

| Capability | Current EvoGrid status | Reason |
|---|---|---|
| Grid cell inspection | Supported | Genome value exists at each coordinate |
| Per-generation charts | Supported | Structured event records exist |
| Causal audit | Supported | Labels and diagnostics are saved |
| Genealogy summary | Supported | Parent-child records are saved |
| Per-cell ancestry | Unsupported | Spatial organism identity is not saved |
| Live control | Supported for EvoGrid | The browser controls a real in-memory run at generation boundaries |
| Continuous-field replay | Supported for reaction-diffusion | Quantized activity fields retain a declared 0 to 1 display range |

The frontend displays an unavailable explanation rather than constructing fake
data when a capability is false. During a live run, causal badges and final
metrics remain visibly pending. They appear only after the complete trajectory
has been scored.

## Live session flow

```text
browser START
     |
     v
POST /api/live/session ----> EvoGrid worker thread (starts paused)
     |                              |
     |                              v
     +<---- GET snapshots ---- read-only generation callback
     |
     +---- POST play / pause / step / speed
```

The current transport uses short JSON polling because the grid is small and the
server is local. The manager keeps at most eight sessions and removes the oldest
finished session when necessary. Closing the server stops its workers. A future
larger simulation can replace polling with streaming without changing the run
view's meaning.

## Immutable live export

```text
completed live trajectory
          |
          v
temporary sibling directory -- hashes + manifest + scores
          |
          v
atomic rename into export root -- register with replay catalog
```

Only completed sessions can be exported. The artifact ID includes the
experiment, configuration, condition, seed, and a state-hash prefix. The writer
never replaces a non-identical destination. Repeating the same export returns
the existing identical artifact. Publication uses a temporary sibling and one
atomic rename, so an interrupted write cannot appear as a finished artifact.

The manifest records the source revision captured when the live session began,
not whichever revision happens to be checked out when export is pressed.

## Local safety

- Bind to `127.0.0.1` by default.
- Resolve only configured artifact directories.
- Treat artifact files as read-only; keep unsaved live runs in memory.
- Limit live-session count and JSON request size.
- Serve only packaged static files.
- Do not execute values found in manifests.
- Do not expose a public port or remote route by default.

## Launch

```bash
uv run amst-lab \
  --artifact artifacts/evogrid-modes-v0.2-a98c396 \
  --port 8765
```

Then open `http://127.0.0.1:8765`.

Use `--no-open` to leave browser opening to the caller. Additional
`--artifact` arguments can be supplied when comparing artifact cohorts.
`uv run python -m amst.lab` is an equivalent direct module launch.
