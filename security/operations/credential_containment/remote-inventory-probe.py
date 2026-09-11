"""Build containment evidence with maintained diagnostic source files."""

import ast
import json
import subprocess
import shlex
from pathlib import Path

source = ast.parse(Path(__file__).with_name("consumer-inventory.py").read_text())
code = next(
    ast.literal_eval(n.value)
    for n in source.body
    if isinstance(n, ast.Assign)
    and any(isinstance(t, ast.Name) and t.id == "code" for t in n.targets)
)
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
