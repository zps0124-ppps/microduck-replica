# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

A third-party whole-robot replica of Pollen Robotics Microduck (mainline: 15× Feetech HD-1910 + Radxa Zero 3W). A documentation-heavy integration repo — each `software/` subdir is a separate service, not one unified codebase. Repo rule: record real-machine conclusions honestly, positive or negative.

## Read only the doc for your task

| Doing… | Read |
|---|---|
| Understanding repo layout, where code lives, running Studio / tools | [docs/claude/architecture.md](docs/claude/architecture.md) |
| Training / evaluating / exporting policies | [docs/claude/training.md](docs/claude/training.md) + `software/training/AGENTS.md` |
| Deploying to the real duck, console buttons, rollback | [docs/claude/deployment.md](docs/claude/deployment.md) |
| Licensing, what must not be committed | [docs/claude/licensing-and-data.md](docs/claude/licensing-and-data.md) |

## Always-apply gotchas

- **Onboard runtime is NOT in this repo.** `robotd`/`padd`/`mediad` live in the fork `fanhao375/Microduck-kissqy`. Don't search here for robotd source.
- **Licensing is mixed and restrictive** — code Apache-2.0, 3D meshes CC BY-NC-SA, onboard models + replica image personal non-commercial. See licensing doc before redistributing or committing.
- **Sim ≠ real.** Training geometry/mass are XL330 sim values; HD-1910 needs real calibration. A sim-passing policy is not real-verified.