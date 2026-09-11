"""Build containment evidence with maintained diagnostic source files."""

import sys
import ast
import json
import subprocess
import shlex
from pathlib import Path

# Preserve filename invocation without requiring PYTHONPATH.
if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from security.operations.credential_containment.ssh_arguments import (
    SSH_ARGUMENTS as _SSH_ARGUMENTS,
)

source = ast.parse(Path(__file__).with_name("consumer-inventory.py").read_text())
code = next(
    ast.literal_eval(n.value)
    for n in source.body
    if isinstance(n, ast.Assign)
    and any(isinstance(t, ast.Name) and t.id == "code" for t in n.targets)
)
ssh = list(_SSH_ARGUMENTS)
command = (
    "export PATH=/Applications/Docker.app/Contents/Resources/bin:/opt/homebrew/bin:/us"
    "r/bin:/bin; cd /Users/ihv/chirpstack-docker; docker compose -f docker-compose.yml"
    " -f docker-compose.local-archive.yml exec -T chirpstack-local-replay python -c "
) + shlex.quote(code)
try:
    r = subprocess.run(
        ssh + [command],
        input=Path("tmp/task-credential-containment/token-fingerprints.json").read_text(),
        text=True,
        capture_output=True,
        timeout=15,
    )
    print(r.returncode, len(json.loads(r.stdout)), r.stderr)
    Path("tmp/task-credential-containment/remote-consumers.json").write_text(r.stdout)
except subprocess.TimeoutExpired as e:
    print("timeout", e.stdout, e.stderr)
