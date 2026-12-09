"""CPU config-invariant checks for the HD-1910 butt walk port (playground v2 recipe)."""

import math

from mjlab.tasks.velocity.mdp import UniformVelocityCommandCfg

from mjlab_microduck.tasks import mdp as microduck_mdp
from mjlab_microduck.tasks import mdp_butt_walk as bw
from mjlab_microduck.tasks.microduck_butt_walk_hd1910_env_cfg import (
    ANG_VEL_Z_RANGE,
    LIN_VEL_X_RANGE,
    MicroduckButtWalkHd1910RlCfg,
    SEATED_Z,
    SEATED_Z_MAX,
    SEATED_Z_SOFT,
    make_microduck_butt_walk_hd1910_env_cfg,
)


def test_seated_velocity_command_replaces_posture_flag():
    cfg = make_microduck_butt_walk_hd1910_env_cfg()
    cmd = cfg.commands["twist"]
    assert isinstance(cmd, UniformVelocityCommandCfg)
    lo, hi = cmd.ranges.lin_vel_x
    assert (lo, hi) == LIN_VEL_X_RANGE and lo < 0.0 < hi      # biased backward
    assert abs(cmd.ranges.ang_vel_z[1]) <= 0.1                 # seated turns are not the job
    assert cmd.rel_standing_envs == 0.2                        # trained idle = docked rest


def test_posture_stack_dropped_and_seated_band_present():
    cfg = make_microduck_butt_walk_hd1910_env_cfg()
    for gone in ("posture_pose_legs", "posture_composite", "posture_height",
                 "posture_height_sharp", "posture_stillness", "rise_bootstrap",
                 "upright_while_tall"):
        assert gone not in cfg.rewards
    assert cfg.rewards["seated_height"].params["target_height"] == SEATED_Z
    # self-negating penalty → POSITIVE weight (AGENTS sign convention)
    assert bw.height_above_l1_penalty.__doc__ and cfg.rewards["seated_height_cap"].weight > 0
    assert cfg.rewards["seated_height_cap"].params["max_height"] == SEATED_Z_SOFT
    assert SEATED_Z < SEATED_Z_SOFT < SEATED_Z_MAX < 0.115     # below standing height


def test_stood_up_and_head_terminations():
    cfg = make_microduck_butt_walk_hd1910_env_cfg()
    assert cfg.terminations["stood_up"].func is bw.root_height_above
    assert cfg.terminations["stood_up"].params["max_height"] == SEATED_Z_MAX
    assert cfg.terminations["head_off_command"].params["max_error"] == 0.8
    assert cfg.terminations["fell_over"].params["limit_angle"] == math.radians(60.0)


def test_seat_friction_event_and_curriculum():
    cfg = make_microduck_butt_walk_hd1910_env_cfg()
    ev = cfg.events["seat_friction"]
    assert ev.params["ranges"] == (0.05, 0.25)                 # slippery first
    assert "seat_friction_range" in cfg.curriculum
    # inherited sitstand hardening is capped (their iter-1400 collapse lesson)
    for name, term in cfg.curriculum.items():
        if name == "seat_friction_range":
            continue
        for key, stages in term.params.items():
            if key.endswith("_stages") and isinstance(stages, list):
                assert all(st["step"] < 1500 * 24 for st in stages), (name, key)


def test_resets_always_seated():
    cfg = make_microduck_butt_walk_hd1910_env_cfg()
    gs = cfg.events["set_ground_state"].params
    assert gs["sitting_prob"] == 1.0 and gs["standing_prob"] == 0.0
    assert gs["face_up_prob"] == 0.0 and gs["face_down_prob"] == 0.0


def test_yaw_hold_fix_round2():
    # Round-1 lesson: progress_ang on a tiny wz range pays a full spin (clip to 1).
    cfg = make_microduck_butt_walk_hd1910_env_cfg()
    assert "progress_ang" not in cfg.rewards
    yaw = cfg.rewards["yaw_rate_l1"]
    assert yaw.func is bw.yaw_rate_error_l1 and yaw.weight > 0.0
    # self-negating helper → positive weight (AGENTS sign convention)
    assert "POSITIVE" in (bw.yaw_rate_error_l1.__doc__ or "")


def test_round2_reward_tuning():
    """Round-2: kill the 'sit still' basin + strengthen stroke discovery."""
    from mjlab_microduck.tasks.microduck_butt_walk_hd1910_env_cfg import (
        TRACK_LIN_STD, PROGRESS_LIN_WEIGHT, SEATED_LEG_POSE_WEIGHT)
    cfg = make_microduck_butt_walk_hd1910_env_cfg()
    # Tighter tracking std: doing nothing at cmd=-0.04 earns <10% (was 37%)
    assert TRACK_LIN_STD <= 0.03
    import math
    idle_fraction = math.exp(-(0.04 / TRACK_LIN_STD) ** 2)
    assert idle_fraction < 0.10, f"idle still earns {idle_fraction:.0%}"
    # Stronger progress gradient
    assert cfg.rewards["progress_lin"].weight == PROGRESS_LIN_WEIGHT >= 3.0
    # Looser leg pose for stroke freedom
    assert cfg.rewards["seated_leg_pose"].weight == SEATED_LEG_POSE_WEIGHT <= 0.35


def test_rl_cfg_isolated():
    assert MicroduckButtWalkHd1910RlCfg.experiment_name == "microduck_hd1910_buttwalk"


def test_registered():
    from mjlab.tasks.registry import list_tasks
    assert "Mjlab-ButtWalk-Flat-MicroDuck-HD1910" in list_tasks()
