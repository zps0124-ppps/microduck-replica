"""THROWAWAY stage-0 feasibility spike (no training, Mac CPU).

Question: can the HD-1910 duck statically balance INVERTED on its head-top with
feet off the ground? Loads the HD1910 mass-scaled full-collision MJCF, poses it
inverted (head-top down), holds the joints with the XML position actuators, and
simulates 3 s from several noisy inits. Reports topple behaviour, CoM offset from
the head-top contact, required torque vs limit, and the inverted-pendulum topple
timescale vs actuator delay. This is a mechanical feasibility probe, NOT a policy.
"""
import math
from pathlib import Path
import numpy as np
import mujoco

XML = (Path(__file__).resolve().parent.parent /
       'microduck-replica/software/training/src/mjlab_microduck/robot/microduck_hd1910/robot_allcollisions.xml')

HOME = {
    'left_hip_yaw': 0.0, 'left_hip_roll': -0.0873, 'left_hip_pitch': -0.4579,
    'left_knee': -0.0049, 'left_ankle': 0.4530,
    'neck_pitch': 0.3491, 'head_pitch': 0.3491, 'head_yaw': 0.0, 'head_roll': 0.0,
    'right_hip_yaw': 0.0, 'right_hip_roll': 0.0873, 'right_hip_pitch': 0.4579,
    'right_knee': 0.0049, 'right_ankle': -0.4530,
}
INVERT_QUAT = np.array([0.0, 0.0, 1.0, 0.0])  # 180 deg about body y (pitch forward)
G = 9.81
DELAY_MS = (60, 120)  # BAM delay 3-6 ticks @ 50 Hz
FORCE_LIMIT = 0.96    # XML chosen_actuator forcerange (N·m)


def name2id(model, objtype, name):
    i = mujoco.mj_name2id(model, objtype, name)
    return i if i >= 0 else None


