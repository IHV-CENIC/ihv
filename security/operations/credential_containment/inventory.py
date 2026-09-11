"""Inventory verifier key references without disclosing credentials."""

import base64
import hashlib
import json
import subprocess
import shlex
from pathlib import Path
from sensors.thingsboard.thingsboard_auth import (
    load_authenticated_session,
    THINGSBOARD_CREDENTIALS_PATH,
    fetch_current_user,
)
from sensors.thingsboard.thingsboard_transport import session_request

root = Path("tmp/task-credential-containment")
old = Path("tmp/task-packet-permanent/verification-key.secret").read_text().strip()
s = load_authenticated_session(THINGSBOARD_CREDENTIALS_PATH)
u = fetch_current_user(s)
keys = session_request(
    s, path=f"/api/apiKeys/{u['id']['id']}?pageSize=100&page=0", method="GET"
)
rows = [
    {
        k: v
        for k, v in x.items()
        if k in ("id", "description", "enabled", "expired", "expirationTime", "createdTime")
    }
    for x in keys["data"]
]
refs = []
for ns in ("ihv-cenic", "nrp-thingsboard"):
    data = json.loads(
        subprocess.check_output(["kubectl", "-n", ns, "get", "secrets", "-o", "json"])
    )
    for obj in data["items"]:
        for k, v in obj.get("data", {}).items():
            if old.encode() in base64.b64decode(v):
                refs.append({"namespace": ns, "secret": obj["metadata"]["name"], "field": k})
code = (
    "import sys,json,hashlib\nfrom pathlib import Path\np=Path('/Users/ihv/chirpstack-dock"
    "er/.env.local-archive')\nlines=dict(x.split('=',1) for x in p.read_text().splitlines("
    ") if '=' in x and not x.startswith('#'))\nexpected=json.load(sys.stdin)['digest']\npr"
    "int(json.dumps({'archive_key_matches':hashlib.sha256(lines.get('ARCHIVE_THINGSBOARD_A"
    "PI_KEY','').encode()).hexdigest()==expected,'environment_mode':oct(p.stat().st_mode &"
    " 0o777)}))\n"
)

r = subprocess.run(
    [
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
        "python3 -c " + shlex.quote(code),
    ],
    input=json.dumps({"digest": hashlib.sha256(old.encode()).hexdigest()}),
    text=True,
    capture_output=True,
    timeout=30,
)
assert r.returncode == 0, "Remote key comparison failed"
result = {
    "keys": rows,
    "has_next": keys.get("hasNext"),
    "kubernetes_references": refs,
    "remote": json.loads(r.stdout),
}
(root / "inventory.json").write_text(json.dumps(result, indent=2) + "\n")
print(json.dumps(result, indent=2))
