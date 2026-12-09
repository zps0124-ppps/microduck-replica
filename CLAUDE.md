# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

A third-party whole-robot replica of Pollen Robotics Microduck (mainline: 15× Feetech HD-1910 + Radxa Zero 3W). A documentation-heavy integration repo — each `software/` subdir is a separate service, not one unified codebase. Repo rule: record real-machine conclusions honestly, positive or negative.

## Read only the doc for your task

| Doing… | Read |
|---|---|
| Understanding repo layout, where code lives, running Studio / tools | [docs/claude/architecture.md](docs/claude/architecture.md) |
| Training / evaluating / exporting policies, watching a policy in the viewer | [docs/claude/training.md](docs/claude/training.md) + `software/training/AGENTS.md` |
| Renting an AutoDL GPU for a training run | `software/training/RUN-PROBE-AUTODL.md` |
| Deploying to the real duck, console buttons/mouth, rollback | [docs/claude/deployment.md](docs/claude/deployment.md) |
| Licensing, what must not be committed | [docs/claude/licensing-and-data.md](docs/claude/licensing-and-data.md) |

## Always-apply gotchas

- **Onboard runtime is NOT in this repo.** The current HD-1910 board (Orange Pi, r14 image) runs `robotd`/`duckweb` built from **Animan-AI/DuckBuddy** — pinned clone at `../upstream/DuckBuddy` (lab-relative, commit `2348b50`). The older Radxa line used `fanhao375/Microduck-kissqy`. Don't search this repo for robotd source.
- **Licensing is mixed and restrictive** — code Apache-2.0, 3D meshes CC BY-NC-SA, onboard models + replica image personal non-commercial. See licensing doc before redistributing or committing.
- **Sim ≠ real.** Training geometry/mass are XL330 sim values; HD-1910 needs real calibration. A sim-passing policy is not real-verified.