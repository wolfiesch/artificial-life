# Alien Garden Architecture

## Product direction

Alien Garden will combine a scientifically inspectable simulation with a rich
visual surface. The simulation owns truth; the renderer owns presentation.

```text
declared world + creature parameters
                 |
                 v
deterministic Flow-Lenia reference engine
                 |
                 +--> immutable scientific trajectory
                 |              |
                 |              +--> hashes, mass accounting, events
                 |              +--> future ALife Lab artifact bridge
                 |
                 +--> visual renderer
                                |
                                +--> palettes, trails, glow, camera
```

A rendering change cannot be allowed to change the scientific trajectory.

## Planned components

| Component | Responsibility | Status |
|---|---|---|
| `contracts.py` | Immutable, hashed multi-channel world state | Implemented |
| `flow_lenia/config.py` | Shared numerical world bounds | Implemented |
| `flow_lenia/reference.py` | Readable NumPy source-of-truth equation | Next |
| `flow_lenia/kernels.py` | Declared radial kernels and growth functions | Next |
| `flow_lenia/backends/` | Measured optimized implementations | Later |
| `discovery/` | Quality-diversity archive and semantic expeditions | Later |
| `ecology/` | Resources, loss, consumption, and interventions | Later |
| `rendering/` | Visually rich but scientifically neutral display | Later |
| `integration/` | Versioned trajectory exchange | Later |

## Delivery order

1. Reproduce canonical Flow-Lenia dynamics with a deterministic NumPy engine.
2. Freeze known-creature parity cases and mass-conservation checks.
3. Build replay and a scientifically neutral multi-channel renderer.
4. Benchmark 128, 256, and 512 square worlds on the MacBook.
5. Add an optimized backend only after parity and measurements.
6. Add automated creature discovery.
7. Introduce resources, environmental variation, and lineage experiments.

The first engine should favor clarity over speed. An optimized backend is valid
only when its saved trajectories remain within declared numerical tolerances of
the reference engine.
