# Cross-system scientific-state protocol v0.1

## Purpose

This development lane tests whether EvoGrid and Alien Garden can exchange
scientific trajectories through one neutral file without sharing private code.
It also introduces one deliberately narrow score for generic state change.

The lane does not claim that the two systems have equivalent organisms,
physics, time scales, or kinds of novelty.

## Architecture

```text
EvoGrid trajectory                    Alien Garden .agrun
        |                                      |
        v                                      v
root exporter                         Alien Garden exporter
        |                                      |
        +-------- .alifetraj v0.1 -------------+
                              |
                              v
                  independent root validator
                              |
                              v
                 shared state-change descriptor
```

The bridge is artifact-only. Alien Garden does not import `amst`, and `amst`
does not import Alien Garden. Both implement the public contract documented in
`alien_garden/integration/`.

## Shared representation

Scientific states use float32 arrays with shape:

```text
[saved time, declared channel, vertical position, horizontal position]
```

Alien Garden exports its two Flow-Lenia matter-density channels directly.
EvoGrid exports 16 occupancy channels: a cell with genome 4 has value one in
`genome_4` and zero in the other 15 channels. This avoids treating the numeric
genome labels 3 and 4 as physical magnitudes.

Environment fields are separate. Alien Garden exports its resource density;
EvoGrid exports its spatial resource-target field. Rendered colors are not a
member of the contract.

## Generic state-change score

For every saved state, the development metric computes five scale-normalized
features:

1. change in total matter relative to the initial state;
2. diversity of mass across declared channels;
3. local spatial variation;
4. spatial concentration; and
5. change from the previous saved state.

Each state is compared with every earlier state. Its contribution is the
distance to the closest historical match. The final score is the mean of those
closest-match distances.

The score is unchanged when every density is multiplied by the same positive
number or when channel order changes. An unchanged trajectory scores exactly
zero. These are representation checks, not proof of biological meaning.

## Visible development smoke

The first real bridge smoke used:

- the Alien Garden dynamic-consumable-resource run for seed 101; and
- the EvoGrid baseline evolving run for seed 101.

Both artifacts passed strict member, shape, type, channel, event, configuration,
and hash validation. Both scores completed without renderer input.

| Source | Saved-state shape | Development score |
|---|---|---:|
| Alien Garden dynamic resource | `[5, 2, 128, 128]` | 0.049966 |
| EvoGrid evolving | `[128, 16, 24, 24]` | 0.007141 |

The absolute values must not be compared as biological novelty. The systems
have different physics, channel counts, world sizes, and run lengths.

## Alien Garden condition check

The score was also measured across the visible four-condition, two-seed Alien
Garden resource cohort:

| Condition | Seed 101 | Seed 202 |
|---|---:|---:|
| Uncoupled control | 0.049963708 | 0.049392267 |
| Inert resource | 0.049963708 | 0.049392267 |
| Static consumable resource | 0.049965729 | 0.049394417 |
| Dynamic consumable resource | 0.049965919 | 0.049394633 |

The uncoupled and inert conditions remain exactly tied, as expected from their
identical matter states. Consumable-resource coupling moves the score in a
consistent direction, but by only about two millionths. Ordinary Flow-Lenia
motion dominates this scalar. Therefore no adaptation or resource-response gate
is being created from this visible result.

## Current limitations

- The score summarizes state change, not useful function.
- Absolute scores are not calibrated across substrates.
- Saved-state spacing affects what the metric can see. Longer runs need a
  frozen maximum checkpoint gap before qualification.
- The artifact carries source claim statuses but does not verify them.
- Environment arrays and events are validated and preserved but are not yet
  used by the generic state-change score.
- The contract currently supports periodic two-dimensional fields only.

## Next qualification design

Before a future beacon or hidden run, freeze a paired causal lane rather than a
raw cross-system score comparison:

1. EvoGrid evolving versus matched frozen and causal-control trajectories.
2. Alien Garden coupled-resource conditions versus matched uncoupled controls.
3. Exact shared-prefix checks before each declared intervention.
4. State scaling, channel permutation, checkpoint removal, event falsification,
   and environment/state mismatch attacks.
5. Within-system treatment-versus-control effects; never rank one substrate's
   absolute score against the other substrate's absolute score.

A future version may add a paired terminal-divergence measurement. It should be
declared before inspecting new qualification evidence.
