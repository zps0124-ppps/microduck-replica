import pathlib

# 1. duckconsole.py: add /api/console/robotd route
dc = pathlib.Path("/home/orangepi/duckweb/duckconsole.py")
t = dc.read_text()
anchor = '        if path != "/api/console/action" or not isinstance(data.get("action"), str):'
route = '''        if path == "/api/console/robotd":
            act = data.get("action", "start")
            if act not in ("start", "stop", "restart"):
                return self._json(dict(ok=False, reason="无效操作"), 400)
            try:
                result = subprocess.run(["systemctl", "--user", act, "robotd-dev.service"],
                                        capture_output=True, text=True, timeout=10)
            except (OSError, subprocess.TimeoutExpired):
                return self._json(dict(ok=False, reason="服务操作超时"), 503)
            if result.returncode:
                return self._json(dict(ok=False, reason=result.stderr.strip()[:120] or "服务操作失败"), 503)
            return self._json(dict(ok=True, message=f"robotd {act} 完成"))
'''
if "/api/console/robotd" not in t:
    t = t.replace(anchor, route + anchor, 1)
    dc.write_text(t)
    print("duckconsole: robotd route added")
else:
    print("duckconsole: route already exists")

# 2. console.html: add button + inline JS
ch = pathlib.Path("/home/orangepi/duckweb/console.html")
h = ch.read_text()
btn_anchor = '<div class="control-footer">'
btn = '''<div class="control-footer" style="margin-bottom:8px">
          <button id="robotd-start" class="accent">启动机器人</button>
          <button id="robotd-stop" class="stop">停止机器人</button>
          <span id="robotd-status" role="status" style="font-size:13px;margin-left:8px"></span>
        </div>
        <script>
        ["start","stop"].forEach(act => {
          document.getElementById("robotd-"+act).onclick = async () => {
            const el = document.getElementById("robotd-status");
            el.textContent = "正在"+(act==="start"?"启动":"停止")+"…";
            try {
              const r = await (await fetch("/api/console/robotd",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({action:act})})).json();
              el.textContent = r.ok ? (r.message||"完成") : (r.reason||"失败");
            } catch { el.textContent = "连接中断"; }
          };
        });
        </script>
        '''
if "robotd-start" not in h:
    h = h.replace(btn_anchor, btn + btn_anchor, 1)
    ch.write_text(h)
    print("console.html: robotd buttons added")
else:
    print("console.html: buttons already exist")
