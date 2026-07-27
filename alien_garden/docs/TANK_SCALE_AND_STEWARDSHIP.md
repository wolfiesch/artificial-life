# Body scale, and the ratchet that was emptying the tank

Date: 2026-07-27

Two changes, one measured and one a bug fix, both found while answering "can the
creatures be bigger?"

## Radius is free, and it needs room

Kernel radius sets interaction range and therefore body scale. It costs nothing
per step, because the kernel is built as a full-grid array and transformed once
at construction, so per-step work is the transform of the world and not of the
kernel. Confirmed rather than assumed:

| grid | radius | ms/step | bodies | median area | largest | anisotropy |
|---|---|---|---|---|---|---|
| 288 | 13 | 2.2 | 11 | 57 | 498 | 0.86 |
| 288 | 24 | 2.2 | 9 | 215 | 895 | 0.58 |
| 288 | 32 | 2.2 | 6 | 196 | 1059 | 0.45 |
| 512 | 13 | 5.5 | 6 | 178 | 1000 | 0.53 |
| 512 | 24 | 5.3 | 8 | 227 | 1174 | 0.79 |
| 512 | 32 | 5.1 | 5 | 334 | 1468 | 0.76 |

4,000 steps from stocked seeding, two channels, mass conserved to 1.000 in every
row. Flat cost across radius at both sizes.

The interaction is the part worth keeping. On 288 a larger radius makes bodies
round: anisotropy falls 0.86 to 0.45 as radius goes 13 to 32. On 512 it holds,
0.79 at radius 24, with roughly four times the area of the old default. Radius
without room produces bigger blobs, not bigger creatures.

Adopted default: **512 grid, radius 24**, which runs the full live loop with
heritable traits at 27 steps/s.

This matches the earlier resolution arm in `MULTI_ATTRACTOR_SEARCH_RESULT.md`,
which found scaling to be a fidelity lever rather than a diversity one. Bodies
get larger and better resolved. They do not become new kinds.

## Measuring instead of trusting the descriptor

The first sweep reported anisotropy 0.00 for two configurations, which is
exactly `dead_form()`. Nothing had died. `describe_form` returns the dead form
above eight parts, because in a single-body probe that many pieces means the
body fragmented, and those rows held nine bodies. A stocked tank holding nine
bodies is working. The per-body `describe_components` is the honest measurement
for a tank, and its own docstring says so.

## The ratchet

A 288 tank left running reached step 56,000 and segmented into **nothing**: one
connected mass, no bodies, no inhabitants. It sat at density 0.1425, which is
exactly `0.95 * mass_ceiling_density`, the cap `_inject_bloom` applies to
itself.

Flow-Lenia conserves mass, so a world cannot drift there. Stewardship walked it
there:

- every long calm injected `bloom_density * cells` of new matter,
- nothing ever removed matter, because the only removal path fires *above* a
  ceiling that blooms deliberately stop short of,
- and a fuller world merges its bodies, which lowers activity, which triggers
  more calms.

Inflow with no outflow, plus a feedback loop pushing the inflow. The tank
filled itself up and stopped being a tank of creatures.

### What density actually buys

Because mass is conserved, density cannot be swept by running one world longer;
it has to be set at seeding. Scaling the stocked seeding and settling for 3,000
steps at 288, radius 13:

| seeded density | bodies | median area |
|---|---|---|
| 0.01 | 12 | 52 |
| 0.02 | 4 | 120 |
| 0.04 | 4 | 382 |
| 0.06 | 4 | 592 |
| 0.10 | 3 | 1,534 |
| 0.1425 | 2 | 8,744 |

Density decides how many separate creatures there are. It is a population
control, not a health metric, and the configured ceiling of 0.15 sits far past
the point where a tank reads as several creatures.

Note that 0.1425 still showed two bodies here, where the live tank showed none.
Seeding scales existing structure; blooms deposit diffuse gaussians at random
positions, which lands matter in the water *between* bodies and welds them.
The spatial distribution matters, not only the total.

### The fix

`working_density`, default 0.05, is the level a tank is steered back toward,
separate from the ceiling as a hard bound on a pathological world. A calm now
asks how full the world already is:

- thin world: inject, as before. A calm may really be scarcity.
- full world: `_thin_water`, the counterpart stewardship never had.

Thinning scales the whole field, so it takes the same fraction from every cell
and thins the film between bodies at the same rate as the bodies themselves,
preserving relative structure. Carving matter out spatially would be stewardship
choosing which creatures die, which is a much larger claim than keeping a tank
in its band. It approaches by a tenth of the gap per intervention, because a
step change in total mass is visible as a whole-frame flicker.

Covered by `tests/test_tank_stewardship.py`, including the ratchet itself: 400
consecutive calms from density 0.14 settle at the working band rather than the
ceiling.

## What this does not do

Bigger, better-separated bodies are the same creatures rendered better. The
stewardship fix stops a tank destroying itself over a long run. Neither produces
a kind of body the search has not already found.
