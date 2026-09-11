"""Read the upload stage and latest watchdog verdict without credential output."""

import json
from pathlib import Path
import subprocess

remote = (
    'import json,pathlib,subprocess\nroot=pathlib.Path.home()\nstate=json.loads((root/"Lib'
    'rary/Application Support/IHV/nightly-upload-state.json").read_text())\nlines=subproce'
    'ss.check_output(["tail","-n","15",str(root/"Library/Logs/ihv/chirpstack-archive-watch'
    'dog.log")],text=True).splitlines()\nobservations=[]\nfor line in lines:\n try: p=json'
    '.loads(line)\n except ValueError: continue\n if isinstance(p,dict) and "checks" in p:'
    '\n  observations.append({"observed_at":p.get("observed_at"),"healthy":p.get("healthy"'
    '),"nightly_upload":next((c for c in p["checks"] if c["name"]=="nightly-upload"),None)'
    ',"heartbeat":next((c for c in p["checks"] if c["name"]=="external-heartbeat"),None)})'
    '\nprint(json.dumps({"upload":state,"watchdog":observations[-3:]},indent=2))\n'
)
result = subprocess.run(
    [
        "ssh",
        "-i",
        str(Path.home() / ".ssh/id_ed25519_ihv_backup"),
        "-o",
        "IdentitiesOnly=yes",
        "-o",
        "BatchMode=yes",
        "-o",
        "ConnectTimeout=10",
        "ihv@ihv-mac-studio.localdomain",
        "python3 -",
    ],
    input=remote,
    text=True,
    capture_output=True,
    check=True,
)
print(result.stdout)
with Path("tmp/task-nightly-upload/observations.jsonl").open("a") as f:
    f.write(json.dumps(json.loads(result.stdout)) + "\n")
