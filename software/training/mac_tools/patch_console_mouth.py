"""Fix: mouth never moves on real robot (mouth_torque=false + no pick-mouth logic).

Two-part fix:
1. Board config: mouth_torque=true (deploy separately via ssh)
2. Console: pick action opens mouth (robot.mouth {open:0.8});
   relax/stop close it (robot.mouth {open:0}).

This patch modifies robot_control.py only. console.html/js unchanged.
Base: current board robot_control.py (with run + roulade patches).

Usage: python patch_console_mouth.py SRC_DIR OUT_DIR
"""
from pathlib import Path
import argparse


def once(source, old, new):
    if source.count(old) != 1:
        raise ValueError("anchor missing or ambiguous: " + old[:70])
    return source.replace(old, new, 1)


def patch_robot_control(src):
    if "_mouth_open" in src:
        raise ValueError("mouth patch already applied")

    # Add a mouth helper after the _send method
    src = once(
        src,
        "    def act(self, action, data):",
        "    def _mouth(self, open_val):\n"
        "        try:\n"
        '            self.call("robot.mouth", {"open": open_val})\n'
        "        except Exception:\n"
        "            pass  # mouth is best-effort; don't fail the action\n"
        "\n"
        "    def act(self, action, data):",
    )

    # relax: close mouth before returning (12-space indent inside with self.lock)
    src = once(
        src,
        '            if action == "relax":\n'
        "                self.driver = None\n"
        '                return self._send("robot.relax", {})',
        '            if action == "relax":\n'
        "                self.driver = None\n"
        "                self._mouth(0.0)\n"
        '                return self._send("robot.relax", {})',
    )

    # pick: open mouth after sending the pick command (16-space indent)
    src = once(
        src,
        "                result = self._send(*COMMANDS[action])\n",
        "                result = self._send(*COMMANDS[action])\n"
        '                if action == "pick":\n'
        "                    self._mouth(0.8)\n",
    )

    # stop (via _motion): close mouth
    src = once(
        src,
        '        if action == "stop":\n'
        '            return self._send("robot.stop", {})',
        '        if action == "stop":\n'
        "            self._mouth(0.0)\n"
        '            return self._send("robot.stop", {})',
    )

    compile(src, "robot_control.py", "exec")
    return src


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("src_dir", type=Path)
    ap.add_argument("out_dir", type=Path)
    a = ap.parse_args()
    a.out_dir.mkdir(parents=True, exist_ok=True)
    rc = (a.src_dir / "robot_control.py").read_text(encoding="utf-8")
    (a.out_dir / "robot_control.py").write_text(patch_robot_control(rc), encoding="utf-8")
    print("mouth-patched robot_control.py written to", a.out_dir)


if __name__ == "__main__":
    main()