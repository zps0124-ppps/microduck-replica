"""HD-1910 seated-rest settle check (run BEFORE trusting the butt-walk height band).

AGENTS rule: a target/rest pose must be a STABLE EQUILIBRIUM — hold its ctrl for 3 s
from noisy inits and check TILT, not just height. This resets the HD-1910 butt-walk
env (all episodes spawn seated), then holds the SPawn joint pose through the position
action for 3 s of physics and reports per-episode trunk z (vs terrain) and tilt.
The spread here defines SEATED_Z / SOFT / MAX for microduck_butt_walk_hd1910_env_cfg.
"""
import os

os.environ["CUDA_VISIBLE_DEVICES"] = ""
os.environ["MUJOCO_GL"] = "glfw"

TASK = "Mjlab-ButtWalk-Flat-MicroDuck-HD1910"
HOLD_S = 3.0
N_ENVS = 8


def main():
    import torch
    import mjlab_microduck.tasks  # noqa: F401  (registers the task + env vars)
    from mjlab.envs import ManagerBasedRlEnv
    from mjlab.tasks.registry import load_env_cfg
    from mjlab.utils.torch import configure_torch_backends

    configure_torch_backends()
    cfg = load_env_cfg(TASK, play=False)
    cfg.scene.num_envs = N_ENVS
    env = ManagerBasedRlEnv(cfg=cfg, device="cpu")
    robot = env.scene["robot"]

    with torch.inference_mode():
        env.reset()
        # Action that holds the CURRENT (seated-spawn) joint pose:
        # mjlab joint_pos action: target = default + scale * raw_action.
        q = robot.data.joint_pos
        default = robot.data.default_joint_pos
        scale = cfg.actions["joint_pos"].scale
        hold_action = ((q - default) / scale).clamp(-80.0, 80.0)
        step_dt = env.cfg.sim.mujoco.timestep * env.cfg.decimation
        n_steps = round(HOLD_S / step_dt)
        z0 = robot.data.root_link_pos_w[:, 2] - env.scene.terrain.env_origins[:, 2]
        drift_max = torch.zeros(N_ENVS)
        for i in range(n_steps):
            env.step(hold_action)
            if i % 10 == 0 or i == n_steps - 1:
                z = robot.data.root_link_pos_w[:, 2] - env.scene.terrain.env_origins[:, 2]
                drift_max = torch.maximum(drift_max, (z - z0).abs())
        z = robot.data.root_link_pos_w[:, 2] - env.scene.terrain.env_origins[:, 2]
        g = robot.data.projected_gravity_b
        tilt = torch.rad2deg(torch.acos((-g[:, 2]).clamp(-1, 1)))
        print("per-env trunk z (m) after 3 s hold:")
        for e in range(N_ENVS):
            print(f"  env {e}: z={float(z[e]):.4f}  z0={float(z0[e]):.4f} "
                  f"drift={float(drift_max[e]):.4f}  tilt={float(tilt[e]):.1f}deg")
        print(f"MEAN z={float(z.mean()):.4f}  min={float(z.min()):.4f}  max={float(z.max()):.4f}")
        print(f"MEAN tilt={float(tilt.mean()):.1f}  max={float(tilt.max()):.1f}  (stability check!)")
        print(f"suggested band: SEATED_Z={float(z.mean()):.3f} "
              f"SOFT={float(z.max()) + 0.012:.3f} MAX={float(z.max()) + 0.028:.3f}")
        env.close()


if __name__ == "__main__":
    main()
