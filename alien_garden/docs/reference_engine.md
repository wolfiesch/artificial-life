# Flow-Lenia Reference Engine

## What is implemented

The NumPy backend independently implements equations 1-7 from Plantec et al.,
*Flow-Lenia: Emergent evolutionary dynamics in mass conservative continuous
cellular automata* ([arXiv:2506.08569](https://arxiv.org/abs/2506.08569)). No
code was copied from the authors' repository.

```text
matter in each channel
        |
        v
periodic radial convolution kernels
        |
        v
Gaussian growth mappings -> affinity per target channel
        |
        v
Sobel gradients + high-density repulsion -> flow vectors
        |
        v
exact square/cell overlap -> next matter state
```

The final overlap calculation sends every source cell's complete mass somewhere
in the periodic world. Several sources may arrive at the same destination; their
mass is added. This is why each channel's total mass stays constant apart from
the small rounding introduced by storing checkpoints as float32 arrays.

## Declared numerical choices

The paper defines the equations but leaves some implementation details open.
Alien Garden freezes these choices so runs remain reproducible:

| Choice | Alien Garden v0.2 behavior |
|---|---|
| World edge | Periodic: matter leaving one side returns on the opposite side |
| Kernel support | Each radial kernel is cut off at its declared scaled radius |
| Convolution | NumPy FFT on float64 working arrays |
| Gradient | Standard 3x3 Sobel stencil divided by 8, with periodic edges |
| Transport | Exact geometric overlap with the paper's uniform square distribution |
| Stored state | Immutable, contiguous float32 array |
| Random start | NumPy `default_rng` with the declared seed |

## Reference case

`configs/reference_world.json` freezes a two-channel pattern found by an Alien
Garden random search. It is intentionally called a candidate creature rather
than a known organism. The file records all rule parameters, initialization,
and expected state hashes through step 512. `scripts/export_reference_frames.py`
reruns it and exits unsuccessfully if any saved hash changes.

## What is not yet proved

This is an equation-faithful independent implementation, not official code
parity. The public authors' repository had no detected license when this engine
was written, and the paper does not provide a complete portable creature
fixture covering every low-level convention. Published-creature parity should
therefore remain open until a reusable fixture and its expected trajectory are
available under clear terms.

The fixed pattern is evidence for localization and deterministic replay only.
It is not evidence of reproduction, heredity, adaptation, or evolution.
