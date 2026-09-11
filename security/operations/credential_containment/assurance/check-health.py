import json
import subprocess
from pathlib import Path

r = Path("tmp/task-credential-containment")
ssh = [
    "ssh",
    "-b",
    "192.168.2.6",
    "-i",
    "/Users/josephording/.ssh/id_ed25519_ihv_backup",
    "-o",
    "BatchMode=yes",
    "-o",
    "ConnectTimeout=10",
    "ihv@ihv-mac-studio",
]
command = (
    "export PATH=/Applications/Docker.app/Contents/Resources/bin:/usr/bin:/bin; cd /Users/"
    "ihv/chirpstack-docker; docker compose -f docker-compose.yml -f docker-compose.local-a"
    "rchive.yml ps --format json"
)
x = subprocess.run(ssh + [command], capture_output=True, text=True, timeout=30)
assert x.returncode == 0
services = [json.loads(line) for line in x.stdout.splitlines()]
proof = [
    {k: s.get(k) for k in ("Service", "State", "Health")}
    for s in services
    if s.get("Service")
    in (
        "chirpstack-local-archive",
        "chirpstack-local-replay",
        "chirpstack",
        "mosquitto",
        "mosquitto-archive",
        "postgres",
    )
]
assert any(
    s["Service"] == "chirpstack-local-replay"
    and s["State"] == "running"
    and s["Health"] == "healthy"
    for s in proof
)
assert any(
    s["Service"] == "chirpstack-local-archive"
    and s["State"] == "running"
    and s["Health"] == "healthy"
    for s in proof
)
(r / "assurance/health.json").write_text(json.dumps(proof, indent=2) + "\n")
print(json.dumps(proof, indent=2))
plan = json.loads((r / "device-token-plan.secret.json").read_text())
secrets = [
    plan["api_key"],
    (r / "replacement-password.secret").read_text(),
    (r / "replacement-key.secret").read_text(),
    Path("tmp/task-packet-permanent/verification-key.secret").read_text(),
]
for d in plan["devices"]:
    secrets.extend([d["before"]["credentialsId"], d["new_token"]])
diff = subprocess.check_output(["git", "diff"], text=True)
assert not any(v in diff for v in secrets)
error = (r / "archive-rotation-error.secret.txt").read_text()
assert not any(v in error for v in secrets)
print("Tracked diff and captured maintenance error contain no matched credential values")
