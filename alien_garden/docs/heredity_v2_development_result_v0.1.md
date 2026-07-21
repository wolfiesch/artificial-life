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

## Beacon-fetch boundary

The v0.1 result remains bound to the pre-beacon source and its documented manual
recovery. The fetch ordering defect now has a regression test and is fixed for
future work by assigning the canonical record hash before strict verification.
This maintenance fix cannot rewrite the historical v0.1 code identity, cohort,
or outcome.

## Next development checkpoint

Before any new freeze or beacon:

1. Run a bounded scan across known development cases and parameter boundaries;
   do not use the future qualification cohort for design choices.
2. Measure the cost of step-resolved tracking and optimize it without changing
   accepted identity decisions.
3. Check reference and optimized numerical behavior around every copied split.
4. Build the lineage explorer from `.agheredity2` without letting rendering
   metadata affect scientific hashes.
5. Decide whether the explicit copy intervention is scientifically the intended
   model; if it is, declare a new v0.2 protocol and only then choose a future
   public-randomness round.

No v0.2 result in this document supports natural reproduction, qualified
organism identity, adaptation, evolution, or open-endedness.
