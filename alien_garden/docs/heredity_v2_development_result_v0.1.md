# Heredity v0.2 development result v0.1

## Status

Alien Garden now has a separate development lane for addressing the frozen v0.1
heredity failure. It does not alter the retained v0.1 artifacts, gates, or
verdict. The lane separates two different kinds of change:

```text
retained v0.1 checkpoints
          |
          +-- identity-only replay --> measures whether weak cross-matches caused tangles
          |
          +-- step-resolved v0.2 run --> changes dynamics through explicit split copying
```

The first branch is counterfactual analysis over unchanged saved matter. The
second is a new development mechanism and can never be reported as a replay of
v0.1 or as tuning-withheld evidence.

The second branch has now produced a real development artifact from the
already-observed q11 case. It reaches three clean split levels and survives
strict independent replay plus five corruption attacks. Because q11 was visible
before v0.2 was designed, this remains development evidence only.

## Frozen failure map

The deterministic analyzer strictly reread the fifteen completed artifacts from
both canonical v0.1 evaluations. The two generated reports are byte-identical at
SHA-256 `3f633e27006e4139fea160c3740c5101399575c53f4052eaee00dc915b7a88c2`.
Their scientific payload SHA-256 is
`ee70a29223192d4b303204700d947ee29f11aeba01e877e30e1ec6187773ef4f`.

| Frozen v0.1 failed gate | Runs failing |
|---|---:|
| Minimum three-level lineage depth | 12 |
| Every split child persists | 10 |
| Parent packet copies within tolerance | 9 |
| No merge or complex identity edge | 8 |
| At least one qualified split | 3 |
| Every split child has one mutation record | 3 |

This shows that identity ambiguity was important, but it was not the only
blocker. Relaxing identity alone would not make the cohort pass.

## Dominant-parent identity replay

The v0.2 identity rule retains every threshold-clearing candidate edge. It
rejects a weaker parent only when the best shifted overlap wins by the declared
absolute margin `0.2`. Close alternatives remain explicit ambiguity.

| Measure | v0.1 tracker | v0.2 identity-only replay |
|---|---:|---:|
| Accepted merge or complex edges | 219 | 34 |
| Weaker candidate edges explicitly rejected | Not represented | 98 |
| Parent decisions retained as ambiguous | Not represented | 17 |

The clean depth-1 near-misses `q07`, `q08`, and `q10` are unchanged. The new
rule therefore does not invent later generations where none were observed.

`q11` is the one important counterfactual: five weak cross-matches are rejected,
its ten complex edges fall to zero, and its identity graph still reaches depth
three. That does **not** make q11 a heredity success. Its saved v0.1 evidence
also contains packet-copy errors up to about `0.00312` against tolerance
`0.0001`, and one recorded split child does not persist into a later checkpoint.

## Step-resolved copying mechanics

The new development runner observes components on consecutive simulation steps.
At an accepted one-step split it:

1. records the parent packet and every child mask;
2. copies the exact parent packet into each accepted child;
3. records before and after parameter-state hashes;
4. applies one bounded, deterministic mutation to each child; and
5. retains all candidate, accepted, rejected, and ambiguous identity decisions.

Empty-component steps are retained as data and start a new root episode if a
qualified component later reappears. The result always reports
`natural_reproduction_or_heredity_supported: false` because this is an explicit
development intervention, not an unseen qualification.

The `.agheredity2` archive stores the case, all specifications, the complete
step digest and audit result, source hashes, and a strict independent replay.
No-clobber writing and corruption attacks are development safeguards; they do
not establish a biological claim.

## Split-bearing q11 development artifact

Copying and mutation change the live trajectory, so the v0.2 split times differ
from the identity-only v0.1 replay. The new q11 run produced:

| Measurement | Result |
|---|---:|
| Simulated steps | 320 |
| Split transitions | `213→214`, `239→240`, `246→247` |
| Split events / children | 3 / 6 |
| Maximum generation depth | 3 |
| Bounded mutation records | 6 |
| Accepted merge or complex edges | 0 |
| Ambiguous parent decisions | 0 |
| Weaker candidates retained but rejected from ancestry | 131 |
| Every child persisted at least one later step | Yes |
| Largest post-copy error | `2.9989039362909864e-08` |

The run ID is
`3e75b27609f04333bdbf7c14cdce8c9f84c0f9201378d1d70dcd0d696fe6632e`.
The no-clobber archive is
`artifacts/heredity-v0.2-development-q11/q11-step-resolved.agheredity2`,
with SHA-256
`a27724786f36866bff3918ac56e488cb21e8881e42a8d25e91daea698a01bb5f`.
An independent read reran all 320 steps and reproduced the complete result.

Five of five attacks passed. Plain member corruption failed its member hash;
forged ancestry, step hashes, removed rejected candidates, and a changed case
were all given updated member hashes and still failed independent replay. The
report is
`artifacts/heredity-v0.2-development-q11/redteam.json`, with SHA-256
`8bf1c46f6ea0caa697624efe4ee83074fc79a626dd5720706d42728b2e835d4f`.

## Replay-bound lineage explorer

The q11 archive now has a static forensic explorer generated only after the
archive passes strict independent replay. Its build manifest binds the source
archive hash above, the red-team report hash above, and lineage data SHA-256
`b67a74b2c6d2cf00e46c23eed2a41c5756408be4d890db9f046e42c7880a2f25`.
Rebuilding into a separate no-clobber directory produced byte-identical lineage
data.

