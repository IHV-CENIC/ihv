"""Map current device credentials to managed consumers without printing values."""

import json
import base64
import subprocess
import hashlib
import shlex
import yaml
from pathlib import Path
from sensors.thingsboard.thingsboard_auth import (
    load_authenticated_session,
    THINGSBOARD_CREDENTIALS_PATH,
)
from sensors.thingsboard.thingsboard_transport import session_request

root = Path("tmp/task-credential-containment")
s = load_authenticated_session(THINGSBOARD_CREDENTIALS_PATH)
cfg = yaml.safe_load(THINGSBOARD_CREDENTIALS_PATH.read_text())
password = cfg["thingsboard"]["auth"]["password"]
devices = session_request(s, path="/api/tenant/devices?pageSize=100&page=0", method="GET")
assert not devices["hasNext"]
tokens = {}
out = {}
for d in devices["data"]:
    identifier = d["id"]["id"]
    c = session_request(s, path=f"/api/device/{identifier}/credentials", method="GET")
    assert c["credentialsType"] == "ACCESS_TOKEN"
    tokens[identifier] = c["credentialsId"]
    out[identifier] = {"name": d["name"], "references": []}
password_refs = []
for ns in ("ihv-cenic", "nrp-thingsboard"):
    for kind in ("secrets", "configmaps", "deployments", "cronjobs"):
        objects = json.loads(
            subprocess.check_output(["kubectl", "-n", ns, "get", kind, "-o", "json"])
        )["items"]
        for obj in objects:
            if kind == "secrets":
                raw = b"\n".join(base64.b64decode(v) for v in obj.get("data", {}).values())
            else:
                raw = json.dumps(obj).encode()
            ref = {"namespace": ns, "kind": kind, "name": obj["metadata"]["name"]}
            if password.encode() in raw:
                password_refs.append(ref)
            for identifier, token in tokens.items():
                if token.encode() in raw:
                    out[identifier]["references"].append(ref)
code = (
    "import os,json,sys,hashlib\nfrom sensors.chirpstack.local_archive.postgres_connection"
    " import open_postgres_connection\nprint('inventory: input',file=sys.stderr,flush=True"
    ");x=json.load(sys.stdin);lookup=x['tokens'];out=[];print('inventory: decoded',file=sy"
    "s.stderr,flush=True)\nfor key in ('ARCHIVE_POSTGRES_DSN','CHIRPSTACK_CORE_POSTGRES_DS"
    "N'):\n print('inventory: connecting '+key,file=sys.stderr,flush=True)\n with open_pos"
    "tgres_connection(os.environ[key]) as c:\n  with c.cursor() as q:\n   print('inventory"
    ": connected',file=sys.stderr,flush=True)\n   q.execute('SET TRANSACTION READ ONLY')\n"
    '   q.execute("SET LOCAL statement_timeout=\'10s\'")\n   q.execute("select dev_eui,var'
    "iables from ihv_archive.sink_configurations\" if key=='ARCHIVE_POSTGRES_DSN' else \"s"
    "elect encode(dev_eui,'hex'),variables from device\")\n   for eui,variables in q.fetc"
    "hall():\n    token=variables.get('ThingsBoardAccessToken','');digest=hashlib.sha256(t"
    "oken.encode()).hexdigest()\n    ids=[identifier for identifier,v in lookup.items() if"
    " v==digest]\n    if token:out.append({'dev_eui':eui,'database':key,'device_ids':ids})"
    "\nprint(json.dumps(out))\n"
)
ssh = [
    "ssh",
    "-b",
    "192.168.2.6",
    "-i",
    "/Users/josephording/.ssh/id_ed25519_ihv_backup",
    "-o",
    "BatchMode=yes",
    "ihv@ihv-mac-studio",
]
command = (
    "export PATH=/Applications/Docker.app/Contents/Resources/bin:/opt/homebrew/bin:/us"
    "r/bin:/bin; cd /Users/ihv/chirpstack-docker; docker compose -f docker-compose.yml"
    " -f docker-compose.local-archive.yml exec -T chirpstack-local-replay python -c "
) + shlex.quote(code)
(root / "consumer-partial.json").write_text(
    json.dumps({"devices": out, "password_references": password_refs}, indent=2) + "\n"
)
print("Managed inventory saved", flush=True)
fingerprints = {
    "tokens": {k: hashlib.sha256(v.encode()).hexdigest() for k, v in tokens.items()}
}
(root / "token-fingerprints.json").write_text(json.dumps(fingerprints))
try:
    r = subprocess.run(
        ssh + [command],
        input=json.dumps(fingerprints),
        text=True,
        capture_output=True,
        timeout=15,
    )
except subprocess.TimeoutExpired as e:
    print("remote_timeout", e.stdout, e.stderr, flush=True)
    raise SystemExit(1)
print(r.stderr)
assert r.returncode == 0, "Remote consumer inventory failed"
for ref in json.loads(r.stdout):
    for identifier in ref["device_ids"]:
        out[identifier]["references"].append(
            {k: v for k, v in ref.items() if k != "device_ids"}
        )
result = {"devices": out, "password_references": password_refs}
(root / "consumer-inventory.json").write_text(json.dumps(result, indent=2) + "\n")
print(json.dumps(result, indent=2))
