"""Replace the archive verifier key, prove reads, then disable the exposed key."""

import sys
import json
import os
import shlex
import subprocess
import time
import urllib.error
from pathlib import Path

# Preserve filename invocation without requiring PYTHONPATH.
if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from security.operations.credential_containment.ssh_arguments import (
    SSH_ARGUMENTS as _SSH_ARGUMENTS,
)
from sensors.thingsboard.thingsboard_auth import (
    load_authenticated_session,
    THINGSBOARD_CREDENTIALS_PATH,
    fetch_current_user,
)
from sensors.thingsboard.thingsboard_transport import session_request, api_request

root = Path("tmp/task-credential-containment")
old = Path("tmp/task-packet-permanent/verification-key.secret").read_text().strip()
old_id = json.loads(
    Path("tmp/task-packet-permanent/verification-key-metadata.json").read_text()
)["id"]["id"]
s = load_authenticated_session(THINGSBOARD_CREDENTIALS_PATH)
u = fetch_current_user(s)
p = root / "replacement-key.secret"
if p.exists():
    raise SystemExit("Replacement already exists; inspect progress before resuming")
new = session_request(
    s,
    path="/api/apiKey",
    method="POST",
    payload={
        "userId": u["id"],
        "description": "IHV archive verifier replacement 2026-09-10",
        "expirationTime": int((time.time() + 30 * 86400) * 1000),
        "enabled": True,
    },
)
value = new.pop("value").removeprefix("ApiKey ")
fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
with os.fdopen(fd, "w") as f:
    f.write(value)
(root / "replacement-key-metadata.json").write_text(json.dumps(new, indent=2) + "\n")
code = (
    "import sys,json,os,subprocess,urllib.request\nfrom pathlib import Path\nx=json.load(s"
    "ys.stdin);root=Path('/Users/ihv/chirpstack-docker');p=root/'.env.local-archive'\nold="
    "p.read_text();expected='ARCHIVE_THINGSBOARD_API_KEY='+x['old']\nassert expected in ol"
    "d.splitlines(),'Installed key differs'\nrequest=urllib.request.Request('https://tb.nr"
    "p-nautilus.io/api/auth/user',headers={'X-Authorization':'ApiKey '+x['new']})\nwith ur"
    "llib.request.urlopen(request,timeout=30) as r:assert json.load(r)['id']['id']==x['use"
    "r_id']\nupdated='\\n'.join('ARCHIVE_THINGSBOARD_API_KEY='+x['new'] if line==expected "
    "else line for line in old.splitlines())+'\\n'\ntmp=p.with_name('.env.local-archive.ro"
    "tation');fd=os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)\nwith os.fdopen(fd,'w"
    "') as f:f.write(updated)\nos.replace(tmp,p)\ncmd=['/Applications/Docker.app/Contents/"
    "Resources/bin/docker','compose','-f','docker-compose.yml','-f','docker-compose.local-"
    "archive.yml']\nr=subprocess.run(cmd+['up','-d','--no-deps','--force-recreate','chirps"
    "tack-local-replay'],cwd=root,capture_output=True)\nif r.returncode:raise SystemExit('"
    "Replay recreation failed; exposed key remains enabled')\ncheck=\"import os,json,urlli"
    "b.request; r=urllib.request.urlopen(urllib.request.Request('https://tb.nrp-nautilus.i"
    "o/api/auth/user',headers={'X-Authorization':'ApiKey '+os.environ['ARCHIVE_THINGSBOARD"
    "_API_KEY']}),timeout=30); print(json.dumps({'user_id':json.load(r)['id']['id']}))"
    "\"\nr=subprocess.run(cmd+['exec','-T','chirpstack-local-replay','python','-c"
    "',check],cwd=root,capture_output=True,text=True)\nassert r.returncode==0,'Running ver"
    "ifier authentication failed'\nassert json.loads(r.stdout)['user_id']==x['user_id']\np"
    "rint(json.dumps({'environment_updated':True,'replay_recreated':True,'running_key_auth"
    "enticated':True}))\n"
)
ssh = list(_SSH_ARGUMENTS)
r = subprocess.run(
    ssh + ["python3 -c " + shlex.quote(code)],
    input=json.dumps({"old": old, "new": value, "user_id": u["id"]["id"]}),
    text=True,
    capture_output=True,
    timeout=90,
)
if r.returncode:
    raise SystemExit(
        "Remote replacement failed; inspect secure state. Old key remains enabled."
    )
result = json.loads(r.stdout)
# Exercise the current production read and device-identity contract before revocation.
check = (
    Path(__file__).resolve().parents[2]
    / "diagnostics/transport_hardening/preflight-storage.py"
).read_text()
command = (
    "export PATH=/Applications/Docker.app/Contents/Resources/bin:/opt/homebrew/bin:/usr/bi"
    "n:/bin; cd /Users/ihv/chirpstack-docker; docker compose -f docker-compose.yml -f dock"
    "er-compose.local-archive.yml exec -T chirpstack-local-replay python -"
)
r = subprocess.run(ssh + [command], input=check, text=True, capture_output=True, timeout=90)
if r.returncode:
    raise SystemExit("Storage verification failed; old key remains enabled")
reads = json.loads(r.stdout)
assert reads and all(x.get("stored") is True for x in reads), (
    "Storage reads failed; old key remains enabled"
)
result["storage_reads"] = reads
revoked = session_request(s, path=f"/api/apiKey/{old_id}/enabled/false", method="PUT")
assert revoked["enabled"] is False
try:
    api_request(
        base_url=s.base_url,
        path="/api/auth/user",
        method="GET",
        headers={"X-Authorization": "ApiKey " + old},
        ssl_context=s.ssl_context,
        timeout_seconds=30,
    )
except urllib.error.HTTPError as e:
    assert e.code == 401, f"Unexpected rejection status {e.code}"
    result["old_key_http_status"] = e.code
else:
    raise SystemExit("Old key was accepted after disable")
result.update(
    {
        "old_key_disabled": True,
        "replacement_key_id": new["id"]["id"],
        "expiration_time": new["expirationTime"],
    }
)
(root / "rotation-result.json").write_text(json.dumps(result, indent=2) + "\n")
print(json.dumps(result, indent=2))
