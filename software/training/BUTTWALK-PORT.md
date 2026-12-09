# Butt-Walk（坐姿Scoot）移植记录 · 2026-12-09

## 来源与许可
- 蓝本：https://github.com/Vottivott/microduck-playground @ `c3c1f386e353564c9f4ac91022b49f278cb82ad0`
  （`hardware/microdock-v2/training/`：env cfg + mdp helpers + patch + README）。
- 按其 LICENSE/NOTICE 移植（代码 Apache 系），出处标注于各文件头注释。
- 用途：microdock-v2 自动充电可行性验证第一阶段（见 `Microduck-Lab/deploy-logs/` 与计划文件）。

## 移植内容
- `tasks/mdp_butt_walk.py`：几何/进度/姿态守卫 helpers（`root_height_above`、`height_above_l1_penalty`、`command_progress`、`yaw_rate_error_l1`、`head_pose_l1`、`head_off_command`、`tilt_l1`、`pitch_target_l1`、`rest_pitch_l1`）。undock 磁力/罩壳模型**未移植**（本轮无坞物理；对接滑留 vx 正方向覆盖）。
- `tasks/microduck_butt_walk_hd1910_env_cfg.py`：注册 `Mjlab-ButtWalk-Flat-MicroDuck-HD1910`。
- `tests/test_buttwalk_hd1910_cfg.py`：7 项配置不变量测试（venv 驱动方式全过）。
- `mac_tools/butt_walk_sit_settle.py`（坐姿静置测量）、`mac_tools/smoke_buttwalk_mac.py`（64×5 冒烟）。

## 相对 playground 的 HD-1910 差异（均在文件内注释）
1. 机器人/执行器：XL330 BAM → microduck_hd1910 质量缩放全碰撞 MJCF + FeetechBamActuatorCfg M6（同 `microduck_hd1910_env_cfg.py`：kp_fw 5、vin 7.4–8.0、delay 3–6）。
2. 坐姿高度带**实测重定**：settle 测得 rest z=0.0614（0.0594–0.0655，漂移≤12mm，倾角≤10.5°，稳定平衡）→ SEATED_Z/SOFT/MAX = 0.061/0.077/0.093（playground 65/80/95 比这高 ~4mm）。
3. wz 指令范围 ±0.3 → ±0.05（对接坐姿不转向；小非零范围守 dead-weight 规则，航向保持由 track_angular_velocity@0 承担）。
4. `CURRICULUM_CAP` 默认 1500（playground 默认关闭并直接发布 iter-1400 检查点以绕开继承课程 1500 崩；我们从根上截断继承段，自己的座椅摩擦课程不受影响）。
5. 删除项按我们 vendored sitstand 实名（posture_composite/posture_height* 等 7 项 + command_vel 课程），不存在的项不假删。

## 验证状态
- 配置测试 7/7 ✓；冒烟 64env×5it ≈2.5s/it，无 NaN；stood_up/fell_over/head_off_command 守卫在随机策略下如期触发 ✓；检查点+ONNX 导出链路跑通 ✓。
- 未做：正式训练（4096env×2000it，AutoDL，预算 ≤¥10——**待用户批准租卡**）、仿真验收评测（训练后）、真机台架（再后）。

## 复现命令（训练机上）
```bash
cd software/training
uv run train Mjlab-ButtWalk-Flat-MicroDuck-HD1910 --env.scene.num-envs 4096 --agent.max-iterations 2000 --agent.logger tensorboard
# 冒烟先行：--env.scene.num-envs 64 --agent.max-iterations 5
```
