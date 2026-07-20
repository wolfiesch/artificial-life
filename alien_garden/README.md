# Alien Garden

Alien Garden is an isolated artificial-life simulation and discovery project.
Its destination is a laboratory of fluid, visually captivating artificial
organisms: Flow-Lenia creatures, multispecies ecosystems, automated novelty
search, regeneration experiments, and eventually learned high-resolution
appearance.

It deliberately does not live inside the root `amst` metric-red-team package.
The two projects may later exchange immutable trajectory artifacts, but they do
not share private implementation code.

## Status

| Area | Status |
|---|---|
| Independent Python package and lockfile | Implemented |
| Immutable world-state contract | Implemented |
| Validated world configuration | Implemented |
| Flow-Lenia reference equation | Planned next |
| Known-creature parity fixtures | Planned next |
| ALife Lab artifact adapter | Planned after engine parity |
| Automated creature discovery | Planned after replay works |
| Resource ecology and localized inheritance | Research phase |
| Neural appearance decoder | Stretch phase |

## Local setup

From this directory:

```bash
uv sync
uv run pytest
uv run alien-garden info
```

The initial scaffold depends only on NumPy at runtime. GPU frameworks are not
included yet; backend choices will follow measurements from the correct
reference implementation.

## Project shape

```text
alien_garden/
  src/alien_garden/      simulation contracts and future engines
  tests/                 project-local verification
  configs/               declared experiment configurations
  docs/                  architecture and scientific proof boundaries
  integration/           future versioned cross-project artifacts
  artifacts/             ignored generated scientific runs
  output/                ignored visual previews
```

See `docs/architecture.md` for the planned system and
`../docs/PROJECT_BOUNDARIES.md` for the repository-level split.
