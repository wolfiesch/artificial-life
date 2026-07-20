# Project map

This repository contains two related but intentionally separate projects.

| Path | Project | Purpose |
|---|---|---|
| Repository root, `src/amst/`, `tests/`, `configs/`, `research/` | Metric red-team and ALife Lab | Test whether artificial-life novelty metrics survive controlled attacks; replay and inspect evidence-bearing experiments. |
| `alien_garden/` | Alien Garden | Build visually rich Flow-Lenia worlds, automated creature discovery, and later multispecies ecology. |

Keep their Python packages, dependencies, tests, commands, and generated artifacts
separate. Do not move exploratory simulation code into `src/amst/`, and do not
import private `amst` modules from Alien Garden. If the projects need to exchange
data, define a small versioned artifact contract under
`alien_garden/integration/` and add an explicit adapter on each side.

Before editing, identify which project owns the requested outcome. Preserve
unrelated dirty files from the other track. The detailed boundary rationale is
in `docs/PROJECT_BOUNDARIES.md`; Alien Garden-specific guidance is in
`alien_garden/AGENTS.md`.
