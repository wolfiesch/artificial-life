# Repository Project Boundaries

## Why there are two projects

The metric red-team and Alien Garden answer different questions:

```text
metric red-team                         Alien Garden

Can a score be fooled?                  Can rich artificial organisms emerge?
          |                                         |
          v                                         v
controlled attacks and evidence         simulation and discovery experiments
          |                                         |
          +---------- versioned artifacts ----------+
```

The metric project must remain able to criticize a simulation without quietly
sharing its assumptions. Alien Garden must remain free to change its physics,
rendering, and search machinery without turning the benchmark package into a
simulation monolith. Keeping code and dependencies separate preserves that
useful independence.

## Ownership

| Concern | Owner |
|---|---|
| Metric definitions, adversarial transforms, evaluator defenses | Root `src/amst/` project |
| Existing EvoGrid and reaction-diffusion evidence fixtures | Root project |
| Existing ALife Lab browser and immutable evidence views | Root project |
| Flow-Lenia physics and resource ecology | `alien_garden/` |
| Creature discovery, quality-diversity search, semantic expeditions | `alien_garden/` |
| Alien Garden cinematic rendering | `alien_garden/` |
| Cross-project trajectory interchange | A versioned contract under `alien_garden/integration/` |

## Integration rule

Integration should look like this:

```text
Alien Garden run
      |
      v
declared, immutable trajectory artifact
      |
      +--> Alien Garden visual review
      |
      +--> explicit ALife Lab adapter
      |
      +--> metric red-team evaluation
```

Avoid direct imports between `alien_garden` and private `amst` modules. A shared
artifact must declare shapes, numeric types, channel meanings, timing, hashes,
and provenance. Neither project should infer scientific meaning from colors or
filenames.

## Current status

- The root metric red-team and ALife Lab are active implementations.
- Alien Garden has a deterministic Flow-Lenia reference engine, resource pilot,
  immutable run artifacts, replay tooling, and candidate observatory.
- The `.alifetraj` v0.1 exchange contract and independent adapters now connect
  the projects through hashed artifacts without private cross-imports.
- Published-creature parity, automated discovery, lineage inference, and a
  cross-system adaptation metric remain planned rather than shipped.
