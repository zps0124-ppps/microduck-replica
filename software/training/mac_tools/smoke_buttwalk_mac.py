"""Mac CPU smoke launcher for the HD-1910 run-probe task (stage-0 plumbing check).

Mirrors smoke_run_mac.py's CPU bypass; targets Mjlab-ButtWalk-Flat-MicroDuck-HD1910.
Smoke only: 64 envs x 5 iterations. Does not modify the author's training logic.
"""
import argparse
import os
from datetime import datetime
from pathlib import Path

os.environ['CUDA_VISIBLE_DEVICES'] = ''
os.environ['MUJOCO_GL'] = 'glfw'

TASK = 'Mjlab-ButtWalk-Flat-MicroDuck-HD1910'


def main():
    parser = argparse.ArgumentParser(description='HD1910 butt-walk · Mac CPU 冒烟')
    parser.add_argument('--num-envs', type=int, default=64)
    parser.add_argument('--iterations', type=int, default=5)
    parser.add_argument('--save-interval', type=int, default=1)
    parser.add_argument('--seed', type=int, default=42)
    args = parser.parse_args()
    if args.num_envs < 4 or args.num_envs % 4 or args.iterations < 1:
        parser.error('环境数应为至少4的4倍数，轮数应为正整数')
    import mjlab_microduck.tasks  # register tasks
    from mjlab.scripts.train import TrainConfig, run_train
    cfg = TrainConfig.from_task(TASK)
    cfg.env.scene.num_envs = args.num_envs
    cfg.agent.max_iterations = args.iterations
    cfg.agent.save_interval = args.save_interval
    cfg.agent.seed = args.seed
    cfg.agent.logger = 'tensorboard'
    folder = Path(__file__).resolve().parent / 'logs' / 'rsl_rl' / cfg.agent.experiment_name
    logdir = folder / (datetime.now().strftime('%Y-%m-%d_%H-%M-%S') + '_mac_cpu_buttwalk_smoke')
    logdir.mkdir(parents=True, exist_ok=False)
    print(f'Mac CPU 跑步冒烟 · {TASK} · {args.num_envs}env x {args.iterations}iters\n保存：{logdir}', flush=True)
    run_train(TASK, cfg, logdir)
    print('SMOKE_DONE', logdir, flush=True)


if __name__ == '__main__':
    main()