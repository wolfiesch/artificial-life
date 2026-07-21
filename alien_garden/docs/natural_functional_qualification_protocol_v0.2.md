# Step-resolved heredity qualification protocol v0.2

## Question

Can the disclosed v0.2 mechanism produce at least one clean, three-level
parent-to-child lineage in a garden configuration that was not available while
the mechanism was being designed?

This is a narrow mechanical heredity test. A passing result would mean that
localized behavioral information was copied at accepted split events, then
mutated within its declared bounds, across at least three split levels. It would
not establish organismhood, biological reproduction, fitness, adaptation,
evolution, or open-endedness.

## What is frozen

The freeze manifest binds exact source, configuration, test, and protocol file
hashes. The important scientific rules are:

| Rule | Frozen choice |
|---|---|
| Simulation length | 320 steps per case |
| Backend | Optimized NumPy, checked against the reference backend at known split boundaries |
| Cohort size | 16 configurations |
| Identity observation | Every consecutive step |
| Parent selection | Dominant-parent rule with all threshold-clearing alternatives retained |
| Copy event | The whole parent event must contain at least two children and every accepted edge from that parent must be a clean split |
| Mutation | One deterministic bounded local mutation per copied child |
| Persistence | Every split child must remain independently identifiable for at least one later transition |
| Required depth | Three clean split levels |
| Replacement | None, including after errors or failed gates |

The v0.1 qualification cohort and every disclosed development seed and parameter
vector are excluded either explicitly or because they lie outside the frozen
grid and new seed range. The v0.2 cohort is derived only after a future drand
Quicknet round is public. The exact round, relays, exclusions, and derivation
domain live in `configs/heredity_qualification_freeze_v0.2.json`.

## Per-run gates

Every completed run keeps all seven gate outcomes:

1. At least one qualified split exists.
2. Every copied child receives the parent's packet before mutation.
3. Every copied child receives exactly one bounded local mutation.
4. Every copied child persists independently for the declared window.
5. The accepted identity graph contains no merge or complex edge.
6. No child has unresolved competing parents.
7. The clean identity graph reaches at least three split levels.

A run passes only if all seven gates pass. A large apparent depth cannot hide a
tangled identity graph: q02 and q14 demonstrated why the merge and ambiguity
gates remain separate.

## Cohort-level gates

The qualification passes only when all of the following are true:

- every frozen file hash matches and the frozen paths are clean;
- the loaded freeze manifest exactly matches the manifest in the freeze commit;
- the freeze commit predates the beacon publication;
- all three declared relays return the same round, signature, and randomness;
- the saved cohort exactly matches deterministic derivation from that beacon;
- all 16 configurations are retained and complete;
- the 11 false-claim controls replay byte-for-byte, including same appearance
  with a different packet and the same packet without a parent edge;
- at least one unseen run passes all seven per-run gates;
- one unseen split-bearing artifact with a rejected candidate rejects all five
  saved-evidence corruption attacks;
- no artifact claims natural biological reproduction or heredity; and
- an independent second evaluation reproduces the scientific payload and every
  artifact hash exactly.

The requirement for a rejected-candidate corruption attack is intentionally
strict. If the unseen cohort contains no artifact to which that attack applies,
the qualification fails rather than silently substituting development evidence.

## Execution order

```text
finish development and tests
          |
          v
freeze exact rules and future round
          |
          v
commit and use a clean detached worktree
          |
          v
wait for all three relays to publish the round
          |
          v
fetch beacon -> derive all 16 cases -> run evaluation 1
                                      -> run evaluation 2 separately
          |
          v
compare complete payloads and artifact hashes
          |
          v
build an explorer from the strongest passing artifact, if one exists
```

No threshold, parameter, identity rule, case, or attack may be changed after the
beacon outcome is visible. Failures and execution errors remain first-class
results. A later attempt would require a disclosed protocol version, a new
freeze commit, and a different future beacon round.

## Held-out adaptation

Adaptation is a stretch gate and is not required for this qualification. It
would need a separate frozen intervention in which a heritable difference
causes better performance under a held-out environmental change. It must never
be inferred merely from lineage depth or survival.
