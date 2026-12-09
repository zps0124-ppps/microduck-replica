"""Butt-walk (seated scoot) MDP helpers, ported from Vottivott/microduck-playground
@ c3c1f386 (hardware/microdock-v2/training/mdp_butt_walk.py, Apache-licensed per their
LICENSE) to this vendored microduck_rl tree.

Scope of this port: the DOCKING strokes only — seated velocity tracking, the seated
height band, heading hold, posture guards. The playground's undock magnet/hood force
models (undock_reset/undock_forces/undock_progress/undock_critic_obs, UNDOCK_*) are
deliberately NOT ported: this capability demo has no dock physics; forward vx is
already in the command range for a future magnet port. See microduck_butt_walk_hd1910_env_cfg.py.

Imports match tasks/mdp.py's header (math/torch/ManagerBasedRlEnv/SceneEntityCfg/
Entity/_DEFAULT_ASSET_CFG/quat_apply/wrap_to_pi) and reuse mdp.head_pose_tracking.
"""

import math

import torch

from mjlab.envs import ManagerBasedRlEnv
from mjlab.managers.scene_entity_config import SceneEntityCfg
from mjlab.entity import Entity
from mjlab.utils.lab_api.math import quat_apply, wrap_to_pi

from mjlab_microduck.tasks.mdp import _DEFAULT_ASSET_CFG, head_pose_tracking

# ── Butt walk (seated locomotion on command) ─────────────────────────────────


def root_height_above(
    env: ManagerBasedRlEnv,
    max_height: float,
    asset_cfg: SceneEntityCfg = _DEFAULT_ASSET_CFG,
) -> torch.Tensor:
    """Terminate when the trunk rises above ``max_height`` (world z above the env origin).

    The "stood up" guard: walking on the feet is the easy way to move, so leaving the
    seated band ends the episode (losing every future per-step reward) instead of being
    priced with a small penalty.
    """
    asset: Entity = env.scene[asset_cfg.name]
    z = asset.data.root_link_pos_w[:, 2] - env.scene.terrain.env_origins[:, 2]
    return torch.nan_to_num(z, nan=0.0) > max_height


def height_above_l1_penalty(
    env: ManagerBasedRlEnv,
    max_height: float,
    asset_cfg: SceneEntityCfg = _DEFAULT_ASSET_CFG,
) -> torch.Tensor:
    """One-sided L1 on trunk z above ``max_height`` (≤ 0: use a POSITIVE weight)."""
    asset: Entity = env.scene[asset_cfg.name]
    z = torch.nan_to_num(asset.data.root_link_pos_w[:, 2] - env.scene.terrain.env_origins[:, 2], nan=0.0)
    return -torch.clamp(z - max_height, min=0.0)


def command_progress(
    env: ManagerBasedRlEnv,
    command_name: str = "twist",
    axis: str = "lin_x",
    min_cmd: float = 0.01,
    asset_cfg: SceneEntityCfg = _DEFAULT_ASSET_CFG,
) -> torch.Tensor:
    """Progress along one commanded rate, linear and capped: achieved / commanded,
    clipped to [-1, 1] (moving the wrong way costs), 0 while that command is below
    ``min_cmd``.

    The Gaussian tracking terms are flat at the small docking speeds (a seated duck
    that never moves already earns most of them), so a stroke that is only starting to
    work gets no gradient. This pays for any motion in the right direction, and nothing
    beyond the commanded rate (no jackpot). ``axis``: "lin_x" or "ang_z".
    """
    asset: Entity = env.scene[asset_cfg.name]
    cmd = env.command_manager.get_command(command_name)
    if axis == "lin_x":
        c, v = cmd[:, 0], asset.data.root_link_lin_vel_b[:, 0]
    else:
        c, v = cmd[:, 2], asset.data.root_link_ang_vel_b[:, 2]
    active = c.abs() > min_cmd
    r = torch.clamp(v / torch.where(active, c, torch.ones_like(c)), -1.0, 1.0)
    return torch.nan_to_num(torch.where(active, r, torch.zeros_like(r)), nan=0.0)


def yaw_rate_error_l1(
    env: ManagerBasedRlEnv,
    command_name: str = "twist",
    cap: float = 1.0,
    asset_cfg: SceneEntityCfg = _DEFAULT_ASSET_CFG,
) -> torch.Tensor:
    """-|yaw rate - commanded yaw rate| (rad/s, capped; ≤ 0: POSITIVE weight).

    The Gaussian yaw tracking is flat by ~0.5 rad/s of error — where slow straight
    scoots settle when they spin to compensate seat friction. A linear cost keeps the
    slope at any error.
    """
    asset: Entity = env.scene[asset_cfg.name]
    cmd = env.command_manager.get_command(command_name)
    err = (asset.data.root_link_ang_vel_b[:, 2] - cmd[:, 2]).abs().clamp(max=cap)
    return torch.nan_to_num(-err, nan=0.0)


