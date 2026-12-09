"""HD-1910 butt walk (seated scoot) — port of Vottivott/microduck-playground
@ c3c1f386 hardware/microdock-v2/training, retargeted to the Feetech HD-1910 duck.

Playground rationale (kept): the dock's seated stroke replaces the sitstand posture
flag with a real velocity command on the same twist slot, always seated resets, a
seated height band (Gaussian + one-sided L1 + "stood up" termination), stroke
progress (linear, capped — the Gaussians are flat at docking speeds), zero-command
stillness (docked rest), seat-floor friction DR with a slippery-first curriculum
(the stroke is discovered on ice, then hardened), and head-up guards (an unpriced
policy bows the 38%-mass head onto the floor to unload the seat).

HD-1910 deltas (this file):
  • robot: microduck_hd1910 mass-scaled full-collision MJCF + FeetechBamActuatorCfg
    M6 (same block as microduck_hd1910_env_cfg.py) instead of XL330 BAM.
  • commands: ang_vel_z ±0.05 instead of ±0.3 — docking never turns while seated (the
    6.6°-overshoot turn is done standing by the walk policy; the hood absorbs ±20 mm);
    a small non-zero range stays per the dead-weight rule, and yaw tracking at 0 is
    the straight-line hold. progress_ang follows the same threshold.
  • CURRICULUM_CAP defaults to 1500 (playground released iter-1400 *because* the
    inherited sitstand hardening at 1500 collapsed butt walk; capping the inherited
    stages fixes the cause, our own curricula keep theirs).
  • seat-height band is MEASURED on HD1910 physics (settle script
    macos-training/butt_walk_sit_settle.py), not carried from XL330's 65 mm
    (AGENTS: a 5 mm-wrong height target once made a goal impossible).
  • undock magnet/hood force models NOT ported (no dock physics in this demo;
    forward vx is in range for a future magnet port).

Deployed via the roll/pick slot pattern; runtime integration is a later decision.
"""

import math
import os
from copy import deepcopy
from dataclasses import replace
from pathlib import Path

import mujoco
from mjlab.envs.mdp import dr
from mjlab.managers import CurriculumTermCfg, EventTermCfg, RewardTermCfg, TerminationTermCfg
from mjlab.managers.scene_entity_config import SceneEntityCfg
from mjlab.tasks.velocity import mdp
from mjlab.tasks.velocity.mdp import UniformVelocityCommandCfg
from mjlab.utils.spec_config import CollisionCfg

from mjlab_microduck.actuator.feetech_bam import FeetechBamActuatorCfg
from mjlab_microduck.robot.microduck_constants import MICRODUCK_STANDUP_ROBOT_CFG
from mjlab_microduck.tasks import mdp as microduck_mdp
from mjlab_microduck.tasks import mdp_butt_walk as bw
from mjlab_microduck.tasks.microduck_sitstand_env_cfg import (
    SITTING_TARGET_OVERRIDES,
    _LEG_JOINTS,
    MicroduckSitStandRlCfg,
    make_microduck_sitstand_env_cfg,
)

_ROBOT_DIR = Path(__file__).resolve().parents[1] / "robot"
HD1910_ALLCOLLISIONS_XML = _ROBOT_DIR / "microduck_hd1910" / "robot_allcollisions.xml"
HD1910_M6_JSON = _ROBOT_DIR / "hd1910" / "1910_m6.json"

EPISODE_LENGTH_S = 12.0

# ── Command ranges (trunk frame) ──────────────────────────────────────────────
# Biased backward: backing into the dock is the job. vy tiny keeps its input alive.
LIN_VEL_X_RANGE = (-0.10, 0.06)
LIN_VEL_Y_RANGE = (-0.01, 0.01)
ANG_VEL_Z_RANGE = (-0.05, 0.05)          # HD-1910 delta: seated turns are not part of docking
ZERO_COMMAND_FRAC = 0.2                  # exact all-zero = sit still (docked rest, deployment idle)
COMMAND_RESAMPLE_S = (2.5, 6.0)

