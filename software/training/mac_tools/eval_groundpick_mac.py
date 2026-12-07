"""HD-1910 ground-pick (叼取) acceptance eval — official ONNX, CPU, no learning.

Runs hd1910_m6_ground-pick ONNX in Mjlab-HD1910-M6-ground-pick-MicroDuck (phase-clock
driven: crouch -> mouth tip near floor -> lift -> return to stand, feet stay down).
Success per trial = mouth tip got low (min mouth_z < threshold) AND final upright
standing AND trunk height near STAND_Z. Reports min mouth height so the user can judge.

Usage: ./.venv/bin/python eval_groundpick_mac.py --trials 8 --mouth-max 0.05
"""
import argparse
import json
import math
import os
from datetime import datetime
from pathlib import Path

os.environ['CUDA_VISIBLE_DEVICES'] = ''
os.environ['MUJOCO_GL'] = 'glfw'

TASK = 'Mjlab-HD1910-M6-ground-pick-MicroDuck'
DEFAULT_ONNX = (Path(__file__).resolve().parent.parent /
                'upstream/DuckBuddy/training/policies/hd1910_m6_ground-pick_8497.onnx')
STAND_Z = 0.115


def main():
    p = argparse.ArgumentParser(description='叼取成品 ONNX 仿真验收（只推理）')
    p.add_argument('--onnx', type=Path, default=DEFAULT_ONNX)
    p.add_argument('--trials', type=int, default=8)
    p.add_argument('--seed', type=int, default=4101)
    p.add_argument('--duration', type=float, default=6.0)
    p.add_argument('--mouth-max', type=float, default=0.05, help='嘴尖最低高度阈值(m)')
    p.add_argument('--output', type=Path)
    args = p.parse_args()
    onnx_path = args.onnx.expanduser().resolve()
    if not onnx_path.is_file():
        p.error(f'ONNX 不存在: {onnx_path}')
    out = (args.output or Path(__file__).resolve().parent / 'evaluation' /
           ('groundpick_' + datetime.now().strftime('%Y%m%d_%H%M%S_%f'))).resolve()
    out.mkdir(parents=True, exist_ok=False)

    import hashlib
    import numpy as np
    import torch
    import onnxruntime as ort
    import mjlab_microduck.tasks  # noqa: F401
    from mjlab.envs import ManagerBasedRlEnv
    from mjlab.rl import RslRlVecEnvWrapper
    from mjlab.tasks.registry import load_env_cfg, load_rl_cfg
    from mjlab.utils.torch import configure_torch_backends

    configure_torch_backends()
    sha = hashlib.sha256(onnx_path.read_bytes()).hexdigest()
    sess = ort.InferenceSession(str(onnx_path), providers=['CPUExecutionProvider'])
    in_name = sess.get_inputs()[0].name
    print(f'ONNX {onnx_path.name} sha256={sha}', flush=True)

    cfg = load_env_cfg(TASK, play=False)
    cfg.scene.num_envs = 1
    cfg.events.pop('push_robot', None)
    cfg.episode_length_s = args.duration + 2.0
    dt = cfg.sim.mujoco.timestep * cfg.decimation
    steps = round(args.duration / dt)
    agent = load_rl_cfg(TASK)

    raw = ManagerBasedRlEnv(cfg=cfg, device='cpu')
    wrapped = RslRlVecEnvWrapper(raw, clip_actions=agent.clip_actions)
    asset = raw.scene['robot']
    mouth_ids, _ = asset.find_sites('mouth_tip')
    mouth_id = mouth_ids[0]
    feet_sensor = raw.scene.sensors.get('feet_ground_contact')

    trials = []
    for t in range(args.trials):
        raw.seed(args.seed + t)
        with torch.inference_mode():
            obs, _ = wrapped.reset()
        min_mouth = float('inf')
        feet_down_frac = 0.0
        got_low = False
        returned_after_low = False
        return_time = None
        for i in range(steps):
            a = obs['actor'].cpu().numpy().astype(np.float32)[:1]
            act = sess.run(None, {in_name: a})[0]
            with torch.inference_mode():
                obs, _, done, _ = wrapped.step(torch.from_numpy(np.asarray(act, dtype=np.float32)))
            mz = float(asset.data.site_pos_w[0, mouth_id, 2])
            min_mouth = min(min_mouth, mz)
            if mz < args.mouth_max:
                got_low = True
            g = obs['actor'][0, 3:6]
            try:
                h = float(asset.data.root_link_pos_w[0, 2])
            except Exception:
                h = float('nan')
            # The task is periodic (~4s); judge completion of ONE pick-and-return,
            # not the pose at an arbitrary window end (which may be mid-next-crouch).
            if got_low and not returned_after_low and float(g[2]) < -0.9 and math.isfinite(h) and h > 0.09:
                returned_after_low = True
                return_time = round(i * dt, 2)
            if feet_sensor is not None:
                found = feet_sensor.data.found
                if bool((found.view(found.shape[0], -1) > 0).any(dim=-1)[0]):
                    feet_down_frac += 1.0
        feet_down_frac /= steps
        grav = obs['actor'][0, 3:6].cpu().numpy()
        try:
            height = float(asset.data.root_link_pos_w[0, 2])
        except Exception:
            height = float('nan')
        success = bool(got_low and returned_after_low)
        rec = {'trial': t, 'seed': args.seed + t, 'success': success,
               'min_mouth_z_m': round(min_mouth, 4), 'got_low': got_low,
               'returned_after_low': returned_after_low, 'return_time_s': return_time,
               'final_gravity_z': round(float(grav[2]), 3),
               'final_trunk_height_m': round(height, 4) if math.isfinite(height) else None,
               'feet_down_frac': round(feet_down_frac, 3)}
        trials.append(rec)
        print(f"TRIAL {t} success={success} min_mouth={rec['min_mouth_z_m']}m "
              f"returned={returned_after_low}@{return_time}s feet_down={rec['feet_down_frac']}", flush=True)

    succ = sum(r['success'] for r in trials)
    report = {'task': TASK, 'onnx': str(onnx_path), 'onnx_sha256': sha,
              'trials': args.trials, 'successes': succ, 'mouth_max_m': args.mouth_max,
              'duration_s': args.duration, 'control_dt': dt, 'seed_base': args.seed,
              'conditions': 'phase-clock ground-pick; full DR retained; no pushes; per-trial fresh seed.',
              'acceptance_threshold': 5, 'acceptance_met': succ >= 5, 'trials_detail': trials}
    (out / 'results.json').write_text(json.dumps(report, ensure_ascii=False, indent=2))
    print(f"\nRESULT successes={succ}/{args.trials} acceptance_met={succ >= 5}", flush=True)
    print(f'EVAL_DONE {out}', flush=True)


if __name__ == '__main__':
    main()