def main():
    # The raw robot XML has no floor; inject a ground plane so contact/topple is real.
    floor = ('<geom name="floor" type="plane" size="5 5 0.1" pos="0 0 0" '
             'contype="1" conaffinity="1" friction="1.0 0.005 0.0001"/>')
    tmp = XML.parent / '_handstand_probe_floor.xml'
    tmp.write_text(XML.read_text().replace('<worldbody>', '<worldbody>\n    ' + floor, 1))
    try:
        model = mujoco.MjModel.from_xml_path(str(tmp))
    finally:
        tmp.unlink(missing_ok=True)
    data = mujoco.MjData(model)
    print(f'model: {XML.name}  nq={model.nq} nu={model.nu} timestep={model.opt.timestep}')

    jadr = {n: model.jnt_qposadr[name2id(model, mujoco.mjtObj.mjOBJ_JOINT, n)] for n in HOME}
    # collision geoms (contype>0)
    col_geoms = [g for g in range(model.ngeom)
                 if model.geom_contype[g] > 0 and model.geom_type[g] != mujoco.mjtGeom.mjGEOM_PLANE]
    # head-top: collision geom in jaw_soft whose mesh is top_head_shell
    jaw_body = name2id(model, mujoco.mjtObj.mjOBJ_BODY, 'jaw_soft')
    top_mesh = name2id(model, mujoco.mjtObj.mjOBJ_MESH, 'top_head_shell')
    head_geoms = [g for g in col_geoms if model.geom_bodyid[g] == jaw_body]
    head_top = [g for g in head_geoms if model.geom_dataid[g] == top_mesh]
    head_top = head_top[0] if head_top else (head_geoms[0] if head_geoms else None)
    feet = [name2id(model, mujoco.mjtObj.mjOBJ_GEOM, n) for n in ('left_foot_collision', 'right_foot_collision')]
    feet = [f for f in feet if f is not None]
    print(f'head_top geom={head_top} jaw collision geoms={head_geoms} feet geoms={feet}')

    trunk = name2id(model, mujoco.mjtObj.mjOBJ_BODY, 'trunk_base')
    dt = model.opt.timestep
    steps = round(3.0 / dt)
    rng = np.random.default_rng(0)

    # Pose variants: a real headstand tucks the legs (lowers CoM) and may straighten
    # the neck to stack the head-top under the body. Test whether ANY pose holds.
    tucked = {**HOME, 'left_knee': -1.2, 'right_knee': 1.2,
              'left_hip_pitch': -1.0, 'right_hip_pitch': 1.0,
              'left_ankle': 0.3, 'right_ankle': -0.3}
    straight_neck = {**HOME, 'neck_pitch': 0.0, 'head_pitch': 0.0}
    tuck_neck = {**tucked, 'neck_pitch': 0.0, 'head_pitch': 0.0}
    POSES = [('home_flip', HOME), ('tucked', tucked),
             ('straight_neck', straight_neck), ('tuck_neck', tuck_neck)]

    results = []
    for pose_name, POSE in POSES:
      for trial in range(3):
        jitter = 0.0 if trial == 0 else 0.02
        data.qpos[:] = 0
        data.qpos[0:3] = [0, 0, 0.30]
        data.qpos[3:7] = INVERT_QUAT
        for n, v in POSE.items():
            data.qpos[jadr[n]] = v + (rng.normal(0, jitter) if jitter else 0.0)
        data.qvel[:] = 0
        mujoco.mj_forward(model, data)
        # lower so the lowest collision geom origin ~ just above ground
        minz = min(data.geom_xpos[g][2] for g in col_geoms)
        data.qpos[2] -= minz - 0.003
        mujoco.mj_forward(model, data)
        # hold joints at HOME via position actuators (ctrl = target joint pos)
        for a in range(model.nu):
            j = model.actuator_trnid[a, 0]
            n = mujoco.mj_id2name(model, mujoco.mjtObj.mjOBJ_JOINT, j)
            if n in POSE:
                data.ctrl[a] = POSE[n]

        com0 = data.subtree_com[0].copy()
        ht0 = data.geom_xpos[head_top].copy() if head_top is not None else com0
        com_height = float(com0[2] - ht0[2])
        com_offset = float(np.linalg.norm(com0[:2] - ht0[:2]))
        topple_time = None
        max_tilt = 0.0
        max_force = 0.0
        head_force_sum = 0.0
        feet_min_z = float('inf')
        for i in range(steps):
            mujoco.mj_step(model, data)
            # trunk z-axis in world; inverted target = (0,0,-1)
            zaxis = data.xmat[trunk].reshape(3, 3)[:, 2]
            tilt = math.degrees(math.acos(np.clip(-zaxis[2], -1, 1)))
            max_tilt = max(max_tilt, tilt)
            if topple_time is None and tilt > 45:
                topple_time = i * dt
            max_force = max(max_force, float(np.abs(data.actuator_force).max()))
            for c in range(data.ncon):
                con = data.contact[c]
                if head_top is not None and (con.geom1 == head_top or con.geom2 == head_top):
                    head_force_sum += abs(con.force[0]) if hasattr(con, 'force') else 0
            for f in feet:
                feet_min_z = min(feet_min_z, float(data.geom_xpos[f][2]))
        held = topple_time is None and max_tilt < 45
        tau = math.sqrt(max(com_height, 1e-4) / G)
        rec = dict(pose=pose_name, trial=trial, jitter=jitter, held_inverted_3s=held,
                   topple_time_s=round(topple_time, 3) if topple_time else None,
                   max_tilt_deg=round(max_tilt, 1), com_height_m=round(com_height, 4),
                   com_offset_from_head_m=round(com_offset, 4),
                   max_actuator_force_Nm=round(max_force, 3), force_limit_Nm=FORCE_LIMIT,
                   feet_min_z_m=round(feet_min_z, 4),
                   topple_timescale_s=round(tau, 3))
        results.append(rec)
        print(f"POSE {pose_name} TRIAL {trial} jitter={jitter} held={held} topple@{rec['topple_time_s']}s "
              f"max_tilt={rec['max_tilt_deg']}deg CoM_h={rec['com_height_m']}m "
              f"CoM_offset={rec['com_offset_from_head_m']}m maxF={rec['max_actuator_force_Nm']}Nm "
              f"feet_minz={rec['feet_min_z_m']}m tau={rec['topple_timescale_s']}s", flush=True)

    print('\n=== FEASIBILITY SUMMARY (per pose, trial0 no jitter) ===')
    for pose_name, _ in POSES:
        r0 = next(r for r in results if r['pose'] == pose_name and r['trial'] == 0)
        best_hold = max((r['topple_time_s'] or 3.0) for r in results if r['pose'] == pose_name)
        print(f"{pose_name}: held={r0['held_inverted_3s']} topple@{r0['topple_time_s']}s "
              f"CoM_h={r0['com_height_m']}m CoM_offset={r0['com_offset_from_head_m']}m "
              f"maxF={r0['max_actuator_force_Nm']}Nm best_topple={best_hold}s")
    print(f'actuator delay {DELAY_MS} ms; topple timescale ~{results[0]["topple_timescale_s"]} s')
    any_held = any(r['held_inverted_3s'] for r in results)
    min_offset = min(r['com_offset_from_head_m'] for r in results)
    print(f'any pose/trial held inverted 3s: {any_held}; min CoM offset across poses: {min_offset} m')
    print('VERDICT:', 'static hold looks possible -> proceed to env+RL spike'
          if any_held else 'static inverted hold NOT stable in any probed pose -> balance-limited, likely infeasible; consider brief dynamic pause or abandon')


if __name__ == '__main__':
    main()