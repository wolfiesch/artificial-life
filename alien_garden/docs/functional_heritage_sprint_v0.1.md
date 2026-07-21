# Controlled functional inheritance sprint v0.1

## Result

Alien Garden now has a deterministic three-generation qualification fixture for
matter-bound behavioral information. The fixture passes all nine frozen gates
and is saved as a self-checking `.agfunctional` artifact.

This is a test of the inheritance machinery, not a claim that a garden creature
reproduced. The family tree is deliberately constructed from simple matter
shapes. A separate replay of the frozen Flow-Lenia reference case proves that
the inherited `mobility` value can change actual simulated movement.

```text
same reference matter
        |
        +-- mobility 0.0 --> next-state hash A
        |
        +-- mobility 1.0 --> next-state hash B
                                  A != B

constructed parent
        |
        +-- split --> two children -- persist
                              |
                              +-- split --> grandchildren -- persist
                                                    |
                                                    +-- split --> great-grandchildren -- persist
```

## Frozen evidence

| Measurement | Result |
|---|---:|
| Saved checkpoints | 5 |
| Qualified split transitions | 3 |
| Split children | 6 |
| Replayed bounded mutations | 6 |
| Maximum generation depth | 3 |
| Passed gates | 9 / 9 |
| Failed gates | 0 |
| Controlled functional inheritance | Supported |
| Natural reproduction or heredity | Not supported |

The causal mobility probe uses `two_channel_teardrop_v0.1` from the embedded
`reference_world.json` document. Starting from exactly the same matter, the
`mobility=0.0` and `mobility=1.0` packets produce different next-state hashes
and an L1 matter difference of `15.357440133753698`.

| Probe value | Next-state SHA-256 |
|---|---|
| Initial matter | `82cdb586563548f06d966004ad7deb5b4767ed80c040e5d35be008bc9f9d350d` |
| Mobility `0.0` | `07adf452f49cfed009f32b1539a8039e5af18c6c2364b554a4f773407886d16e` |
| Mobility `1.0` | `c3851ef386e786c064627a05730beea136fbbfd2530de696eab1b3e9050eda5b` |

## Nine required gates

| Gate | What it prevents |
|---|---|
| Packet changes actual Flow-Lenia state | Calling an inert label functional |
| At least one qualified split | Calling a lookalike a child |
| Every child copies the parent before mutation | Guessing inheritance from appearance |
| Mutation records replay as complete hash chains | Editing packet arrays without a valid event |
| Every split child receives one declared mutation | Quietly omitting descendants from the record |
| Every mutation is bounded and mask-bound | Mutating too far or outside the child |
| Every split child persists one later transition | Counting a momentary fragment as an offspring lineage |
| No merge or complex identity edge | Counting branches that immediately recombine |
| Three-generation depth | Calling a single split multigeneration evidence |

The mutation check is active replay, not label checking. The reader starts from
the saved pre-mutation packet, applies each requested local mutation through the
production mutation function, and requires every intermediate and final hash to
match.

## Attacks that fail

Focused tests deliberately reject:

- a visually matching component with the wrong packet;
- the same packet appearing elsewhere without a parent-child edge;
- a requested mutation above the frozen bound;
- a packet value too small to change the float32 Flow-Lenia state;
- a pedigree too shallow to meet the three-generation gate;
- split branches that merge again;
- changed artifact array bytes; and
- attempts to overwrite an existing artifact.

The complete 11-attack retained report, including falsified identity, missing
mutation records, reordered checkpoints, detached packet hashes, and the
renderer-only control, is documented in
`functional_heritage_redteam_result_v0.1.md`.

## Artifact and reproducibility

Generated evidence is ignored by Git at:

- `artifacts/functional-heritage-v0.1/controlled-three-generation.agfunctional`
- `artifacts/functional-heritage-v0.1/controlled-three-generation-replay.agfunctional`

Both independent builds are byte-identical:

`3861c9f8fea19562a8e1f2b974f4f4f5b8ed5ddc62594b4e9eef40ea1d14d2b3`

The deterministic ZIP stores the exact matter and packet arrays, all four
versioned specifications, the embedded behavior reference case, the identity
graph, mutation records, derived gate results, and hashes of the implementation
files used to build it. Reading recomputes the graph, packets, mutations,
behavior probe, and gates. Publishing is atomic and refuses to replace an
existing path.

Build and inspect it with:

```bash
uv run alien-garden build-functional-fixture \
  --output artifacts/functional-heritage-v0.1/controlled-three-generation.agfunctional
uv run alien-garden inspect-functional-heritage \
  artifacts/functional-heritage-v0.1/controlled-three-generation.agfunctional
```

## Proof boundary and next step

The sprint proves that Alien Garden can carry a behavior-changing packet through
a controlled family tree, copy it before bounded child mutation, and reject
several common false positives. It does not prove that Flow-Lenia dynamics
created the splits, that any component is an organism, that the descendants are
viable, or that inherited differences improve performance.

The next qualification should use a source-bound simulated run instead of
hand-built matter shapes. It should freeze the policy before deriving an unseen
cohort, require independently persistent natural split candidates, repeat the
attacks against those runs, and keep adaptation under a separate held-out
resource gate.