# ── Seated band (trunk z above terrain origin, m) — MEASURED for HD-1910/M6 ──
# butt_walk_sit_settle.py (2026-12-09, 8 envs, hold 3 s from noisy seated spawns):
# rest z = 0.0614 mean, 0.0594-0.0655 spread, drift ≤ 12 mm, tilt 1.4-10.5° (spawn
# noise, no collapse) — a genuine stable equilibrium ~4 mm BELOW the XL330 recipe's
# 65 mm. Band: Gaussian at the measured mean, soft cap +16 mm over observed max,
# terminate +27 mm (standing is 0.115, so "stood up" trips well before that).
SEATED_Z = 0.061
SEATED_Z_SOFT = 0.077
SEATED_Z_MAX = 0.093                     # "stood up": standing is 0.115
SEATED_STD = 0.02
RESET_SIT_Z_RANGE = (0.055, 0.070)       # spawn box around the measured rest

# Seated upright: the dock meets the trunk in the trunk frame; consistent near-zero
# seated pitch keeps the port square to the adapter (official sit leans ~7° back).
ENABLE_SEATED_UPRIGHT = os.environ.get("MICRODUCK_BW_UPRIGHT", "1") != "0"
SEATED_UPRIGHT_STD = float(os.environ.get("MICRODUCK_BW_UPRIGHT_STD", "0.07"))
SEATED_UPRIGHT_WEIGHT = float(os.environ.get("MICRODUCK_BW_UPRIGHT_WEIGHT", "1.5"))
TILT_L1_WEIGHT = float(os.environ.get("MICRODUCK_BW_TILT_L1", "0"))
# Heading hold while scooting. ROUND-1 FIX: default ON at 1.0 (was 0 = off like the
# playground's dock release, whose ±0.3 yaw commands kept progress_ang honest; with
# our ±0.05 range the Gaussian track term alone went flat near the spin the seat
# friction induces). The linear L1 keeps slope at any yaw error.
YAW_L1_WEIGHT = float(os.environ.get("MICRODUCK_BW_YAW_L1", "1.0"))
PITCH_TARGET_DEG = float(os.environ.get("MICRODUCK_BW_PITCH_TARGET", "3.0"))
PITCH_L1_WEIGHT = float(os.environ.get("MICRODUCK_BW_PITCH_L1", "0"))
REST_PITCH_WEIGHT = float(os.environ.get("MICRODUCK_BW_REST_PITCH", "0"))

# ── Seat friction: plastic shell on PLA/wood ≈ 0.3-0.5; model defaults are 1.0 ──
_FEET = r"^(left|right)_foot_collision$"
SEAT_FRICTION_RANGE = tuple(float(v) for v in
                            os.environ.get("MICRODUCK_BW_SEAT_MU", "0.3,1.0").split(","))
SEATED_COLLISION = CollisionCfg(
    geom_names_expr=(".*_collision",),
    condim={_FEET: 3, ".*_collision": 3},
    priority={_FEET: 1, ".*_collision": 1},
    friction={_FEET: (1.0,), ".*_collision": (sum(SEAT_FRICTION_RANGE) / 2,)},
)


def _hd1910_seated_spec():
    """The HD-1910 mass-scaled full-collision model with unnamed terrain-colliding
    geoms named ``<body>_<k>_collision`` so CollisionCfg/friction DR can address them
    (the export leaves everything but the soles unnamed)."""
    spec = mujoco.MjSpec.from_file(str(HD1910_ALLCOLLISIONS_XML))
    counts: dict[str, int] = {}
    for geom in spec.geoms:
        if geom.name or geom.contype != 1:
            continue
        body = geom.parent.name
        k = counts.get(body, 0)
        counts[body] = k + 1
        geom.name = f"{body}_{k}_collision"
    return spec


# Slippery-first discovery: a seated stroke on the default grippy seat never moves.
ENABLE_SEAT_FRICTION_CURRICULUM = os.environ.get("MICRODUCK_BW_MU_CURRICULUM", "1") != "0"
SEAT_FRICTION_STAGES = ((0, (0.05, 0.25)), (400, (0.15, 0.45)), (900, (0.25, 0.7)), (1500, SEAT_FRICTION_RANGE))
ENABLE_PROGRESS = os.environ.get("MICRODUCK_BW_PROGRESS", "1") != "0"

# Head up (see module docstring); linear price + hard limit.
HEAD_L1_WEIGHT = float(os.environ.get("MICRODUCK_BW_HEAD_L1", "5.0"))
HEAD_MAX_ERROR = float(os.environ.get("MICRODUCK_BW_HEAD_TERM", "0.8"))     # rad; 0 = no termination

