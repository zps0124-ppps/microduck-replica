# Architecture & repo map

Read this when you need to know where things live or how to run a service/tool.

## Onboard runtime lives elsewhere (two lines — don't mix them up)

`robotd` / `padd` are **not vendored here**.

- **Current working duck (the one on the bench):** Orange Pi Zero 3W, DuckBuddy-derived image (r14+). Its runtime + web console come from **`Animan-AI/DuckBuddy`** — pinned sparse clone at lab-relative `../upstream/DuckBuddy` @ `2348b50` (`training/`, `robotd/src/`, `duck-control/src/`, `robotd-params/src/` all checked out there). Board layout: `~/robot/{duck.toml, active.toml→duck.toml, walk*.toml, policies/, robotd-runtime/hd1910/robotd}`, console at `~/duckweb/` served on :8088, services `robotd-dev` / `duckweb-dev` (user systemd).
- **Older Radxa Zero 3W line (replica images R17/V164-era):** runtime from fork `fanhao375/Microduck-kissqy` (pollen 0.15.1 + Feetech bus + I²C IMU + UDP pad), pinned in `software/image/README.md`. The Sept `feetech` branch of `fanhao375/microduck` is historical.

When reading runtime behavior for the bench duck, read `upstream/DuckBuddy/robotd/src/*` — e.g. `control.rs` (per-skill action scale, `kissqy_skill_passthrough` filter bypass, mouth target gated on `driving`).

## software/ — separate services

| Dir | What | Run |
|---|---|---|
| `training/` | Vendored `microduck_rl` (mjlab/MuJoCo Warp + rsl_rl PPO + Rhoban BAM) + HD-1910 tasks + Luwu M6 params + DuckBuddy r16 skills | see [training.md](training.md) |
| `studio/` | Web console **on the duck**: status, relax, servo zero, IMU direction, gamepad, 遥控, logs | `python software/studio/run.py` · tests `python software/studio/run_tests.py` |
| `training-studio/` | **PC-side** web training workbench: experiments, curves, eval, ONNX export (separate from on-duck Studio) | `python software/training-studio/run.py` (node deps via `package.json`) |
| `image/` | Replica SD-image build | `software/image/README.md` |
| `updater/` | Signed component packages, offline upload, install/rollback | `software/updater/` |
| `duck-echo/` | Local sit/stand voice (R3 button, Chinese model, no cloud key) | `software/duck-echo/` |

`software/飞特适配架构.md` documents the official runtime architecture (per-tick seams, boot sequence), Feetech-vs-Dynamixel differences, and the imu_to_dxl firmware contract.

## hardware/ · tools/ · scripts/

- `hardware/` — PCB engineering (bus IMU board, servo HUB, battery interface) + `imu_to_dxl/` STM32G031+LSM6DSV16X firmware (`firmware/VALIDATION.md` records what is/isn't verified).
- `tools/` — `servo-web/` serial debug bench (`python tools/servo-web/server.py --port COM5 [--imu-jlink imu-jlink.json | --fake]`), `gait-analysis/`, `radxa/` card flashing, `imu200/`, `FeeTech_HD1910M_Servo/` & `sts3215Servo_testtool/` servo testers, `rufus/`.
- root `scripts/` — CAD/assembly helpers: `analyze_holes.py`, `export_assembly_stl.py`, `render_assembly.py`, `fetch_upstream.sh`.

## docs/ & records

`docs/` (navigation `docs/README.md`), plus root `调试记录.md` (debug log), `踩坑记录.md` (pitfalls), `构建日志.md` (build log). Mechanical CAD lives in the separate `fanhao375/microduck-replica-cad` repo. `docs/HD-1910训练前数据清单.md` is the pre-training measurement checklist (geometry/mass/joint calibration).