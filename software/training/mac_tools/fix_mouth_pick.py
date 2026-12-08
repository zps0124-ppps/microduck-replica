import pathlib
p = pathlib.Path("/home/orangepi/duckweb/robot_control.py")
t = p.read_text()
# The blanket mouth-close runs after pick's mouth-open, undoing it.
# Make it conditional: skip for pick.
old = "            self._mouth(0.0)\n            if action == \"walk\":"
new = "            if action != \"pick\":\n                self._mouth(0.0)\n            if action == \"walk\":"
if old in t:
    t = t.replace(old, new, 1)
    p.write_text(t)
    print("fixed: mouth-close skips pick")
else:
    print("anchor not found")
