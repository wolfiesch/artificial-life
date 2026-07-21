# Natural functional heredity qualification protocol v0.1

## Decision being tested

The test asks whether at least one previously unseen Alien Garden run produces a
clean, mechanically measured chain of localized functional information across
three split levels. Passing requires all nine frozen gates in one run. A split
that later merges, a child that disappears before the next checkpoint, a packet
that only resembles its parent's packet, or an unrecorded mutation does not
count.

The narrow positive claim is localized **functional inheritance** in a
garden-generated, identity-qualified split lineage. The protocol does not test
organismhood, natural biological reproduction, fitness, adaptation, evolution,
or open-endedness.

## What was visible before the freeze

The controlled three-level pedigree and all eleven visible red-team attacks were
available during development. Twenty-four retained candidates from the first
garden expedition were run for 512 steps. Three of those disclosed candidates
were also run for 1,024 steps. No disclosed run passed all nine gates: one
512-step run passed eight gates but reached only one split level, while a longer
run reached three counted split levels only through later ambiguous merge and
complex edges and therefore remained rejected.

Those failures informed one pre-freeze duration decision: the qualification
window is 1,024 steps so a run has time to produce later generations. Copy,
identity, persistence, mutation, and merge rules were not loosened. Every
disclosed parameter vector and seed is listed in the freeze manifest and cannot
enter the unseen cohort.

## Freeze and unseen cohort

```text
commit exact code, inputs, gates, and cohort policy
                      |
                      v
 wait for drand quicknet round 30598271 (2026-07-21 01:42:57 UTC)
                      |
                      v
require three frozen relays to return the same round/signature/randomness
                      |
                      v
derive 16 unique parameter combinations and seeds without running the simulator
                      |
                      v
run and retain all 16, including errors and failed gates
                      |
                      v
repeat into a different no-clobber directory and compare exact scientific hashes
```

The beacon target is 600 rounds, or 30 minutes, after the observed selection
round. The cohort derivation uses only the frozen beacon randomness, candidate
index, and field name. It does not examine simulation scores. Candidate
replacement is forbidden.

## Passing rule

The overall qualification passes only when all of the following are true:

1. Every frozen file has its declared SHA-256 hash, the frozen paths are clean,
   and the commit predates the beacon.
2. The saved beacon record hash recomputes exactly, all three declared relays
   agree after the publish time, and the returned randomness equals SHA-256 of
   the returned signature.
3. The cohort is exactly the cohort derived from the frozen manifest and beacon.
4. All 16 configurations are retained and finish evaluation.
5. Every completed run passes the causal behavior probe.
6. The cohort contains at least one identity-qualified split.
7. At least one run passes all nine heredity gates, including three split levels.
8. The exact 11/11 development red-team report replays byte-for-byte.
9. All four frozen artifact-corruption and renderer controls respond as declared.

The first and second evaluation outputs must also have identical scientific
payload hashes and identical `.agfunctional` artifact hashes. Exact repetition
does not turn a failed qualification into a pass; it only shows that the failure
is reproducible.

## No-retuning rule

After the target beacon is published, no code, threshold, parameter menu,
checkpoint, candidate, seed, attack, or reporting rule may change within v0.1.
Every failed gate and execution error remains in the saved output. If v0.1
fails, it is reported as a failed qualification. Any later attempt requires a
new version, a written reason for the change, and another future beacon.

## Beacon proof boundary

The harness checks exact agreement across the three frozen relays and checks the
drand rule that the published randomness is the SHA-256 hash of the signature.
It does not perform its own BLS cryptographic signature verification, so the
result must not claim that stronger verification step.
