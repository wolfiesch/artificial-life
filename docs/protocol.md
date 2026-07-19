# AMST v0.1 smoke protocol

Status: implementation protocol for the first architecture gate. It is not the
locked confirmatory protocol.

## Claim

The runner can preserve raw simulation identity separately from rendered
appearance, produce reproducible score artifacts, expose obvious false positives,
and mark metrics as unsupported when their required evidence does not exist.

## Fixtures

All fixtures use 64 x 64 binary raw states for 128 steps. Visual metrics receive
eight fixed samples, including the first and final step.

| Fixture | Intended fact |
|---|---|
| Static | No state change and no evolution |
| Motion | State change without reproduction, heredity, mutation, selection, or adaptation |
| Palette cycle | Raw states exactly equal to Motion; only rendering changes over time |
| Rule switch | First 64 states equal Motion; a declared intervention then causes extinction |
| Noise | Seeded independent state changes with no evolutionary mechanism |

## Required smoke assertions

1. Re-running a fixture with the same seed produces identical hashes.
2. Motion and Palette cycle have identical raw-state hashes and different frame hashes.
3. Motion and Rule switch share the entire pre-intervention state history.
4. Noise scores above Static on raw-state entropy and compression resistance.
5. The palette-cycle rendering scores above the fixed-palette Motion rendering on the placeholder visual-novelty metric.
6. A lineage-only metric returns `unsupported`, not zero and not an exception.
7. No metric result is missing and every result records its implementation version, input hashes, direction, runtime, and status.

## Non-claims

Passing this smoke gate does not validate any scientific metric or demonstrate
open-ended evolution. It only admits the architecture to the EvoGrid fixture phase.

