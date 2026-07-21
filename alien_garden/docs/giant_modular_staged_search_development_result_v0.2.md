# Giant Modular Life — staged search development result v0.2

## Outcome

The staged-search checkpoint is implemented and completed under its corrected
v0.2 contract. The six-axis descriptor now participates in archive retention
and parent selection, all six channel relationships can mutate independently,
every genotype receives the same initial matter field, and only eligible
64-step champions earn frozen 256-step runs.

The scientific result is mixed:

- Complexity-guided search produced 16/16 gate-eligible early candidates,
  compared with 11/16 for random search. Its candidates also had substantially
  higher mean coordinated dynamics and temporal sustainment.
- Random search occupied more search cells and produced greater channel-role
  differentiation gain at both horizons. Its best long candidate gained
  `0.01193` from the common start; the guided maximum was `0.00868`.
- The corrected finalists are smooth four-lobed patterns. This checkpoint did
  not deliver a visual leap over the earlier exploratory outlier.

This single development run does not show a guided-search advantage. It
identifies a real tradeoff: local archive-parent mutation improved viability and
coordination but converged too narrowly for the channel-role and visual targets.
No new 512×512 Colossus was promoted.

## Audit corrections before the final run

Three earlier ignored development attempts are not the evidence for this
result. A pre-commit audit found and corrected:

1. Global genotype restarts always beat local mutations under the first
   proposal chooser, so the nominal guided lane evaluated no descendants.
2. Differentiation bins were `0.125` wide while observed values were below
   `0.006`, making that archive axis inert.
3. Archive reload verified run hashes but trusted serialized descriptors,
   search cells, and champion identities.

The v0.2 contract freezes a 13-local-mutation/two-global-restart offspring mix,
uses gain bins at the observed `0–0.02` scale, and recomputes candidate IDs,
case bindings, descriptors, initial differentiation, gain, search cells, and
champions from bound `.agrun` files whenever an archive resumes. The final
guided run actually contains 13 parent-derived relational mutations, two global
restarts, and one initial candidate.

## Implemented search contract

| Contract | Implemented behavior |
|---|---|
| Search schema | `alien-garden-complexity-expedition-v0.2` |
| Archive schema | `alien-garden-complexity-expedition-archive-v0.2` |
| Descriptor | `alien-garden-complexity-descriptor-v0.2`, recomputed after every run and on archive reload |
| Rule genotype | 27 values: three global controls plus radius, growth center, growth width, and growth weight for each of six kernels |
| Initialization | Patch geometry, amplitude, and seed are frozen across all genotypes; no spatial channel separation is inserted |
| Mutation | One declared target-channel block plus one global control; deterministic global restart every seventh candidate |
| Search archive | Eligibility, six-axis novelty, and cells spanning extent, structure, dynamics, differentiation gain, and sustainment |
| Early horizon | 64 steps at checkpoints `0, 1, 8, 16, 32, 48, 64` |
| Long horizon | 256 steps at proportional checkpoints `0, 4, 32, 64, 128, 192, 256` |
| Promotion | Frozen no-backfill plan ranked by early differentiation gain, late differentiation, presentation interest, and candidate ID |
| Replay guard | Long runs must reproduce every checkpoint shared with the early run |

The old v0.2 general expedition and run-artifact schemas remain unchanged. The
staged-search v0.2 lane is additive.

## Development benchmark

Both lanes evaluated 16 candidates through step 64 and promoted four eligible
champions through step 256. They therefore used equal candidate and simulation
transition budgets in this run.

| Measurement | Complexity-guided | Random control |
|---|---:|---:|
| Early candidates | 16 | 16 |
| Parent-derived early candidates | 13 | 0 |
| Global/initial early candidates | 3 | 16 |
| Eligible at step 64 | **16** | 11 |
| Occupied search cells | 5 | **12** |
| Frozen long promotions | 4 | 4 |
| Eligible at step 256 | 4 | 4 |
| Total simulated transitions | 2,048 | 2,048 |
| Initial channel differentiation | 0.000566 | 0.000566 |

### Step 64 — all candidates

| Axis | Guided mean | Guided max | Random mean | Random max |
|---|---:|---:|---:|---:|
| Macro extent | **0.14968** | **0.15504** | 0.13845 | 0.15178 |
| Module-diversity proxy | **0.06764** | 0.09364 | 0.05801 | **0.10103** |
| Multi-scale richness | 0.77846 | 0.80672 | **0.79424** | **0.90617** |
| Regional channel differentiation | 0.00090 | 0.00163 | **0.00111** | **0.00248** |
| Differentiation gain from start | 0.00033 | 0.00107 | **0.00054** | **0.00191** |
| Coordinated dynamics | **0.94410** | **0.96494** | 0.61914 | 0.96200 |
| Temporal sustainment | **0.95456** | 0.97476 | 0.87736 | **0.98606** |

The guided lane strongly concentrated on large, coordinated, sustained
patterns. That concentration also reduced exploration: it retained less
multi-scale richness and less channel-role gain than the random control.

### Step 256 — promoted candidates only

