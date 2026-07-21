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
| `explorer.py` and `explorer_assets/` | No-clobber searchable archive, interactive cinematic microscope, and source-bound presentation bundles | Implemented v0.2 |
| `capture.py` | Versioned tours and deterministic Living-style offline PNG capture with adjacent-checkpoint binding | Implemented v0.2 |
| `ecology.py` | Hard-bounded resource fields, shared matter cost, and complete resource/matter equations | Implemented v0.2 |
| `lineage.py` | Periodic checkpoint components, conservative split candidates, and resemblance measurements | Implemented v0.1; no organism or heredity claim |
| `ecology_analysis.py` | Source-bound paired cohort report plus one lineage sidecar per run | Implemented v0.1 |
| `heredity.py` | Matter-bound behavioral values, mobility effect, growth/cost copying, and bounded local mutation | Development primitives implemented v0.1 |
| `identity.py` | Periodic overlap/composition graph for continuation, split, merge, complex, and new components | Development fixtures implemented v0.1 |
| `heritage.py` | Source-bound passive marker replay, identity records, bounded split copy, and no-clobber `.agheritage` artifacts | Implemented v0.1; not functional heredity |
| `functional_heritage.py` and `controlled_pedigree.py` | Causal mobility probe, direct packet copying, replayed mutation, persistent identity, attacks, and deterministic `.agfunctional` artifact | Controlled three-generation fixture implemented v0.1 |
| `natural_functional.py` and `heredity_qualification.py` | Source-bound garden runs, future-beacon cohort derivation, frozen gates, artifact attacks, and exact repeat comparison | Frozen unseen v0.1 completed and failed; first-generation copying observed, multigeneration qualification remains |
| `identity_v2.py` and `heredity_v2.py` | Audited dominant-parent resolution plus exact, hash-bound copying at accepted consecutive-step splits | Development primitives implemented v0.2; changed mechanism, not v0.1 replay |
| `natural_functional_v2.py` and `natural_functional_v2_artifact.py` | Step-resolved active-packet runner, empty-component episodes, immutable `.agheredity2` archives, and strict independent replay | Four of sixteen frozen unseen v0.2 cases pass all seven run gates |
| `heredity_v2_analysis.py` | Read-only counterfactual identity replay over strict retained v0.1 artifacts | Implemented v0.1; exact repeat, no source-state changes |
| `heredity_v2_redteam.py` | Visible member, ancestry, digest, candidate, and case corruption attacks | Five of five attacks pass on the q11 development archive |
| `heredity_v2_development.py` | No-clobber full known-cohort artifacts and exact cohort comparison | Corrected 16-case development cohort repeats exactly; never an unseen qualification |
| `heredity_v2_parity.py` | One-step reference/optimized comparisons at strict saved split boundaries | Numeric and identity parity pass at nine boundaries across q07, q11, and q13 |
| `heredity_qualification_v2.py` | Future-beacon cohort derivation, seven per-run gates, all-case retention, strict replay, controls, unseen corruption attacks, and exact repeat comparison | Frozen v0.2 passed: 4/16 runs, 17/17 cohort checks, exact repeat |
| `lineage_explorer_v2.py` | Strict-replay static family tree, split-copy/mutation inspector, rejected-candidate audit, qualification receipt binding, and explicit proof boundary | Unseen qualified q08 site browser-verified; scientific state unchanged |
| `functional_redteam.py` | Named false-claim and corruption attacks with canonical no-clobber reports | Visible development red team passes 11/11; frozen unseen artifact attacks pass 4/4 |
| `lineage_explorer.py` | Replay-only static family tree, packet inspector, checkpoints, and gate display | Controlled and strongest unseen near-miss browser-verified v0.1 |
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
10. Add localized inherited parameters, a persistent identity rule, and a
    passive marker artifact. Done for the v0.5 development foundation.
11. Bind the functional packet to identity-qualified, independently persistent
    children across multiple controlled generations. Done for the constructed
    v0.1 qualification fixture.
12. Freeze the policy and qualify source-bound, garden-produced splits in an
    unseen cohort. The v0.1 attempt failed; the separately frozen v0.2 mechanism
    passed its narrow localized functional-inheritance claim without establishing
    biological reproduction or adaptation.
13. Diagnose the v0.1 failure without rewriting it, then build and red-team a
    separately versioned step-resolved v0.2 mechanism. Identity-only replay and
    the q11 split-bearing development artifact, full known-case stress cohort,
    parity checks, frozen unseen cohort, and qualified visual replay are complete.

The first engine should favor clarity over speed. An optimized backend is valid
only when its saved trajectories remain within declared numerical tolerances of
the reference engine.
