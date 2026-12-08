"""Stage-0 free speed sweep: how fast can the EXISTING official walk ONNX go stably?

Sweeps commanded vx (0.15 -> 0.45 m/s) for the official HD1910 walk policies in the
HD1910 velocity env (full DR, no pushes), multiple seeds per level, ~12 s each.
Reports survival, mean actual forward speed, tracking error per level -> the max
stable speed of the existing policy (decides speed-bump vs new-gait training).
Inference only, no learning. Mac CPU.
"""
import argparse
import json
import os
from datetime import datetime
from pathlib import Path

os.environ['CUDA_VISIBLE_DEVICES'] = ''
os.environ['MUJOCO_GL'] = 'glfw'

TASK = 'Mjlab-Velocity-Flat-MicroDuck-HD1910'
POLICY_DIR = Path(__file__).resolve().parent.parent / 'upstream/DuckBuddy/training/policies'
POLICIES = ['hd1910_walk_m6_lateral_9497.onnx', 'hd1910_walk_kissqy_m6_p5_8498.onnx']
LEVELS = [0.15, 0.20, 0.25, 0.30, 0.35, 0.40, 0.45]


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--seeds', type=int, default=3)
    p.add_argument('--duration', type=float, default=12.0)
    p.add_argument('--seed-base', type=int, default=5101)
    p.add_argument('--output', type=Path)
    p.add_argument('--levels', type=str, default='')
    p.add_argument('--policies', type=str, default='')
    p.add_argument('--pushes', action='store_true',
                   help='keep velocity pushes (robustness margin) instead of removing them')
    args = p.parse_args()
    out = (args.output or Path(__file__).resolve().parent / 'evaluation' /
           ('speedsweep_' + datetime.now().strftime('%Y%m%d_%H%M%S_%f'))).resolve()
    out.mkdir(parents=True, exist_ok=False)

    import numpy as np
    import torch
    import onnxruntime as ort
    import mjlab_microduck.tasks  # noqa: F401
    from mjlab.envs import ManagerBasedRlEnv
    from mjlab.rl import RslRlVecEnvWrapper
    from mjlab.tasks.registry import load_env_cfg, load_rl_cfg
    from mjlab.utils.torch import configure_torch_backends
    configure_torch_backends()

    levels = [float(v) for v in args.levels.split(',')] if args.levels else LEVELS
    policies = args.policies.split(',') if args.policies else POLICIES
    report = {'task': TASK, 'levels': levels, 'seeds': args.seeds, 'pushes': args.pushes,
              'duration_s': args.duration, 'policies': {}}

    for pol_name in policies:
        pol_path = POLICY_DIR / pol_name
        if not pol_path.is_file():
            print(f'SKIP missing {pol_name}', flush=True)
            continue
        sess = ort.InferenceSession(str(pol_path), providers=['CPUExecutionProvider'])
        in_name = sess.get_inputs()[0].name
        cfg = load_env_cfg(TASK, play=False)
        cfg.scene.num_envs = 1
        if not args.pushes:
            cfg.events.pop('push_robot', None)
        cfg.episode_length_s = args.duration + 2.0
        cmd = cfg.commands['twist']
        cmd.resampling_time_range = (10000., 10000.)
        cmd.heading_command = False
        cmd.ranges.heading = None
        for name in ('rel_standing_envs', 'rel_heading_envs', 'rel_world_envs',
                     'rel_forward_envs', 'rel_turn_in_place_envs'):
            setattr(cmd, name, 0.0)
        for name in ('head_pose', 'body_pose'):
            cfg.commands[name].ranges = tuple((0., 0.) for _ in cfg.commands[name].ranges)
            cfg.commands[name].resampling_time_range = (10000., 10000.)
        for key in ('standing_envs', 'head_pose_range', 'body_pose_range', 'command_vel'):
            cfg.curriculum.pop(key, None)
        dt = cfg.sim.mujoco.timestep * cfg.decimation
        steps = round(args.duration / dt)
        agent = load_rl_cfg(TASK)
        raw = ManagerBasedRlEnv(cfg=cfg, device='cpu')
        wrapped = RslRlVecEnvWrapper(raw, clip_actions=agent.clip_actions)
        robot = raw.scene['robot']
        live_cmd = raw.command_manager.get_term('twist')
        pol_results = []
        for vx in levels:
            live_cmd.cfg.ranges.lin_vel_x = (vx, vx)
            live_cmd.cfg.ranges.lin_vel_y = (0., 0.)
            live_cmd.cfg.ranges.ang_vel_z = (0., 0.)
            trials = []
            for s in range(args.seeds):
                raw.seed(args.seed_base + s)
                with torch.inference_mode():
                    obs, _ = wrapped.reset()
                survived = True
                asum = 0.0
                cnt = 0
                reasons = []
                for i in range(steps):
                    a = obs['actor'].cpu().numpy().astype(np.float32)[:1]
                    act = sess.run(None, {in_name: a})[0]
                    with torch.inference_mode():
                        obs, _, done, _ = wrapped.step(torch.from_numpy(np.asarray(act, dtype=np.float32)))
                    if i * dt >= 1.0:
                        asum += float(robot.data.root_link_lin_vel_b[0, 0])
                        cnt += 1
                    if bool(done[0]):
                        survived = False
                        reasons = [n for n, v in raw.termination_manager._term_dones.items() if bool(v[0])]
                        break
                mean_vx = asum / cnt if cnt else None
                trials.append({'seed': args.seed_base + s, 'survived': survived,
                               'mean_actual_vx': round(mean_vx, 3) if mean_vx is not None else None,
                               'error': round(abs(mean_vx - vx), 3) if mean_vx is not None else None,
                               'reasons': reasons})
            n_surv = sum(t['survived'] for t in trials)
            errs = [t['error'] for t in trials if t['error'] is not None]
            acts = [t['mean_actual_vx'] for t in trials if t['mean_actual_vx'] is not None]
            row = {'target_vx': vx, 'survived': f'{n_surv}/{args.seeds}',
                   'mean_actual_vx': round(float(np.mean(acts)), 3) if acts else None,
                   'mean_error': round(float(np.mean(errs)), 3) if errs else None,
                   'trials': trials}
            pol_results.append(row)
            print(f"{pol_name} vx={vx:.2f} survived={n_surv}/{args.seeds} "
                  f"actual={row['mean_actual_vx']} err={row['mean_error']}", flush=True)
        report['policies'][pol_name] = pol_results
        wrapped.close()

    (out / 'results.json').write_text(json.dumps(report, ensure_ascii=False, indent=2))
    print('\n=== MAX STABLE SPEED (survived all seeds, error<0.06) ===')
    for pol, rows in report['policies'].items():
        stable = [r['target_vx'] for r in rows
                  if r['survived'] == f'{args.seeds}/{args.seeds}'
                  and r['mean_error'] is not None and r['mean_error'] < 0.06]
        print(f'{pol}: max stable vx = {max(stable) if stable else None}')
    print(f'SWEEP_DONE {out}', flush=True)


if __name__ == '__main__':
    main()