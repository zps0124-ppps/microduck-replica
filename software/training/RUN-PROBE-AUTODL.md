# 跑步探底 AutoDL 操作手册（预算硬上限 ≤¥15）

任务：`Mjlab-Run-Flat-MicroDuck-HD1910`（microduck_run_env_cfg.py，冒烟+测试已过）。
目标：探明轻跑（短腾空+冲击封顶）在仿真里能到什么速度/形态，再决定全量训练。

## 1. 租机
- AutoDL 卡区选 **RTX 4090 24G**（单卡，选有货最便宜的区），**数据盘默认最小**即可。
- 镜像选基础镜像 **PyTorch 2.x / CUDA 12.x**（uv 会自己装 torch cu129，宿主机版本不重要）。
- 预计费用：算力 ~¥2/h × 2h + 开机 = **≤¥15 硬上限**；到点必须关机。

## 2. 装机（复制粘贴）
```bash
git clone -b r16-roll-import https://github.com/zps0124-ppps/microduck-replica.git
cd microduck-replica/software/training
export UV_HTTP_TIMEOUT=300
uv sync --frozen --python 3.12          # 拉 CUDA 依赖，几分钟
uv run list-envs | grep Run            # 应列出 Mjlab-Run-Flat-MicroDuck-HD1910
# 先跑 64×5 冒烟（<1分钟），确认这台机器 CUDA 路径没问题再上规模：
uv run train Mjlab-Run-Flat-MicroDuck-HD1910 \
  --env.scene.num-envs 64 --agent.max-iterations 5 --agent.logger tensorboard
```
冒烟不过 → 立即停止（`/usr/bin/shutdown` 关机），回来贴日志给我，**不要**直接跑规模。

## 3. 探底训练（冒烟过后）
```bash
nohup sh -c 'uv run train Mjlab-Run-Flat-MicroDuck-HD1910 \
  --env.scene.num-envs 2048 --agent.max-iterations 1500 \
  --agent.save_interval 250 --agent.seed 42 \
  --agent.run-name hd1910-run-probe-$(date +%m%d) --agent.logger tensorboard; \
  /usr/bin/shutdown' > probe.log 2>&1 &
```
- 预计 1.5–2.5h；**跑完自动关机**（`/usr/bin/shutdown` 是 AutoDL 实例内关机命令）。
- 中途想手动止损：`pkill -f train` 后 `/usr/bin/shutdown`。

## 4. 判据（回来下载/查看）
下载 `software/training/logs/rsl_rl/microduck_hd1910_run/*/`（config.yaml + model_*.pt + onnx + events，约 50–100MB）后看：
1. **速度**：tensorboard `Metrics/twist/error_vel_xy` 在命令 vx≥0.5 时是否收敛；`mean_episode_length` 是否爬升。
2. **形态**：`uv run play Mjlab-Run-Flat-MicroDuck-HD1910 --checkpoint-file logs/.../model_1500.pt` 录像看是否出现弹跳+短腾空。
3. **安全**：`Episode_Reward/body_impact` 应 ≈0（没乱摔）；`fell_over` 率低。
4. 结论分档：
   - 实际能稳跑 **≥0.5 m/s 且形态像跑** → 值得全量训（4096 envs × 4000–6000 iters，另议预算）。
   - 0.4–0.5 之间、形态一般 → 调奖励（air_time/impact 权重、vx 上限）再探一轮 ≤¥10。
   - 学不出/速度反而不如快走 → 停手，维持现有 0.35"跑档"。

## 5. 安全红线
- 任何步骤失败 → 先关机再分析，不挂着计时。
- 全程只动 AutoDL 上的代码副本；**不动板子**（探底策略上机要等仿真判据过了、并走 slot-only 部署评审）。