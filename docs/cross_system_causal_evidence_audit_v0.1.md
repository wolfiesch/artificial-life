# Cross-system causal evidence audit v0.1

## Purpose

The evidence auditor turns an immutable cross-system qualification result into
a second, readable receipt. It answers three separate questions:

1. Are the saved files internally consistent and still byte-for-byte bound to
   the recorded hashes?
2. Did the original frozen qualification gates pass?
3. Did a second evaluation of the same saved trajectories reproduce the exact
   scientific payload?

Keeping those questions separate matters. A failed scientific result can still
be an honestly preserved and technically valid evidence package.

## Boundary

The auditor was added after the v0.1 scientific protocol was frozen. It is
post-processing software, not a new qualification gate and not a second metric
implementation. It cannot change a trajectory, derive a cohort, recompute a
causal distance, remove a failed gate, or turn a failure into a pass.

The official qualification continues to run from the clean detached worktree at
commit `e4f67f60824f6e2f11b7f244cb4bedc91fa7657f`. Auditor development on the
current branch therefore cannot change the frozen result.

## What it checks

| Evidence | Independent check |
|---|---|
| Result package | Required files, schema, scientific self-hash, exact copied pair and gate records |
| Freeze, beacon, and cohort | Canonical hashes, cross-references, relay identities, signature-to-randomness hash, no outcome filtering, unique withheld seeds |
| Qualification gates | Exact frozen gate-ID coverage, unique records, honest pass/fail counts, retained failure details |
| Pair records | Unique and complete cohort shape, bounded finite distances, matching terminal and mean summaries |
| Generator outputs | Generator self-hashes, cohort bindings, exact artifact set, and every `.alifetraj` file hash |
| Provenance | Clean source state at the commit that last changed the committed freeze file |
| Repeat | Exact scientific hash, pair records, gate records, freeze, beacon, and cohort |

The auditor intentionally does **not** duplicate the five-view distance formula.
Duplicating the formula would create another implementation that could disagree
in subtle ways while appearing independent. The frozen evaluator remains the
scientific implementation; the auditor verifies the durable receipt around it.

## Official command

After the two frozen evaluations exist:

```bash
uv run python -m amst.cross_system_evidence_cli \
  --qualification artifacts/cross-system-causal-qualification-v0.1-r30584416 \
  --evogrid-directory artifacts/cross-system-qualification-evogrid-v0.1-r30584416 \
  --alien-directory artifacts/cross-system-qualification-alien-v0.1-r30584416 \
  --repeat artifacts/cross-system-causal-qualification-v0.1-r30584416-repeat \
  --freeze-source configs/qualification/cross_system_causal_v0.1_freeze.json \
  --repository . \
  --output artifacts/cross-system-causal-evidence-audit-v0.1-r30584416
```

The output directory is no-clobber and contains:

| File | Meaning |
|---|---|
| `audit.json` | Machine-readable audit checks, frozen gates, separate system summaries, claim boundary, and limitations |
| `report.md` | Plain-English pass/fail tables and exact reproduction command |
| `pairs.csv` | One row per matched treatment/control pair |
| `divergence.svg` | Separate EvoGrid and Alien Garden time-series panels; never a cross-system ranking |
| `receipt.json` | SHA-256 bindings for every generated audit output |

Exit code `0` means the full receipt inputs were supplied and both the evidence
audit and frozen qualification passed. A partial audit remains explicitly
labeled incomplete even when every check possible from its supplied files
passes.
Exit code `1` means the evidence was inconsistent or the honestly retained
qualification outcome failed. Input/usage errors return `2`; the report keeps
the two kinds of failure separate.

## Development rehearsal

Before the official round, the complete auditor path was exercised on a
separate temporary clone with a different short-future drand round. This was a
development rehearsal only; it is not part of the frozen v0.1 qualification
and cannot be cited as its result.

| Item | Development evidence |
|---|---|
| Rehearsal drand round | `30582871` |
| Temporary clean freeze commit | `8e876959a2edb340258957f451471050c9d44570` |
| Generated exchange files | 16 EvoGrid and 12 Alien Garden |
| Evaluated causal pairs | 16 / 16 |
| Frozen-format gates | 24 / 24 passed |
| Repeated scientific payload | Exact match: `2a713c104080b1f08592d98a7b251c61e76bc7f99b815f3d84a366314fb01c37` |
| Evidence-auditor checks | 34 / 34 passed |
| Audit payload | `b5aae838617c92ce23eb8b0b460c49b40074d9e92beacfe49c4620fb8229fd0a` |
| Output receipt | `fa5792023e7b7b085b1c0ec3027f42581e5acec231028bc516c921a91292fe01` |

The rehearsal also exposed two presentation defects before the official run:
the recorded command was not directly runnable, and a shared plot scale hid
Alien Garden's smaller within-system values. The command now records a quoted
`python -m` invocation, and the two plot panels disclose and use independent
scales. Neither change touches the frozen evaluator or its output.

## Claim boundary

A complete passing receipt can support only a robust causal-divergence
measurement on the declared cohorts. It does not establish adaptation,
evolution, reproduction, heredity, organism identity, or open-endedness. The
auditor reports EvoGrid and Alien Garden separately and never ranks their raw
divergence values.
