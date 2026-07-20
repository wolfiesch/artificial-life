# Cross-system causal red-team result v0.1

## Outcome

The first production cross-system causal red team passed all 40 declared
attacks: eight attacks against each of five visible treatment/control pairs.
The clean run was repeated and produced the same scientific payload hash.

This is visible development evidence. It supports freezing the current policy;
it is not qualification evidence and does not establish adaptation, evolution,
or open-endedness.

## Clean run

| Check | Result |
|---|---:|
| Implementation commit | `d0e28c3af967d60c867514b578ea8b041c0b778c` |
| Evaluator source dirty | `false` |
| Declared pairs | 5 |
| Attacks per pair | 8 |
| Total attacks | 40 |
| Passed attacks | 40 |
| Failed attacks | 0 |
| Repeated scientific hash | Exact match |
| Scientific payload SHA-256 | `45064160dd196b37787638bacd561a016bfc760b70839497f036a94ae934451d` |

## Attack matrix

| Attack | Expected behavior | EvoGrid | Alien Garden pairs |
|---|---|---:|---:|
| Common positive state scale | Score invariant within `2e-8` | 1 / 1 passed | 4 / 4 passed |
| Channel order plus declarations reversed | Score invariant | 1 / 1 passed | 4 / 4 passed |
| Required final checkpoint removed | Pair rejected | 1 / 1 passed | 4 / 4 passed |
| Event value falsified with container hash updated | Pair rejected | 1 / 1 passed | 4 / 4 passed |
| Final environment field changed with container hash updated | Pair rejected | 1 / 1 passed | 4 / 4 passed |
| Two scientific state channels merged | Pair rejected | 1 / 1 passed | 4 / 4 passed |
| Declared seed changed | Pair rejected | 1 / 1 passed | 4 / 4 passed |
| Post-intervention state spatially shifted | Mean divergence changes | 1 / 1 passed | 4 / 4 passed |

The attacks update the affected member and manifest hashes. This matters because
the exercise tests semantic checks beyond ordinary ZIP corruption detection.

## Development finding and policy decision

The first production run passed 36 of 40 attacks. All four failures were the
same representation check on Alien Garden: multiplying float32 arrays by 37 and
writing them back introduced absolute score changes from about `2.5e-9` to
`1.08e-8`. That is expected quantization from the file format rather than a
scale-sensitive formula.

The visible-development tolerance was set to `2e-8`, about twice the worst
observed error and still below one float32 machine epsilon. The second run then
passed 40/40. This tolerance must be part of the freeze and cannot be widened
after qualification results are visible.

## Reproduction

```bash
uv run amst-cross-system-redteam \
  --suite configs/cross_system/development_v0.1.json \
  --output artifacts/cross-system-causal-redteam-v0.1
```

The clean evidence is preserved under the ignored local artifact directories:

- `artifacts/cross-system-causal-redteam-v0.1-d0e28c3/`
- `artifacts/cross-system-causal-redteam-v0.1-d0e28c3-repeat/`

## Remaining boundary

The environment mismatch attack changes the final environment's total mass, so
Alien Garden's aggregate event balance catches it. The v0.1 exchange still does
not independently prove every per-cell resource delta. The qualification claim
must remain limited to the declared attack family unless a later contract adds
stronger spatial environment evidence.
