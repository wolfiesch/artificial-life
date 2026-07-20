# Cross-system causal qualification result v0.1

## Outcome

The frozen cross-system causal-divergence qualification passed. A future public
randomness round derived an unseen cohort after the implementation, policies,
gates, and claim language were committed. The untouched frozen evaluator
accepted all 16 declared treatment/control pairs and passed all 24 frozen gates.

The same saved exchange artifacts were evaluated a second time into a separate
no-clobber directory. The scientific payload hashes matched exactly. The later
post-processing evidence auditor then passed all 34 receipt checks.

This result supports one narrow conclusion:

> The frozen paired measurement robustly recorded caused scientific-state
> divergence relative to matched controls on the declared EvoGrid and Alien
> Garden cohorts.

It does **not** establish adaptation, evolution, reproduction, heredity,
organism identity, or open-endedness. The absolute values are not used to rank
EvoGrid against Alien Garden.

## Control boundary

| Item | Saved evidence |
|---|---|
| Frozen implementation commit | `e4f67f60824f6e2f11b7f244cb4bedc91fa7657f` |
| Freeze commit time | `2026-07-20T12:30:03Z` |
| Target drand quicknet round | `30584416` |
| Round publication time | `2026-07-20T14:10:12Z` |
| Freeze lead time | 6,009 seconds |
| Randomness | `bee8d4c6e7c50d3528bc4c009397abde10418c9c2a9998bc24879b1bab57f31a` |
| Relay agreement | 3 / 3 frozen HTTPS relays |
| Outcome filtering | None |
| Development seeds excluded | `101`, `202`, `303` |
| Derived seeds | 12 unique seeds with no development overlap |
| Derived settings | 4 EvoGrid worlds and 2 Alien Garden ecology settings |

The round was public after publication, so this is tuning-withheld and
externally timed rather than collaborator-hidden or sealed confirmation. The
three relays agreed and the randomness equaled SHA-256 of the recorded
signature. The BLS signature itself was not independently verified.

## Frozen outcome

| Check | Result |
|---|---:|
| Expected causal pairs | 16 |
| Evaluated causal pairs | 16 |
| EvoGrid pairs | 8 |
| Alien Garden pairs | 8 |
| Frozen gates | 24 / 24 passed |
| Failed gates retained | 0 |
| Positive terminal divergence | 16 / 16 pairs |
| Clean frozen source provenance | 28 / 28 exchange artifacts |
| Bounded reported distances | 16 / 16 pairs |
| Seed overlap | 0 |
| World/ecology parameter overlap | 0 |
| Repeated scientific payload | Exact match |
| Evidence-auditor checks | 34 / 34 passed |

## Within-system summaries

These summaries stay inside each system. Their scales and substrates differ, so
they are not evidence that one system changed “more” or is more lifelike.

| System | Pairs | Positive terminal results | Terminal range | Mean post-intervention range |
|---|---:|---:|---:|---:|
| EvoGrid | 8 | 8 / 8 | `0.8` to `0.8` | `0.614881342957` to `0.681386701662` |
| Alien Garden | 8 | 8 / 8 | `0.0000534759621` to `0.002132550397` | `0.0000259677683` to `0.000803315473` |

EvoGrid's terminal value reaches `0.8` in every declared pair because four of
the five normalized views are completely separated at the final checkpoint.
That is a property of this descriptor and cohort, not a biological ceiling or a
cross-system performance score. Alien Garden's smaller continuous-field values
remain positive and internally measurable; no minimum magnitude threshold was
introduced after seeing them.

The complete pair records, checkpoint series, artifact bindings, and separate
environment divergences are preserved in `pairs.json` and the auditor's
`pairs.csv`.

## Evidence chain

| Evidence layer | Scientific or receipt hash |
|---|---|
| Freeze manifest | `888364b5260d479cb0c74ca65a7c29cd1abe854c268294ac4ff9b9f5f9135637` |
| Beacon record | `d233bbd36cb6188316b3cb9b5acdeaf36502d44328847aea257cd1f8af11185c` |
| Derived cohort | `80a93ad63e9a62ab4b5006d1e09deaf57eb7a2dd2d40e61c0a62519b3dab1559` |
| EvoGrid generation | `05b7626dd1754bbf530f276923d1ee6375a892b8d51ac609a3b2a8ff5518fc15` |
| Alien Garden generation | `0762b9e21b283e7875d34311545ca43e0d1a3a7e5e625b7cd55a2d1371c437c4` |
| Qualification scientific payload | `87cc15c40818a3fefe9d6655e161948f8f37c71251d4597c8320ef08afb3cb07` |
| Repeated qualification payload | `87cc15c40818a3fefe9d6655e161948f8f37c71251d4597c8320ef08afb3cb07` |
| Evidence-audit payload | `4e885eb0884c3cf3bdd23df5537395213a8c740ab2bdf5e6f9ce1333342afa1e` |
| Evidence-output receipt | `ef63e9dec7f6813e5a217c01dfa8ee316d38e0df106271acd1b7958869d361a3` |

The primary and repeat `summary.json` files are byte-identical at SHA-256
`e76fa3899a866aafed46c7789aa70d5e4af3ff86f9ee4d465251a6f276f5009d`.
The audit binds every copied result file, all 28 `.alifetraj` files, the exact
generator summaries, the committed freeze, and the repeated pair/gate payloads.

## Preserved local artifacts