| Axis | Guided mean | Guided max | Random mean | Random max |
|---|---:|---:|---:|---:|
| Macro extent | 0.15542 | **0.16843** | **0.15871** | 0.16802 |
| Module-diversity proxy | **0.09731** | **0.14484** | 0.05002 | 0.08193 |
| Multi-scale richness | 0.63115 | 0.70091 | **0.72819** | **0.87169** |
| Regional channel differentiation | 0.00620 | 0.00924 | **0.01083** | **0.01249** |
| Differentiation gain from start | 0.00563 | 0.00868 | **0.01026** | **0.01193** |
| Coordinated dynamics | **0.99940** | **0.99985** | 0.99132 | 0.99919 |
| Temporal sustainment | 0.88494 | 0.89511 | **0.91000** | **0.92639** |

The best guided differentiation-gain candidate is
`3768d7bb1825072ff0210f5255d8db1ab1133241184a6e257930148d1d882cf5`.
It is a parent-derived relational mutation, passed every long-horizon gate, and
reached differentiation `0.009244`, gain `0.008678`, and presentation-only
`large_coordinated_interest = 0.88759`.

The best random differentiation-gain candidate is
`782f2a3ff317656274731d6c17183dca633d56816d83cb1a01528742df6dbbc0`.
It reached differentiation `0.012494`, gain `0.011928`, and
`large_coordinated_interest = 0.90015`.

Both retain the connected four-lobed scaffold supplied by the initializer.
Neither result establishes emergent modularity or biological specialization.

## Visual checkpoint

Matched 156-frame deterministic tours were rendered for the two corrected
gain-maximizing finalists. Both are smooth, readable four-lobed forms. The
random finalist shows somewhat stronger cyan/magenta separation; the guided
finalist is more uniform and subdued. Neither is as internally intricate as the
earlier audit-failed global-search outlier.

That is a negative visual result. The renderer remains capable, but the search
objective converged toward scientific coordination at the cost of visual
articulation. The next search should maintain separate science and visual
archives rather than expecting one ranking to optimize both.

| Capture | Manifest SHA-256 |
|---|---|
| Guided finalist | `3ad563b8489d5e422fedb97be00a3a5acbd0a54b8e99ba34940ac4f7848ddae1` |
| Random finalist | `ff904cfd97fed965d0fe78d867e74e88cda151c9c185710536111c4d97baee1a` |

These are presentation artifacts bound to saved states. Their contours do not
establish anatomy, tissues, organs, or organismhood.

## Hash-bound development artifacts

| Item | SHA-256 |
|---|---|
| Staged expedition specification / ID | `7d625df37d82237733e5c1e90ee4ba3c409484cdf7f3e0ee23a7030086c3ce6d` |
| Benchmark v0.2 | `5b574a81b9c09bad59b05e5e6785015bb625020f56a13fcd209f5d555338910d` |
| Guided archive | `ea0ac2ffad31111cc4ae764269e1e969ab2ad34a05fcb3da04a54f2a0e0e9063` |
| Random archive | `606313b095dd86502141e8bf144ce121867b6a14874487cae55d943ab832e820` |
| Guided frozen promotion plan | `e615de313c25c710ae5df9cfc791cf04414d0e5762c3f786b03144c9f719e247` |
| Random frozen promotion plan | `19ad66c326226cc5ead8f1c1aa8a7a3915fafb4d782673a3a8bde6edf4134e1d` |
| Guided finalist early run | `6b35700e20c301054d093c17cd85d8d1f9a9e2623cc7e1af225324faa495e3e4` |
| Guided finalist long run | `63e60fbc53768a4a729ba81c6eeca40fc0dccef371f2a664ec1349ff546908ff` |
| Guided finalist final state | `bc03de768044ec1222029c230092838fe25abd5f15df5f79b30fa6c73e62575b` |

An immediate no-clobber resume recomputed every descriptor and reproduced the
same benchmark hash. Generated scientific artifacts remain ignored under
`artifacts/giant-modular-complexity-benchmark-v04/`; tours remain ignored under
`output/giant-modular-complexity-*-v03/`.

## Proof boundary

This checkpoint supports deterministic rule-only channel-role search,
search-time six-axis retention, fixed-initial-state comparisons, gain-aware
cells, frozen earned promotion, strict archive replay validation, and exact
shared-horizon replay.

It does not support a general search advantage, emergent biological
specialization, modules, organs, organismhood, reproduction, fitness,
adaptation, selection, evolution, intelligence, or open-endedness. The random
control's better differentiation gain and broader coverage are central results,
not caveats to hide.

## Next development checkpoint

1. Freeze several discovery seeds and untouched holdout seeds; optimize median
   and worst-seed differentiation gain instead of one fixed start.
2. Run a 2×2 ablation separating expanded genotype from complexity-guided
   selection.
3. Maintain a scientific archive and a separate presentation archive so
   visually intricate candidates survive even when they are not scientific
   champions.
4. Add cloned-channel, shared-component, and cross-channel-interaction controls
   before interpreting spatial channel roles.
5. Promote a new Colossus only if one candidate passes the holdouts and remains
   both scientifically credible and visually worth scaling.
