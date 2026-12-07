# HD-1910 叼取（ground-pick）部署记录 · 2026-12-08

路线同滚翻：先官方成品（仿真达标→实机由用户手动验证），slot-only 部署，复用控制台已有按钮。

## 1. 官方成品 ONNX
- `hd1910_m6_ground-pick_8497.onnx`，sha256 `da26951cb23b01c3af38d100f16c69df8b82fd6179625c73606602158904e948`。
- obs[1,61]→actions[1,14]，14 关节标准顺序，action_scale=1.0，default_joint_pos 同站立角。
- 来源：上游 DuckBuddy@2348b50，run `ground_pick/2026-11-27_19-01-28_hd1910-m6-ground-pick-train-20261127/model_8497.pt`。
- 已复制到板 `~/robot/policies/`（sha 一致，新文件）。

## 2. 任务与仿真验收（已通过）
- 任务 `Mjlab-HD1910-M6-ground-pick-MicroDuck`（r16，cloth-near 父任务 + HD1910 M6）。**相位时钟驱动，GP_PERIOD=4.0s**（下降~1.5s + 低位~0.6s + 上升~1.5s + 休息~2.4s）；语义=下蹲让嘴尖尽量近地（cloth-near ~4mm）再回站，双脚不离地。
- 入口 `macos-training/eval_groundpick_mac.py`：官方 ONNX 逐 trial 推理，保留 DR，无推搡。
- 判据：**嘴尖最低高度 < 0.05m（got_low）且降下后回站直立过（returned_after_low）**。注意任务是周期循环，不能用固定窗口末尾姿态判成功（6s=1.5周期会落在第二次下蹲）——首版误判 3/8，改为完成 latch 后 **8/8**。
- 结果：8/8，嘴尖最低 4.0–5.6mm，双脚接触 99%，回站时刻 1.18–4.4s。证据 `macos-training/evaluation/groundpick_20261208_002709_865347/results.json`。

## 3. 运行时兼容性
- control.rs `Net::GroundPick` 用 `ground_pick_action_scale` + `gain×ground_pick_gain_ratio`；`kissqy_skill_passthrough`(=bus.hd1910_kissqy_profile=true) 对 GroundPick **旁路低通=无滤波**，与官方训练一致。
- 命令为相位时钟（非 twist 速度）；robotd 的 ground_pick 技能按 ground_pick_period 驱动。

## 4. 板上改动（仅 ground_pick 槽）
- `~/robot/duck.toml` [policy]：`ground_pick = "none"` → 官方 ONNX 路径；新增 `ground_pick_period = 4.0`、`ground_pick_action_scale = 1.0`、`ground_pick_gain_ratio = 1.0`。
- 备份 `duck.toml.before-groundpick-20261208`。
- **未动**：sitstand=hip5_trial、walk=kissqy_m6_p5_8498、stand=noise10_9997、roulade=官方滚翻、增益/零位/IMU。TOML 解析通过。

## 5. 控制台（无需补丁）
- 活板控制台**已有「叼取」按钮**（console.html `data-action="pick"`；robot_control REQUIRES `pick:(ground_pick,)`、COMMANDS `pick:(robot.do,{skill:ground_pick})`）。模型加载后自动启用。
- 验证：启动 robotd-dev（不上力），GET /api/console → pick_action=True、ground_pick=loaded；POST /api/console/action {action:pick} → `{"ok":true}`（robotd 接受，证明请求到达），无扭矩无动作，随即停止。
- 注意：robotd 启动后需 ~4–5s 才把 ground_pick 报告为 loaded；3s 时曾显示 configured（加载/缓存时序），等足即正常。

## 6. 实机测试（用户手动）
开 `http://duck-0000.local:8088` → 唤醒/站立站稳 → 托稳护住、前方留空地 → 点「叼取」（有确认弹窗）→ 观察下蹲嘴尖近地→回站。失败显示 robotd 原因。

## 7. 回退
`cp ~/robot/duck.toml.before-groundpick-20261208 ~/robot/duck.toml` → `systemctl --user restart robotd-dev`（ground_pick 恢复 none，其余不变）。模型文件保留。

## 8. 交付物
- [x] 源码：eval_groundpick_mac.py（+ 滚翻工具已在 mac_tools）
- [x] 配置：ground_pick 槽 + period/scale/gain，钉版上游 2348b50
- [x] ONNX：官方成品 sha256 记录
- [x] 评测：仿真 8/8 results.json
- [x] 安装/回退：本文件
- [ ] 演示视频 + 实机验收：用户手动