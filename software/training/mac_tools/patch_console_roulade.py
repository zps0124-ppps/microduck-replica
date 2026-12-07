"""Add a 前滚翻 button to the live DuckBuddy console (duckconsole + robot_control).

Reuses the existing interface: robot_control.REQUIRES/COMMANDS + console.html
data-action button. console.js is generic (auto-wires [data-action], enables via
status.actions, shows ok/reason, has safety confirm) so it needs NO change.
Does not touch models, zero calibration, other actions, or 全部卸力.

Usage: python patch_console_roulade.py SRC_DIR OUT_DIR
SRC_DIR must contain robot_control.py and console.html (fetched from the board).
OUT_DIR gets the patched candidates. Deployment is a separate operation.
"""
from pathlib import Path
import argparse
import shutil


def once(source, old, new):
    if source.count(old) != 1:
        raise ValueError("anchor missing or ambiguous: " + old[:70])
    return source.replace(old, new, 1)


def patch_robot_control(src):
    if '"roulade": ("roulade",)' in src:
        raise ValueError("roulade already in REQUIRES")
    src = once(src, '    "walk": ("walk",),\n}',
               '    "walk": ("walk",),\n    "roulade": ("roulade",),\n}')
    src = once(src, '    "walk": ("robot.enable", {"on": True}),\n}',
               '    "walk": ("robot.enable", {"on": True}),\n'
               '    "roulade": ("robot.do", {"skill": "roulade"}),\n}')
    compile(src, "robot_control.py", "exec")
    return src


def patch_html(src):
    if 'data-action="roulade"' in src:
        raise ValueError("roulade button already present")
    src = once(src, '<button class="accent" data-action="walk" disabled>启用行走</button>',
               '<button class="accent" data-action="walk" disabled>启用行走</button>\n'
               '          <button data-action="roulade" disabled>前滚翻</button>')
    return src


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("src_dir", type=Path)
    ap.add_argument("out_dir", type=Path)
    a = ap.parse_args()
    a.out_dir.mkdir(parents=True, exist_ok=True)
    rc = (a.src_dir / "robot_control.py").read_text(encoding="utf-8")
    ht = (a.src_dir / "console.html").read_text(encoding="utf-8")
    (a.out_dir / "robot_control.py").write_text(patch_robot_control(rc), encoding="utf-8")
    (a.out_dir / "console.html").write_text(patch_html(ht), encoding="utf-8")
    print("candidates written:", a.out_dir / "robot_control.py", a.out_dir / "console.html")


if __name__ == "__main__":
    main()