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
  server.py         read-only local HTTP and JSON service
  static/
    index.html      semantic application shell
    styles.css      black scientific-instrument design system
    app.js          Canvas renderer, filters, charts, and playback
```

The package is deliberately isolated from the simulation engine. A viewer bug
must not change a scientific artifact or alter a simulation result.

## Browser contract

The browser receives `alife-lab-catalog-v0.1` and
`alife-lab-run-view-v0.1` documents. A run view contains these broad sections:

| Section | Meaning |
|---|---|
| `identity` | Experiment, artifact, run, configuration, condition, and seed |
| `timeline` | Generation bounds and named intervention markers |
| `viewport` | Renderer kind, dimensions, palette, and state frames |
| `charts` | Named numeric series aligned to the timeline |
| `metrics` | Scalar scores with status and direction |
| `audit` | Explicit causal labels and their status |
| `capabilities` | Honest feature negotiation for optional UI panels |
| `provenance` | Artifact hashes and source revision |

The v0.1 transport places the small EvoGrid states directly in the run response.
Future adapters may add chunked or streamed transports without changing the
meaning of the surrounding fields.

## Adapter rule

An experiment adapter must answer four questions:

1. Can it recognize this artifact without guessing from colors?
2. How does it list runs and their filterable identity?
3. How does it map raw state into a declared renderer kind?
4. Which charts, audits, and inspection abilities are genuinely supported?

The EvoGrid adapter recognizes the trajectory manifest and exposes a
`categorical-grid` viewport. A future particle adapter might expose `particles`
with positions and radii; the application shell would remain the same.

## Capability negotiation

Optional panels depend on explicit flags:

| Capability | Current EvoGrid status | Reason |
|---|---|---|
| Grid cell inspection | Supported | Genome value exists at each coordinate |
| Per-generation charts | Supported | Structured event records exist |
| Causal audit | Supported | Labels and diagnostics are saved |
| Genealogy summary | Supported | Parent-child records are saved |
| Per-cell ancestry | Unsupported | Spatial organism identity is not saved |
| Live control | Unsupported in v0.1 | Prototype is a replay reader |

The frontend displays an unavailable explanation rather than constructing fake
data when a capability is false.

## Local safety

- Bind to `127.0.0.1` by default.
- Resolve only configured artifact directories.
- Treat artifact files as read-only.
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
