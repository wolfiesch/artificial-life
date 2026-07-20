# Cross-system causal completion audit v0.1

## Purpose

This ledger prevents the project from declaring the large cross-system goal
complete based on a plausible story or a narrow passing test. Each of the nine
criteria in `CROSS_SYSTEM_CAUSAL_QUALIFICATION_PLAN.md` needs current, saved
evidence. **Pending** and **partial** are not passes.

This file was started before the official qualification cohort existed. The
qualification rows must be filled from the untouched frozen run, never from the
development rehearsal or from memory.

## Current completion ledger

| # | Requirement | Status before official run | Authoritative evidence | What remains |
|---:|---|---|---|---|
| 1 | Versioned paired declaration and evaluator work through `.alifetraj` for both systems without private cross-imports | **Proven in development** | `alien_garden/integration/trajectory_exchange_v0.1.json`; `src/amst/cross_system_causal.py`; `alien_garden/src/alien_garden/qualification.py`; five-pair hash `5da1e7b8dd6b9623cacae04910a7faaccff61f38fe1e747004692a06d7791231`; static import search found zero imports in either direction | Confirm the official result contains both project IDs |
| 2 | Every accepted pair is hash-bound and passes matching, checkpoint, channel, prefix, event, and environment checks | **Proven in development** | `tests/test_cross_system_causal.py`; `docs/cross_system_causal_development_result_v0.1.md`; five accepted development pairs; event and environment corruption attacks rejected | Confirm all 16 official pairs pass the same frozen checks |
| 3 | Descriptor is deterministic, bounded, scale invariant, channel-order invariant, zero for identical pairs, and spatially sensitive | **Proven in visible development** | `tests/test_cross_system_causal.py`; `tests/test_cross_system_qualification.py`; exact development repeat hash; common-scale and channel-permutation attacks; identical-pair zero test; spatial-scramble attack | Confirm boundedness and exact repeated payload on the official cohort |
| 4 | Every required visible attack has an explicit expected outcome and passes on both systems where applicable | **Proven** | `docs/cross_system_causal_redteam_result_v0.1.md`; 40/40 attacks; exact repeated payload `45064160dd196b37787638bacd561a016bfc760b70839497f036a94ae934451d` | Nothing unless saved evidence is later contradicted |
| 5 | Freeze binds implementation, policy, cohort derivation, gates, and claim language before outcomes are visible | **Proven** | `configs/qualification/cross_system_causal_v0.1_freeze.json`; commit `e4f67f60824f6e2f11b7f244cb4bedc91fa7657f`; manifest SHA-256 `888364b5260d479cb0c74ca65a7c29cd1abe854c268294ac4ff9b9f5f9135637`; 6,009-second lead over target round | Confirm the official execution uses this exact clean commit |
| 6 | One tuning-withheld, non-overlapping cohort runs under the frozen protocol and retains every failed gate | **Pending** | Target drand round `30584416`; expected `2026-07-20T14:10:12Z`; no cohort or outcome exists yet | Fetch three-relay beacon, derive once, generate 28 artifacts, evaluate 16 pairs, preserve all gates |
| 7 | Repeating the frozen run produces the same scientific payload hashes | **Pending** | Auditor rehearsal matched, but rehearsal evidence is not qualification evidence | Re-evaluate the exact official saved artifacts into a second no-clobber directory and compare hashes |
| 8 | Root and Alien tests pass, both packages build, and reports include commands, hashes, limitations, and project boundary | **Partial** | Current root checkpoint: 140 tests, lint, source build, and wheel build pass; auditor rehearsal: 34/34 checks; prior Alien checkpoint: 51 tests and package build passed | Rerun both complete project checkpoints after the official result and inspect the final report/receipt contents |
| 9 | Claims remain no broader than the evidence | **Frozen; final inspection pending** | Exact claim is frozen as causal divergence on declared cohorts, explicitly not adaptation, evolution, reproduction, heredity, or open-endedness; cross-system ranking disabled | Confirm the qualification report, auditor report, and final result document preserve this wording and all limitations |

## Saved development evidence

| Evidence | First run | Exact repeat |
|---|---|---|
| Five-pair causal descriptor | `artifacts/cross-system-causal-development-v0.1-db6e31b/` | `artifacts/cross-system-causal-development-v0.1-db6e31b-repeat/` |
| Forty-attack red team | `artifacts/cross-system-causal-redteam-v0.1-d0e28c3/` | `artifacts/cross-system-causal-redteam-v0.1-d0e28c3-repeat/` |
| Auditor real-file rehearsal | `artifacts/cross-system-auditor-rehearsal-result-r30582871/` | `artifacts/cross-system-auditor-rehearsal-result-r30582871-repeat/` |
| Auditor receipt | `artifacts/cross-system-auditor-rehearsal-audit-v0.1-r30582871-final3/` | Audit payload `b5aae838617c92ce23eb8b0b460c49b40074d9e92beacfe49c4620fb8229fd0a` |

The artifact directories are immutable local evidence and intentionally ignored
by Git. The committed result documents preserve their scientific hashes and
claim boundaries. The development and rehearsal rows cannot substitute for the
official qualification rows.

## Final audit procedure

After the official run:

1. Record the exact beacon, cohort, generator, qualification, repeat, audit,
   and receipt hashes in this file.
2. Inspect every frozen gate and every evidence-auditor check, including
   failures; do not summarize a failure away.
3. Rerun root and Alien Garden tests, lint, and builds from the current branch,
   while separately confirming that scientific generation came from the clean
   frozen worktree.
4. Search both package trees again for prohibited private cross-imports.
5. Read the rendered qualification and audit reports, not only their JSON
   counters.
6. Change a row to **Proven** only when its listed evidence directly covers the
   full requirement.
7. Declare the large goal complete only if all nine rows are proven and no
   required work remains.

## Claim allowed if every row passes

The strongest permitted conclusion is:

> The frozen paired measurement robustly recorded caused scientific-state
> divergence relative to matched controls on the declared EvoGrid and Alien
> Garden cohorts.

It still cannot establish adaptation, evolution, reproduction, heredity,
organism identity, or open-endedness, and it cannot be used to rank the raw
divergence magnitudes of the two systems.
