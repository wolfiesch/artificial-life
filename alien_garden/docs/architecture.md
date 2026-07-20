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

The experiment spine wraps the reference engine without changing its equation:

```text
canonical experiment spec + named RNG streams
                    |
                    v
reference engine + scheduled interventions
                    |
                    v
strict .agrun artifact
     |              |              |
     v              v              v
scientific state   events       reconciled resources
     |
     +--> replay viewer
```

## Planned components

| Component | Responsibility | Status |
|---|---|---|
| `contracts.py` | Immutable, hashed multi-channel world state | Implemented |
| `flow_lenia/config.py` | Shared numerical world bounds | Implemented |
| `flow_lenia/reference.py` | Readable NumPy source-of-truth equation | Implemented |
| `flow_lenia/kernels.py` | Declared radial kernels and growth functions | Implemented |
| `flow_lenia/transport.py` | Periodic Sobel flow and mass-conserving transport | Implemented |
| `reference_case.py` | Versioned fixed-case loader and hash milestones | Implemented |
| `raw_preview.py` | Plain two-channel PNG inspection | Implemented |
| `trajectory.py` | Atomic, validated `.agtraj` evidence files | Implemented |
| `recording.py` | Reference-case recording workflow | Implemented |
| `viewer.py` and `viewer_assets/` | Static artifact-backed replay viewer | Implemented |
| `experiments.py` | Canonical specs, run identities, named RNG streams, interventions | Implemented |
| `accounting.py` | Deterministic events and reconciled resource ledgers | Implemented |
| `run_artifact.py` | Strict `.agrun` evidence container and manual promotion | Implemented |
| `experiment_runner.py` | Reference-backed deterministic experiment execution | Implemented |
| `batch.py` | Resumable matched-seed cohort execution | Implemented |
| `flow_lenia/backends/` | Measured optimized implementations | Later |
| `discovery/` | Quality-diversity archive and semantic expeditions | Later |
| `ecology/` | Resource fields and feedback into simulated dynamics | Later |
| `rendering/` | Visually rich but scientifically neutral display | Later |
| `integration.py` and `integration/` | Versioned artifact-only trajectory exchange | Implemented v0.1 |

## Delivery order

1. Reproduce the published Flow-Lenia equations with a deterministic NumPy engine. Done.
2. Freeze an independent Alien Garden case and mass-conservation checks. Done.
3. Establish published-creature parity when a licensed fixture and complete
   numerical conventions are available.
4. Build artifact replay and a scientifically neutral multi-channel viewer. Done.
5. Benchmark 128, 256, and 512 square worlds on the MacBook. Done.
6. Add the versioned experiment spine and matched-seed smoke cohort. Done.
7. Add an optimized backend only after measurements and reference parity tests.
8. Add automated creature discovery.
9. Introduce resource feedback, environmental variation, and lineage experiments.

The first engine should favor clarity over speed. An optimized backend is valid
only when its saved trajectories remain within declared numerical tolerances of
the reference engine.
