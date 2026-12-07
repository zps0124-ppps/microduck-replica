"""HD-1910 forward-roll (roulade) acceptance eval — official ONNX, CPU, no learning.

Runs the official hd1910_m6_roulade ONNX in the registered Mjlab-HD1910-M6-roulade
play environment (full DR retained), forced standing start, one episode per trial
with a fresh seed (different friction/mass/IMU/encoder/COM draws + spawn yaw/z).

Success per trial = over-the-head latch AND rotation frontier >= gate AND final
upright AND trunk height near STAND_Z. The roulade env deletes fell_over, so
success is judged from state, not termination reason.

Also measures time-to-260deg (the roll) and time-to-upright-after-roll to inform
the runtime policy.roulade_duration.

Usage:
  ./.venv/bin/python eval_roulade_mac.py --trials 8 --gate-deg 300
"""
import argparse
import json
import math
import os
from datetime import datetime
from pathlib import Path

os.environ['CUDA_VISIBLE_DEVICES'] = ''
os.environ['MUJOCO_GL'] = 'glfw'

TASK = 'Mjlab-HD1910-M6-roulade-MicroDuck'
DEFAULT_ONNX = (Path(__file__).resolve().parent.parent /
                'upstream/DuckBuddy/training/policies/hd1910_m6_roulade_11497.onnx')
STAND_Z = 0.115


