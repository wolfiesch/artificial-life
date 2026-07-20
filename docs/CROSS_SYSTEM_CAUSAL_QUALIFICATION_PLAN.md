# Cross-system causal qualification plan

## Objective

Build and qualify a substrate-neutral way to measure **caused scientific-state
divergence** in EvoGrid and Alien Garden. The framework must compare a treatment
only with its own matched control. It must not rank the raw scores of the two
systems or turn state change into an unsupported claim about adaptation,
evolution, or open-endedness.

This document is the durable scoreboard for the large development goal. It is
updated when evidence changes the best next step, while frozen qualification
rules are never changed after their qualification data becomes visible.

## How the pieces connect

```text
EvoGrid pair                         Alien Garden pair
evolving + matched control           coupled + uncoupled control
          |                                      |
          +---------- .alifetraj v0.1 -----------+
                                 |
                    strict pair-integrity checks
                                 |
                    normalized post-change distance
                                 |
                    within-system causal effect records
                                 |
                 visible attacks -> freeze -> new evidence
```

The root project owns validation, comparison, attacks, freezing, and reporting.
Alien Garden owns its simulator and `.agrun` exporter. The projects exchange
only the public `.alifetraj` artifact; neither imports the other's private code.

## What exists today

| Capability | Status | Evidence boundary |
|---|---|---|
| `.alifetraj` v0.1 state bridge | Built and clean-smoke tested | Scientific arrays, environment, events, configuration, hashes, and source provenance |
| Generic within-run state-change score | Development-tested | Describes motion/change only |
| EvoGrid behavioral qualification | Passed separately | Supports claims only inside the frozen EvoGrid protocol |
| Declarative held-out EvoGrid workflow | Built | EvoGrid-only; useful as a design reference, not a cross-system runner |
| Cross-system paired causal descriptor | Built and development-tested | Five clean pairs across both systems |
| Cross-system red-team suite | Passed visible development | 40 / 40 attacks passed twice |
| Frozen cross-system qualification | Passed | 16/16 unseen pairs, 24/24 gates, exact repeat hash, and 34/34 receipt checks |
| Post-processing evidence auditor | Official receipt passed | 34/34 checks verified saved hashes, gate retention, artifact provenance, and exact repeat without changing the metric |

## Measurement contract to build

One comparison record contains a treatment artifact, its matched control, a
declared intervention step, and the exact checkpoint schedule expected before
the files are opened. A valid pair has the same source system, seed, spatial
shape, channel identities, time unit, time step, and checkpoint schedule.

The primary descriptor is normalized treatment/control state distance after the
intervention. Each state is converted to a probability-like distribution by
dividing by its total non-negative mass, then compared with total-variation
distance. To avoid an all-or-nothing answer when exact cells have completely
different channel labels, the final value averages five views: exact cells,
channel totals, total density by location, and two coarser spatial grids. In
plain English, the value is zero when the scientific matter is in the same
places and channels, and grows toward one as those distributions separate. This
makes the descriptor insensitive to a harmless common change of units while
retaining both spatial and channel information.

Required outputs per pair:

| Output | Meaning |
|---|---|
| Prefix check | Treatment and control scientific states are exactly equal at all declared checkpoints before intervention |
| Post-change series | Normalized state distance at every checkpoint from intervention onward |
| Terminal divergence | Distance at the last checkpoint |
| Mean post-change divergence | Average distance after intervention |
| Environment divergence | Separate context showing whether resource fields differ; never folded silently into the state score |
| Evidence bindings | Artifact hashes, source revision, configuration hash, event hash, checkpoint list, channel IDs, and declaration hash |

The first version is a causal **divergence descriptor**, not an adaptation
metric. A positive value means the declared intervention changed the recorded
state relative to its control, assuming the pair declaration and integrity
checks are sound. It does not say the change was useful, inherited, improving,
or open-ended.

## Development and qualification lanes

| Lane | Data may guide changes? | Purpose |
|---|---:|---|
| `dev_public` | Yes | Build the comparison, attack it, and set policies using already-visible evidence |
| `qualification_hidden` | No | One evaluation of newly derived, tuning-withheld pairs under the frozen policy |
| `sealed_confirmation` | No | Optional later replication from evidence not controlled by this repository |

Qualification data becomes visible the moment any scientific state, score,
check result, or outcome-derived summary from that cohort is inspected. After
that point, failed rules are reported as failures; they are not relaxed or
retuned on the same cohort.

## Work plan and live status

