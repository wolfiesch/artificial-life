# Evaluator mutation protocol

Version: `evaluator-redteam-v0.1`

## Purpose

An evaluator can produce tidy tables while its bookkeeping is wrong. This suite
deliberately corrupts one narrow fact at a time and checks that the real
qualification gates reject it.

```text
known-good input
      |
      +----> production gate ----> must PASS
      |
      +----> change one fact ----> same production gate ----> must FAIL
                                                        |
                                                        v
                                             mutation test PASSES
```

The final line is easy to misread: an expected inner gate failure is good. The
top-level mutation test passes only when the unmodified input passes and the
corrupted input fails exactly the intended gate.

## Frozen mutations

| Mutation | Changed fact | Facts held fixed | Required rejection |
|---|---|---|---|
| `appearance_source_state_hash_lie` | One render variant declares a false source-state hash | State, frame, event, and lineage arrays | `<source>_source_hashes_truthful` |
| `genealogy_inactive_parent` | One birth names an organism that was not alive in the prior generation | State, frame, and event arrays | `genealogy_parent_chains_integrity` |
| `score_direction_single_row_reversal` | One result changes `higher` to `lower` | Metric ID and numeric scores | consistency gate and adapter-declaration gate |
| `score_direction_systematic_reversal` | Every result changes `higher` to `lower` | Metric ID and numeric scores | adapter-declaration gate only |

The two score-direction attacks cover different failure modes. A one-row change
creates an obvious contradiction. A system-wide change remains internally
consistent, so it can only be caught by comparing the results with the frozen
metric adapter that defines what the score means.

## Run

This suite uses NumPy, the deterministic smoke fixtures, and one EvoGrid panel.
It does not load DINO, CLIP, PyTorch, or a language model. It is intended to run
on an ordinary MacBook CPU.

```bash
uv run amst-evaluator-redteam \
  --output artifacts/evaluator-redteam-v0.1
```

The output directory is immutable and contains:

| File | Contents |
|---|---|
| `mutations.json` | Baseline checks, corrupted checks, exact failed gates, and evidence that unrelated arrays stayed unchanged |
| `checks.json` | One top-level pass/fail result per mutation |
| `summary.json` | Counts, environment, source revision, and a content hash |
| `report.md` | Human-readable explanation and results table |

## Pass rule

For every mutation:

1. all gates must accept the clean input;
2. the corrupted input must fail;
3. the failed gate IDs must exactly equal the frozen expected list; and
4. the artifact must record the hashes or values that were intentionally held
   fixed.

An extra failed gate is treated as a failed mutation test. This keeps each
attack narrow and makes accidental side effects visible.

## Scientific boundary

Passing this suite does not validate a novelty metric. It proves only that four
specific evaluator bookkeeping corruptions are detected. New evaluator claims
need new mutations.
