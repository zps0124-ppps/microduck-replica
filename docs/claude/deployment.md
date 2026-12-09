# Real-duck deployment, console, rollback

Read this when putting a policy on the robot, patching the web console, or rolling back.

## Slot-only deployment (never reflash to swap one policy)

- A new policy = a **new file** in `~/robot/policies/`; keep old models.
- Change **only its action slot** in `~/robot/duck.toml` `[policy]` (walk / stand / sitstand / ground_pick / kick_* / roulade). Leave other slots, gains, zero offsets/signs, IMU config untouched.
- Back up the config first (`duck.toml.before-<change>-<date>`); rollback = restore backup + `systemctl --user restart robotd-dev`.
- Per-robot calibration (joint_offsets, joint_signs, EEPROM zero) is unique to each duck — preserve it. The active config is `~/robot/active.toml → duck.toml`; `robotd-dev` reads it. `/etc/robot/robotd.toml` is a separate production instance.
- Runtime scaling/filtering is per-slot: e.g. roulade uses `roulade_action_scale`/`roulade_gain_ratio`/`roulade_duration`, and `kissqy_skill_passthrough` (= `bus.hd1910_kissqy_profile`) bypasses head/leg low-pass for skill nets. Match the policy's trained action_scale/filtering before deploying.

## Safe real-test protocol

Support/unload the duck, clear space, full battery. `systemctl --user start robotd-dev` → `rpc.py enable` → `rpc.py init` (stand) → verify upright (`rpc.py watch`: gravity≈[0,0,-1], fallen=False) → `rpc.py record N file` → trigger (`rpc.py do roulade`, or gamepad) → observe → `rpc.py relax`. Log attitude, target-vs-actual angle, temp, current. On fault, judge mechanical/calibration/control-tracking/policy before changing anything.

## Web console (live = duckconsole + robot_control)

The on-duck console served by `duckweb-dev` is `~/duckweb/duckconsole.py` + `robot_control.py` + `console.html/js/css` (NOT the older DirectControls `duckweb.py`). To add an action button, reuse the generic interface:
- `robot_control.py`: add to `REQUIRES` (action → required policy keys) and `COMMANDS` (action → `(method, params)`). `act()` handles it generically (checks model loaded → robot.stop → send → ok/CommandError reason).
- `console.html`: add `<button data-action="<name>" disabled>…</button>`.
- `console.js` and routing need **no change** — JS auto-wires `[data-action]`, enables via `status.actions`, has a safety confirm, shows ok/reason.
- Patch script: `software/training/mac_tools/patch_console_roulade.py` (example: 前滚翻 → `robot.do {"skill":"roulade"}`). Back up the two files, replace, `systemctl --user restart duckweb-dev`.
- Verify reach without motion: start robotd-dev (torque OFF), POST `/api/console/action` (needs `Origin: http://<Host>` + JSON) → robotd response proves the request arrived; no enable = no motion.

## Mouth control (learned the hard way, 2026-12-08)

- Mouth = servo index **9** in the 15-joint array (between head_roll and right_hip_yaw); the 14-D policy never touches it. Positions: `MOUTH_CLOSED=-5°`, `MOUTH_OPEN=+30°` (`duck-control/src/model.rs`).
- Config: `[bus] mouth_torque` gates powering; with `mouth_torque=false, mouth_wake=true` the servo is limp except during speech → mouth never moves for skills. Set **`mouth_torque=true`** on the bench duck.
- IPC `robot.mouth {"open":0..1}` sets an intent, but the control loop only writes the mouth target when **`driving`=enabled ∧ bringup=Ready ∧ controller ∧ !limp_fall** (`robotd/src/main.rs ~2939`). A fallen/held robot ignores mouth commands — check `safety.fallen` in `robot.state` first.
- Console wiring (in `robot_control.py`): pick opens mouth `0.8` + a **1.5 s daemon Timer** auto-closes; stand/relax/stop close it (pick exempted — blanket close ran after open and undid it).
- Also deployed: `/api/console/robotd` route + 启动/停止机器人 buttons (calls `systemctl --user start/stop robotd-dev`; pattern copied from the camera route).
- **Diagnose like this:** subscribe `robot.state` and print `targets/joints/currents_ma` index 9 before/after a `robot.mouth` call — a target that never changes = `driving=false`, not a dead IPC.

## Baseline & records

A sealed file-level board baseline (configs + policies + binaries + sha256 + manifest) is the rollback reference; keep it outside Git (large/private). Deployment logs with install/rollback steps live in `Microduck-Lab/deploy-logs/` and `software/training/mac_tools/records/`.