The explorer shows the seven accepted identities across split levels zero
through three, the packet before copying, immediately after copying, and after
bounded mutation, plus the weaker candidate edges retained by the dominant-parent
audit. Eight mechanics checks pass. A ninth, visually separate check says that
the frozen unseen qualification is pending. Rendering is explicitly recorded as
`scientific_state_changed: false` and cannot upgrade the development verdict.

The browser-reviewed screenshot is
`output/playwright/heredity-v0.2/review-heredity-v0.2-lineage-explorer.png`,
with SHA-256
`8fe76a582bbed519a002303a177e951d9b67bbeb4a574cf6bbdab55cfb7d8a64`.
The site can be rebuilt with:

```bash
uv run alien-garden-heredity-v2 build-explorer \
  artifacts/heredity-v0.2-development-q11/q11-step-resolved.agheredity2 \
  --redteam-report artifacts/heredity-v0.2-development-q11/redteam.json \
  --output artifacts/heredity-v0.2-development-q11/lineage-explorer-new
```

## Beacon-fetch boundary

The v0.1 result remains bound to the pre-beacon source and its documented manual
recovery. The fetch ordering defect now has a regression test and is fixed for
future work by assigning the canonical record hash before strict verification.
This maintenance fix cannot rewrite the historical v0.1 code identity, cohort,
or outcome.

## Sixteen-case development stress cohort

The complete, already-revealed v0.1 cohort was reused as a known-case stress
suite for 320 steps per case. This is deliberately stronger than selecting only
the earlier near-misses, but it is still outcome-derived development work and
cannot count as the future unseen test.

The first run exposed an event-grouping defect: q02 and q14 each contained a
parent with one edge labeled `split` alongside edges labeled `complex`. The
runner selected the lone split-labeled edge and tried to copy into one child.
That failed with `split copying requires at least two children`. The failed
14/16 result is retained at
`artifacts/heredity-v0.2-development-cohort-first/`; its summary SHA-256 is
`083b3b4f8de0fb8d64d5cb7ca63dab3e3541d1fd51a2e9a4ce8277c3a55c08bd`.

The correction treats the whole parent event as the unit of evidence. Copying
now occurs only when a parent has at least two accepted child edges and every
one of those edges belongs to a clean split. Mixed split/complex events remain
visible disqualified ancestry and receive no copy intervention.

Two independent corrected runs produced byte-identical summaries and all
sixteen artifact hashes matched:

| Measurement | Corrected result |
|---|---:|
| Completed cases | 16 / 16 |
| Split-bearing cases | 10 |
| Total clean split events / children | 23 / 46 |
| Cases reaching any recorded depth three | 6 |
| Cases reaching clean depth three | q07, q11, q13 |
| Accepted merge or complex edges retained | 649 |
| Ambiguous parent decisions retained | 260 |
| Scientific payload SHA-256 | `708c7ec81de9cf032e6319bf4bba324e71d479958264d8920ef498e023c755f4` |
| Each summary file SHA-256 | `5925a2134dbea7307ce355382e6552760ddab0567326799926376dc60f0346a0` |
| Repeat comparison SHA-256 | `75008802988381d666cd9170ceaea00a893cdc7109f65f8eb303d38b897813fe` |

The large ambiguity totals are not hidden successes. q02 and q14 have apparent
depths 21 and 48 only because tangled ancestry persists across many steps; both
fail the clean-identity requirement. The repeat comparison is stored at
`artifacts/heredity-v0.2-development-cohort-comparison.json`.

## Backend parity, attacks, and runtime cost

At all three saved split boundaries in each clean depth-three case—nine
boundaries total—the NumPy reference and optimized backends agree within
`rtol=1e-6`, `atol=1e-7` and produce identical identity decisions. The three
parity scientific payload hashes are:

| Known case | Parity payload SHA-256 |
|---|---|
| q07 | `2533517032a93f6fbef77e9dfe1066a75affdb8dadb1923d11385fc165fb4374` |
| q11 | `940bd73b0ea38e80151399a2d7e2ec9636d84fc6a3e0dd59f14c255171e04d90` |
| q13 | `04a44c0affa4dc98e120db6b0521b6d9c2a6218ca3bd829f2c2571fd3f45474e` |

q11 and q13 each pass all five corruption attacks. q07 contains no rejected
weak candidate, so the candidate-removal attack is not applicable to that
archive; the two other clean cases provide that evidence. This is an input
precondition, not a passed q07 attack.

A three-run Hyperfine comparison over 256 q11 steps measured raw behavioral
physics at `5.58 ± 0.23` seconds and full step-resolved tracking at
`7.99 ± 0.85` seconds on this Mac. Tracking was about `1.43×` slower, which is
acceptable for a sixteen-case qualification. The raw benchmark file SHA-256 is
`b6bd4b32fe779696c96b21b4ba8991e92c574919fe68b705eca4e7be00553300`.

## Next development checkpoint

Before any new freeze or beacon:

1. Add v0.2 qualification-level resemblance controls without using a future
   cohort for design choices.
2. Decide whether the explicit copy intervention is scientifically the intended
   model; if it is, declare a new v0.2 protocol and only then choose a future
   public-randomness round.

No v0.2 result in this document supports natural reproduction, qualified
organism identity, adaptation, evolution, or open-endedness.