# Hips off their stops (parked limits = servo heat at rest); off by default.
HIP_LIMIT_WEIGHT = float(os.environ.get("MICRODUCK_BW_HIP_LIMIT", "0"))
HIP_LIMIT_MARGIN = float(os.environ.get("MICRODUCK_BW_HIP_LIMIT_MARGIN", "0.15"))
LEG_TORQUE_STAGES = [tuple(float(v) for v in s.split(":")) for s in
                     os.environ.get("MICRODUCK_BW_TORQUE", "").split(",") if s]
_HIPS = r"^(left|right)_hip_(roll|yaw)$"
_LEG_ACTUATORS = r"^(left|right)_(hip_yaw|hip_roll|hip_pitch|knee|ankle)$"

# Cap the INHERITED sitstand hardening (head-pose range, pushes, action rate, rise
# speed all step up at iter 1500 and collapsed butt walk there). Default 1500;
# "" / 0 keeps every inherited stage (playground default) for A/B.
CURRICULUM_CAP = int(os.environ.get("MICRODUCK_BW_CURRICULUM_CAP", "1500"))
_OWN_CURRICULA = ("seat_friction_range",)

TRACK_LIN_STD = 0.025                    # ROUND-2: tightened from 0.04. At cmd=-0.04, v=0
                                         # earns exp(-(0.04/0.025)^2)=8% instead of 37%.
                                         # Kills the "sit still and collect base reward" basin.
TRACK_ANG_STD = 0.25
PROGRESS_LIN_WEIGHT = 3.0                # ROUND-2: was 2.0. Stronger discovery gradient for
                                         # the backward stroke (the main failure of round 1).
SEATED_LEG_POSE_WEIGHT = 0.3             # ROUND-2: was 0.5. Looser leg constraint gives the
                                         # push-retract stroke more freedom to emerge.


