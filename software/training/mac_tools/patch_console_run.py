"""Add a 跑 (run) hold-button to the live console = walk policy at higher vx.

Speed study showed the deployed kissqy walk ONNX is stable to command ~0.55 but
saturates at ~0.35-0.40 m/s actual (servo speed limit, not falls). This adds
DIRECTIONS["run"]=(0.35,0,0) + a hold button; no training, no robotd change.
Base: the roulade-patched console files (current board state). If anchors fail,
re-fetch the live files — the board may have changed.

Usage: python patch_console_run.py SRC_DIR OUT_DIR
"""
from pathlib import Path
import argparse


def once(source, old, new):
    if source.count(old) != 1:
        raise ValueError("anchor missing or ambiguous: " + old[:70])
    return source.replace(old, new, 1)


def patch_robot_control(src):
    if '"run": (0.35' in src:
        raise ValueError("run direction already present")
    src = once(src, '    "forward": (0.18, 0.0, 0.0),\n',
               '    "forward": (0.18, 0.0, 0.0),\n    "run": (0.35, 0.0, 0.0),\n')
    compile(src, "robot_control.py", "exec")
    return src


def patch_html(src):
    if 'data-direction="run"' in src:
        raise ValueError("run button already present")
    if '<button data-drive="run"' in src:
        raise ValueError("stale data-drive run button present; remove it first")
    src = once(src, '<button class="accent" data-action="walk" disabled>启用行走</button>',
               '<button class="accent" data-action="walk" disabled>启用行走</button>\n'
               '          <button data-direction="run" disabled>跑（按住）</button>')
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
    print("run-button candidates written to", a.out_dir)


if __name__ == "__main__":
    main()