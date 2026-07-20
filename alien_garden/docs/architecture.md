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
                 |              +--> versioned ALife Lab artifact bridge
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
     +--> source-bound component/split observations
     +--> matched-seed ecology analysis
```

The discovery and visual surface consume the same immutable run artifacts:

```text
versioned expedition spec
          |
          v
resumable guided or random search
          |
          +--> checkpoint + bounded retained archive
                              |
                              +--> static searchable explorer
                              |       |
                              |       +--> binary replay microscope
                              |       +--> branch/remix request JSON
                              |
                              +--> deterministic offline tour capture
```

Search state, scientific state, and visual state remain separate. The browser
can alter palettes, channel ramps, overlays, camera framing, and tours without
writing back to a simulation artifact.

## Components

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
| `experiment_runner.py` | Backend-selectable deterministic experiment execution | Implemented |
| `flow_lenia/optimized.py` | Faster NumPy backend with reference parity coverage | Implemented |
| `batch.py` | Resumable matched-seed cohort execution | Implemented |
| `exploration.py` | Resumable archive-guided/random expeditions, normalized descriptors, bounded archive, branch/remix provenance | Implemented v0.2 |
| `exploration_benchmark.py` | Equal-budget descriptive search comparison | Implemented v0.1 |
| `explorer.py` and `explorer_assets/` | No-clobber searchable archive and interactive cinematic microscope | Implemented v0.1 |
| `capture.py` | Versioned tours and deterministic offline PNG capture | Implemented v0.1 |
| `ecology.py` | Hard-bounded resource fields, shared matter cost, and complete resource/matter equations | Implemented v0.2 |
| `lineage.py` | Periodic checkpoint components, conservative split candidates, and resemblance measurements | Implemented v0.1; no organism or heredity claim |
| `ecology_analysis.py` | Source-bound paired cohort report plus one lineage sidecar per run | Implemented v0.1 |
| Localized inherited rules and persistent identity | Reproduction, heredity, and ancestry across generations | Later |
| `integration.py` and `integration/` | Versioned artifact-only trajectory exchange | Implemented v0.1 |

## Delivery order

1. Reproduce the published Flow-Lenia equations with a deterministic NumPy engine. Done.
2. Freeze an independent Alien Garden case and mass-conservation checks. Done.
3. Establish published-creature parity when a licensed fixture and complete
   numerical conventions are available.
4. Build artifact replay and a scientifically neutral multi-channel viewer. Done.
5. Benchmark 128, 256, and 512 square worlds on the MacBook. Done.
6. Add the versioned experiment spine and matched-seed smoke cohort. Done.
7. Add an optimized backend only after measurements and reference parity tests. Done.
8. Add automated candidate discovery, cinematic exploration, and capture. Done for v0.1.
9. Add bounded resource feedback, shared matter cost, conservative split
   observations, and a frozen paired pilot. Done for v0.2.
10. Add localized inherited parameters, a persistent identity rule, and
    multi-generation tests before making reproduction or heredity claims.

The first engine should favor clarity over speed. An optimized backend is valid
only when its saved trajectories remain within declared numerical tolerances of
the reference engine.
