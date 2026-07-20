# Cross-system causal completion audit v0.1

## Purpose

This ledger prevents the project from declaring the large cross-system goal
complete based on a plausible story or a narrow passing test. Each of the nine
criteria in `CROSS_SYSTEM_CAUSAL_QUALIFICATION_PLAN.md` needs current, saved
evidence. **Pending** and **partial** are not passes.

This file was started before the official qualification cohort existed and was
completed from the untouched frozen run's saved evidence. No row uses the
development rehearsal as a substitute for qualification evidence.

## Final completion ledger

| # | Requirement | Final status | Authoritative evidence | What remains |
|---:|---|---|---|---|
| 1 | Versioned paired declaration and evaluator work through `.alifetraj` for both systems without private cross-imports | **Proven** | Public contract `alien_garden/integration/trajectory_exchange_v0.1.json`; independent generators; 8 official pairs from each project; static import search found zero imports in either direction | Nothing |
| 2 | Every accepted pair is hash-bound and passes matching, checkpoint, channel, prefix, event, and environment checks | **Proven** | 16/16 accepted official pairs; `all_declared_pairs_are_present_and_valid` passed; 34/34 receipt checks bind every pair and all 28 exchange files | Nothing |
| 3 | Descriptor is deterministic, bounded, scale invariant, channel-order invariant, zero for identical pairs, and spatially sensitive | **Proven** | Visible invariant/zero/scramble tests and 40-attack red team; official boundedness gate passed 16/16; exact repeated payload `87cc15c40818a3fefe9d6655e161948f8f37c71251d4597c8320ef08afb3cb07` | Nothing |
| 4 | Every required visible attack has an explicit expected outcome and passes on both systems where applicable | **Proven** | `docs/cross_system_causal_redteam_result_v0.1.md`; 40/40 attacks; exact repeated payload `45064160dd196b37787638bacd561a016bfc760b70839497f036a94ae934451d` | Nothing unless saved evidence is later contradicted |
| 5 | Freeze binds implementation, policy, cohort derivation, gates, and claim language before outcomes are visible | **Proven** | Freeze commit `e4f67f6`; manifest `888364b5…5637`; 6,009-second lead; official provenance gate confirms all 28 files came from the clean freeze commit | Nothing |
| 6 | One tuning-withheld, non-overlapping cohort runs under the frozen protocol and retains every failed gate | **Proven** | Round `30584416`; three agreeing relays; cohort `80a93ad6…1559`; 12 unique seeds; zero seed/parameter overlap; 16/16 pairs and 24/24 gates; failed-gate array retained and empty | Nothing |
| 7 | Repeating the frozen run produces the same scientific payload hashes | **Proven** | Primary and repeat scientific hashes both `87cc15c40818a3fefe9d6655e161948f8f37c71251d4597c8320ef08afb3cb07`; their `summary.json` files are byte-identical | Nothing |
| 8 | Root and Alien tests pass, both packages build, and reports include commands, hashes, limitations, and project boundary | **Proven** | Clean freeze: root 133 tests and Alien 51 tests passed; both lint and source/wheel builds passed; current auditor 7 focused tests passed; final result and audit reports contain commands, hashes, boundary, and limitations | Nothing |
| 9 | Claims remain no broader than the evidence | **Proven** | Frozen qualification report, receipt report, and committed result all use the exact causal-divergence claim; adaptation/evolution/open-endedness and cross-system ranking remain forbidden | Nothing |

All nine criteria have direct current evidence. No required completion item is
pending, partial, inferred from intent, or supported only by rehearsal data.

## Official qualification evidence

| Evidence | Hash or result |
|---|---|
| Beacon record | `d233bbd36cb6188316b3cb9b5acdeaf36502d44328847aea257cd1f8af11185c` |
| Cohort manifest | `80a93ad63e9a62ab4b5006d1e09deaf57eb7a2dd2d40e61c0a62519b3dab1559` |
| EvoGrid generation | `05b7626dd1754bbf530f276923d1ee6375a892b8d51ac609a3b2a8ff5518fc15` |
| Alien Garden generation | `0762b9e21b283e7875d34311545ca43e0d1a3a7e5e625b7cd55a2d1371c437c4` |
| Primary qualification | `87cc15c40818a3fefe9d6655e161948f8f37c71251d4597c8320ef08afb3cb07` |
| Exact repeat | `87cc15c40818a3fefe9d6655e161948f8f37c71251d4597c8320ef08afb3cb07` |
| Evidence audit | 34 / 34; `4e885eb0884c3cf3bdd23df5537395213a8c740ab2bdf5e6f9ce1333342afa1e` |
| Output receipt | `ef63e9dec7f6813e5a217c01dfa8ee316d38e0df106271acd1b7958869d361a3` |
| Final result document | `docs/cross_system_causal_qualification_result_v0.1.md` |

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

## Completed final audit procedure

The final audit performed these steps:

1. Recorded every beacon, cohort, generator, qualification, repeat, audit, and
   receipt hash above and in the final result document.
2. Inspected all 24 frozen gates and all 34 evidence-auditor checks; none failed.
3. Reran both complete frozen project tests, lint checks, and builds while
   confirming generation used the clean frozen worktree.
4. Searched both package trees for prohibited private cross-imports; none were
   found.
5. Read both rendered reports and visually inspected the disclosed separate-
   scale divergence plot.
6. Preserved the shared-worktree contradiction: unrelated Alien exploration
   edits trip the current freeze guard and one untracked lint check, while the
   clean frozen source used for the result is fully green.
7. Marked every row proven only after its listed direct evidence existed.

## Claim allowed if every row passes

The strongest permitted conclusion is:

> The frozen paired measurement robustly recorded caused scientific-state
> divergence relative to matched controls on the declared EvoGrid and Alien
> Garden cohorts.

It still cannot establish adaptation, evolution, reproduction, heredity,
organism identity, or open-endedness, and it cannot be used to rank the raw
divergence magnitudes of the two systems.
