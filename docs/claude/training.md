# Training, evaluation, export

Read this when training/evaluating/exporting policies. **Then read `software/training/AGENTS.md`** — it holds the hard invariants and reward-design/sim2real lessons; this doc is just the entry points.

## Setup & commands (Linux/WSL2 + NVIDIA CUDA + uv)

```bash
cd software/training
uv sync --frozen --python 3.12
uv run list-envs                                    # live task registry
# SMOKE TEST — always before any long run (catches ~95% of config errors for cents):
uv run --frozen train <TASK_ID> --env.scene.num-envs 64 --agent.max-iterations 5 --agent.logger tensorboard
uv run train <TASK_ID> --env.scene.num-envs 4096     # full run
uv run play <TASK_ID> --wandb-run-path <entity/project/run_id>
uv run scripts/export.py <TASK_ID> ...               # → ONNX, bakes obs normalizer (mandatory path)
uv run scripts/infer_policy.py --walking out.onnx    # CPU MuJoCo deployment rehearsal
uv run --with pytest pytest tests/                   # single: pytest tests/test_x.py::test_y
```

Task IDs: `Mjlab-Velocity-{Flat,Rough}-MicroDuck-HD1910` (walking); r16 skills `Mjlab-HD1910-M6-{roulade,sitstand,standup,ground-pick}-MicroDuck`; local addition `Mjlab-Run-Flat-MicroDuck-HD1910` (light-run probe). Resume: `--agent.resume True --agent.load-checkpoint model_XXXX.pt`. Logs/checkpoints under `software/training/logs/` stay local.

## Mac CPU (no GPU)

The working Mac entry is the **sibling** `Microduck-Lab/macos-training/` (outside this repo): `train_mac.py`, `play_mac.py`, `evaluate_walk.py`, `.venv` (mjlab 1.3.0 / torch 2.9.1 / warp 1.12.0). It bypasses the Linux launcher's EGL/GPU hardcoding and uses the mjlab CPU branch + glfw. Versioned tools live in `software/training/mac_tools/`:
- Smokes (config sanity before any GPU spend): `smoke_roulade_mac.py`, `smoke_run_mac.py`.
- Acceptance evals (ONNX, inference-only): `eval_roulade_mac.py` (head latch + rotation frontier + return-to-stand; gotcha: the spawn-mix curriculum overrides cfg edits via managers — pop `roulade_spawn_mix` and force standing through `event_manager`, assert frontier≈0 at start); `eval_groundpick_mac.py` (mouth-tip min-z + upright-after-low; periodic task — judge completion by latch, not by pose at a fixed window end); `speed_sweep_mac.py` (stepped vx sweep → max stable speed of a walk policy; `--pushes` for robustness margin).
- Viewer: `play_run_mac.py --checkpoint model_NNN.pt` opens a native MuJoCo window (any task's .pt; close window to exit).
- Console patch scripts (`patch_console_*.py`, `fix_mouth_*.py`, `add_robotd_button.py`) — see [deployment.md](deployment.md).

## Provenance & pins

- `UPSTREAM.md` — microduck_rl snapshot pin (fanhao375/microduck_rl@d9e1926, Pollen baseline d424a0c, BAM 62bd8ce, Luwu 1910_m6.json 326d77a).
- `R16-IMPORT.md` — DuckBuddy r16 dual-model pack pin (Animan-AI/DuckBuddy@2348b50), import mechanics, verification, and export-metadata caveat.
- Upstream reference clone: sibling `Microduck-Lab/upstream/DuckBuddy` (sparse). Official finished ONNX policies in its `training/policies/`.

## Sim ≠ real

Geometry/mass/inertia are still XL330 sim values. HD-1910 real differences (servo 21 g vs 18 g, stall 1.47 N·m@7.4V, 320:1, backlash ≤0.5°) need real calibration — `docs/HD-1910训练前数据清单.md`. Verify physics assumptions in sim before training; a sim-passing policy is not real-verified. Export interface must match the runtime: obs[1,61]→actions[1,14], 14-servo joint order, action_scale, units.

## Run-probe result (2026-12-08, `microduck_run_env_cfg.py`)

vx widened to 0.8 + `std_running` above 0.45 + `air_time_adaptive` + trunk/head `body_impact` cap. cfg tests 5/5, Mac smoke clean, 1500-iter probe on a 4090 (`PROBE_EXIT=0`): policy is stable (≈4% falls) and earns air-time, **but speed still saturates ~0.34 m/s** — posture/regularizer rewards outvote velocity tracking, so no run gait emerges. Walking's ~0.35–0.40 ceiling is servo-speed/stride-limited; the console 0.35 "跑" is the practical top. A real run needs reward redesign (velocity weight, action_rate schedule, stride/cadence targets), not parameter nudging — decided to stop there.

## AutoDL field notes

- From the instance, PyPI ran ~0.1–1 MB/s; USTC mirror ~5 MB/s. Use `--default-index https://mirrors.ustc.edu.cn/pypi/simple` with a **nohup'd `uv sync`**. uv does NOT resume partial downloads (completed wheels are cache-reusable; a killed run re-downloads partials).
- `uv run <anything>` on a fresh box does an implicit sync with the **default** (slow) index and grabs the cache/venv lock — never start `uv run` while a sync is running; wait for it.
- The AutoDL ssh gateway kills long foreground commands (~40–60 s): wrap everything long in `nohup … > log 2>&1 &`, poll with short one-shot commands, read logs via `tr '\r' '\n'` (progress bars are CR-written).
- `--agent.save_interval` saves at multiples only — the final iteration has no checkpoint (1500 iters @250 → last model_1250).
- Append `; /usr/bin/shutdown` to the training command for auto-stop of billing; `/root/autodl-tmp` survives shutdowns.
- Full operator handbook: `software/training/RUN-PROBE-AUTODL.md`.