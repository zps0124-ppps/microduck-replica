"""Add a 前滚翻 (forward-roll) button to the patched duckweb DirectControls.

Applies to a duckweb.py that ALREADY has DirectControls (patch_action_buttons.py)
and optionally the model-trial patch. Reuses the existing /api/direct-control
interface and robotd JSON-RPC; adds action "roulade" -> robot.do {"skill":"roulade"}.
Displays robotd's accepted/reason. Keeps 全部卸力 and all other actions untouched.
Does NOT modify models, zero calibration, or other动作.

Usage: python patch_roulade_button.py INPUT.py OUTPUT.py
Output is an installation candidate; deployment is separate.
"""
from pathlib import Path
import argparse


def once(source, old, new):
    if source.count(old) != 1:
        raise ValueError("anchor missing or ambiguous: " + old[:70])
    return source.replace(old, new, 1)


def patch(source):
    if "class DirectControls:" not in source:
        raise ValueError("DirectControls not installed; run patch_action_buttons.py first")
    if '"roulade"' in source or "direct-roulade" in source:
        raise ValueError("roulade button already installed")

    # 1) allow the roulade action
    source = once(
        source,
        'action not in {"stand", "stop", "relax", *self.VELOCITIES}',
        'action not in {"stand", "stop", "relax", "roulade", *self.VELOCITIES}',
    )

    # 2) handle roulade via robot.do, before the velocity branch (robotd gates driving/policy)
    source = once(
        source,
        "                if action in self.VELOCITIES:",
        '                if action == "roulade":\n'
        '                    result = rpc(path, "robot.do", {"skill": "roulade"}, timeout=0.5)\n'
        '                    if not isinstance(result, dict) or result.get("accepted") is not True:\n'
        '                        reason = result.get("reason") if isinstance(result, dict) else None\n'
        '                        return {"ok": False, "reason": reason or "滚翻未获确认，请检查机器人状态"}, 503\n'
        '                    return {"ok": True, "message": "滚翻指令已接受，请观察是否完整滚翻回站"}, 200\n'
        "                if action in self.VELOCITIES:",
    )

    # 3) HTML: add 前滚翻 as its own full-width row after the stand/stop/relax row.
    #    Separate row so the shared .direct-row grid (also used by model-trial) is untouched.
    source = once(
        source,
        '<button id="direct-relax">全部卸力</button></div>',
        '<button id="direct-relax">全部卸力</button></div>\n'
        '    <div class="direct-row skill-row"><button id="direct-roulade">前滚翻</button></div>',
    )

    # 4) STYLE: full-width skill row (append after the relax rule; do not alter .direct-row)
    source = once(
        source,
        "#direct-relax {color:#a62323;border-color:#e4b8b8}",
        "#direct-relax {color:#a62323;border-color:#e4b8b8}\n"
        ".skill-row {grid-template-columns:repeat(1,minmax(0,1fr));margin-top:8px}",
    )

    # 5) JS: roulade onclick (mirror relax: cancel drive, request, show message/reason)
    source = once(
        source,
        'document.getElementById("direct-relax").onclick = async () => {\n'
        '  cancelDrive();driveReady(false);const r = await directRequest("relax");directMessage(r.message || r.reason);\n'
        "};",
        'document.getElementById("direct-relax").onclick = async () => {\n'
        '  cancelDrive();driveReady(false);const r = await directRequest("relax");directMessage(r.message || r.reason);\n'
        "};\n"
        'document.getElementById("direct-roulade").onclick = async () => {\n'
        '  cancelDrive();driveReady(false);const r = await directRequest("roulade");directMessage(r.message || r.reason);\n'
        "};",
    )

    compile(source, "duckweb.py", "exec")
    return source


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("input", type=Path)
    ap.add_argument("output", type=Path)
    a = ap.parse_args()
    if a.input.resolve() == a.output.resolve():
        ap.error("Write a separate candidate file")
    a.output.write_text(patch(a.input.read_text(encoding="utf-8")), encoding="utf-8")
    print("roulade button candidate written:", a.output)