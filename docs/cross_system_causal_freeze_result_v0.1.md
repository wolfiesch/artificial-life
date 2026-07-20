# Cross-system causal qualification freeze result v0.1

## Outcome

The cross-system qualification protocol was frozen successfully before its
future randomness round. At freeze time, no qualification cohort, trajectory,
state, score, or outcome-derived summary existed.

| Item | Frozen value |
|---|---|
| Freeze commit | `e4f67f60824f6e2f11b7f244cb4bedc91fa7657f` |
| Freeze commit time | `2026-07-20T12:30:03Z` |
| Freeze manifest SHA-256 | `888364b5260d479cb0c74ca65a7c29cd1abe854c268294ac4ff9b9f5f9135637` |
| drand quicknet target round | `30584416` |
| Expected publication | `2026-07-20T14:10:12Z` |
| Lead time | 6,009 seconds |
| Runtime freeze checks | 8 / 8 passed |
| Target available at freeze audit | No; relay returned HTTP 425 |

## What is bound

The manifest binds:

- the pair evaluator, qualification runner, exchange reader, red-team policy,
  EvoGrid simulator, Alien Garden simulator, exporters, supporting contracts,
  fixed case files, package declarations, and dependency locks;
- the five-view normalized total-variation formula and its zero-to-one range;
- the `2e-8` float32 scale-invariance tolerance;
- all integrity, completeness, provenance, isolation, boundedness, and positive
  divergence gates;
- four EvoGrid worlds and two Alien Garden ecology settings, with two unseen
  seeds per setting and no outcome-based filtering;
- the exact drand chain, relays, round, timing rule, and verification limits;
  and
- the requirement to retain failed gates, never rank raw magnitudes across
  systems, never expand the biological claim, and never retune this version on
  the qualification cohort.

## Pre-freeze dress rehearsal

A fake-randomness development rehearsal used the full intended cohort shape:
16 causal pairs and 28 exchange artifacts. All 16 pairs validated and had
positive terminal divergence. A second rehearsal generated all artifacts from
a clean worktree; every EvoGrid and Alien Garden artifact reported the same
clean commit and `source_dirty=false`.

Those rehearsal seeds and parameters came from fake development randomness and
cannot be used as qualification evidence.

## Next irreversible step

After round `30584416` publishes, fetch and verify it across the three frozen
relays, derive the cohort once, and generate both systems from a clean worktree
at the freeze commit. Any failed qualification gate must remain visible and
must not be used to change this protocol version.