def _head_pose_error(env: ManagerBasedRlEnv, command_name: str, asset_cfg: SceneEntityCfg) -> torch.Tensor:
    """(N, 4) neck/head joint error vs the commanded pose deltas (as head_pose_tracking measures it)."""
    head_pose_tracking(env, command_name=command_name, asset_cfg=asset_cfg)  # caches the joint ids
    asset: Entity = env.scene[asset_cfg.name]
    ids = env._head_pose_neck_ids
    measured = asset.data.joint_pos[:, ids] + asset.data.joint_pos[:, env._head_pose_bl_ids] * env._head_pose_bl_mask
    return measured - asset.data.default_joint_pos[:, ids] - env.command_manager.get_command(command_name)


def head_pose_l1(
    env: ManagerBasedRlEnv,
    command_name: str = "head_pose",
    asset_cfg: SceneEntityCfg = _DEFAULT_ASSET_CFG,
) -> torch.Tensor:
    """Mean |error| of the 4 neck/head joints vs the commanded pose (≤ 0: POSITIVE weight).

    The Gaussian head tracking is flat once the head is far off, and an unpriced policy
    bows the (heavy) head forward to shift weight onto the seat's front edge. A linear
    price keeps a constant pull back to the commanded pose.
    """
    return torch.nan_to_num(-_head_pose_error(env, command_name, asset_cfg).abs().mean(dim=-1), nan=0.0)


def head_off_command(
    env: ManagerBasedRlEnv,
    max_error: float,
    command_name: str = "head_pose",
    asset_cfg: SceneEntityCfg = _DEFAULT_ASSET_CFG,
) -> torch.Tensor:
    """Terminate when any neck/head joint is more than ``max_error`` rad off the commanded pose."""
    return torch.nan_to_num(_head_pose_error(env, command_name, asset_cfg).abs(), nan=0.0).max(dim=-1).values > max_error


def tilt_l1(
    env: ManagerBasedRlEnv,
    asset_cfg: SceneEntityCfg = _DEFAULT_ASSET_CFG,
) -> torch.Tensor:
    """Linear tilt cost: -|projected gravity xy| (≤ 0: POSITIVE weight).

    A Gaussian upright term has no gradient far from upright; this pulls equally at any
    tilt.
    """
    asset: Entity = env.scene[asset_cfg.name]
    return torch.nan_to_num(-torch.linalg.norm(asset.data.projected_gravity_b[:, :2], dim=-1), nan=0.0)


def pitch_target_l1(
    env: ManagerBasedRlEnv,
    target_deg: float = 3.0,
    asset_cfg: SceneEntityCfg = _DEFAULT_ASSET_CFG,
) -> torch.Tensor:
    """Linear cost on trunk pitch away from ``target_deg`` (forward lean positive) plus
    |roll| (≤ 0: POSITIVE weight). The scoot stroke leans a few degrees forward; keeping
    one consistent seated pitch matters because the dock meets the trunk in its own frame.
    """
    asset: Entity = env.scene[asset_cfg.name]
    g = asset.data.projected_gravity_b
    pitch = torch.atan2(-g[:, 0], -g[:, 2])
    roll = torch.atan2(g[:, 1], -g[:, 2])
    return torch.nan_to_num(-(torch.abs(pitch - math.radians(target_deg)) + torch.abs(roll)), nan=0.0)


def rest_pitch_l1(
    env: ManagerBasedRlEnv,
    target_deg: float = 3.0,
    command_name: str = "twist",
    command_threshold: float = 0.01,
    asset_cfg: SceneEntityCfg = _DEFAULT_ASSET_CFG,
) -> torch.Tensor:
    """At the zero command only: linear pitch cost toward ``target_deg`` (≤ 0: POSITIVE weight).

    The seated stroke rocks the trunk; any tilt cost while moving kills it. At rest the
    policy drifts past the scooting lean, so this pins the REST pitch to the stroke's lean
    and leaves the stroke free.
    """
    asset: Entity = env.scene[asset_cfg.name]
    cmd = env.command_manager.get_command(command_name)
    still = (torch.norm(cmd[:, :2], dim=1) + torch.abs(cmd[:, 2])) < command_threshold
    g = asset.data.projected_gravity_b
    pitch = torch.atan2(-g[:, 0], -g[:, 2])
    return torch.nan_to_num(-torch.abs(pitch - math.radians(target_deg)) * still.float(), nan=0.0)