| Stage | Immutable directory |
|---|---|
| Beacon | `artifacts/cross-system-qualification-beacon-v0.1-r30584416/` |
| Outcome-free derivation | `artifacts/cross-system-qualification-derivation-v0.1-r30584416/` |
| EvoGrid generator | `artifacts/cross-system-qualification-evogrid-v0.1-r30584416/` |
| Alien Garden generator | `artifacts/cross-system-qualification-alien-v0.1-r30584416/` |
| Primary qualification | `artifacts/cross-system-causal-qualification-v0.1-r30584416/` |
| Exact repeat | `artifacts/cross-system-causal-qualification-v0.1-r30584416-repeat/` |
| Evidence audit | `artifacts/cross-system-causal-evidence-audit-v0.1-r30584416/` |

These directories are ignored by Git so large scientific arrays are not added
to source control. They are immutable and no-clobber. The committed result and
completion-ledger documents preserve their identifying hashes.

## Exact staged commands

The scientific stages ran from the clean detached worktree at the freeze
commit. `$OFFICIAL_ARTIFACTS` below was the main repository's absolute
`artifacts/` directory.

```bash
OFFICIAL_WORKTREE=/tmp/alife-qualification-e4f67f6
OFFICIAL_ARTIFACTS='/Users/wolfgangschoenberger/Projects/artificial life/artifacts'

PYTHONPATH="$OFFICIAL_WORKTREE/src" .venv/bin/python -m amst.cross_system_qualification_cli fetch-beacon \
  --freeze "$OFFICIAL_WORKTREE/configs/qualification/cross_system_causal_v0.1_freeze.json" \
  --output "$OFFICIAL_ARTIFACTS/cross-system-qualification-beacon-v0.1-r30584416"

PYTHONPATH="$OFFICIAL_WORKTREE/src" .venv/bin/python -m amst.cross_system_qualification_cli derive \
  --freeze "$OFFICIAL_WORKTREE/configs/qualification/cross_system_causal_v0.1_freeze.json" \
  --beacon "$OFFICIAL_ARTIFACTS/cross-system-qualification-beacon-v0.1-r30584416/beacon.json" \
  --output "$OFFICIAL_ARTIFACTS/cross-system-qualification-derivation-v0.1-r30584416"

PYTHONPATH="$OFFICIAL_WORKTREE/src" .venv/bin/python -m amst.cross_system_qualification_cli generate-evogrid \
  --cohort "$OFFICIAL_ARTIFACTS/cross-system-qualification-derivation-v0.1-r30584416/cohort_manifest.json" \
  --output "$OFFICIAL_ARTIFACTS/cross-system-qualification-evogrid-v0.1-r30584416"

PYTHONPATH="$OFFICIAL_WORKTREE/alien_garden/src" alien_garden/.venv/bin/python -m alien_garden.cli run-cross-qualification \
  "$OFFICIAL_ARTIFACTS/cross-system-qualification-derivation-v0.1-r30584416/cohort_manifest.json" \
  --output "$OFFICIAL_ARTIFACTS/cross-system-qualification-alien-v0.1-r30584416"

PYTHONPATH="$OFFICIAL_WORKTREE/src" .venv/bin/python -m amst.cross_system_qualification_cli evaluate \
  --freeze "$OFFICIAL_WORKTREE/configs/qualification/cross_system_causal_v0.1_freeze.json" \
  --beacon "$OFFICIAL_ARTIFACTS/cross-system-qualification-beacon-v0.1-r30584416/beacon.json" \
  --cohort "$OFFICIAL_ARTIFACTS/cross-system-qualification-derivation-v0.1-r30584416/cohort_manifest.json" \
  --evogrid-directory "$OFFICIAL_ARTIFACTS/cross-system-qualification-evogrid-v0.1-r30584416" \
  --alien-directory "$OFFICIAL_ARTIFACTS/cross-system-qualification-alien-v0.1-r30584416" \
  --output "$OFFICIAL_ARTIFACTS/cross-system-causal-qualification-v0.1-r30584416"
```

The final command was repeated unchanged except for the output suffix
`-repeat`. Post-processing then ran from the current root branch:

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

## Final verification

| Scope | Tests | Lint | Build |
|---|---:|---:|---:|
| Frozen root project at `e4f67f6` | 133 passed | Passed | Source and wheel passed |
| Frozen Alien Garden at `e4f67f6` | 51 passed | Passed | Source and wheel passed |
| Current post-processing auditor | 7 focused tests passed | Passed | Included in current root build |

The shared main worktree also contained unrelated, concurrent Alien Garden
exploration changes after the scientific freeze. Its current root run had 139
passes and one intended freeze-hash guard failure because three frozen Alien
files no longer match `e4f67f6`. The dirty Alien track had 67 passing tests and
a passing build, plus one unused-import lint error in an untracked exploration
test. Those files were not edited, reverted, included in the result commit, or
used for scientific generation. The clean frozen worktree is the authoritative
qualification source.

## Limitations

- The cohort is small: four EvoGrid settings and two Alien Garden settings with
  two seeds each. It demonstrates the declared measurement path, not universal
  behavior across artificial-life systems.
- The public beacon prevents pre-selection by this repository but does not
  provide independent collaborators or sealed confirmation.
- The drand BLS signature was not independently verified; three HTTPS relays
  agreed and the signature-to-randomness hash was checked.
- The evidence auditor independently checks receipts and relationships but does
  not reimplement the five-view scientific metric.
- Alien Garden v0.1 binds aggregate resource accounting and saved environment
  fields, not every per-cell resource delta as a separately signed event.
- Positive divergence means the declared intervention changed saved state
  relative to its matched control. It does not say the change was beneficial,
  inherited, adaptive, evolutionary, or open-ended.
- A later v0.2 or sealed confirmation must use a new protocol and new evidence;
  this observed v0.1 result cannot be retuned.
