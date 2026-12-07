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

Task IDs: `Mjlab-Velocity-{Flat,Rough}-MicroDuck-HD1910` (walking); r16 skills `Mjlab-HD1910-M6-{roulade,sitstand,standup,ground-pick}-MicroDuck`. Resume: `--agent.resume True --agent.load-checkpoint model_XXXX.pt`. Logs/checkpoints under `software/training/logs/` stay local.

## Mac CPU (no GPU)

The working Mac entry is the **sibling** `Microduck-Lab/macos-training/` (outside this repo): `train_mac.py`, `play_mac.py`, `evaluate_walk.py`, `.venv` (mjlab 1.3.0 / torch 2.9.1 / warp 1.12.0). It bypasses the Linux launcher's EGL/GPU hardcoding and uses the mjlab CPU branch + glfw. Versioned tools live in `software/training/mac_tools/`:
- `smoke_roulade_mac.py` — roulade task CPU smoke.
- `eval_roulade_mac.py` — official ONNX acceptance eval (forced standing start + DR; success = head latch + rotation frontier + upright).
- `patch_console_roulade.py` — see [deployment.md](deployment.md).

## Provenance & pins

- `UPSTREAM.md` — microduck_rl snapshot pin (fanhao375/microduck_rl@d9e1926, Pollen baseline d424a0c, BAM 62bd8ce, Luwu 1910_m6.json 326d77a).
- `R16-IMPORT.md` — DuckBuddy r16 dual-model pack pin (Animan-AI/DuckBuddy@2348b50), import mechanics, verification, and export-metadata caveat.
- Upstream reference clone: sibling `Microduck-Lab/upstream/DuckBuddy` (sparse). Official finished ONNX policies in its `training/policies/`.

## Sim ≠ real

Geometry/mass/inertia are still XL330 sim values. HD-1910 real differences (servo 21 g vs 18 g, stall 1.47 N·m@7.4V, 320:1, backlash ≤0.5°) need real calibration — `docs/HD-1910训练前数据清单.md`. Verify physics assumptions in sim before training; a sim-passing policy is not real-verified. Export interface must match the runtime: obs[1,61]→actions[1,14], 14-servo joint order, action_scale, units.