| Phase | Deliverable | Current state |
|---|---|---|
| 1. Define finish line | This plan, claim boundary, lanes, and completion criteria | Complete |
| 2. Pair evaluator | Versioned declaration, strict loader, causal divergence, CLI, tests | Complete; focused tests pass |
| 3. Visible development cohort | EvoGrid and Alien Garden matched pairs with reproducible artifacts | Complete; five pairs passed and repeated exactly |
| 4. Metric red team | Representation-preserving and evidence-corrupting attacks with frozen expected outcomes | Complete; 40/40 visible attacks passed twice |
| 5. Freeze | Hash-bound code/config/policy plus future cohort derivation | Complete at `e4f67f6`; target round was still unpublished |
| 6. Qualification | One untouched run, machine-readable report, failed gates preserved | Complete; 24/24 frozen gates passed on round `30584416` |
| 7. Final audit | Full tests/builds, reproducibility rerun, limitations, and clean local commit | Complete; exact repeat, 34/34 receipt checks, both frozen packages green |

Phase 6 ran from the clean detached worktree at `e4f67f6`. The evidence auditor
ran afterward against the saved, immutable outputs; it was not a qualification
gate and could not alter the frozen result.

## Required red-team attacks

The visible red team must distinguish harmless representation changes from
scientific corruption.

| Attack | Expected result | Why |
|---|---|---|
| Multiply both states by a positive common scale | Same divergence | A unit change should not alter the result |
| Permute state channels and their declarations together | Same divergence | Channel storage order is not scientific meaning |
| Remove a required checkpoint | Reject pair | Missing time evidence can hide when divergence began |
| Falsify a declared event with internally consistent file hashes | Reject or fail an explicit coherence gate | Container hashes alone cannot establish truthful event meaning |
| Pair a state trajectory with the wrong environment | Reject or fail an explicit coherence gate | Resource context is part of causal evidence |
| Merge distinct state channels | Reject pair | Combining meanings destroys declared scientific detail |
| Spatially scramble post-intervention state | Materially alter the divergence and record attack detection | Location is part of these spatial systems |
| Compare different seeds, source systems, or checkpoint schedules | Reject pair | They are not matched controls |

If a semantic corruption cannot be detected from `.alifetraj` v0.1 alone, the
result is not papered over. The contract must be extended through an explicit
new version, or the limitation must remain a failed completion item.

## Freeze requirements

Before qualification, save one no-clobber freeze record containing:

- hashes of the evaluator, exchange reader, metric, declaration schema, and
  red-team policy;
- exact pair types, seeds/configuration derivation, checkpoint schedule, and
  intervention rules;
- metric formulas and numerical tolerances;
- expected pass/fail behavior for every attack;
- all qualification gates and report wording boundaries; and
- a commitment to the source revision and clean/dirty state.

The qualification cohort must be disjoint from visible development seeds and
world parameter fingerprints. The derivation must be committed before the new
trajectories are generated or inspected.

## Completion criteria

The large goal is complete only when every item below has current, saved
evidence. The live requirement-by-requirement ledger is
`docs/cross_system_causal_completion_audit_v0.1.md`:

1. A versioned paired declaration and evaluator work for at least one EvoGrid
   pair type and one Alien Garden pair type through `.alifetraj`, without
   cross-importing private packages.
2. Every accepted pair is hash-bound and passes matching, checkpoint, channel,
   pre-intervention-prefix, event, and environment-coherence checks.
3. The descriptor is deterministic, bounded, scale invariant, channel-order
   invariant, zero for identical pairs, and sensitive to meaningful
   post-intervention spatial/state divergence.
4. All required visible red-team attacks have explicit expected outcomes and
   pass those expectations on both systems where the attack is applicable.
5. A freeze artifact binds implementation, policy, cohort derivation, gates,
   and claim language before qualification evidence is visible.
6. A tuning-withheld cohort with no seed or world-parameter overlap is run once
   under the frozen protocol. All results, including failed gates, are retained.
7. Repeating the same frozen run produces the same scientific payload hashes.
8. Root and Alien Garden focused tests pass, both packages build, and the
   evidence reports include exact commands, hashes, limitations, and the
   project boundary.
9. Claims remain no broader than the evidence. Passing can establish a robust
   cross-system causal-divergence measurement on the declared cohorts; it
   cannot by itself establish adaptation, evolution, or open-endedness.

## Decisions still allowed during visible development

- Exact event/environment coherence rules after inspecting what v0.1 exposes.
- Which EvoGrid causal controls make the clearest development pairs.
- Whether Alien Garden needs a longer checkpoint schedule to provide useful
  post-intervention evidence.
- Numerical tolerances justified by deterministic reruns.
- Whether a v0.2 exchange contract is needed to bind intervention semantics.

These decisions become fixed at Phase 5. Qualification results may motivate a
new protocol version, but never a revision of the already-observed evaluation.

### Visible numerical decision log

The first production red-team run found that multiplying float32 states by 37
and writing them back changed the normalized divergence series by at most
`1.07593123656e-8` across the five visible pairs. This comes from float32
rounding, not the formula's scale dependence. The development policy therefore
sets the representation-invariance absolute tolerance to `2e-8`, roughly twice
the worst visible error and still below one float32 machine epsilon. This value
must be frozen before qualification and must not be widened in response to
qualification results.
