# Natural functional heredity qualification result v0.1

## Verdict

**The frozen v0.1 unseen qualification failed.** No unseen run passed all nine
heredity gates, and one of the sixteen fixed runs lost every qualified component
before the final checkpoint. The result does not establish garden-generated
multigeneration functional heredity, natural reproduction, adaptation, or
evolution.

This is a useful negative result rather than an absent result. Fifteen runs
completed, every completed run passed the causal behavior gate, the cohort
contained 30 measured split events and 52 bounded mutation records, three runs
passed eight of nine gates, all frozen evidence attacks responded correctly,
and the entire failure repeated exactly.

## Frozen qualification identity

| Item | Exact value |
|---|---|
| Frozen commit | `634a0a1ebf31c49d2c3742ced5bab5f0ecd27527` |
| Commit time | `2026-07-21T01:21:53Z` |
| Drand quicknet round | `30598271` |
| Expected publish time | `2026-07-21T01:42:57Z` |
| Observed randomness | `9aee653f8fcdaca07cd97f88b2ad142f1a20590dcc21f05809ab0c0e7cf8772e` |
| Beacon record canonical SHA-256 | `b4b75bc992f935a3db15f0c72785af1097efc8bb5a41994f811d630f2bf321aa` |
| Cohort manifest scientific hash | `0f1e19f3911fa9f54c33867edd106d4d6c2c5cb84897510a33dacceed69509d4` |
| First scientific payload hash | `a61737d88f43aa39953574d66d93dd6d193844cdf422b83e157f59e223cd6021` |
| Second scientific payload hash | `a61737d88f43aa39953574d66d93dd6d193844cdf422b83e157f59e223cd6021` |
| Completed artifact hashes match | Yes, all 15 |
| Qualification passed | No, in both repeats |

The complete ignored evidence directory is
`artifacts/heredity-qualification-v0.1-r30598271/`. The first and second
canonical `summary.json` files are byte-identical at SHA-256
`1b0a4feb6a012bfa4e465b7b2a0f70f1b124ba2b9ec28f1d58f658a4367c6bc1`.
The repeat comparison file has SHA-256
`ecb5546b5e3fa59e0847fafd7d335fd37c8347c40782a677b380423852e454fa`.

## Frozen checks

| Check group | Result |
|---|---:|
| Frozen file hashes, clean worktree, and pre-beacon commit | 4/4 pass |
| Beacon record hash, round, signature-derived randomness, relay agreement, and timing | 5/5 pass |
| Cohort derivation and retention | 2/2 pass |
| All configurations completed | **Fail: 15/16** |
| Behavior causality in completed runs | 15/15 pass |
| Cohort contains an identity-qualified split | Pass: 30 events |
| At least one run passes all nine heredity gates | **Fail: 0/16** |
| No natural reproduction or heredity claim in artifacts | 15/15 pass |
| Exact visible red-team replay | 11/11 pass |
| Frozen unseen-artifact attacks | 4/4 pass |

Overall, 16 of 18 qualification checks passed. The two failed checks remain in
both retained summaries.

## Run outcomes

| Outcome | Count | Meaning |
|---|---:|---|
| Completed | 15 | Produced strict replay artifacts |
| Execution error | 1 | `q00` had no qualified component at step 672 |
| Passed all nine gates | 0 | v0.1 qualification failed |
| Passed eight gates | 3 | `q07`, `q08`, and `q10`; each failed only depth three |
| Reached measured depth three or greater | 3 | Rejected because copying, persistence, or merge ambiguity also failed |
| Runs with no measured split | 3 | Correctly failed split, copy, mutation, persistence, and depth gates |

The three clean near-misses each produced a persistent first-generation split
with causal packet behavior, direct pre-mutation copying, complete mutation
records, bounded local mutation, child persistence, and no merge or complex
edge. None produced a clean second and third split generation. Their artifact
hashes are:

| Case | Gates | Depth | Artifact SHA-256 |
|---|---:|---:|---|
| `heredity_q_07_7a0d11f5360e` | 8/9 | 1 | `8bf0daa79050dbd49a2a18fdad7522a6d8c8f23355941735bb801312d3cc5c18` |
| `heredity_q_08_ee5e996d9324` | 8/9 | 1 | `7dd2eae800db5a805519b7682403a15e85ca616511ac50ec3370d8be7f3b6330` |
| `heredity_q_10_b3fcd88beecb` | 8/9 | 1 | `2c62cb26e8cc39aa123103536777b702b2d6d04415a8cf28fe23970942e01a5c` |

Several runs reached larger numeric depth values, including depths 3, 6, and 7.
Those values do not rescue the claim: the same graphs contained failed copy,
child-persistence, merge, or complex-edge gates. The frozen evaluator therefore
refused to convert visually busy branching into heredity evidence.

## Beacon fetch recovery

The first frozen CLI fetch attempt failed before cohort derivation or simulation.
`fetch_beacon_record` called the strengthened verifier before assigning the
record's own `beacon_record_sha256`, so the otherwise agreeing responses were
rejected because the hash was absent.

Frozen code and rules were not edited. The recovery reconstructed the already
declared record fields from the same three frozen relays, assigned the hash with
the frozen `canonical_sha256` function, and passed the unchanged frozen verifier
before deriving the cohort. No cohort or simulation outcome existed before the
recovery. The retained recovery record has SHA-256
`4e58d171ef9982a9d1f9946cf7fa4c505d998ddf1cb310d67089272d04e24742`.

This recovery preserves outcome independence, but the ordering bug must be
fixed under a later code version before another freeze.

## Adversarial and replay evidence

The exact controlled 11-attack report replayed at SHA-256
`c78b83b7bdc584a352bc36c9b34cbb7926ac9dba5ed51c4eb3427b23965796d3`.
The unseen-artifact matter-byte corruption, derived-identity falsification, and
run-identity falsification were rejected. Changing renderer metadata left the
scientific artifact hash unchanged.

Both complete evaluations produced the same scientific payload and the same 15
artifact hashes. Exact repetition establishes deterministic failure; it does
not turn the failed heredity gate into a pass.

## Visual evidence

The existing lineage explorer was built from `q07`, the strongest clean
near-miss. It contains 33 matter checkpoints, one root, four persistent split
children, direct packet values, four local mutations, and all nine gate cards.
The corrected interface labels it `Unseen garden run`, `1 split level`, and
`Observed depth-1 packet lineage`; it also visibly reports `8 / 9`,
`FAILED GATES PRESENT`, and the failed three-split-level gate. Its corrected
build file has SHA-256
`e6c084f4f54b607913d5097938ab981f5c127524c1eb90a0f9d15f88c130dc3a`.

## Claim boundary and next version

v0.1 directly supports the following narrower statements:

- The frozen active packet affected Flow-Lenia behavior in all completed unseen
  cases.
- Some unseen garden-generated splits copied that packet before bounded local
  mutation and produced persistent first-generation children.
- The identity, corruption, replay, and no-retuning machinery detected and
  retained failures as designed.

v0.1 does **not** support multigeneration garden heredity. A v0.2 development
cycle should study why clean first-generation children usually remain stable
without splitting again, why later branching often introduces packet drift and
merge ambiguity, and why one world loses every qualified component. Any changed
dynamics, gates, tracking rules, or tolerances require a disclosed version and a
new future beacon.
