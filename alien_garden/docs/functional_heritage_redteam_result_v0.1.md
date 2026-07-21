# Functional heritage red-team result v0.1

## Result

The controlled three-generation inheritance artifact survived its visible
development red team: all 11 attacks produced the expected rejection or
unchanged scientific result. This checks whether the evidence machinery notices
specific false claims and corrupted records. It does not yet test an unseen
garden-produced cohort.

| Measurement | Result |
|---|---:|
| Named attacks | 11 |
| Expected outcomes observed | 11 |
| Unexpected outcomes | 0 |
| Exact replay reports | 2 |
| Reports byte-identical | Yes |

## Attack matrix

| Attack | Required response | Observed |
|---|---|---|
| Same appearance, different packet | Fail copy gate | Passed |
| Same packet, no parent edge | Fail split gate | Passed |
| Falsified parent identity | Reject artifact | Passed |
| Packet edit without mutation record | Fail mutation hash-chain gate | Passed |
| Mutation beyond the declared bound | Fail mutation-bound gate | Passed |
| Child disappears too soon | Fail persistence gate | Passed |
| Split branches merge later | Fail identity gate | Passed |
| Checkpoints reordered | Reject evidence | Passed |
| Packet detached from matter hash | Reject evidence | Passed |
| Renderer metadata changes only | Scientific evidence unchanged | Passed |
| Packet label has no behavioral effect | Fail behavior gate | Passed |

“Passed” means the attack was caught in the expected way. It does not mean the
attacked evidence was accepted.

## Retained evidence

The no-clobber reports are ignored by Git and retained at:

- `artifacts/functional-heritage-redteam-v0.1/report.json`
- `artifacts/functional-heritage-redteam-v0.1-replay/report.json`

Both reports have SHA-256:

`c78b83b7bdc584a352bc36c9b34cbb7926ac9dba5ed51c4eb3427b23965796d3`

The report reader requires canonical JSON, validates every SHA-256 field,
requires unique attack names, and recomputes the summary from the individual
results. Publishing is atomic and refuses to overwrite an existing report.

Run and inspect the report with:

```bash
uv run alien-garden redteam-functional-heritage \
  --output artifacts/functional-heritage-redteam-v0.1/report.json
uv run alien-garden inspect-functional-redteam \
  artifacts/functional-heritage-redteam-v0.1/report.json
```

## Proof boundary and next step

This report establishes that the controlled evidence system detects the 11
declared development attacks. The family tree remains constructed, the attack
set was visible during development, and no natural reproduction, organism
identity, adaptation, or open-ended evolution claim follows.

The next scientific step is to freeze the code, configuration hashes, attacks,
and success policy before deriving a source-bound cohort that development has
not seen. The visual lineage explorer can be built before that freeze because
it should only display evidence, never change how evidence is scored.
