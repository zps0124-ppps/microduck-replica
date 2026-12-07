# Architecture & repo map

Read this when you need to know where things live or how to run a service/tool.

## Onboard runtime lives elsewhere

`robotd` / `padd` / `mediad` (the duck's control program) are **not vendored here**. They are a fork of `pollen-robotics/microduck` at **`fanhao375/Microduck-kissqy`** (Apache-2.0), with Feetech HD-1910 servo bus, I²C IMU module, gyro fusion, and UDP gamepad added on top of official 0.15.1. The branch/commit a given image uses is pinned in `software/image/README.md`. The older first-attempt Feetech backend (official 0.14.1, `feetech` branch of `fanhao375/microduck`) is historical reference only — `cargo test -p duck-control -p robotd-params -p robotd`.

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