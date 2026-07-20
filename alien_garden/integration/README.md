# ALife trajectory exchange v0.1

This directory owns the artifact-only boundary between Alien Garden and the
root metric-red-team project. Neither Python package imports the other.

## Container

An exchange artifact uses the `.alifetraj` suffix and is a deterministic ZIP
container with exactly five members:

| Member | Meaning |
|---|---|
| `manifest.json` | Identity, shapes, channel meanings, provenance, and member hashes |
| `configuration.json` | Source-system configuration needed to interpret the run |
| `states.npy` | Float32 scientific state with shape `[time, channel, y, x]` |
| `environment.npy` | Float32 environment state with shape `[time, channel, y, x]` |
| `events.json` | Ordered scientific events with declared names and values |

The machine-readable contract declaration is
`trajectory_exchange_v0.1.json`.

## Scientific meaning

Every channel is declared independently. A channel declaration includes its
identifier, role, value domain, and plain-English meaning. Array position alone
does not define meaning.

All state and environment values are non-negative densities. A system with no
environment channels writes an array with shape `[time, 0, y, x]`. Time is
represented by both array index and the source simulation step.

EvoGrid categorical genomes are exported as 16 one-hot occupancy channels.
Alien Garden exports each Flow-Lenia matter channel directly and exports its
resource field as one environment channel. This avoids pretending that an
EvoGrid genome number and a Flow-Lenia density have the same physical meaning.

## Integrity and provenance

Each payload member has a SHA-256 hash in `manifest.json`. The manifest also
declares the source project, source artifact or scientific commitment, Git
revision, dirty state, engine, backend, condition, seed, boundary behavior,
and source schema.

Readers reject missing members, extra members, hash mismatches, undeclared
channels, wrong shapes, wrong numeric types, non-finite values, negative
densities, duplicate time steps, and invalid claim statuses.

Writers create artifacts atomically and refuse to overwrite an existing file.

## Claim boundary

The contract carries claim statuses but does not create claims. The first
cross-system metric reads only `states.npy` and reports generic state change.
It does not establish organism identity, reproduction, heredity, adaptation,
evolution, novelty of function, or open-endedness.
