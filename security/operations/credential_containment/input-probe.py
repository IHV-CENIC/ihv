"""Probe containment input transport using the shared SSH connection settings."""

from pathlib import Path
import sys
import json
import subprocess
import shlex

# Preserve filename invocation without requiring PYTHONPATH.
if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from security.operations.credential_containment.ssh_arguments import (
    SSH_ARGUMENTS as _SSH_ARGUMENTS,
)

ssh = list(_SSH_ARGUMENTS)
code = (
    "import sys,json;print('started',file=sys.stderr,flush=True);x=json.load(sys.stdin);pr"
    "int(len(x['tokens']))"
)
command = (
    "export PATH=/Applications/Docker.app/Contents/Resources/bin:/usr/bin:/bin; cd /Us"
    "ers/ihv/chirpstack-docker; docker compose -f docker-compose.yml -f docker-compose"
    ".local-archive.yml exec -T chirpstack-local-replay python -c "
) + shlex.quote(code)
try:
    r = subprocess.run(
        ssh + [command],
        input=json.dumps({"tokens": {str(i): "x" * 64 for i in range(29)}}),
        text=True,
        capture_output=True,
        timeout=10,
    )
    print(r.returncode, r.stdout, r.stderr)
except subprocess.TimeoutExpired as e:
    print("timeout", e.stdout, e.stderr)
