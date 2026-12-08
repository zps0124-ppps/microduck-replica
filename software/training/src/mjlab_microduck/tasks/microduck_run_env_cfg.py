"""HD-1910 light-run probe: faster-than-walk with short flight, impact-capped.

Built on the HD1910 velocity recipe (identical obs layout, DR, BAM M6 actuator,
delays — sim2real parity preserved). The running hooks the codebase already
ships are switched on here (mirrors the rollers env pattern):

  • commands.lin_vel_x widened to (0.0, 0.8) m/s — past the walk-geometry
    saturation ~0.4 seen in the stage-0 speed sweep;
  • variable_posture gets a loose ``std_running`` regime above 0.45 m/s so the
    body may pitch/bounce (walk recipe pinned std_running == std_walking);
  • air_time swapped for ``air_time_adaptive`` (walk window vs shorter, faster
    run window, running_threshold 0.45);
  • a trunk+head contact sensor + body_impact_cost caps landing force — this is
    a 轻跑 probe, not a sprint; hardware wear is the constraint we respect;
  • action_rate tax relaxed slightly for higher cadence; upright kept STRONG
    (the velocity family's forward-fall lesson).

No waypoint/keyframe trajectory: gait discovery is RL's job (AGENTS: episodic
pose-landing lesson applies to held poses; this is periodic, so stay on the
velocity skeleton).
"""

from copy import deepcopy
from dataclasses import replace

from mjlab.managers import RewardTermCfg
from mjlab.sensor import ContactMatch, ContactSensorCfg

from mjlab_microduck.tasks import mdp as microduck_mdp

from .microduck_hd1910_env_cfg import MicroduckHD1910RlCfg, make_microduck_hd1910_velocity_env_cfg


def make_microduck_run_env_cfg(play: bool = False, rough: bool = False):
    if rough:
        raise ValueError("Run probe is flat-terrain only for now")
    cfg = make_microduck_hd1910_velocity_env_cfg(play=play, rough=False)

    # --- 1) commands into the run regime ---
    cmd = cfg.commands["twist"]
    cmd.ranges.lin_vel_x = (0.0, 0.8)
    cmd.ranges.lin_vel_y = (-0.2, 0.2)
    cmd.ranges.ang_vel_z = (-1.0, 1.0)

    # --- 2) pose: loose running tolerance above 0.45 m/s (rollers pattern) ---
    # The velocity pose term selects LEG servo joints only (neck/head/passive
    # already excluded via asset_cfg), so no passive_.* entry here — the strict
    # resolver rejects unmatched patterns (caught by Mac CPU smoke).
    std_running = {
        r".*hip_yaw.*": 0.4,
        r".*hip_roll.*": 0.5,
        r".*hip_pitch.*": 0.6,
        r".*knee.*": 0.6,
        r".*ankle.*": 0.35,
    }
    cfg.rewards["pose"].params["std_running"] = std_running
    cfg.rewards["pose"].params["running_threshold"] = 0.45

    # --- 3) air time: adaptive walk/run windows ---
    old = cfg.rewards["air_time"].params
    feet_sensor = old.get("sensor_name", "feet_ground_contact")
    cfg.rewards["air_time"] = RewardTermCfg(
        func=microduck_mdp.air_time_adaptive,
        weight=3.0,
        params={
            "sensor_name": feet_sensor,
            "command_name": "twist",
            "command_threshold": 0.01,
            "running_threshold": 0.45,
            "walk_threshold_min": 0.10,
            "walk_threshold_max": 0.25,
            "run_threshold_min": 0.05,
            "run_threshold_max": 0.22,
        },
    )

    # --- 4) impact cap on trunk + head (a 轻跑, not a slam) ---
    impact_sensor = ContactSensorCfg(
        name="body_impact",
        primary=ContactMatch(
            mode="body", pattern=r"^(trunk_base|jaw_soft|yaw_roll_motion)$", entity="robot"),
        secondary=ContactMatch(mode="body", pattern="terrain"),
        fields=("force",), reduce="netforce", num_slots=1,
    )
    cfg.scene.sensors += (impact_sensor,)
    cfg.rewards["body_impact"] = RewardTermCfg(
        func=microduck_mdp.body_impact_cost,
        weight=-0.05,
        params={"sensor_name": impact_sensor.name, "threshold": 6.0},
    )

    # --- 5) cadence freedom, posture discipline kept ---
    cfg.rewards["action_rate_l2"].weight = -0.06
    return cfg


RUN_RL_CFG = replace(deepcopy(MicroduckHD1910RlCfg),
                     experiment_name="microduck_hd1910_run",
                     run_name="hd1910_m6_run_probe")

