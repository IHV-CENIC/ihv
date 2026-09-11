import json
import subprocess

cfg = json.loads(subprocess.check_output(["kubectl", "config", "view", "-o", "json"]))
e = next(u["user"]["exec"] for u in cfg["users"] if u["name"] == "oidc")
r = subprocess.run(
    [e["command"], *e["args"], "--force-refresh"], capture_output=True, text=True, timeout=50
)
print("refresh exit", r.returncode)
if r.returncode == 0:
    x = json.loads(r.stdout)
    print("credential refreshed; expires", x.get("status", {}).get("expirationTimestamp"))
else:
    print("refresh failed; no credential output disclosed")
