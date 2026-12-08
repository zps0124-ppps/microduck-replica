import pathlib

p = pathlib.Path("/home/orangepi/duckweb/robot_control.py")
t = p.read_text()

# Replace the pick mouth-open with open + auto-close timer
old = '                if action == "pick":\n                    self._mouth(0.8)\n'
new = ('                if action == "pick":\n'
       '                    self._mouth(0.8)\n'
       '                    import threading\n'
       '                    if hasattr(self, "_mouth_timer") and self._mouth_timer:\n'
       '                        self._mouth_timer.cancel()\n'
       '                    self._mouth_timer = threading.Timer(4.5, lambda: self._mouth(0.0))\n'
       '                    self._mouth_timer.daemon = True\n'
       '                    self._mouth_timer.start()\n')

if old in t:
    t = t.replace(old, new, 1)
    p.write_text(t)
    print("added 4.5s auto-close timer after pick")
else:
    print("anchor not found")
