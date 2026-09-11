"""Apply the frozen token plan over SSH without disclosing token values."""

import sys
import subprocess
import shlex
import json
import os
from pathlib import Path

# Preserve filename invocation without requiring PYTHONPATH.
if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from security.operations.credential_containment.ssh_arguments import (
    SSH_ARGUMENTS as _SSH_ARGUMENTS,
)

root = Path("tmp/task-credential-containment")
ssh = list(_SSH_ARGUMENTS)
base = (
    "export PATH=/Applications/Docker.app/Contents/Resources/bin:/opt/homebrew/bin:/usr/bi"
    "n:/bin; cd /Users/ihv/chirpstack-docker; "
)
compose = "docker compose -f docker-compose.yml -f docker-compose.local-archive.yml "
r = subprocess.run(
    ssh + [base + compose + "stop chirpstack-local-replay"],
    capture_output=True,
    text=True,
    timeout=45,
)
assert r.returncode == 0, "Replay pause failed"
print("Replay paused; raw archive remains active", flush=True)
remote_code = Path(__file__).with_name("rotate-archive-tokens.py").read_text()
wrapper = """import json,sys,subprocess,os
from pathlib import Path
os.environ['PATH']='/Applications/Docker.app/Contents/Resources/bin:/opt/homebrew/bin:/usr/bin:/bin'
os.chdir('/Users/ihv/chirpstack-docker')
plan=json.load(sys.stdin)
cmd=['docker','compose','-f','docker-compose.yml','-f','docker-compose.local-archive.yml']
container=subprocess.check_output(cmd+['ps','-q','postgres'],text=True).strip()
metadata=json.loads(subprocess.check_output(['docker','inspect',container],text=True))[0]
env=dict(x.split('=',1) for x in metadata['Config']['Env'] if '=' in x)
plan['core_admin']={'host':'postgres','dbname':'chirpstack','user':env['POSTGRES_USER'],'password':env['POSTGRES_PASSWORD']}
code=CODE_VALUE
result=subprocess.run(cmd+['exec','-T','chirpstack-local-archive','python','-c',code],input=json.dumps(plan),text=True)
raise SystemExit(result.returncode)
""".replace("CODE_VALUE", repr(remote_code))
command = "python3 -c " + shlex.quote(wrapper)
with (root / "archive-token-results.jsonl").open("w") as output:
    r = subprocess.run(
        ssh + [command],
        input=(root / "device-token-plan.secret.json").read_text(),
        stdout=output,
        stderr=subprocess.PIPE,
        text=True,
        timeout=600,
    )
if r.returncode:
    fd = os.open(
        root / "archive-rotation-error.secret.txt",
        os.O_WRONLY | os.O_CREAT | os.O_TRUNC,
        0o600,
    )
    os.fchmod(fd, 0o600)
    with os.fdopen(fd, "w") as error_file:
        error_file.write(r.stderr)
    print(
        (
            "Rotation stopped. Replay remains paused. Inspect results and reconcile before"
            " resuming."
        )
    )
    raise SystemExit(1)
rows = [
    json.loads(line)
    for line in (root / "archive-token-results.jsonl").read_text().splitlines()
]
assert len(rows) == 26
r = subprocess.run(
    ssh + [base + compose + "start chirpstack-local-replay"],
    capture_output=True,
    text=True,
    timeout=45,
)
assert r.returncode == 0, "Replay resume failed"
print("Rotated 26 tokens; old tokens rejected; both consumers updated; replay resumed")
