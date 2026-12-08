import pathlib
p = pathlib.Path("/home/orangepi/duckweb/robot_control.py")
t = p.read_text()
old = '            if action == "walk":\n                self.driver, self.sequence = client, -1'
new = '            self._mouth(0.0)\n            if action == "walk":\n                self.driver, self.sequence = client, -1'
if old in t and t.count("self._mouth") < 5:
    t = t.replace(old, new, 1)
    p.write_text(t)
    print("added mouth-close on stand/wake/sit")
else:
    print("skip")
