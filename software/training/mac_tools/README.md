# mac_tools — HD-1910 滚翻验收与部署工具（Mac 侧）

工作副本在 `Microduck-Lab/macos-training/`（及 `duckbuddy_studio/`），此处为版本化记录。
运行需用 `macos-training/.venv`（mjlab 1.3.0 / torch 2.9.1 / warp 1.12.0 / onnx / onnxruntime）。

## 工具

- `smoke_roulade_mac.py` — Mac CPU 冒烟：`Mjlab-HD1910-M6-roulade-MicroDuck` 64env×5iter，验证 r16 引入后任务可建/步进/存检查点。租卡前护栏。
- `eval_roulade_mac.py` — 滚翻成品 ONNX 仿真验收：强制站立起始 + 保留 DR，按过头 latch + 旋转前沿≥阈值 + 回站直立判成功。官方 hd1910_m6_roulade_11497.onnx 实测 8/8。
- `eval_groundpick_mac.py` — 叼取成品 ONNX 仿真验收：相位时钟任务（GP_PERIOD=4s），按"嘴尖最低高度<阈值 + 降下后回站直立过"判完成（周期任务不能用固定窗口末尾姿态）。官方 hd1910_m6_ground-pick_8497.onnx 实测 8/8（嘴尖~4mm）。
- `patch_console_roulade.py` — **活板控制台**（duckconsole.py + robot_control.py + console.html）加「前滚翻」按钮。复用泛型接口：robot_control REQUIRES/COMMANDS 各加一条 + console.html 加 data-action 按钮；console.js/路由零改动。这是实际部署用的补丁。
- `patch_roulade_button.py` — 【遗留】针对旧 DirectControls 版 duckweb.py 的补丁。活板控制台已不是该架构，**勿用于当前板子**；保留作历史参考。

## records/

- `roulade-20261207.md` — 完整部署记录：仿真验收、官方 ONNX 核对、运行时兼容性、板上 roulade 槽改动、实机测试遥测、网页按钮部署+验证、回退。
- `roulade-eval-results.json` — 滚翻仿真验收 8/8 原始结果。
- `groundpick-20261208.md` / `groundpick-eval-results.json` — 叼取部署记录 + 仿真验收 8/8 结果。
- `console-robot_control.candidate.py` / `console.candidate.html` — 控制台补丁候选（已部署到板）。

## 上游

r16 训练包/官方 ONNX/运行时源码来自 `Animan-AI/DuckBuddy @ 2348b50`（见 ../R16-IMPORT.md）。
训练工程仓库 = 本 fork（zps0124-ppps/microduck-replica），upstream = fanhao375/microduck-replica。