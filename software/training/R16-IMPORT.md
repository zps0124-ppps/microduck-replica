# r16 双机型训练包引入记录（2026-12-07）

## 来源与钉版

- 上游仓库：https://github.com/Animan-AI/DuckBuddy
- 钉版提交：`2348b507c812dc3dbbc55c37ecf93bc81eab78b5`（2026-12-06）
- 本地来源副本：`Microduck-Lab/upstream/DuckBuddy`（sparse checkout：`training/`、`hardware/rev-a/mjcf/`、`hardware/rev-a/mjcf-hd1910/`）
- 引入命令：`python training/install_into_mjlab.py <本目录>`（用 macos-training/.venv 的 python 跑 make_models）
- 原有快照钉版不变：microduck_rl 快照 d9e1926（Pollen 基线 d424a0c）、BAM 62bd8ce、Luwu 1910_m6.json 326d77a，见 UPSTREAM.md。

## 引入内容

- BAM 执行器：`actuator/hl2915.py`、`actuator/hd1910.py`
- 常量：`robot/hl2915_constants.py`、`robot/hd1910_constants.py`
- 质量缩放 MJCF：`robot/microduck_hl2915/`（850 g，舵机 28 g）、`robot/microduck_hd1910/`（806 g，舵机 21 g），由上游 `hardware/rev-a/mjcf/mjcf_mass.py` 变换生成；`assets` 为相对符号链接 `../microduck/assets`（引入脚本原生产绝对链接，已改相对，保证异机可克隆）。
- BAM m4 参数：`robot/microduck_*/{hl2915,hd1910}_m4.json`
- 任务包：`tasks/hl2915.py`、`tasks/r16_skills/`（10 个 r16 配方）
- 幂等补丁：`tasks/mdp.py` 追加 `lateral_window_velocity_tracking`；`tasks/__init__.py` 追加 `import mjlab_microduck.tasks.hl2915`

## 验证（Mac CPU，mjlab 1.3.0 / torch 2.9.1 / warp 1.12.0）

- `import mjlab_microduck` 正常；任务总数 137，HD1910 任务 28。
- **`Mjlab-HD1910-M6-roulade-MicroDuck` 已注册**；`Mjlab-HD1910-M6-sitstand-MicroDuck`、`Mjlab-SitStand-Flat-Backlash-Kp16-HD1910-MicroDuck`（用户坐下补偿的基础模型父任务）均在。
- 滚翻冒烟：`macos-training/smoke_roulade_mac.py`，64 env × 5 iter，约 4.06 s/iter，无 NaN、无越界终止，全部奖励项计算正常且惩罚项 ≤0，检查点 model_0..4.pt + 自动导出 ONNX 落盘。
  日志：`macos-training/logs/rsl_rl/microduck_roulade/2026-12-07_18-58-51_mac_cpu_roulade_smoke/`

## 官方成品 ONNX 核对（C 段部署用）

- `hd1910_m6_roulade_11497.onnx` sha256 `cc88e35d50db622d90b962791de5fa34d6310542e401e7354704d84d200e1eec`
- obs[1,61]→actions[1,14]；joint_names 为 14 策略关节标准顺序；action_scale=1.0；default_joint_pos 与 HD-1910 文档站立角一致。
- 训练来源（元数据）：`logs/rsl_rl/microduck_roulade/2026-11-27_22-40-55_hd1910-m6-roulade-train-20261127/model_11497.pt`

## 已知导出注意事项（D 段自训导出前必须处理）

本地 run_train 自动导出的 ONNX 图维度正确（61→14，passive 关节已滤除），但 **metadata 的 joint_names/default_joint_pos 仍列 28 关节（含 passive_*_backlash 交错）**，与官方成品的 14 关节元数据不一致。robotd 若按元数据映射关节会出错。自训导出必须走上游 `scripts/export.py` 正规路径，或导出后过滤元数据至 14 策略关节，并与官方成品逐项比对后再上机。

## 运行时缩放风险（C 段部署前核实）

板上 `walk-hd1910.toml` 全局 `action_scale=0.9`、`standing_action_scale=0.6`、头/腿低通滤波；官方滚翻 ONNX 按 action_scale=1.0、无滤波训练。部署 roulade 槽前必须确认 robotd 对该槽实际生效的缩放/滤波（模型包元数据 vs toml），必要时为 roulade 单独设 1.0/无滤波，避免"训推不一致"。