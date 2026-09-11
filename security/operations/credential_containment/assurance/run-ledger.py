"""Build containment evidence with maintained diagnostic source files."""

import subprocess
import json
import shlex
import sys
from pathlib import Path
from datetime import datetime, timezone

# Preserve filename invocation without requiring PYTHONPATH.
if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[4]))

from security.operations.credential_containment.ssh_arguments import (
    SSH_ARGUMENTS as _SSH_ARGUMENTS,
)

r = Path("tmp/task-credential-containment")
plan = json.loads((r / "device-token-plan.secret.json").read_text())
plan["cutoff"] = datetime.fromtimestamp(
    (r / "archive-token-results.jsonl").stat().st_mtime, timezone.utc
).isoformat()
ssh = list(_SSH_ARGUMENTS)
command = (
    "export PATH=/Applications/Docker.app/Contents/Resources/bin:/usr/bin:/bin; cd /Us"
    "ers/ihv/chirpstack-docker; docker compose -f docker-compose.yml -f docker-compose"
    ".local-archive.yml exec -T chirpstack-local-replay python -c "
) + shlex.quote(Path(__file__).with_name("live-ledger.py").read_text())
x = subprocess.run(
    ssh + [command], input=json.dumps(plan), capture_output=True, text=True, timeout=45
)
if x.returncode:
    print("Ledger probe failed", x.returncode)
    raise SystemExit(1)
result = json.loads(x.stdout)
result["cutoff"] = plan["cutoff"]
name = sys.argv[1] if len(sys.argv) > 1 else "ledger-initial.json"
(r / "assurance" / name).write_text(json.dumps(result, indent=2) + "\n")
print(json.dumps({k: v for k, v in result.items() if k != "recent_devices"}, indent=2))
print("Devices observed:", len(result["recent_devices"]))
