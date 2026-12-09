# Butt-Walk 第二轮训练策略 · 2026-12-09

## 第一轮诊断（2000 iter, TRAIN_EXIT=0, 4096env, ~68min）

固定指令验收（eval_buttwalk_mac.py, 5 trial × 8s × 3 组）：

| 指令 | 通过 | 速度误差 | 自旋(rad/s) | 诊断 |
|---|---|---|---|---|
| 倒退 -0.04 | 0/5 | 0.040 | 0.005 | **坐死不动**：v≈0，策略发现"不动"比"动"划算 |
| 前进 +0.05 | 0/5 | 0.019 | 0.50 | **边动边转**：progress_ang 漏洞奖励了同向旋转 |
| 静止 0 | 5/5 | 0.0001 | 0.0 | 完美 |

坐姿高度全程 0.053–0.058（带内），无站起/倒伏终止。身体控制能力没问题，**问题纯在奖励结构**。

### 根因

1. **progress_ang 漏洞**（已修）：wz 范围 ±0.05 时，`command_progress(axis=ang_z)` 的 v/c 裁剪让任何同向旋转拿满分。playground 原版 ±0.3 范围下此漏洞不明显。
2. **"不动"妥协盆地**：`track_linear_velocity` Gaussian std=0.04，cmd=-0.04 而 v=0 时仍拿 exp(-1)=37% 底分（×weight 3.0 = 1.11/step）。加上坐姿/直立/腿姿奖励，不动每步净赚 ~4 分。策略一旦学会"输出小动作保持坐姿"就进入了这个盆地，progress_lin 的线性梯度（2.0/0.04=50 per m/s）不足以把它拉出来。
3. **腿姿约束偏紧**：seated_leg_pose weight=0.5, std=0.6 把腿拉向折叠姿态，限制了 push-retract stroke 的探索空间。

## 第二轮改动（5 处，每处有归因）

| # | 参数 | R1→R2 | 效果 | 风险与兜底 |
|---|---|---|---|---|
| 1 | progress_ang | 存在→**删除** | 转圈不再白拿分 | 无（yaw 由 #2 接管） |
| 2 | yaw_rate_l1 | 无→**w=1.0** | 线性航向罚，Gaussian 平坦区也有梯度 | 慢转(<0.1)仍正收益→可接受（对接精度±20mm由罩壳吸收） |
| 3 | TRACK_LIN_STD | 0.04→**0.025** | 不动底分 37%→**8%**，梯度×4 | 0.025 处小误差(0.01)仍有 exp(-0.16)=85% 梯度，不会死区 |
| 4 | progress_lin weight | 2.0→**3.0** | stroke 发现梯度 +50% | capped at 1，无 jackpot |
| 5 | seated_leg_pose weight | 0.5→**0.3** | 腿自由度 +40%，stroke 更容易涌现 | 高度带+stood_up 终止兜底防站起 |

### 不动的（保持归因纯净）

座椅摩擦课程(0.05→1.0)、高度带(61/77/93mm)、指令范围(vx -0.10..+0.06, wz ±0.05)、
零指令 20%、episode 12s、所有终止(stood_up/fell_over/head_off/nan)、头部守卫(L1=5, term=0.8rad)、
CURRICULUM_CAP=1500、4096env×2000iter、seed=42、save_interval=100。

## 验收标准（与 R1 同一张成绩单）

```
eval_buttwalk_mac.py --trials 5 --duration 8 --max-err 0.015 --max-spin 0.20
```

| 指令 | 通过条件 |
|---|---|
| back -0.04 | err<0.015, spin<0.20, 坐姿带内, 无终止, **5/5** |
| forward +0.05 | 同上 **5/5** |
| rest 0 | 同上 **5/5** |

**ACCEPTANCE = 三组全 5/5。** 任何一组 <5/5 即未通过，需分析后决定 R3。

## 若 R2 仍失败的预案（不提前实施）

| 症状 | 下一步 |
|---|---|
| 倒退仍不动 | progress_lin→4.0, std→0.02; 或加 STRAIGHT_FRAC=0.5 强制直线指令 |
| 前进仍转 | yaw_rate_l1→2.0; 或 TRACK_ANG_STD→0.10 |
| 站起作弊 | SEATED_Z_MAX→0.085; seated_height_cap weight→30 |
| 头扎地 | HEAD_L1→8.0; HEAD_MAX_ERROR→0.6 |
| 全部改善但不够 | 加训到 3000 iter（playground 原版 max_iterations=3000） |

## 执行

```bash
# 实例上（GPU 模式开机后）
cd /root/autodl-tmp/microduck-replica && git pull
cd software/training
# 冒烟（硬门禁）
uv run train Mjlab-ButtWalk-Flat-MicroDuck-HD1910 --env.scene.num-envs 64 --agent.max-iterations 5 --agent.logger tensorboard
# 正式（冒烟过后）
nohup bash -c 'uv run train Mjlab-ButtWalk-Flat-MicroDuck-HD1910 \
  --env.scene.num-envs 4096 --agent.max-iterations 2000 --agent.save_interval 100 \
  --agent.seed 42 --agent.run-name hd1910-buttwalk-r2-1209 --agent.logger tensorboard \
  > /root/autodl-tmp/train_r2.log 2>&1; echo TRAIN_R2_EXIT=$? >> /root/autodl-tmp/train_r2.log; \
  /usr/bin/shutdown' > /dev/null 2>&1 &
```

预计 ~68min（R1 实测 2.04s/iter × 2000），预算 ≤¥3。