def make_microduck_butt_walk_hd1910_env_cfg(play: bool = False, rough: bool = False):
    if rough:
        raise ValueError("Butt walk is flat-terrain only (docking happens on floors)")
    cfg = make_microduck_sitstand_env_cfg(play=play, rough=False)
    cfg.episode_length_s = EPISODE_LENGTH_S
    cfg.is_finite_horizon = True

    # ── Robot: HD-1910 mass-scaled full collisions + Feetech M6 BAM ──────────
    robot = deepcopy(MICRODUCK_STANDUP_ROBOT_CFG)
    robot.articulation.actuators = (
        FeetechBamActuatorCfg(
            json_path=str(HD1910_M6_JSON),
            target_names_expr=(r"^(?!passive_).*",),
            kp_fw=5.0,
            vin_range=(7.4, 8.0),
            vin_drop_gain_range=(0.0, 0.2),
            vin_min=7.0,
            delay_min_lag=3,
            delay_max_lag=6,
        ),
    )
    cfg.scene.entities["robot"] = replace(
        robot, spec_fn=_hd1910_seated_spec, collisions=(SEATED_COLLISION,))

    # Seated contact robustness (same solver hardening as the playground).
    cfg.sim.mujoco.iterations = 30
    cfg.sim.mujoco.ls_iterations = 50

    # ── Seat friction DR + slippery-first curriculum ─────────────────────────
    cfg.events["seat_friction"] = EventTermCfg(
        mode="reset", func=dr.geom_friction,
        params={"asset_cfg": SceneEntityCfg(
                    "robot", geom_names=(r"^(?!(left|right)_foot_collision$).*_collision$",)),
                "operation": "abs",
                "ranges": SEAT_FRICTION_STAGES[0][1] if ENABLE_SEAT_FRICTION_CURRICULUM else SEAT_FRICTION_RANGE,
                "shared_random": True},
    )
    if ENABLE_SEAT_FRICTION_CURRICULUM:
        cfg.curriculum["seat_friction_range"] = CurriculumTermCfg(
            func=microduck_mdp.event_param_curriculum,
            params={"event_name": "seat_friction",
                    "param_stages": [{"step": it * 24, "params": {"ranges": rng}}
                                     for it, rng in SEAT_FRICTION_STAGES]},
        )

    # ── Command: the usual velocity twist on the posture-flag slot ────────────
    sit_cmd = cfg.commands["twist"]
    cfg.commands["twist"] = UniformVelocityCommandCfg(
        entity_name=getattr(sit_cmd, "entity_name", "robot"),
        resampling_time_range=COMMAND_RESAMPLE_S,
        rel_standing_envs=ZERO_COMMAND_FRAC,
        rel_heading_envs=0.0,
        rel_forward_envs=0.0,
        heading_command=False,
        debug_vis=play,
        ranges=UniformVelocityCommandCfg.Ranges(
            lin_vel_x=LIN_VEL_X_RANGE, lin_vel_y=LIN_VEL_Y_RANGE,
            ang_vel_z=ANG_VEL_Z_RANGE, heading=None),
    )

    # ── Drop the posture stack and everything reading the sit/stand flag ──────
    for name in ("posture_pose_legs", "posture_composite", "posture_height",
                 "posture_height_sharp", "posture_stillness", "rise_bootstrap",
                 "upright_while_tall"):
        cfg.rewards.pop(name, None)
    cfg.curriculum.pop("command_vel", None)

    # ── Task: track the twist while seated ────────────────────────────────────
    cfg.rewards["track_linear_velocity"] = RewardTermCfg(
        func=mdp.track_linear_velocity, weight=3.0,
        params={"command_name": "twist", "std": TRACK_LIN_STD})
    cfg.rewards["track_angular_velocity"] = RewardTermCfg(
        func=mdp.track_angular_velocity, weight=1.5,
        params={"command_name": "twist", "std": TRACK_ANG_STD})
    if ENABLE_PROGRESS:
        cfg.rewards["progress_lin"] = RewardTermCfg(
            func=bw.command_progress, weight=PROGRESS_LIN_WEIGHT,
            params={"command_name": "twist", "axis": "lin_x", "min_cmd": 0.01})
        # ROUND-1 LESSON (2026-12-09): progress_ang on the tiny ±0.05 wz range is a
        # reward hole — actual/command clips to +1 for a full spin at a near-zero
        # yaw command, so the duck spun its seat (error_vel_yaw 1.35 rad/s at iter
        # 1999). Dropped. Heading is held instead by track_angular_velocity plus the
        # linear yaw L1 below (playground's own cure for "slow scoots settle into a
        # spin when the Gaussian goes flat").
    if YAW_L1_WEIGHT > 0:
        cfg.rewards["yaw_rate_l1"] = RewardTermCfg(
            func=bw.yaw_rate_error_l1, weight=YAW_L1_WEIGHT,
            params={"command_name": "twist"})
    cfg.rewards["still_at_zero"] = RewardTermCfg(
        func=microduck_mdp.stillness_at_zero_command, weight=1.0,
        params={"command_name": "twist", "command_threshold": 0.01, "vel_std": 0.03})

    # Seated band: Gaussian at the riding height; one-sided L1 above the soft cap
    # (self-negating → POSITIVE weight); termination when it stands.
    cfg.rewards["seated_height"] = RewardTermCfg(
        func=microduck_mdp.height_target_gaussian, weight=1.0,
        params={"target_height": SEATED_Z, "std": SEATED_STD})
    cfg.rewards["seated_height_cap"] = RewardTermCfg(
        func=bw.height_above_l1_penalty, weight=20.0,
        params={"max_height": SEATED_Z_SOFT})
    # Loose seated leg pose: legs stay folded forward without blocking the stroke.
    cfg.rewards["seated_leg_pose"] = RewardTermCfg(
        func=microduck_mdp.pose_target_match, weight=SEATED_LEG_POSE_WEIGHT,
        params={"std": 0.6, "joint_indices": _LEG_JOINTS,
                "target_overrides": SITTING_TARGET_OVERRIDES})
    if ENABLE_SEATED_UPRIGHT:
        cfg.rewards["seated_upright"] = RewardTermCfg(
            func=mdp.upright, weight=SEATED_UPRIGHT_WEIGHT,
            params={"std": SEATED_UPRIGHT_STD,
                    "asset_cfg": SceneEntityCfg("robot", body_names=("trunk_base",))})
    if TILT_L1_WEIGHT > 0:
        cfg.rewards["tilt_l1"] = RewardTermCfg(func=bw.tilt_l1, weight=TILT_L1_WEIGHT)
    if PITCH_L1_WEIGHT > 0:
        cfg.rewards["pitch_target_l1"] = RewardTermCfg(
            func=bw.pitch_target_l1, weight=PITCH_L1_WEIGHT,
            params={"target_deg": PITCH_TARGET_DEG})
    if REST_PITCH_WEIGHT > 0:
        cfg.rewards["rest_pitch_l1"] = RewardTermCfg(
            func=bw.rest_pitch_l1, weight=REST_PITCH_WEIGHT,
            params={"target_deg": PITCH_TARGET_DEG, "command_name": "twist"})

    # Head: commandable but never bowed — Gaussian + linear price + hard limit.
    cfg.rewards["head_pose_tracking"].weight = 1.5
    cfg.rewards["head_pose_tracking"].params.update({"fine_std": 0.15, "fine_weight": 0.5})
    if HEAD_L1_WEIGHT > 0:
        cfg.rewards["head_pose_l1"] = RewardTermCfg(
            func=bw.head_pose_l1, weight=HEAD_L1_WEIGHT, params={"command_name": "head_pose"})

    # Hips off their stops (cost >= 0 → NEGATIVE weight); off by default.
    if HIP_LIMIT_WEIGHT > 0:
        cfg.rewards["hip_limit_proximity"] = RewardTermCfg(
            func=microduck_mdp.joint_pos_limit_proximity, weight=-HIP_LIMIT_WEIGHT,
            params={"asset_cfg": SceneEntityCfg("robot", joint_names=(_HIPS,)),
                    "margin": HIP_LIMIT_MARGIN})
    if LEG_TORQUE_STAGES:
        first_it, first_w = LEG_TORQUE_STAGES[0]
        cfg.rewards["leg_torques"] = RewardTermCfg(
            func=mdp.joint_torques_l2, weight=-first_w if first_it == 0 else 0.0,
            params={"asset_cfg": SceneEntityCfg("robot", actuator_names=(_LEG_ACTUATORS,))})
        cfg.curriculum["leg_torques_weight"] = CurriculumTermCfg(
            func=microduck_mdp.reward_weight,
            params={"reward_name": "leg_torques",
                    "weight_stages": [{"step": int(it) * 24, "weight": -w}
                                      for it, w in LEG_TORQUE_STAGES]})

    # ── Terminations ──────────────────────────────────────────────────────────
    cfg.terminations["stood_up"] = TerminationTermCfg(
        func=bw.root_height_above, params={"max_height": SEATED_Z_MAX})
    cfg.terminations["fell_over"] = TerminationTermCfg(
        func=mdp.bad_orientation, params={"limit_angle": math.radians(60.0)})
    if HEAD_MAX_ERROR > 0:
        cfg.terminations["head_off_command"] = TerminationTermCfg(
            func=bw.head_off_command, params={"max_error": HEAD_MAX_ERROR,
                                              "command_name": "head_pose"})

    # ── Resets: always seated ─────────────────────────────────────────────────
    gs = cfg.events["set_ground_state"].params
    gs["sitting_prob"] = 1.0
    gs["standing_prob"] = 0.0
    gs["face_down_prob"] = 0.0
    gs["face_up_prob"] = 0.0
    gs["sitting_z_min"], gs["sitting_z_max"] = RESET_SIT_Z_RANGE
    if "pose_range" in cfg.events["reset_base"].params:
        cfg.events["reset_base"].params["pose_range"]["z"] = RESET_SIT_Z_RANGE

    # ── Cap inherited sitstand hardening (see module docstring) ───────────────
    if CURRICULUM_CAP > 0:
        for name, term in cfg.curriculum.items():
            if name in _OWN_CURRICULA:
                continue
            for key, stages in list(term.params.items()):
                if key.endswith("_stages") and isinstance(stages, list):
                    term.params[key] = [st for st in stages if st["step"] < CURRICULUM_CAP * 24]
    return cfg


MicroduckButtWalkHd1910RlCfg = replace(
    deepcopy(MicroduckSitStandRlCfg),
    experiment_name="microduck_hd1910_buttwalk",
    run_name="hd1910_m6_buttwalk",
    save_interval=100,
    max_iterations=3000,
)