def main():
    p = argparse.ArgumentParser(description='滚翻成品 ONNX 仿真验收（只推理，不学习）')
    p.add_argument('--onnx', type=Path, default=DEFAULT_ONNX)
    p.add_argument('--trials', type=int, default=8)
    p.add_argument('--seed', type=int, default=3101)
    p.add_argument('--duration', type=float, default=5.0)
    p.add_argument('--gate-deg', type=float, default=300.0)
    p.add_argument('--output', type=Path)
    args = p.parse_args()
    if not 1 <= args.trials <= 32:
        p.error('trials 1..32')
    onnx_path = args.onnx.expanduser().resolve()
    if not onnx_path.is_file():
        p.error(f'ONNX 不存在: {onnx_path}')
    out = (args.output or Path(__file__).resolve().parent / 'evaluation' /
           ('roulade_' + datetime.now().strftime('%Y%m%d_%H%M%S_%f'))).resolve()
    out.mkdir(parents=True, exist_ok=False)

    import hashlib
    import numpy as np
    import torch
    import onnxruntime as ort
    import mjlab_microduck.tasks  # noqa: F401  register r16 tasks
    from mjlab.envs import ManagerBasedRlEnv
    from mjlab.rl import RslRlVecEnvWrapper
    from mjlab.tasks.registry import load_env_cfg, load_rl_cfg
    from mjlab.utils.torch import configure_torch_backends

    configure_torch_backends()
    sha = hashlib.sha256(onnx_path.read_bytes()).hexdigest()
    sess = ort.InferenceSession(str(onnx_path), providers=['CPUExecutionProvider'])
    in_name = sess.get_inputs()[0].name
    in_shape = sess.get_inputs()[0].shape
    print(f'ONNX {onnx_path.name} sha256={sha} input={in_name}{in_shape}', flush=True)

    cfg = load_env_cfg(TASK, play=False)  # train cfg keeps full DR
    cfg.scene.num_envs = 1
    cfg.events.pop('push_robot', None)
    # Force standing-only start (deployment triggers roll from stand).
    ev = cfg.events['set_roulade_state']
    ev.params['standing_prob'] = 1.0
    ev.params['midroll_prob'] = 0.0
    # The spawn-mix curriculum overrides the event params via the manager at step 0
    # (cfg writes alone are no-ops). Remove it so standing-only actually holds.
    cfg.curriculum.pop('roulade_spawn_mix', None)
    # Keep episode longer than the eval window so time_out never resets mid-eval.
    cfg.episode_length_s = args.duration + 2.0
    dt = cfg.sim.mujoco.timestep * cfg.decimation
    steps = round(args.duration / dt)
    agent = load_rl_cfg(TASK)
    gate = math.radians(args.gate_deg)
    roll_gate = math.radians(260.0)

    raw = ManagerBasedRlEnv(cfg=cfg, device='cpu')
    wrapped = RslRlVecEnvWrapper(raw, clip_actions=agent.clip_actions)
    asset = raw.scene['robot']
    # Belt-and-suspenders: force standing-only on the live event manager too.
    raw.event_manager.get_term_cfg('set_roulade_state').params.update(
        standing_prob=1.0, midroll_prob=0.0)

    trials = []
    for t in range(args.trials):
        raw.seed(args.seed + t)
        with torch.inference_mode():
            obs, _ = wrapped.reset()
        init_frontier = float(getattr(raw, '_roulade_max', torch.zeros(1))[0])
        if init_frontier > math.radians(5.0):
            raise RuntimeError(f'trial {t} 起始前沿 {math.degrees(init_frontier):.1f}° 非站立起始，停止以免误导')
        roll_step = None
        upright_step = None
        frontier_max = 0.0
        for i in range(steps):
            a = obs['actor'].cpu().numpy().astype(np.float32)
            if a.shape[0] != 1:
                a = a[:1]
            act = sess.run(None, {in_name: a})[0]
            act_t = torch.from_numpy(np.asarray(act, dtype=np.float32))
            with torch.inference_mode():
                obs, _, done, _ = wrapped.step(act_t)
            fm = float(getattr(raw, '_roulade_max', torch.zeros(1))[0])
            frontier_max = max(frontier_max, fm)
            if roll_step is None and fm >= roll_gate:
                roll_step = i
            g = obs['actor'][0, 3:6]
            if roll_step is not None and upright_step is None and float(g[2]) < -0.9:
                upright_step = i
        # final state
        frontier = float(getattr(raw, '_roulade_max', torch.zeros(1))[0])
        latch = bool(getattr(raw, '_roulade_head_latch', torch.zeros(1, dtype=torch.bool))[0])
        grav = obs['actor'][0, 3:6].cpu().numpy()
        upright = bool(grav[2] < -0.9)
        try:
            height = float(asset.data.root_link_pos_w[0, 2])
        except Exception:
            height = float('nan')
        height_ok = bool(height > 0.09) if math.isfinite(height) else upright
        success = bool(latch and frontier >= gate and upright and height_ok)
        rec = {
            'trial': t, 'seed': args.seed + t, 'success': success,
            'head_latch': latch, 'frontier_deg': round(math.degrees(frontier), 1),
            'frontier_max_deg': round(math.degrees(frontier_max), 1),
            'final_upright': upright, 'final_gravity_z': round(float(grav[2]), 3),
            'trunk_height_m': round(height, 4) if math.isfinite(height) else None,
            'roll_260_time_s': round(roll_step * dt, 2) if roll_step is not None else None,
            'upright_after_roll_time_s': round(upright_step * dt, 2) if upright_step is not None else None,
        }
        trials.append(rec)
        print(f"TRIAL {t} seed={rec['seed']} success={success} latch={latch} "
              f"frontier={rec['frontier_deg']}deg upright={upright} z={rec['trunk_height_m']} "
              f"roll260={rec['roll_260_time_s']}s rise={rec['upright_after_roll_time_s']}s", flush=True)

    succ = sum(r['success'] for r in trials)
    roll_times = [r['roll_260_time_s'] for r in trials if r['roll_260_time_s'] is not None]
    rise_times = [r['upright_after_roll_time_s'] for r in trials if r['upright_after_roll_time_s'] is not None]
    report = {
        'task': TASK, 'onnx': str(onnx_path), 'onnx_sha256': sha,
        'trials': args.trials, 'successes': succ, 'gate_deg': args.gate_deg,
        'duration_s': args.duration, 'control_dt': dt, 'seed_base': args.seed,
        'conditions': 'standing start forced; full DR (friction/mass/IMU/encoder/COM) retained; '
                      'no pushes; per-trial fresh seed. Voltage DR not explicit in roulade env.',
        'acceptance_threshold': 5, 'acceptance_met': succ >= 5,
        'median_roll_260_s': round(float(np.median(roll_times)), 2) if roll_times else None,
        'median_rise_s': round(float(np.median(rise_times)), 2) if rise_times else None,
        'trials_detail': trials,
    }
    (out / 'results.json').write_text(json.dumps(report, ensure_ascii=False, indent=2))
    print(f"\nRESULT successes={succ}/{args.trials} acceptance_met={succ >= 5} "
          f"median_roll260={report['median_roll_260_s']}s median_rise={report['median_rise_s']}s", flush=True)
    print(f'EVAL_DONE {out}', flush=True)


if __name__ == '__main__':
    main()